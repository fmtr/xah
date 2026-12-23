import asyncio
from typing import Annotated, ClassVar

from pydantic import Field
from pydantic_ai import ModelRetry
from pydantic_core import to_json

from xah.harness.base import Harness
from xah.harness.controller import Controller
from xah.toolsets.audition.status import Status
from xah.toolsets.base.tool import Tool
from xah.toolsets.subagent.toolset import Subagent


Wait = Annotated[float, Field(ge=0, le=120, description='Seconds to wait before returning a background ID.')]


# TODO: Give each subagent tool dedicated Input/Output models and ACP projections.
class AgentTool(Tool):
    @property
    def registry(self) -> Subagent:
        return self.ctx.deps.toolsets.all.name[Subagent.name]

    @staticmethod
    def summary(agent: Controller):
        data = dict(id=agent.id, status=agent.status, turns=len(agent.turns))
        if agent.turns:
            turn = agent.turns[-1]
            data.update(latest=turn.status, error=turn.error)
        return data

    async def submit(self, agent: Controller, prompt: str, wait: float):
        if agent.status != Status.READY:
            raise ModelRetry('Agent is busy; wait for completion or cancel the current turn.')
        agent.notify = None
        turn = agent.send(prompt)
        done, _ = await asyncio.wait([agent.worker], timeout=wait)
        data = self.summary(agent)
        if done:
            data.update(output=turn.output)
        else:
            from xah.toolsets.subagent.result import Result
            from xah.toolsets.utils.toolset import Utils

            self.ctx.deps.toolsets.all.name[Utils.name].activated = True

            def notify(completed):
                self.feedback(f'{self.registry.name} {agent.id} turn {completed.number}: {completed.status}. Use {self.registry.get_name(Result)}.')

            agent.notify = notify
        return to_json(data).decode()


class SubagentTool(AgentTool):
    Harness: ClassVar[type[Harness]]

    async def start(self, **grants) -> Controller:
        registry = self.registry
        registry.activated = True
        agent = await self.Harness.spawn(self.ctx.deps, call_id=self.call_id, **grants)
        registry.agents.append(agent)
        return agent


class Managed(AgentTool):
    id: str

    @property
    def controller(self) -> Controller:
        if self.id not in self.registry.agents.id:
            from xah.toolsets.subagent.status import Status as ListAgents

            raise ModelRetry(f'Unknown subagent ID. List agents with {self.registry.get_name(ListAgents)}.')
        return self.registry.agents.id[self.id]
