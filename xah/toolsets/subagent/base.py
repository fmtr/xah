import asyncio
from typing import Annotated, ClassVar

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry
from pydantic_core import to_jsonable_python

from xah.toolsets.base.input import Input
from xah.toolsets.base.output import Output

from xah.harness.base import Harness
from xah.harness.controller import Controller
from xah.toolsets.audition.status import Status
from xah.toolsets.base.tool import Tool
from xah.toolsets.subagent.toolset import Subagent


Wait = Annotated[float, Field(ge=0, le=120, description='Seconds to wait before returning a background ID.')]


class AgentInput(Input):
    id: str


class Summary(Output):
    id: str
    state: Status
    turns: int
    latest: Status | None = None
    error: str = ''
    output: JsonValue = None

    @property
    def title(self):
        title = self.request.input.title
        if not isinstance(self.request.input, AgentInput):
            title = f'{title} → agent `{self.id}`'
        return f'{title} · {self.latest or self.state}'


class AgentTool(Tool):
    @property
    def registry(self) -> Subagent:
        return self.ctx.deps.toolsets.all.name[Subagent.name]

    @staticmethod
    def summary(agent: Controller):
        summary = Summary(id=agent.id, state=agent.status, turns=len(agent.turns))
        if agent.turns:
            turn = agent.turns[-1]
            summary.latest = turn.status
            summary.error = turn.error
        return summary

    async def submit(self, agent: Controller, prompt: str, wait: float):
        if agent.status != Status.READY:
            raise ModelRetry('Agent is busy; wait for completion or cancel the current turn.')
        agent.notify = None
        turn = agent.send(prompt)
        done, _ = await asyncio.wait([agent.worker], timeout=wait)
        data = self.summary(agent)
        if done:
            data.output = to_jsonable_python(turn.output)
        else:
            from xah.toolsets.subagent.result import Result
            from xah.toolsets.utils.toolset import Utils

            self.ctx.deps.toolsets.all.name[Utils.name].activated = True

            def notify(completed):
                if completed.status == Status.CANCELLED:
                    self.feedback(self.registry.cancellation_notice(agent))
                    return
                self.feedback(f'{self.registry.name} {agent.id} turn {completed.number}: {completed.status}. Use {self.registry.get_name(Result)}.')

            agent.notify = notify
        return data


class SubagentTool(AgentTool):
    Harness: ClassVar[type[Harness] | None] = None

    async def start(self, **grants) -> Controller:
        registry = self.registry
        registry.activated = True
        parent = self.ctx.deps
        runtime = self.Harness.Runtime if self.Harness else parent.runtime
        agent = await Controller.start(runtime, parent, call_id=self.call_id, **grants)
        registry.agents.append(agent)
        return agent


class Managed(AgentTool):
    @property
    def controller(self) -> Controller:
        if self.id not in self.registry.agents.id:
            from xah.toolsets.subagent.status import Status as ListAgents

            raise ModelRetry(f'Unknown subagent ID. List agents with {self.registry.get_name(ListAgents)}.')
        return self.registry.agents.id[self.id]
