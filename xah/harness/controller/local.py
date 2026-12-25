from __future__ import annotations

import asyncio
from functools import cached_property
from typing import TYPE_CHECKING, Any, Self

from acp.schema import DeniedOutcome, RequestPermissionResponse
from corio import Path
from corio.iterator import ilist
from pydantic_acp import MemorySessionStore

from xah.harness.base import HarnessAcp
from xah.harness.controller.base import Controller
from xah.harness.deps import HarnessAgentDeps, HarnessDeps
from xah.options.base import Policies, Policy
from xah.options.path import PathCwd, SelectPath
from xah.settings import Settings
from xah.server.acp.prompt_execution import PromptExecution
from xah.server.acp.usage import UsageReporterRegistry
from xah.harness.controller.status import Status
from xah.toolsets.fs.permissions import Permissions

if TYPE_CHECKING:
    from pydantic_acp.runtime.prompts import PromptRunOutcome


class Execution(PromptExecution):
    """

    Prompt execution that keeps the final agent output for the controller.

    """

    async def run_prompt(self, **kwargs: Any) -> PromptRunOutcome:
        self.output = None
        outcome = await super().run_prompt(**kwargs)
        self.output = outcome.result.output
        return outcome


class LocalController[T](Controller[T]):
    """

    Run a subagent harness in-process with grants delegated by its parent.

    """

    @classmethod
    async def start(cls, runtime: type[HarnessAcp], parent: HarnessAgentDeps, *,
                    read: Path | None = None, write: Path | None = None, call_id: str | None = None,
                    policies: dict[str, str] | None = None) -> Self:
        """

        Start a child harness restricted to the parent's model and path grants.

        """
        model_id = parent.model_id
        cwd = parent.options.cls[PathCwd].value
        roots = {}
        for permission, requested in ((Permissions.Read, read), (Permissions.Write, write)):
            inherited = parent.options.name[permission.__name__].value
            target = inherited if requested is None else cwd / requested
            roots[permission.__name__] = Permissions(permission).resolve(parent, target)

        class Child(runtime):
            @cached_property
            def settings(self) -> Settings:
                return parent.settings

            @cached_property
            def session_store(self) -> MemorySessionStore:
                return MemorySessionStore()

            @cached_property
            def command_types(self) -> ilist:
                return ilist()

            @cached_property
            def deps(self) -> HarnessDeps:
                deps = super().deps
                deps.runtime = runtime
                for toolset in deps.toolsets.all:
                    policy = toolset.options.cls[Policy]
                    if policies is not None:
                        policy.current_value = policies.get(toolset.name, Policies.DISABLED)
                    ceiling = Policy.VALUES.index(policy.value)
                    allowed = Policy.VALUES[:ceiling + 1]
                    policy.options = [choice for choice in policy.options if choice.value in allowed]
                for option in deps.options:
                    if isinstance(option, SelectPath) and option.name in roots:
                        option.delegate(parent.options.name[option.name], roots[option.name])
                return deps

            async def start_session(self) -> None:
                # No user profile or restored session may override the delegated grants.
                await asyncio.gather(*(provider.startup(self.deps) for provider in self.providers))
                self.deps.notify_options()
                if model_id is None:
                    return
                selected = self.models.model_id.get(model_id)
                if selected is None:
                    raise ValueError(f'Parent model {model_id} is unavailable to the subagent')
                self.deps.select_model(selected)
                self.agent.model = self.deps.model

        self = cls()
        self.harness = Child(usage_reporters=UsageReporterRegistry())
        self.connection = self.harness.acp_agent
        self.connection.on_connect(self)
        self.execution = Execution(self.connection._prompt_runtime)
        self.connection._prompt_runtime._execution = self.execution
        await self.open_session(cwd, call_id)
        return self

    @property
    def output(self) -> T:
        return self.execution.output

    async def request_permission(self, **kwargs: Any) -> RequestPermissionResponse:
        """

        Deny every permission request; subagents run under the parent's policy.

        """
        return RequestPermissionResponse(outcome=DeniedOutcome(outcome='cancelled'))

    async def cancel(self) -> None:
        if self.status == Status.RUNNING:
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
        await self.connection.cancel_descendants(self.session_id)

    async def disconnect(self) -> None:
        await self.connection.close_session(session_id=self.session_id)
