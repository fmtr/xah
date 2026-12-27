from functools import cached_property

import pytest
from acp.schema import FileEditToolCallContent, ToolCallProgress, ToolCallStart
from corio import jsn
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.options.base import Policies
from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.shell.toolset import Shell as ShellBase
from xah.toolsets.terminal.terminal import Terminal
from xah.toolsets.terminal.toolset import Terminals


@pytest.mark.asyncio
async def test_terminal_model_returns_separate_from_acp_log_projection(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['xah'])
    head, tail = 'BATCH-HEADER-16', 'BATCH-FOOTER-52'
    size = Terminal.DIFF_BYTES + 1
    script = f"printf '%s\\n%0{size}d\\n%s\\n' {head} 0 {tail}"
    small_script = "printf '%s%s' small- log-39"
    interactive_script = "IFS= read -r value; printf 'echo:%s\\n' \"$value\""
    monkeypatch.setattr(ShellBase.Tools[0], 'QUICK_COMPLETION_TIMEOUT', 0.5)

    cells = [
        f'small = tool.shell.run(script={small_script!r}, timeout=10)',
        'print(tool.terminals.status(terminal_id=small.terminal.id).terminal.status)',
        f'large = tool.shell.run(script={script!r}, timeout=10)\nprint(large.terminal.output_size)',
        'checked = tool.terminals.status(terminal_id=large.terminal.id)\nprint(checked.terminal.output_size)',
        'print(checked.terminal.transcript.splitlines()[0], checked.terminal.transcript.splitlines()[-1])',
        'print(checked.terminal.transcript)',
        f'live = tool.shell.run(script={interactive_script!r}, timeout=10)',
        'sent = tool.terminals.send(terminal_id=live.terminal.id, text="sample-47")\nprint(sent.input_id)',
        'print(sent.terminal.transcript.splitlines()[-1])',
        'failed = tool.shell.run(script="exit 7", timeout=10)',
    ]
    remaining = iter(cells)
    returns = []

    async def respond(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                returns.append(part.content)
                yield 'Done.'
                return
        code = next(remaining)
        yield {0: DeltaToolCall(name='execute', json_args=jsn.to_json({'code': code}))}

    class Shell(ShellBase):
        POLICY = Policies.FULL

    class Runtime(HarnessAcp):
        @classes
        def Toolsets(cls):
            return [Shell, Terminals]

        @classes
        def Providers(cls):
            return []

        @property
        def stock_models(self):
            return [FunctionModel(stream_function=respond)]

        @cached_property
        def session_store(self):
            return MemorySessionStore()

    runtime = Runtime(usage_reporters=UsageReporterRegistry())
    client = BlackBoxHarness(adapter=runtime.acp_agent)
    await client.initialize()
    await client.new_session(cwd=str(tmp_path))
    try:
        for _ in cells:
            await client.prompt_text('Inspect the synthetic terminal sessions.')
        log_size = len(head) + size + len(tail) + 3
        assert returns[:5] == ['', 'completed', str(log_size), str(log_size), f'{head} {tail}']
        assert len(returns[5]) == Threshold.CELL_OUTPUT_CHARS
        assert returns[5].startswith(head) and tail not in returns[5]
        assert returns[6] == '' and returns[7] and 'sample-47' not in returns[7]
        assert returns[8:] == ['echo:sample-47', '']

        starts = client.updates_of_type(ToolCallStart)
        completed = {
            update.tool_call_id: update for update in client.updates_of_type(ToolCallProgress)
            if update.status == 'completed'
        }
        small_run, large_run, _, failed_run = [start for start in starts if 'script' in (start.raw_input or {})]
        small_status, large_status = [
            start for start in starts if set(start.raw_input or {}) == {'terminal_id'}
        ]
        failed = completed[failed_run.tool_call_id]
        assert failed.field_meta['xah.dev/exitCode'] == 7
        assert failed.field_meta['xah.dev/terminalStatus'] == 'failed'
        assert small_run.field_meta['xah.dev/toolName'] == 'shell.run'
        assert small_status.field_meta['xah.dev/toolName'] == 'terminals.status'
        for call in (small_run, small_status):
            fields = completed[call.tool_call_id].field_meta
            assert fields['xah.dev/terminalId'] == small_status.raw_input['terminal_id']
            assert fields['xah.dev/terminalStatus'] == 'completed'
            assert fields['xah.dev/exitCode'] == 0
            content = completed[call.tool_call_id].content
            diff, = [block for block in content if isinstance(block, FileEditToolCallContent)]
            assert diff.new_text == 'small-log-39'
        for call in (large_run, large_status):
            content = completed[call.tool_call_id].content
            assert not any(isinstance(block, FileEditToolCallContent) for block in content)

        sent, = [start for start in starts if 'text' in (start.raw_input or {})]
        content = completed[sent.tool_call_id].content
        diff, = [block for block in content if isinstance(block, FileEditToolCallContent)]
        assert f'{returns[7]}] sample-47' in diff.new_text
        assert diff.new_text.endswith('echo:sample-47\n')
    finally:
        await client.close_session()
