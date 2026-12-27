import asyncio
import gc
import weakref

import pytest
from corio import Path
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage

from xah.tests.test_base import harness
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.shell.run import Run
from xah.toolsets.shell.toolset import Shell
from xah.toolsets.terminal.base import TerminalOutput
from xah.toolsets.terminal.kill import Kill
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.terminal import TerminalStatus
from xah.toolsets.terminal.toolset import Terminals


def context(runtime):
    model = TestModel(
        call_tools=[],
        custom_output_args={"block": False, "reasons": []},
    )
    runtime.deps.model = model
    return RunContext(
        deps=runtime.deps,
        model=model,
        usage=RunUsage(),
        tool_call_id="call-terminal",
    )


def test_short_terminal_does_not_notify_after_completion(tmp_path, monkeypatch):
    runtime = harness(Path(tmp_path))
    toolset = runtime.deps.toolsets.all.cls[Shell]
    monkeypatch.setattr(Run, "QUICK_COMPLETION_TIMEOUT", 0.05)
    tool = Run(
        ctx=context(runtime),
        toolset=toolset,
        script="printf terminal-e2e",
        timeout=30,
    )

    result = asyncio.run(tool.run())
    terminal = runtime.deps.toolsets.all.cls[Terminals].terminals[0]

    assert isinstance(result, TerminalOutput)
    assert result.terminal is terminal
    assert result.terminal.transcript == "terminal-e2e"
    assert terminal.tail() == "terminal-e2e"
    assert terminal.status is TerminalStatus.COMPLETED
    assert terminal.on_status is None


def test_quick_terminal_returns_the_full_transcript(tmp_path):
    runtime = harness(Path(tmp_path))
    toolset = runtime.deps.toolsets.all.cls[Shell]
    ctx = context(runtime)
    tool_name = toolset.get_name(Run)
    tools = asyncio.run(toolset.get_tools(ctx))
    size = Threshold.CELL_OUTPUT_CHARS + 1
    result = asyncio.run(
        toolset.call_tool(
            tool_name,
            {"script": f"printf '%0{size}d' 0", "timeout": 30},
            ctx,
            tools[tool_name],
        )
    )

    terminal = runtime.deps.toolsets.all.cls[Terminals].terminals[0]

    assert result.terminal.id == terminal.id
    assert result.terminal.transcript == "0" * size


@pytest.mark.asyncio
async def test_background_terminal_exposes_transcript_after_completion(tmp_path, monkeypatch):
    runtime = harness(Path(tmp_path))
    monkeypatch.setattr(Run, "QUICK_COMPLETION_TIMEOUT", 0.05)
    toolset = runtime.deps.toolsets.all.cls[Shell]
    size = Threshold.CELL_OUTPUT_CHARS + 1
    tool = Run(
        ctx=context(runtime),
        toolset=toolset,
        script=f"printf '%0{size}d' 0 && sleep 0.2",
        timeout=30,
    )

    result = await tool.run()
    terminal = runtime.deps.toolsets.all.cls[Terminals].terminals[0]

    assert result.terminal is terminal
    assert terminal.was_background
    assert terminal.status is TerminalStatus.RUNNING

    await terminal.process

    assert terminal.status is TerminalStatus.COMPLETED
    assert result.terminal.transcript == "0" * size


@pytest.mark.asyncio
async def test_toolset_releases_tool_after_terminal_finishes(tmp_path, monkeypatch):
    runtime = harness(Path(tmp_path))
    toolset = runtime.deps.toolsets.all.cls[Shell]
    monkeypatch.setattr(Run, "QUICK_COMPLETION_TIMEOUT", 0.05)
    ctx = context(runtime)
    tools = await toolset.get_tools(ctx)
    task = asyncio.create_task(
        toolset.call_tool(
            toolset.get_name(Run),
            {"script": "sleep 1", "timeout": 30},
            ctx,
            tools[toolset.get_name(Run)],
        )
    )

    result = await task
    terminals = runtime.deps.toolsets.all.cls[Terminals].terminals
    terminal = terminals[0]
    tool_ref = weakref.ref(terminal.on_status.__self__)

    assert result.terminal.id == terminal.id
    assert not toolset.instances
    assert terminal.status.value == "running"
    assert tool_ref() is not None

    await terminal.process
    gc.collect()

    assert terminal.status.value == "completed"
    assert terminal.on_status is None
    assert tool_ref() is None


@pytest.mark.asyncio
async def test_terminal_status_lists_background_terminals(tmp_path, monkeypatch):
    runtime = harness(Path(tmp_path))
    monkeypatch.setattr(Run, "QUICK_COMPLETION_TIMEOUT", 0.05)
    toolset = runtime.deps.toolsets.all.cls[Shell]
    tool = Run(
        ctx=context(runtime),
        toolset=toolset,
        script="printf status-sample && sleep 30",
        timeout=30,
    )

    await tool.run()
    terminal = runtime.deps.toolsets.all.cls[Terminals].terminals[0]
    status = Status(ctx=context(runtime), toolset=runtime.deps.toolsets.all.cls[Terminals])

    result = await status.run()

    assert result.terminals[0] is terminal
    assert result.terminals[0].status is TerminalStatus.RUNNING
    assert result.terminals[0].transcript == "status-sample"

    await terminal.kill()


@pytest.mark.parametrize("tool_class", [Status, Kill])
def test_terminal_management_tools_report_unknown_ids_to_the_agent(tmp_path, tool_class):
    runtime = harness(Path(tmp_path))
    toolset = runtime.deps.toolsets.all.cls[Terminals]
    ctx = context(runtime)
    tool_name = toolset.get_name(tool_class)
    tools = asyncio.run(toolset.get_tools(ctx))

    with pytest.raises(ModelRetry):
        asyncio.run(
            toolset.validate(
                ctx,
                tools[tool_name].tool_def,
                {"terminal_id": "unknown"},
            )
        )

    assert not runtime.deps.toolsets.all.cls[Terminals].terminals


def test_terminal_kill_operates_on_a_background_shell_process(tmp_path, monkeypatch):
    runtime = harness(Path(tmp_path))
    monkeypatch.setattr(Run, "QUICK_COMPLETION_TIMEOUT", 0.05)
    toolset = runtime.deps.toolsets.all.cls[Shell]
    tool = Run(
        ctx=context(runtime),
        toolset=toolset,
        script="sleep 30",
        timeout=30,
    )

    result = asyncio.run(tool.run())
    terminal = runtime.deps.toolsets.all.cls[Terminals].terminals[0]
    kill = Kill(
        ctx=context(runtime),
        toolset=runtime.deps.toolsets.all.cls[Terminals],
        terminal_id=terminal.id,
    )

    kill_result = asyncio.run(kill.run())

    assert result.terminal.id == terminal.id
    assert kill_result.terminal.status is TerminalStatus.KILLED
