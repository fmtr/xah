from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Self, Sequence

if TYPE_CHECKING:
    from pydantic_acp import AcpSessionContext
    from pydantic_ai import RunContext
    from pydantic_ai.toolsets import CombinedToolset

    from xah.harness.base import HarnessAcp
    from xah.models.base import Provider

from corio import Path, strings
from corio.iterator import IterDiffer, ilist
from corio.strings import join_natural
from pydantic_acp import AdapterModel
from pydantic_ai.messages import SystemPromptPart
from pydantic_deep import DeepAgentDeps

from xah.caps.context import AgentSummaryContextManager
from xah.constants import HARNESS_FEEDBACK
from xah.obs import logger
from xah.options.base import Select
from xah.options import path
from xah.options.profile import Profile
from xah.options.thinking import ThinkingEffort
from xah.settings import Settings
from xah.toolsets.base.common import ToolsetBase
from xah.harness.manager import ToolsetsManager, ToolsetsManagerAgent


class Feedback(list[SystemPromptPart]):
    """

    Harness messages queued for delivery to the next model request.

    """

    def __init__(self) -> None:
        """

        Start empty with the ready event cleared.

        """
        super().__init__()
        self.ready = asyncio.Event()
        self.actions: dict[int, str] = {}
        self.pending: dict[str, int] = {}

    def notify(self, message: str | SystemPromptPart, *, key: str | None = None) -> None:
        """

        Replace pending state by key, or skip identical unkeyed feedback.

        """
        if isinstance(message, str):
            message = SystemPromptPart(content=strings.trim(HARNESS_FEEDBACK, message))

        if key is not None:
            if key in self.pending:
                self[self.pending[key]] = message
                return
            self.pending[key] = len(self)
            self.append(message)
        elif message.content not in {part.content for part in self}:
            self.append(message)

    def enqueue_action(self, message: str) -> None:
        if message not in self.actions.values():
            self.actions[len(self)] = message
            self.append(SystemPromptPart(content=strings.trim(HARNESS_FEEDBACK, message)))

    def take_actions(self) -> str:
        messages = list(self.actions.values())
        for index in reversed(self.actions):
            del self[index]
            for key, position in self.pending.items():
                if position > index:
                    self.pending[key] -= 1
        self.actions.clear()
        if not self:
            self.ready.clear()
        return strings.trim(*messages)

    def append(self, message: SystemPromptPart) -> None:
        """

        Queue a part and signal that feedback is waiting.

        """
        super().append(message)
        self.ready.set()

    def clear(self) -> None:
        """

        Drop queued parts and reset the ready event.

        """
        super().clear()
        self.pending.clear()
        self.actions.clear()
        self.ready.clear()


@dataclass
class HarnessAgentDeps(DeepAgentDeps):
    """

    Runtime state and session options shared by one agent run.

    """

    feedback: Feedback = field(default_factory=Feedback, init=False)
    runtime: type[HarnessAcp] | None = field(default=None, kw_only=True)
    settings: Settings = field(default_factory=lambda: Settings.instance)
    cwd_default: Path = field(default_factory=Path.cwd)
    PathRead: type[path.PathRead] = field(default=path.PathRead, kw_only=True)
    PathWrite: type[path.PathWrite] = field(default=path.PathWrite, kw_only=True)
    toolsets_classes: Sequence[type[ToolsetBase]] = field(default_factory=tuple)
    model: AdapterModel | None = None
    context_manager: AgentSummaryContextManager | None = field(default=None, kw_only=True)
    _config_update: Callable[[], Awaitable[None]] | None = field(default=None, kw_only=True)

    @property
    def model_id(self) -> str | None:
        """

        The identifier of the currently selected model, if any.

        """
        if self.model is not None:
            return self.model.model_id

    @cached_property
    def artifacts_dir(self) -> Path:
        """

        Directory for files the session produces.

        """
        return self.cwd_default / self.settings.path.home.name / "artifacts"

    @cached_property
    def agents_dir(self) -> Path:
        """

        Directory holding agent instruction files.

        """
        return self.cwd_default / self.settings.path.home.name / 'agents'

    @cached_property
    def terminals_dir(self) -> Path:
        """

        Directory receiving managed terminal logs.

        """
        return self.cwd_default / self.settings.path.home.name / "terminals"

    async def update_config(self) -> None:
        """

        Push current option state to the client, when a hook exists.

        """
        if self._config_update is None:
            return
        await self._config_update()

    @cached_property
    def toolsets(self) -> ToolsetsManagerAgent:
        """

        The toolset manager for this agent.

        """
        return ToolsetsManagerAgent(self)

    def after_compress(self) -> None:
        """

        Restore tool and option context that compaction removed.

        """
        for toolset in self.toolsets.all:
            toolset.after_compress()
        for option in self.options:
            option.after_compress(self)

    def notify_options(self) -> None:
        """

        Announce the current value of every session option.

        """
        for option in self.options:
            option.notify(self)

    @property
    def options(self) -> ilist[Select]:
        """

        The session options available to this agent.

        """
        return self.base_options

    @cached_property
    def base_options(self) -> ilist[Select]:
        """

        Build the path and toolset session options available to this agent.

        """
        options = [
            path.PathCwd.from_cwd(
                cwd=self.cwd_default,
                description="Working directory.",
            ),
            self.PathRead.from_cwd(
                cwd=self.cwd_default,
                description="Directory available to read and execute from.",
            ),
            self.PathWrite.from_cwd(
                cwd=self.cwd_default,
                description="Directory available for file changes.",
            ),
        ]
        toolset_options = ilist(
            option
            for toolset in self.toolsets.all
            for option in toolset.options
        )
        options.extend(
            toolset_options.name[name]
            for name in sorted(toolset_options.name)
        )
        return ilist(options)

    def set_config_value(self, config_id: str, value: str) -> None:
        """

        Apply a configuration value to the matching session option.

        """
        self.options.id[config_id].set_value(value, self)

    @staticmethod
    def get_toolset(ctx: RunContext) -> CombinedToolset:
        """

        Provide the agent's combined toolset from its dependencies.

        """
        return ctx.deps.toolsets.combined


