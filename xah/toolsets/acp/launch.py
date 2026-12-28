from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Annotated, Self

from corio import Path
from corio.hash import get_hash_readable
from corio.shell import ex
from corio.shell.dsl.expression import Expression
from pydantic import Field, model_validator
from pydantic_ai import ModelRetry

from xah.harness.controller.external import ExternalController
from xah.server.acp.local import LocalRun
from xah.toolsets.acp.toolset import Acp
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.subagent.base import AgentTool

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class LaunchInput(Input):
    """

    Existing workspace to reuse or a template to copy for a fresh session.

    """

    workspace: Annotated[Path | None, Permissions(Permissions.Read, default_to_cwd=False)] = Field(
        default=None, description='Existing session directory to use in place. Omit for a fresh workspace.'
    )
    workspace_template: Annotated[Path | None, Permissions(Permissions.Read, default_to_cwd=False)] = Field(
        default=None, description='Copy this directory into a fresh workspace instead of using workspace.'
    )

    @model_validator(mode='after')
    def check_workspace(self) -> Self:
        """

        Reject combining an existing workspace with a template.

        """
        if self.workspace and self.workspace_template:
            raise ValueError('Choose workspace or workspace_template, not both.')
        return self

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Block describing the workspace source.

        """
        if self.workspace:
            workspace = f'Use in place: {self.inline_code(str(self.workspace))}'
        elif self.workspace_template:
            workspace = f'Copy from: {self.inline_code(str(self.workspace_template))}'
        else:
            workspace = 'Fresh workspace'
        return [self.content_block(workspace)]


class Launched(Output):
    """

    Identifier and file locations of a launched external agent.

    """

    id: Exposed[str]
    workspace: Exposed[Path]
    log: Exposed[Path]
    transcript: Exposed[Path]

    @property
    def title(self) -> str:
        """

        Input title extended with the launched agent id.

        """
        return f'{self.request.input.title} → agent `{self.id}`'

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Workspace, log and transcript paths.

        """
        details = [
            f'- **Workspace:** {self.inline_code(str(self.workspace))}',
            f'- **Log:** {self.inline_code(str(self.log))}',
            f'- **Transcript:** {self.inline_code(str(self.transcript))}',
        ]
        return [self.content_block('\n'.join(details))]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Locations of the log and transcript files.

        """
        return [self.tool_location(self.log), self.tool_location(self.transcript)]


class LaunchBase(AgentTool):
    """

    Base that prepares a workspace and starts an external ACP agent.

    """

    KIND = Kinds.OTHER

    @property
    def approval(self) -> bool:
        """

        Always require approval to launch an external application.

        """
        return True

    async def run(self) -> Launched:
        """

        Prepare the workspace, start the agent and register it.

        """
        registry = self.registry
        command = self.expression.tokens()
        if self.workspace:
            self.resolve(self.workspace, Permissions(Permissions.Write))
        root = self.resolve(self.ctx.deps.agents_dir, Permissions(Permissions.Write))
        run = LocalRun(root / get_hash_readable(self.call_id, length=4))
        run.directory.mkdir(mode=0o700, parents=True)
        workspace = self.workspace or run.workspace
        try:
            if not self.workspace:
                workspace.mkdir()
                if self.workspace_template:
                    await asyncio.to_thread(run.copy, self.workspace_template, workspace)
            async with asyncio.timeout(60):
                agent = await ExternalController.start(command, workspace, cwd=self.cwd, call_id=self.call_id, run=run)
        except Exception as error:
            raise ModelRetry(f'{error!r}; see {run.log}') from error
        registry.agents.append(agent)
        return Launched(id=agent.id, workspace=workspace, log=run.log, transcript=run.transcript)


class ExpressionInput(LaunchInput):
    """

    Executable and arguments forming the command that starts the agent.

    """

    executable: str
    args: list[str] = Field(default_factory=list)

    @property
    def title(self) -> str:
        """

        Projected title showing the launch command.

        """
        return f'Launch ACP agent {self.inline_code(str(self.expression))}'

    @property
    def expression(self) -> Expression:
        """

        Shell expression for the executable and its arguments.

        """
        return ex(self.executable)(*self.args)


class Launch(LaunchBase[Acp], ExpressionInput):
    """

    Launch a trusted ACP stdio application. Supply each argument separately without
    shell quoting. This is not a sandbox. Use subagent.inspect and subagent.send
    with the returned ID. No prompt is sent at launch.

    """
