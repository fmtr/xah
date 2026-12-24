import asyncio
import os
from types import SimpleNamespace

import pytest
from pydantic import PrivateAttr
from corio import Path
from corio.shell import ex

from xah.harness.deps import HarnessAgentDeps
from xah.toolsets.base.projection.output import ProjectionRequestOutput
from xah.toolsets.base.tool import Tool, ValidationAbort
from xah.toolsets.python.test import Test as PythonTest
from xah.toolsets.shell.run import Run
from xah.toolsets.terminal.base import TerminalOutput, TerminalStatuses, TerminalTool
from xah.toolsets.terminal.send import RunningTerminal, Send as SendTool
from xah.toolsets.terminal.status import Status as StatusTool
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.terminal.terminal import (
    Terminal,
    TerminalInput,
    TerminalStatus,
)
from xah.toolsets.terminal.toolset import Terminals


class RecordingTool(Tool):
    _notifications: int = PrivateAttr(default=0)

    def notify(self):
        self._notifications += 1
        return "notified"


def test_output_directories_are_under_cwd_default(tmp_path):
    deps = HarnessAgentDeps(
        settings=SimpleNamespace(path=SimpleNamespace(home=Path("~/.workspace"))),
        cwd_default=Path(tmp_path),
    )

    assert deps.artifacts_dir == Path(tmp_path) / ".workspace" / "artifacts"
    assert deps.terminals_dir == Path(tmp_path) / ".workspace" / "terminals"


def test_terminal_statuses_format_paths_relative_to_cwd_default(tmp_path):
    cwd_default = Path(tmp_path)
    output_path = cwd_default / ".workspace" / "terminals" / "terminal.log"
    output_path.parent.mkdir(parents=True)
    output_path.touch()
    terminal = Terminal(
        id="test",
        expression=ex.sleep("0.1"),
        timeout=2,
        cwd="/other/workspace",
        output_path=output_path,
    )

    statuses = TerminalStatuses(terminals=[terminal], cwd_default=cwd_default)

    assert ".workspace/terminals/terminal.log" in statuses.agent[0]


