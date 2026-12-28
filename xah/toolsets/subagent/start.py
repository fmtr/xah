from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from corio import Path

from xah.options.base import Policy
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.subagent.base import SubagentTool, Summary, Wait
from xah.toolsets.subagent.toolset import Subagent

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class Input(InputBase):
    """

    Optional first prompt, read root and wait budget for the new subagent.

    """

    prompt: str | None = None
    # toolsets: list[str] | None = None
    read: Annotated[Path | None, Permissions(Permissions.Read, default_to_cwd=False)] = None
    wait: Wait = 5

    @property
    def title(self) -> str:
        """

        Projected title previewing the first prompt, if any.

        """
        if self.prompt is None:
            return 'Start idle subagent'
        return f'Start subagent · {self.preview(self.prompt, limit=48)}'

    @property
    def content(self) -> list[ProjectionContent] | None:
        """

        First prompt as a block when provided.

        """
        if self.prompt:
            return [self.content_block(self.prompt)]


class Start(SubagentTool[Subagent], Input):
    """

    Start a persistent agent with the parent's harness and permissions.
    Omit prompt to configure first.

    """

    async def run(self) -> Summary:
        """

        Start the agent with inherited policies, then submit any prompt.

        """
        policies = {
            toolset.name: toolset.options.cls[Policy].value
            for toolset in self.ctx.deps.toolsets.permitted
            # if self.toolsets is None or toolset.name in self.toolsets
        }
        agent = await self.start(read=self.read, policies=policies)
        if self.prompt is None:
            return self.summary(agent)
        return await self.submit(agent, self.prompt, self.wait)
