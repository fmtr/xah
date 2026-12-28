from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Annotated, Any, ClassVar

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry
from pydantic_core import to_jsonable_python

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input
from xah.toolsets.base.output import Output

from xah.harness.base import Harness
from xah.harness.controller.base import Controller, Turn
from xah.harness.controller.local import LocalController
from xah.harness.controller.status import Status
from xah.toolsets.base.tool import Tool
from xah.toolsets.subagent.toolset import Subagent

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


Wait = Annotated[float, Field(ge=0, le=120, description='Seconds to wait before returning a background ID.')]


class AgentInput(Input):
    """

    Identifier of the subagent a call addresses.

    """

    id: str


class Summary(Output):
    """

    Condensed state of one subagent and its latest turn.

    """

    id: Exposed[str]
    state: Exposed[Status]
    turns: Exposed[int]
    latest: Exposed[Status | None] = None
    error: Exposed[str] = ''
    output: Exposed[JsonValue] = None

    @property
    def title(self) -> str:
        """

        Input title extended with the addressed agent and status.

        """
        title = self.request.input.title
        if not isinstance(self.request.input, AgentInput):
            title = f'{title} → agent `{self.id}`'
        return f'{title} · {self.latest or self.state}'

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Input blocks plus error, text output or structured fields.

        """
        blocks: list[ProjectionContent] = list(self.request.input.content or [])
        if self.error:
            blocks.append(self.content_block(self.error))
        elif isinstance(self.output, str):
            blocks.append(self.content_block(self.output))
        elif self.output is not None:
            blocks.extend(super().content)
        return blocks


class AgentTool(Tool):
    """

    Base for tools that drive or report on subagents.

    """

    @property
    def registry(self) -> Subagent:
        """

        The configured subagent toolset holding all agents.

        """
        return self.ctx.deps.toolsets.all.name[Subagent.name]

    @staticmethod
    def summary(agent: Controller) -> Summary:
        """

        Condense an agent's state and latest turn status.

        """
        summary = Summary(id=agent.id, state=agent.status, turns=len(agent.turns))
        if agent.turns:
            turn = agent.turns[-1]
            summary.latest = turn.status
            summary.error = turn.error
        return summary

    async def submit(self, agent: Controller, prompt: str, wait: float) -> Summary:
        """

        Send a turn, wait briefly, then wire permission and completion feedback.

        """
        if agent.status != Status.READY:
            raise ModelRetry('Agent is busy; wait for completion or cancel the current turn.')
        agent.notify = None
        pending = asyncio.get_running_loop().create_future()

        from xah.toolsets.subagent.inspect import Inspect

        def permission(request_id: int) -> None:
            """

            Stop waiting and tell the parent agent to review the request.

            """
            from xah.toolsets.subagent.approve import Approve

            if not pending.done():
                pending.set_result(None)
            self.feedback(
                f'Agent `{agent.id}` needs permission #{request_id}. '
                f'Use {self.registry.get_name(Inspect)} with view=pending, then {self.registry.get_name(Approve)}.'
            )

        agent.on_permission = permission
        turn = agent.send(prompt)
        await asyncio.wait([agent.worker, pending], timeout=wait, return_when=asyncio.FIRST_COMPLETED)
        data = self.summary(agent)
        if agent.worker.done():
            data.output = to_jsonable_python(turn.output)
        else:
            from xah.toolsets.subagent.result import Result

            def notify(completed: Turn) -> None:
                """

                Queue follow-up feedback when the agent's turn finishes.

                """
                if completed.status == Status.CANCELLED:
                    self.feedback(self.registry.cancellation_notice(agent))
                    return
                prefix = f'{self.registry.name} {agent.id} turn {completed.number}: {completed.status}.'
                if completed.status == Status.FAILED:
                    inspect = self.registry.get_name(Inspect)
                    self.feedback(f'{prefix} Use tool.{inspect} with view=history, tail=True for the error.')
                    return
                self.feedback(f'{prefix} Use tool.{self.registry.get_name(Result)} for turn {completed.number}.')

            agent.notify = notify
        return data


class SubagentTool(AgentTool):
    """

    Base for tools that launch a subagent with a dedicated harness.

    """

    Harness: ClassVar[type[Harness] | None] = None

    async def start(self, **grants: Any) -> Controller:
        """

        Launch the dedicated-harness controller and register it.

        """
        registry = self.registry
        parent = self.ctx.deps
        runtime = self.Harness.Runtime if self.Harness else parent.runtime
        agent = await LocalController.start(runtime, parent, call_id=self.call_id, **grants)
        registry.agents.append(agent)
        return agent


class Managed(AgentTool):
    """

    Base resolving an existing subagent from its ID.

    """

    @property
    def controller(self) -> Controller:
        """

        Resolve the addressed agent or retry with a listing hint.

        """
        if self.id not in self.registry.agents.id:
            from xah.toolsets.subagent.status import Status as ListAgents

            raise ModelRetry(f'Unknown subagent ID. List agents with {self.registry.get_name(ListAgents)}.')
        return self.registry.agents.id[self.id]