@dataclass
class HarnessDeps(HarnessAgentDeps):
    """

    Agent dependencies that also carry the discovered model catalogue.

    """

    session: AcpSessionContext | None = None
    _notify: Callable[[str], Awaitable[None]] | None = field(default=None, init=False, repr=False)
    models: ilist[AdapterModel] = field(default_factory=ilist)
    providers: ilist[Provider] = field(default_factory=ilist)

    async def notify(self, message: str) -> None:
        """

        Deliver an action in the current ACP turn or start one when idle.
        Use feedback.notify for passive updates that should never start work.

        """
        if self._notify is None:
            raise RuntimeError('Notifications require a connected ACP session')
        await self._notify(message)

    def __post_init__(self) -> None:
        """

        Wire the initial model catalogue into the session options.

        """
        self.on_models_changed()
        if self.models:
            self.on_model_selected(self.models.current)

    def on_models_changed(self) -> None:
        """

        Offer the current model list to every toolset with model options.

        """
        for toolset in self.toolsets.all:
            toolset.on_models_changed(self.models)

    def on_model_selected(self, model: AdapterModel) -> None:
        """

        Tell every toolset which model is now active.

        """
        for toolset in self.toolsets.all:
            toolset.on_model_selected(model)

    async def refresh_models(self, provider: Provider) -> int:
        """

        Replace one provider's models with its freshly discovered catalogue.

        """
        names = await provider.discover()
        current = self.models.current
        other = [m for m in self.models if not m.model_id.startswith(f'{provider.name}:') or m is current]
        current_id = current.model_id if current else None
        fresh = [provider.build(name) for name in dict.fromkeys(names)
                 if f'{provider.name}:{name}' != current_id]
        self.models[:] = other + fresh
        if current is None and self.models:
            self.models.current = self.models[0]
            self.model = self.models.current.override
        self.on_models_changed()
        if current is None and self.models.current:
            self.on_model_selected(self.models.current)
        await self.update_config()
        return len(set(names))

    def apply_profile(self, profile: Profile) -> None:
        """

        Apply a saved profile's model and option values to this session.

        """
        values = profile.options.copy()
        model_id = values.pop('model', None)
        if model_id is not None:
            if model := self.models.model_id.get(model_id):
                self.select_model(model)
            else:
                logger.warning(f'Profile {profile.name}: skipping unavailable model {model_id}')

        options = {Profile.key(option.id): option for option in self.options}
        if unknown := IterDiffer(options, values).added:
            names = join_natural(sorted(unknown))
            logger.warning(f'Profile {profile.name}: skipping unknown options {names}')
        for key, value in values.items():
            if key in unknown:
                continue
            options[key].set_value(value, self)

    def select_model(self, model: AdapterModel) -> None:
        """

        Make a model current and notify every toolset.

        """
        self.models.current = model
        self.model = model.override
        self.on_model_selected(model)

    @property
    def model_id(self) -> str | None:
        """

        Prefer the catalogue's current model over the run-level model.

        """
        if self.models.current:
            return self.models.current.model_id
        return super().model_id

    @property
    def thinking(self) -> ThinkingEffort | None:
        """

        The thinking-effort option for the current model, if any.

        """
        return self.thinking_for(self.models.current)

    def thinking_for(self, model: AdapterModel | None) -> ThinkingEffort | None:
        """

        Return the thinking-effort option offered for one model.

        """
        if not model:
            return None
        provider_name, _, name = model.model_id.partition(':')
        providers = self.providers.name
        if provider_name in providers:
            return providers[provider_name].thinking_option(name)

    @property
    def options(self) -> ilist[Select]:
        """

        Session options plus the current model's thinking-effort option.

        """
        options = ilist(super().options)
        if option := self.thinking:
            options.append(option)
        return options

    @cached_property
    def toolsets(self) -> ToolsetsManager:
        """

        The session toolset manager wired to the ACP session.

        """
        return ToolsetsManager(self)

    @staticmethod
    def get_toolset(ctx: RunContext) -> CombinedToolset:
        return ctx.deps.toolsets.combined

    def clone_for_subagent(self, max_depth: int = 0) -> Self:
        return super().clone_for_subagent(max_depth=max_depth)
