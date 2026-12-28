from __future__ import annotations

import asyncio
import os
import signal
import time
from collections.abc import Callable
from enum import StrEnum, auto
from typing import TYPE_CHECKING, ClassVar

from pydantic import Field, InstanceOf
from pydantic.json_schema import SkipJsonSchema

from corio import Path, dm
from corio.function import cp
from corio.shell.dsl.expression import Expression
from xah.toolsets.base.exposure import Exposed

if TYPE_CHECKING:
    from io import BufferedWriter


class TerminalStatus(StrEnum):
    """

    Lifecycle state of a background terminal.

    """

    CREATED = auto()
    RUNNING = auto()
    COMPLETED = auto()
    TIMED_OUT = auto()
    KILLED = auto()
    FAILED = auto()


class TerminalInput(dm.Base):
    """

    Raw text sent to a terminal, with the log line recording it.

    """

    raw: str
    log: str
    newline: bool


class Terminal(dm.Base):
    """

    A background process with captured output and sent input in its log.

    """

    READ_CHUNK_SIZE: ClassVar[int] = 4096
    TAIL_LENGTH: ClassVar[int] = 256
    DIFF_BYTES: ClassVar[int] = 256 * 1024
    TRANSCRIPT_CHARS: ClassVar[int] = 8 * 1024 * 1024
    id: Exposed[str] = Field(description="Identifier used by the terminal management tools.")
    expression: InstanceOf[Expression] = Field(description="DSL expression being run.", exclude=True)
    timeout: Exposed[int | None] = Field(default=None, description="Maximum execution time in seconds; None means no timeout.")
    cwd: Exposed[str] = Field(description="Working directory used by the command.")
    output_path: Exposed[Path] = Field(description="File receiving captured stdout, stderr, and logged input.")
    env: dict[str, str] = Field(default_factory=os.environ.copy, exclude=True, repr=False)
    on_status: SkipJsonSchema[Callable[[], str] | None] = Field(default=None, exclude=True)
    status: Exposed[TerminalStatus] = Field(
        default=TerminalStatus.CREATED,
        description="Lifecycle state of the process.",
    )
    output_size: Exposed[int] = Field(
        default=0,
        description="Byte size of the terminal log, including captured output and sent input.",
    )
    was_background: Exposed[bool] = Field(
        default=False,
        description="Whether the launching tool call returned before the process finished.",
    )
    exit_code: Exposed[int | None] = Field(
        default=None,
        description="Process exit code once the process has finished.",
    )

    _started_at: float = 0
    _last_output_at: float = 0
    _finished_at: float = 0
    _process_handle: asyncio.subprocess.Process | None = None

    @property
    def runtime(self) -> float:
        """

        Seconds from start until finish or now.

        """
        finished_at = self._finished_at or time.monotonic()
        return finished_at - self._started_at

    @property
    def output_idle(self) -> float:
        """

        Seconds since the last captured output.

        """
        return time.monotonic() - self._last_output_at

    def tail(self, length: int | None = None) -> str:
        """

        Read the last bytes of the terminal log.

        """
        if length is None:
            length = self.TAIL_LENGTH
        with self.output_path.open("rb") as file:
            file.seek(max(self.output_size - length, 0))
            output = file.read(length).decode(errors="replace")
        return output.strip()

    @property
    def transcript(self) -> Exposed[str]:
        """

        Read the current saved log on access, up to 8 Mi characters. Display only
        the slice you need. Use ranged file reads for larger logs.

        """
        text = self.read_output(self.TRANSCRIPT_CHARS + 1)
        if len(text) > self.TRANSCRIPT_CHARS:
            raise ValueError('Large terminal log. Use tool.files.read on output_path with offset and limit.')
        return text

    def read_output(self, max_chars: int | None = None) -> str:
        """

        Read up to a character limit from the terminal log.

        """
        with self.output_path.open(
            "r",
            encoding="utf-8",
            errors="replace",
            newline="",
        ) as file:
            return file.read(max_chars)

    @cp
    def process(self) -> asyncio.Task[None]:
        """

        Start the subprocess task and record when it began.

        """
        self._started_at = time.monotonic()
        self._last_output_at = self._started_at
        return asyncio.create_task(self._run())

    def set(self, status: TerminalStatus) -> None:
        """

        Update the status and notify the callback when it changes.

        """
        if self.status == status:
            return
        self.status = status
        if self.on_status:
            self.on_status()

    async def start(self) -> TerminalStatus:
        """

        Create the log and start the subprocess task.

        """
        self.status = TerminalStatus.RUNNING
        self.output_path.parent.mkdirf()
        self.output_path.touch()
        self.process
        return self.status

    async def send(self, terminal_input: TerminalInput) -> None:
        """

        Log and write input to the process stdin.

        """
        raw = terminal_input.raw
        if terminal_input.newline:
            raw += "\n"

        with self.output_path.open("a", encoding="utf-8", newline="") as log_file:
            log_file.write(terminal_input.log)
            log_file.flush()
        self.output_size += len(terminal_input.log.encode("utf-8"))

        self._process_handle.stdin.write(raw.encode("utf-8"))
        await self._process_handle.stdin.drain()

    async def _read(self, stream: asyncio.StreamReader, output_file: BufferedWriter) -> None:
        """

        Copy subprocess output into the terminal log as it arrives.

        """
        while chunk := await stream.read(self.READ_CHUNK_SIZE):
            output_file.write(chunk)
            output_file.flush()
            self.output_size += len(chunk)
            self._last_output_at = time.monotonic()

    async def _run(self) -> None:
        """

        Run the subprocess, capture its streams, and record its final status.

        """
        readers = []
        terminated = False
        output_file = self.output_path.open("ab")
        try:
            process = await asyncio.create_subprocess_exec(
                self.expression.name,
                *self.expression.tokens(args_only=True),
                cwd=self.cwd,
                env=self.env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
            self._process_handle = process
            readers = [
                asyncio.create_task(self._read(process.stdout, output_file)),
                asyncio.create_task(self._read(process.stderr, output_file)),
            ]
            try:
                await asyncio.wait_for(process.wait(), timeout=self.timeout)
            except TimeoutError:
                self.set(TerminalStatus.TIMED_OUT)
            except asyncio.CancelledError:
                self.set(TerminalStatus.KILLED)
                raise
            finally:
                if self.status in (TerminalStatus.TIMED_OUT, TerminalStatus.KILLED):
                    for reader in readers:
                        reader.cancel()
                    await self._terminate(process)
                    terminated = True
                await asyncio.gather(*readers, return_exceptions=True)

            self.exit_code = process.returncode
            if self.status == TerminalStatus.RUNNING:
                status = TerminalStatus.COMPLETED if process.returncode == 0 else TerminalStatus.FAILED
                self.set(status)
        except asyncio.CancelledError:
            if self._process_handle and not terminated:
                await self._terminate(self._process_handle)
            self.set(TerminalStatus.KILLED)
            raise
        except OSError as error:
            self.set(TerminalStatus.FAILED)
            error_text = str(error).encode()
            output_file.write(error_text)
            output_file.flush()
            self.output_size += len(error_text)
        finally:
            if self._process_handle is not None:
                self._process_handle.stdin.close()
            output_file.close()
            self._finished_at = time.monotonic()
            self._process_handle = None
            self.on_status = None

    async def _terminate(self, process: asyncio.subprocess.Process) -> None:
        """

        Kill the whole process group of a stopped subprocess.

        """
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return

    async def kill(self) -> TerminalStatus:
        """

        Cancel the process task unless it already finished.

        """
        if self.process.done():
            return self.status
        self.process.cancel()
        await asyncio.gather(self.process, return_exceptions=True)
        return self.status

