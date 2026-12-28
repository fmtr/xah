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

    from xah.commands.base import Command


class Execution(PromptExecution):
    """

    Prompt execution that keeps the final agent output for the controller.

    """

    async def run_prompt(self, **kwargs: Any) -> PromptRunOutcome:
        """

        Run the prompt, capturing the final output for the controller.

        """
        self.output = None
        outcome = await super().run_prompt(**kwargs)
        self.output = outcome.result.output
        return outcome


class LocalController[T](Controller[T]):
    """

    Run a subagent harness in-process with grants delegated by its parent.

    """

    FIXED_OPTIONS = (Permissions.Read.__name__, Permissions.Write.__name__, PathCwd.__name__)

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
            """

            Runtime variant inheriting the parent's settings and limits.

            """

            @cached_property
            def settings(self) -> Settings:
                """

                Reuse the parent's settings instance.

                """
                return parent.settings

            @cached_property
            def session_store(self) -> MemorySessionStore:
                """

                Keep child transcripts in memory only.

                """
                return MemorySessionStore()

            @cached_property
            def command_types(self) -> ilist[type[Command]]:
                """

                Advertise no slash commands to the child session.

                """
                return ilist()

            @cached_property
            def deps(self) -> HarnessDeps:
                """

                Apply policy ceilings and delegated path grants to the child deps.

                """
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
                """

                Start providers without letting profiles override delegated grants.

                """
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
        """

        The final output captured by the execution wrapper.

        """
        return self.execution.output

    async def request_permission(self, **kwargs: Any) -> RequestPermissionResponse:
        """

        Deny every permission request; subagents run under the parent's policy.

        """
        return RequestPermissionResponse(outcome=DeniedOutcome(outcome='cancelled'))

    async def cancel(self) -> None:
        """

        Cancel the running turn and any descendant sessions.

        """
        if self.status == Status.RUNNING:
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
        await self.connection.cancel_descendants(self.session_id)

    async def disconnect(self) -> None:
        """

        Close the in-process child session.

        """
        await self.connection.close_session(session_id=self.session_id)
