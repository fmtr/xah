from __future__ import annotations

import asyncio
from enum import StrEnum
from functools import cached_property
from typing import ClassVar

import humanize
from pydantic import Field
from acp.schema import FileEditToolCallContent, ToolCallLocation

from corio import Constants, Path, env, strings
from corio.function import ccp, cp
from corio.hash import get_hash_readable
from corio.iterator import ilist
from corio.shell.dsl.expression import Expression

from xah.class_collections import classes
from xah.toolsets.base.output import Output
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool, ValidationAbort

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.terminal.terminal import Terminal


class TerminalOutput(Output):
    terminal: Exposed[Terminal]
    cwd_default: Path

    SUMMARY_MASK: ClassVar[str] = strings.trim("""
        Terminal `{id}` running `{command}` for {runtime}.
        Last output: {last_output} ago.
        Status: `{status}`; exit code: `{exit_code}`.
    """)

    @property
    def path(self) -> Exposed[Path]:
        """

        Terminal log path relative to the session working directory.

        """
        return self.terminal.output_path.relative_to(self.cwd_default)

    @property
    def summary(self) -> str:
        terminal = self.terminal
        command = strings.truncate_mid(str(terminal.expression), length=20)
        runtime = humanize.precisedelta(terminal.runtime, format="%0.1f")
        output_idle = humanize.precisedelta(terminal.output_idle, format="%0.1f")
        return strings.Mask(self.SUMMARY_MASK).format(
            id=terminal.id,
            command=command,
            cwd=terminal.cwd,
            runtime=runtime,
            status=terminal.status,
            exit_code=terminal.exit_code,
            last_output=output_idle,
        )

    @property
    def command(self) -> Exposed[str]:
        """

        Command expression the terminal is running.

        """
        return str(self.terminal.expression)

    COMMAND_LANGUAGE: ClassVar[str] = "bash"

    @property
    def title(self) -> str:
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} `{self.terminal.status}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [ToolCallLocation(path=str(self.terminal.output_path))]

    @property
    def content(self) -> list[ProjectionContent]:
        output_path = str(self.terminal.output_path)
        command = self.code_block(self.command, language=self.COMMAND_LANGUAGE)
        content = [self.content_block(self.summary), self.content_block(command)]
        limit = self.terminal.DIFF_BYTES
        if self.terminal.output_path.stat().st_size > limit:
            content.append(self.content_block(f'Large log omitted. Inspect `{self.path}` in ranges.'))
            return content
        text = self.terminal.read_output(limit)
        content.append(FileEditToolCallContent(type='diff', path=output_path, old_text='', new_text=text))
        return content


class TerminalStatuses(Output):
    terminals: Exposed[list[Terminal]]


class TerminalToolBase(Tool):
    """

    Base for tools that address a managed terminal.

    """

    KIND = Kinds.OTHER

    @cp
    def terminal(self) -> Terminal:
        return self.terminals.id[self.terminal_id]

    @ccp
    def Output(cls) -> type[TerminalOutput]:
        return TerminalOutput

    @cp
    def output(self) -> TerminalOutput:
        return self.Output(
            terminal=self.terminal,
            cwd_default=self.ctx.deps.cwd_default,
        )

    @cached_property
    def terminals(self) -> ilist[Terminal]:
        from xah.toolsets.terminal.toolset import Terminals

        return self.ctx.deps.toolsets.all.cls[Terminals].terminals


class VirtualEnvironmentVariable(StrEnum):
    UV_PROJECT_ENVIRONMENT = 'UV_PROJECT_ENVIRONMENT'
    VIRTUAL_ENV = 'VIRTUAL_ENV'


class TerminalTool(TerminalToolBase):
    """

    Run a DSL subprocess expression as a managed background terminal.

    """

    TERMINAL_CLASS: ClassVar[type[Terminal]] = Terminal
    QUICK_COMPLETION_TIMEOUT: ClassVar[int] = 5
    timeout: int | None = Field(default=None, description="Maximum execution time in seconds; None means no timeout.")

    @cp
    def terminal_id(self) -> str:
        return get_hash_readable(self.call_id, length=4)

    def notify(self) -> str:
        message = strings.trim(f"""
            Terminal has changed state:

            {self.output.summary}
        """)
        self.feedback(message)
        return message

    @cached_property
    def expression(self) -> Expression:
        raise NotImplementedError

    @property
    def env(self) -> dict[str, str]:
        environment = env.get_dict()
        for variable in VirtualEnvironmentVariable:
            environment.pop(variable, None)
        return environment

    @cached_property
    def output_path(self) -> Path:
        directory = self.ctx.deps.terminals_dir
        directory.mkdirf()
        executable_name = Path(self.expression.name).name
        return directory / f"{executable_name}-{self.terminal_id}.log"

    async def run(self) -> TerminalOutput:
        terminal = self.TERMINAL_CLASS(
            id=self.terminal_id,
            expression=self.expression,
            timeout=self.timeout,
            cwd=str(self.cwd),
            output_path=self.output_path,
            env=self.env,
        )
        self.terminals.append(terminal)
        await terminal.start()
        try:
            await asyncio.wait_for(
                asyncio.shield(terminal.process),
                timeout=self.QUICK_COMPLETION_TIMEOUT,
            )
        except TimeoutError:
            if not terminal.process.done():
                terminal.was_background = True
                terminal.on_status = self.notify

        return self.output


class ManagementInput(InputBase):
    terminal_id: str


class TerminalManagementTool(TerminalToolBase, ManagementInput):
    """

    Operate on an existing managed terminal.

    """

    EVENT: ClassVar[str]
    terminal_id: str = Field(description="Identifier of the background terminal.")

    @classes
    def Validators(cls) -> list[type[Tool]]:
        return [ExistingTerminal]


class ExistingTerminal(TerminalManagementTool):
    terminal_id: str | None

    async def validate(self) -> None:
        if self.terminal_id is None:
            return

        if self.terminal_id not in self.terminals.id:
            raise ValidationAbort(
                f"Terminal with ID '{self.terminal_id}' not found"
            )