@pytest.mark.parametrize(
    ("output_text", "status", "was_background", "shows_path"),
    [
        ("a" * Threshold.TERMINAL_INLINE_CHARS, TerminalStatus.COMPLETED, False, False),
        ("é" * (Threshold.TERMINAL_INLINE_CHARS // 2 + 1), TerminalStatus.COMPLETED, False, False),
        ("b" * (Threshold.TERMINAL_INLINE_CHARS + 1), TerminalStatus.COMPLETED, False, True),
        ("small", TerminalStatus.COMPLETED, True, True),
        ("small", TerminalStatus.RUNNING, False, True),
    ],
)
def test_terminal_status_shows_tail_and_externalized_path(
    tmp_path,
    output_text,
    status,
    was_background,
    shows_path,
):
    cwd_default = Path(tmp_path)
    output_path = cwd_default / ".workspace" / "terminals" / "sample.log"
    output_path.parent.mkdir(parents=True)
    output_path.write_text(output_text)
    terminal = Terminal(
        id="test",
        expression=ex.sleep("0.1"),
        timeout=2,
        cwd="/other/workspace",
        output_path=output_path,
        output_size=len(output_text.encode()),
        status=status,
        was_background=was_background,
    )

    output = TerminalOutput(terminal=terminal, cwd_default=cwd_default)
    status_text = TerminalStatuses(
        terminals=[terminal],
        cwd_default=cwd_default,
    ).agent[0]
    relative_path = ".workspace/terminals/sample.log"
    shown_tail = terminal.tail()

    assert (relative_path in output.agent) is shows_path
    assert (relative_path in status_text) is shows_path
    assert shown_tail in output.agent
    assert shown_tail in status_text


def test_terminal_output_path_treats_absolute_executable_as_a_filename(tmp_path):
    harness_cwd = Path(tmp_path / "project")
    home = Path(tmp_path / ".xah")
    deps = SimpleNamespace(
        cwd_default=harness_cwd,
        terminals_dir=harness_cwd / home.name / "terminals",
        settings=SimpleNamespace(path=SimpleNamespace(home=home)),
    )
    tool = Run.model_construct(
        ctx=SimpleNamespace(deps=deps, tool_call_id="absolute-shell"),
    )
    tool.__dict__["expression"] = SimpleNamespace(name="/system/bin/bash")

    assert tool.output_path.parent == harness_cwd / home.name / "terminals"
    assert tool.output_path.name.startswith("bash-")


@pytest.mark.asyncio
async def test_terminal_finishes_when_child_exits_with_stdin_still_open(tmp_path):
    terminal = Terminal(
        id="synthetic-terminal",
        expression=ex.echo("finished"),
        timeout=1,
        cwd=str(tmp_path),
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await asyncio.wait_for(asyncio.shield(terminal.process), timeout=2)

    assert terminal.status == TerminalStatus.COMPLETED
    assert terminal.exit_code == 0
    assert terminal.output_path.read_text() == "finished\n"


@pytest.mark.asyncio
async def test_terminal_writes_output_to_file(tmp_path):
    tool = RecordingTool.model_construct()
    terminal = Terminal(
        id="test",
        on_status=tool.notify,
        expression=ex.sh("-c", "printf first; printf second >&2"),
        timeout=2,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await terminal.process

    assert terminal.status == TerminalStatus.COMPLETED
    assert tool._notifications == 1
    assert terminal.on_status is None
    assert terminal.output_size == len("firstsecond")
    assert terminal.output_path.read_text() == "firstsecond"
    assert terminal.tail(length=terminal.output_size) == "firstsecond"


def test_terminal_send_tool_exposes_text_and_newline_options():
    schema = SendTool.model_json_schema()
    text = "synthetic-command-sequence-" * 8
    input_model = SendTool.input.model_validate(
        {"terminal_id": "synthetic-terminal", "text": text}
    )

    assert SendTool in Terminals.Tools
    assert RunningTerminal in SendTool.Validators
    assert "text" in schema["properties"]
    assert schema["properties"]["newline"]["default"] is True
    assert input_model.text == text
    assert input_model.newline
    assert text[:10] in input_model.title
    assert text not in input_model.title
    assert text in input_model.content[0].content.text


@pytest.mark.asyncio
async def test_terminal_send_validation_rejects_completed_terminals(tmp_path):
    terminal = Terminal(
        id="synthetic-terminal",
        expression=ex.sleep("0.1"),
        cwd=str(tmp_path),
        output_path=Path(str(tmp_path / "terminal.log")),
        status=TerminalStatus.COMPLETED,
    )

    class TerminalStore:
        id = {terminal.id: terminal}

    class ValidatorWithTerminalStore(RunningTerminal):
        @property
        def terminals(self):
            return TerminalStore()

    validator = ValidatorWithTerminalStore.model_construct(terminal_id=terminal.id)

    with pytest.raises(ValidationAbort):
        await validator.validate()

    assert not terminal.output_path.exists()


@pytest.mark.asyncio
async def test_terminal_send_tool_writes_input_to_stdin_and_log(tmp_path):
    script = (
        "while IFS= read -r received; do "
        "printf 'received:%s\\n' \"$received\"; "
        "[ \"$received\" = finish-session ] && break; "
        "done"
    )
    terminal = Terminal(
        id="synthetic-terminal",
        expression=ex.sh("-c", script),
        timeout=2,
        cwd=str(tmp_path),
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    class TerminalStore:
        id = {terminal.id: terminal}

    class SendWithTerminalStore(SendTool):
        @property
        def terminals(self):
            return TerminalStore()

    deps = SimpleNamespace(
        cwd_default=Path(tmp_path),
        settings=SimpleNamespace(paths=SimpleNamespace(name="sample")),
    )
    tool = SendWithTerminalStore.model_construct(
        ctx=SimpleNamespace(deps=deps, tool_call_id="synthetic-call-first"),
        terminal_id=terminal.id,
        text="synthetic command\n",
        newline=True,
    )
    input_id = tool.input_id

    await terminal.start()
    await asyncio.sleep(0.05)
    output = await tool.run()
    assert 'received:synthetic command' in output.agent
    final_tool = SendWithTerminalStore.model_construct(
        ctx=SimpleNamespace(deps=deps, tool_call_id="synthetic-call-final"),
        terminal_id=terminal.id,
        text="finish-session",
        newline=True,
    )
    final_input_id = final_tool.input_id
    final_output = await final_tool.run()
    await terminal.process

    log = terminal.output_path.read_text()
    input_log = f"[SAMPLE INPUT {input_id}] synthetic command"
    final_log = f"[SAMPLE INPUT {final_input_id}] finish-session"

    assert terminal.status == TerminalStatus.COMPLETED
    assert log.splitlines().count("received:") == 1
    assert input_log in log
    assert final_log in log
    assert "received:synthetic command" in log
    assert "received:finish-session" in log
    assert log.index(input_log) < log.index(final_log)
    assert "[agent input]" not in log
    assert terminal.output_size == len(log.encode())
    assert f"Sent input with ID {input_id} to terminal {terminal.id}" in output.agent
    assert f"Sent input with ID {final_input_id} to terminal {terminal.id}" in final_output.agent


@pytest.mark.asyncio
async def test_terminal_send_can_write_without_appending_a_newline(tmp_path):
    terminal = Terminal(
        id="synthetic-terminal",
        expression=ex.sh(
            "-c",
            "IFS= read -r -N 4 received; printf 'received:%s\\n' \"$received\"",
        ),
        timeout=2,
        cwd=str(tmp_path),
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await asyncio.sleep(0.05)
    await terminal.send(
        TerminalInput(
            raw="ping",
            log="\n[ORBIT INPUT 7a3c] ping\n",
            newline=False,
        )
    )
    await terminal.process

    log = terminal.output_path.read_text()

    assert terminal.status == TerminalStatus.COMPLETED
    assert "[ORBIT INPUT 7a3c] ping" in log
    assert "received:ping" in log


@pytest.mark.asyncio
async def test_terminal_runs_with_a_full_environment_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("XAH_SAMPLE_INHERITED", "ambient")
    environment = os.environ.copy()
    environment["XAH_SAMPLE_OVERRIDE"] = "synthetic-secret-petal"
    terminal = Terminal(
        id="test",
        expression=ex.sh(
            "-c",
            "printf '%s|%s' \"$XAH_SAMPLE_INHERITED\" \"$XAH_SAMPLE_OVERRIDE\"",
        ),
        timeout=2,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
        env=environment,
    )

    await terminal.start()
    await terminal.process

    assert terminal.status == TerminalStatus.COMPLETED
    assert terminal.output_path.read_text() == "ambient|synthetic-secret-petal"
    assert "env" not in terminal.model_dump()
    assert "synthetic-secret-petal" not in repr(terminal)


def test_python_test_adds_coverage_options_to_terminal_environment():
    tool = PythonTest.model_construct(coverage=True)

    from xah.toolsets.terminal.base import VirtualEnvironmentVariable

    inherited = {k: v for k, v in os.environ.items() if k not in VirtualEnvironmentVariable}
    assert tool.env == inherited | {
        "PYTEST_ADDOPTS": "--cov . --cov-report term-missing:skip-covered",
    }


def test_python_test_inherits_terminal_environment_without_coverage():
    tool = PythonTest.model_construct(coverage=False)

    from xah.toolsets.terminal.base import VirtualEnvironmentVariable

    inherited = {k: v for k, v in os.environ.items() if k not in VirtualEnvironmentVariable}
    assert tool.env == inherited


@pytest.mark.asyncio
async def test_terminal_tool_can_remove_inherited_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("XAH_SAMPLE_INHERITED", "ambient")

    class TerminalStore:
        def __init__(self):
            self.id = {}

        def append(self, terminal):
            self.id[terminal.id] = terminal

    terminals = TerminalStore()

    class EnvironmentTool(TerminalTool):
        @property
        def terminal_id(self):
            return "sample"

        @property
        def terminals(self):
            return terminals

        @property
        def cwd(self):
            return str(tmp_path)

        @property
        def expression(self):
            return ex.sh(
                "-c",
                "printf '%s|%s' \"${XAH_SAMPLE_INHERITED-unset}\" \"$XAH_SAMPLE_TOOL_ENV\"",
            )

        @property
        def env(self):
            environment = super().env
            environment.pop("XAH_SAMPLE_INHERITED", None)
            environment["XAH_SAMPLE_TOOL_ENV"] = "forwarded"
            return environment

        @property
        def output_path(self):
            return Path(str(tmp_path / "tool.log"))

    tool = EnvironmentTool.model_construct(
        ctx=SimpleNamespace(deps=SimpleNamespace(cwd_default=Path(tmp_path))),
    )

    result = await tool.run()

    assert result.show_full_output
    assert result.displayed_output == "unset|forwarded"
    assert os.environ["XAH_SAMPLE_INHERITED"] == "ambient"


@pytest.mark.asyncio
async def test_terminal_output_formats_lifecycle_for_agent(tmp_path):
    terminal = Terminal(
        id="test",
        on_status=lambda: "notified",
        expression=ex.sleep("0.1"),
        timeout=2,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    output = TerminalOutput(terminal=terminal, cwd_default=Path(tmp_path))
    assert output.path == Path("terminal.log")
    assert "`test`" in output.agent
    assert f"`{TerminalStatus.RUNNING}`" in output.agent
    await terminal.process

    assert "completed" in output.agent
    assert terminal.on_status is None


def test_terminal_output_projection_uses_absolute_location(tmp_path):
    cwd_default = Path(tmp_path)
    output_path = cwd_default / ".workspace" / "terminals" / "terminal.log"
    output_path.parent.mkdir(parents=True)
    output_text = "inline projection sample"
    output_path.write_text(output_text)
    terminal = Terminal(
        id="test",
        expression=ex.sleep("0.1"),
        timeout=2,
        cwd=str(cwd_default),
        output_path=output_path,
        output_size=len(output_text.encode()),
        status=TerminalStatus.COMPLETED,
    )
    request = ProjectionRequestOutput(
        tool_cls=StatusTool,
        toolset_cls=Terminals,
        raw_input={},
        cwd=cwd_default,
        input=StatusTool.model_construct(),
        serialized_output="",
        status="completed",
    )
    output = TerminalOutput(
        terminal=terminal,
        cwd_default=cwd_default,
        request=request,
        show_full_output=True,
    )

    assert output.path == Path(".workspace/terminals/terminal.log")
    assert output.projection.locations[0].path == str(output_path)
    assert output.projection.content[-1].new_text == output_text


@pytest.mark.asyncio
async def test_terminal_tail_reads_from_output_file(tmp_path):
    tool = RecordingTool.model_construct()
    terminal = Terminal(
        id="test",
        on_status=tool.notify,
        expression=ex.echo("0123456789"),
        timeout=2,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await terminal.process

    assert terminal.tail(5) == "6789"


@pytest.mark.asyncio
async def test_terminal_kill_stops_the_process(tmp_path):
    tool = RecordingTool.model_construct()
    terminal = Terminal(
        id="test",
        on_status=tool.notify,
        expression=ex.sleep("10"),
        timeout=2,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await asyncio.sleep(0)
    await terminal.kill()

    assert terminal.status == TerminalStatus.KILLED


@pytest.mark.asyncio
async def test_terminal_kill_terminates_the_process_group(tmp_path):
    tool = RecordingTool.model_construct()
    terminal = Terminal(
        id="test",
        on_status=tool.notify,
        expression=ex.sh("-c", "sleep 30 & echo $!; wait"),
        timeout=2,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await asyncio.sleep(0.05)
    child_pid = int(terminal.tail().strip())

    await terminal.kill()
    for _ in range(25):
        if not os.path.exists(f"/proc/{child_pid}"):
            break
        await asyncio.sleep(0.02)
    else:
        pytest.fail(f"Process {child_pid} is still running")


@pytest.mark.asyncio
async def test_terminal_timeout_terminates_the_process_group(tmp_path):
    tool = RecordingTool.model_construct()
    terminal = Terminal(
        id="test",
        on_status=tool.notify,
        expression=ex.sh("-c", "sleep 30 & echo $!; wait"),
        timeout=1,
        cwd="/tmp",
        output_path=Path(str(tmp_path / "terminal.log")),
    )

    await terminal.start()
    await terminal.process
    child_pid = int(terminal.tail().strip())

    assert terminal.status == TerminalStatus.TIMED_OUT
    for _ in range(25):
        if not os.path.exists(f"/proc/{child_pid}"):
            break
        await asyncio.sleep(0.02)
    else:
        pytest.fail(f"Process {child_pid} is still running")
