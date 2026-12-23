from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Self, Sequence

from corio import Path
from corio.iterator import ilist
from pydantic_acp import AdapterModel
from pydantic_deep import DeepAgentDeps

from xah.caps.context import AgentSummaryContextManager
from xah.settings import Settings
from xah.options import path
from xah.toolsets.base.common import ToolsetBase
from xah.harness.manager import ToolsetsManager, ToolsetsManagerAgent


@dataclass
class HarnessAgentDeps(DeepAgentDeps):
    settings: Any = field(default_factory=lambda: Settings.instance)
    cwd_default: Path = field(default_factory=Path.cwd)
    PathRead: type[path.PathRead] = field(default=path.PathRead, kw_only=True)
    PathWrite: type[path.PathWrite] = field(default=path.PathWrite, kw_only=True)
    toolsets_classes: Sequence[type[ToolsetBase]] = field(default_factory=tuple)
    model: AdapterModel | None = None
    context_manager: AgentSummaryContextManager | None = field(default=None, kw_only=True)
    _config_update: Callable[[], Awaitable[None]] | None = field(default=None, kw_only=True)

    @cached_property
    def artifacts_dir(self) -> Path:
        return self.cwd_default / self.settings.path.home.name / "artifacts"

    @cached_property
    def auditions_dir(self) -> Path:
        return self.cwd_default / self.settings.path.home.name / 'auditions'

    @cached_property
    def terminals_dir(self) -> Path:
        return self.cwd_default / self.settings.path.home.name / "terminals"

    async def update_config(self):
        if self._config_update is None:
            return
        await self._config_update()

    @cached_property
    def toolsets(self) -> ToolsetsManagerAgent:
        return ToolsetsManagerAgent(self)

    def after_compress(self):
        for toolset in self.toolsets.all:
            toolset.after_compress()

    @property
    def options(self):
        return self.base_options

    @cached_property
    def base_options(self):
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

    def set_config_value(self, config_id, value):
        self.options.id[config_id].set_value(value, self)

    @staticmethod
    def get_toolset(ctx):
        return ctx.deps.toolsets.combined


@dataclass
class HarnessDeps(HarnessAgentDeps):
    models: ilist[AdapterModel] = field(default_factory=ilist)
    providers: ilist = field(default_factory=ilist)

    def __post_init__(self):
        self.on_models_changed()
        if self.models:
            self.on_model_selected(self.models.current)

    def on_models_changed(self):
        for toolset in self.toolsets.all:
            toolset.on_models_changed(self.models)

    def on_model_selected(self, model):
        for toolset in self.toolsets.all:
            toolset.on_model_selected(model)

    async def refresh_models(self, provider):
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

    @property
    def thinking(self):
        if not self.models.current:
            return None
        provider_name, _, name = self.models.current.model_id.partition(':')
        providers = self.providers.name
        if provider_name in providers:
            return providers[provider_name].thinking_option(name)

    @property
    def options(self):
        options = ilist(super().options)
        if option := self.thinking:
            options.append(option)
        return options

    @cached_property
    def toolsets(self) -> ToolsetsManager:
        return ToolsetsManager(self)

    @staticmethod
    def get_toolset(ctx):
        return ctx.deps.toolsets.combined

    def clone_for_subagent(self, max_depth: int = 0) -> Self:
        return super().clone_for_subagent(max_depth=max_depth)
