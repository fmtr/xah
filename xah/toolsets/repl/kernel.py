import ast
import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack

from corio import Path, dm, strings
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.repl.catalog import Catalog
from pydantic_ai import ModelRetry, ToolFailed
from pydantic_monty import (
    AsyncFunctionSnapshot, AsyncMonty, AsyncMontySession, MontyComplete,
    MontyError, MontyRuntimeError, ResourceLimits,
)

from xah.toolsets.repl.approval import CellDeclined, scope
from xah.toolsets.repl.expose import wrap


type Dispatch = Callable[[str, dict], Awaitable[dm.Base | str]]

LIMITS: ResourceLimits = dict(
    max_suspensions=Threshold.REPL_SUSPENSIONS,
    max_feed_duration_secs=Threshold.CELL_COMPUTE_SECONDS,
    max_memory=Threshold.REPL_MEMORY_BYTES,
    max_recursion_depth=Threshold.REPL_RECURSION_DEPTH,
)
MAX_CODE = Threshold.CELL_CODE_CHARS
MAX_OUTPUT = Threshold.CELL_OUTPUT_CHARS
TRUNCATED = '…[truncated]'
RESET_NOTICE = 'REPL reset. Variables and definitions were lost. Earlier tool calls were not rolled back.'
MAX_CALLS = Threshold.CELL_TOOL_CALLS
_DISPLAY = Path(__file__).with_name('display.py').read_text()


def _with_display(code: str) -> str:
    """

    Wrap a trailing expression in ``_show`` so Monty renders it.

    """
    # Render inside Monty: converting the final value on the host unwraps protected models.
    body = ast.parse(code).body
    if not body or not isinstance(body[-1], ast.Expr):
        return code
    last = body[-1]
    lines = code.encode().splitlines(keepends=True)
    before = b''.join(lines[:last.lineno - 1]) + lines[last.lineno - 1][:last.col_offset]
    expression = ast.get_source_segment(code, last)
    return f'{before.decode()}_show(({expression}))'


class Kernel:
    """

    Serialize cells against one session's Monty interpreter. Refresh the tool
    catalogue independently of user variables and scope approvals to one cell.

    """

    def __init__(self, catalog: Catalog) -> None:
        """

        Start an unstarted kernel bound to one tool catalog.

        """
        self.catalog = catalog
        self._loaded: Catalog | None = None
        self._lock = asyncio.Lock()
        self._stack = AsyncExitStack()
        self._session: AsyncMontySession | None = None
        self._remaining = LIMITS['max_suspensions']
        self._pending_notice = ''

    def _response(self, output: str) -> str:
        """

        Prepend any pending reset notice and cap the output length.

        """
        if self._pending_notice:
            output = '\n'.join((self._pending_notice, output))
            self._pending_notice = ''
        if len(output) > MAX_OUTPUT:
            return output[:MAX_OUTPUT - len(TRUNCATED)] + TRUNCATED
        return output.rstrip('\n')

    async def aclose(self) -> None:
        """

        Discard the Monty session and release its resources.

        """
        self._session = None
        self._remaining = LIMITS['max_suspensions']
        await self._stack.aclose()

    async def execute(self, code: str, dispatch: Dispatch, *, catalog: Catalog | None = None) -> str:
        """

        Run one cell under the lock, dispatching tool calls and reporting failures.

        """
        catalog = self.catalog if catalog is None else catalog
        output = ''

        def capture(stream: str, text: str) -> None:
            """

            Accumulate streamed output up to the output cap.

            """
            nonlocal output
            output += text[:MAX_OUTPUT + 1 - len(output)]

        async with self._lock:
            if len(code) > MAX_CODE:
                return self._response(f'ValueError: code exceeds {MAX_CODE} characters')
            token = scope.set(set())
            try:
                if self._session is None:
                    pool = await self._stack.enter_async_context(AsyncMonty(max_processes=1))
                    self._session = await self._stack.enter_async_context(pool.checkout(limits=LIMITS))
                    self._loaded = None
                if catalog is not self._loaded:
                    await self._session.feed_run(strings.join([catalog.bootstrap, _DISPLAY], sep='\n'))
                    self._loaded = catalog

                calls = 0
                lookup = dict.fromkeys(catalog.names, dispatch)
                step = await self._session.feed_start(
                    _with_display(code), print_callback=capture, external_lookup=lookup,
                )
                while not isinstance(step, MontyComplete):
                    # Monty charges every host suspension, including lazy attributes.
                    self._remaining -= 1
                    if not self._remaining:
                        await self.aclose()
                        self._pending_notice = f'Cell stopped: suspension budget reached. {RESET_NOTICE}'
                        return self._response(output)
                    if not isinstance(step, AsyncFunctionSnapshot) or step.object_id or step.is_os_function:
                        step = await step.resume_auto()
                        continue
                    name = step.function_name
                    if name not in lookup:
                        step = await step.resume_auto()
                        continue
                    calls += 1
                    try:
                        if calls > MAX_CALLS:
                            raise RuntimeError('Tool call limit exceeded')
                        value = await dispatch(catalog.names[name], step.kwargs)
                        result = value if isinstance(value, str) else wrap(value)
                    except CellDeclined as error:
                        await self.aclose()
                        return self._response(f'Cell stopped: declined call #{calls}. {RESET_NOTICE} {error}')
                    except (ModelRetry, ToolFailed) as error:
                        message = f'{type(error).__name__}: {error}'
                        step = await step.resume({'exception': Exception(message)})
                    except Exception as error:
                        step = await step.resume({'exception': error})
                    else:
                        step = await step.resume({'return_value': result})

            except asyncio.CancelledError:
                # Cancellation has no response, so notify the next cell instead.
                self._pending_notice = f'Previous cell cancelled. {RESET_NOTICE}'
                await self.aclose()
                raise
            except (SyntaxError, RecursionError) as error:
                capture('stderr', f'{type(error).__name__}: {error}')
            except MontyError as error:
                cause = error.exception() if isinstance(error, MontyRuntimeError) else None
                if isinstance(cause, (TimeoutError, MemoryError)):
                    notice = f'{type(cause).__name__}: {RESET_NOTICE}'
                    self._pending_notice = strings.join([self._pending_notice, notice], sep='\n')
                    await self.aclose()
                capture('stderr', str(error))

            finally:
                scope.reset(token)

            # A dump omits host objects. Never silently restore a partial namespace.
            if self._remaining <= MAX_CALLS:
                await self.aclose()
                self._pending_notice = f'REPL suspension budget reached. {RESET_NOTICE}'
            elif self._remaining <= 4 * MAX_CALLS:
                self._pending_notice = (
                    f'REPL checkout: {self._remaining} suspensions left. '
                    f'Checkpoint now; variables reset after a cell with {MAX_CALLS} or fewer remaining.'
                )
            return self._response(output)
