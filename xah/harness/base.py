from __future__ import annotations

import asyncio
import json
from functools import cached_property
from typing import TYPE_CHECKING, Any, Generic, Self, Sequence, TypeVar, cast
from acp.exceptions import RequestError
from acpremote import TransportOptions, serve_acp
from cached_classproperty import cached_classproperty
import corio
from corio import PackagePaths, Path
from xah.server.acp.local import local_run
from corio.function import ccp
from corio.iterator import ilist, strip_none
from pydantic_ai import Agent
from pydantic_ai.capabilities import AbstractCapability
from pydantic_acp import (
    AdapterConfig,
    AgentBridgeBuilder,
    FileSessionStore,
    ModelSelectionState,
)
from pydantic_acp.projection import DefaultToolClassifier, ProjectionAwareToolClassifier
from pydantic_deep import StuckLoopDetection

from xah.paths import paths
from xah.caps.context import AgentSummaryContextManager
from xah.caps.notifications import Notifications
from xah.caps.traffic import ModelTrafficLogger
from xah.instructions.base import Instruction
from xah.instructions.registry import Instructions as InstructionRegistry
from xah.class_collections import classes
from xah.harness.deps import HarnessAgentDeps, HarnessDeps
from xah.options import path
from xah.models import CatalogueModel, OpenAI
from xah.models.chatgpt import ChatGPT
from pydantic_acp import AdapterModel
from xah.obs import logger
from xah.options.provider import ConfigOptionsProvider
from xah.server.acp.shutdown import serve_until_sigterm
from xah.server.acp.prompt_execution import AgentAcp
from xah.server.acp.usage import UsageReporter, UsageReporterRegistry

from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.tool import Kinds
from xah.toolsets.repl.toolset import Repl
from xah.toolsets.utils.toolset import Utils

if TYPE_CHECKING:
    from websockets.asyncio.server import ServerConnection

    from pydantic_ai.messages import ModelMessage
    from pydantic_ai.models import Model
    from pydantic_acp.agent_types import RuntimeAgent
    from pydantic_acp.bridges import CapabilityBridge
    from pydantic_acp.models import ModelOverride
    from pydantic_acp.runtime.prompts import PromptBlock
    from pydantic_acp.session.state import AcpSessionContext

    from xah.commands.base import Command
    from xah.harness.controller.base import Controller
    from xah.models.base import Provider
    from xah.server.acp.server import ApprovalBridgeMetadata, SessionAgentSource
    from xah.settings import Settings


AgentDepsT = TypeVar("AgentDepsT", bound=HarnessAgentDeps)
DepsT = TypeVar("DepsT", bound=HarnessDeps)


class HarnessProjectionAwareToolClassifier(ProjectionAwareToolClassifier):
    """

    Classify tool calls by the kind their xah tool declares.

    """

    def _projection_kind(self, tool_name: str) -> str:
        for toolset in self.projection_maps:
            tool_class = toolset.get_tool(tool_name, None)
            if tool_class is not None:
                return tool_class.KIND.value

        projection_kind = super()._projection_kind(tool_name)
        if projection_kind in Kinds:
            return projection_kind
        return Kinds.OTHER.value


class HarnessModelsProvider:
    """

    Serve the harness's session-specific model list to the ACP adapter.

    """

    def __init__(self, source: SessionAgentSource, models: ilist[AdapterModel]) -> None:
        self.source = source
        self.models = models

    def get_model_state(self, session: AcpSessionContext, agent: RuntimeAgent) -> ModelSelectionState:
        del agent
        runtime = self.source.get_runtime(session)
        models = runtime.deps.models
        current = models.current
        return ModelSelectionState(
            available_models=list(models),
            current_model_id=current.model_id if current else None,
        )

    def get_prompt_model_override(
        self,
        session: AcpSessionContext,
        agent: RuntimeAgent,
        prompt: Sequence[PromptBlock],
        model_override: ModelOverride | None,
    ) -> ModelOverride:
        # ACP's startup catalogue does not include models discovered in this session.
        del prompt, model_override
        runtime = self.source.get_runtime(session)
        current = runtime.deps.models.current
        if current is None:
            raise RequestError.invalid_params({'reason': 'No model is available. Configure a model provider or sign in.'})
        return current.override

    def set_model(self, session: AcpSessionContext, agent: RuntimeAgent, model_id: str) -> ModelSelectionState:
        runtime = self.source.get_runtime(session)
        models = runtime.deps.models
        model = models.model_id[model_id]
        runtime.deps.select_model(model)
        agent.model = model.override
        return ModelSelectionState(
            available_models=list(models),
            current_model_id=model.model_id,
        )


class HarnessBase(Generic[AgentDepsT]):
    """

    A directly usable agent without Xah or ACP-specific defaults.

    """

    NAME = None
    title = "Xah"
    description = "Root/orchestrator agent"
    instructions = f"""
        You are {paths.name} v{paths.metadata.version_dev}: {paths.metadata.description}.
        Developed by {paths.metadata.org_friendly}.
        """
    deps_type = cast(type[AgentDepsT], HarnessAgentDeps)

    @ccp
    def PathRead(cls) -> type[path.PathRead]:
        return path.PathRead

    @ccp
    def PathWrite(cls) -> type[path.PathWrite]:
        return path.PathWrite

    model_settings = {}
    retries = 20
    stuck_loop_max_repeated = 3

    def __init__(self, *, model: Model | None, cwd_default: Path, settings: Settings) -> None:
        self.model = model
        self.cwd_default = cwd_default
        self.settings = settings

    @ccp
    def name(cls) -> str:
        return cls.NAME or cls.__name__

    @ccp
    def launch_message(cls) -> str:
        return (
            f"Launching {paths.name} v{paths.metadata.version_dev} "
            f"(corio v{corio.get_version()})"
        )

    @classes
    def Instructions(cls) -> list[type[Instruction]]:
        from xah.instructions.agent import Agent
        from xah.instructions.static import Static

        return [Static, Agent]

    @classes
    def Toolsets(cls) -> list[type[ToolsetBase]]:
        return []

    @classes
    def Commands(cls) -> list[type[Command]]:
        return []

    @cached_property
    def deps_kwargs(self) -> dict[str, Any]:
        return {}

    @cached_property
    def deps(self) -> AgentDepsT:
        return self.deps_type(
            settings=self.settings,
            cwd_default=self.cwd_default,
            toolsets_classes=self.Toolsets,
            PathRead=self.PathRead,
            PathWrite=self.PathWrite,
            model=self.model,
            **self.deps_kwargs,
        )

    @cached_property
    def capabilities(self) -> list[AbstractCapability]:
        """

        Extra agent capabilities contributed by this harness subclass.

        """
        return []

    @cached_property
    def notifications(self) -> Notifications:
        return Notifications()

    @cached_property
    def stuck_loop_detection(self) -> StuckLoopDetection:
        return StuckLoopDetection(max_repeated=self.stuck_loop_max_repeated, ignore_tools=set())

    @cached_property
    def model_traffic_logger(self) -> ModelTrafficLogger:
        return ModelTrafficLogger(label=self.name)

    @cached_property
    def agent_capabilities(self) -> list[AbstractCapability]:
        """

        Full capability list handed to the underlying pydantic-ai agent.

        """
        return strip_none(
            *self.capabilities,
            self.notifications,
            self.stuck_loop_detection,
            self.model_traffic_logger,
        )

    @cached_property
    def output(self) -> type[str]:
        return str

    @ccp
    def paths(cls) -> PackagePaths | None:
        return None

    @ccp
    def Settings(cls) -> type[Settings]:
        from xah.settings import Settings

        return Settings

    @cached_property
    def agent(self) -> Agent[AgentDepsT, str]:
        agent = Agent[AgentDepsT, str](
            model=self.model,
            output_type=self.output,
            deps_type=self.deps_type,
            toolsets=[self.deps_type.get_toolset],
            capabilities=self.agent_capabilities,
            retries=self.retries,
        )
        InstructionRegistry.register(agent, type(self))
        agent.description = self.description
        return agent

    @classmethod
    def from_parent(cls, parent: HarnessDeps) -> Self:
        self = cls(
            model=parent.model,
            settings=parent.settings,
            cwd_default=parent.cwd_default,
        )
        from xah.options.base import Policy

        for option in self.deps.options:
            if isinstance(option, Policy):
                self.deps.set_config_value(option.name, Policy.Policies.FULL)
                continue
            parent_option = parent.options.name.get(option.name)
            if parent_option is None:
                continue
            option.current_value = parent_option.current_value
        self.deps.notify_options()
        return self


class Harness(HarnessBase[AgentDepsT], Generic[AgentDepsT]):
    """

    A directly usable agent with Xah's default configuration.

    """

    @ccp
    def TOOLSETS(cls):
        from xah.toolsets.acp.toolset import Acp as AcpToolset
        from xah.toolsets.context.toolset import Context as ContextToolset
        from xah.toolsets.fs.toolset import Files as FilesToolset
        from xah.toolsets.kb.toolset import Knowledgebase as KnowledgebaseToolset
        from xah.toolsets.python.toolset import Python as PythonToolset
        from xah.toolsets.subagent.toolset import Subagent as SubagentToolset
        from xah.toolsets.terminal.toolset import Terminals as TerminalsToolset
        from xah.toolsets.shell.toolset import Shell as ShellToolset
        from xah.toolsets.skills.toolset import Skills as SkillsToolset
        from xah.toolsets.todo.toolset import Todo as TodoToolset
        from xah.toolsets.utils.toolset import Utils as UtilsToolset
        from xah.toolsets.web.toolset import Web as WebToolset

        class Catalogue:
            Acp = AcpToolset
            Context = ContextToolset
            Files = FilesToolset
            Knowledgebase = KnowledgebaseToolset
            Python = PythonToolset
            Subagent = SubagentToolset
            Terminals = TerminalsToolset
            Shell = ShellToolset
            Skills = SkillsToolset
            Todo = TodoToolset
            Utils = UtilsToolset
            Web = WebToolset

        return Catalogue

    @classes
    def Toolsets(cls) -> list[type[ToolsetBase]]:
        return [
            cls.TOOLSETS.Context,
            cls.TOOLSETS.Files,
            cls.TOOLSETS.Terminals,
            cls.TOOLSETS.Shell,
            cls.TOOLSETS.Python,
            # cls.TOOLSETS.Web,
            cls.TOOLSETS.Skills,
            cls.TOOLSETS.Todo,
            cls.TOOLSETS.Utils,
        ]

    @classes
    def Commands(cls) -> list[type[Command]]:
        from xah.commands.policy import Policy
        from xah.commands.test import Test

        from xah.commands.profile import ProfileCommand

        commands = [Policy, ProfileCommand, Test]
        for component in [*cls.Providers, *cls.Toolsets]:
            if component.Command is not None:
                commands.append(component.Command)
        return commands

    @classes
    def Providers(cls) -> list[type[Provider]]:
        return [OpenAI, ChatGPT]

    @cached_property
    def declared_providers(self) -> ilist[Provider]:
        return ilist(provider(settings=self.settings) for provider in self.Providers)

    @cached_property
    def providers(self) -> ilist[Provider]:
        return ilist(provider for provider in self.declared_providers if provider.is_available)

    @cached_property
    def command_types(self) -> ilist[type[Command]]:
        unavailable = {provider.Command for provider in self.declared_providers if not provider.is_available}
        return ilist(command for command in self.Commands if command not in unavailable)

    @property
    def stock_models(self) -> tuple[Model, ...]:
        return ()

    @cached_property
    def models(self) -> ilist[AdapterModel]:
        declared = [p.build(name) for p in self.providers for name in p.seeds]
        declared.extend(CatalogueModel.from_model(model) for model in self.stock_models)
        return ilist(declared)

    @cached_property
    def stuck_loop_detection(self) -> StuckLoopDetection:
        from xah.toolsets.fs.edit import Edit
        from xah.toolsets.fs.toolset import Files
        from xah.toolsets.utils.sleep import Sleep
        from xah.toolsets.utils.toolset import Utils

        return StuckLoopDetection(
            max_repeated=self.stuck_loop_max_repeated,
            ignore_tools={
                Files.get_name(Edit),
                Utils.get_name(Sleep),
            },
        )

    @cached_property
    def agent_capabilities(self) -> list[AbstractCapability]:
        return strip_none(
            *self.capabilities,
            self.notifications,
            # self.stuck_loop_detection,
            self.model_traffic_logger,
        )

    @ccp
    def paths(self) -> PackagePaths:
        from xah.paths import paths

        return paths

    @ccp
    def Settings(cls) -> type[Settings]:
        from xah.settings import Settings as SettingsBase
        parent = next(base for base in cls.__mro__[1:] if hasattr(base, SettingsBase.__name__))
        Settings = parent.Settings
        if cls.paths is parent.paths:
            return Settings

        return Settings.subclass(paths=cls.paths)

    @ccp
    def AgentSource(cls) -> type[SessionAgentSource[HarnessDeps]]:
        """

        Select the ACP session agent source class.

        """
        from xah.server.acp.server import SessionAgentSource

        return SessionAgentSource

    @cached_property
    def deps_kwargs(self) -> dict[str, Any]:
        return dict(runtime=self.Runtime)

    @ccp
    def Runtime(cls) -> type[HarnessAcp]:
        """

        Build the launchable ACP runtime class for this harness.

        """
        class HarnessRuntime(cls, HarnessAcp):
            NAME = cls.name

        return HarnessRuntime

    @classmethod
    def launch(cls) -> None:
        return cls.Runtime.launch_sync()

    @classmethod
    async def spawn(cls, parent: HarnessAgentDeps, **kwargs: Any) -> Controller:
        """

        Start this harness as a child agent controlled by a parent run.

        """
        from xah.harness.controller.local import LocalController

        return await LocalController.start(cls.Runtime, parent, **kwargs)


class HarnessAcp(Harness[DepsT], Generic[DepsT]):
    """

    The ACP-backed harness and launchable application entry point.

    """

    deps_type = HarnessDeps

    def __init__(
        self,
        *,
        session: AcpSessionContext | None = None,
        bridges: Sequence[CapabilityBridge] = (),
        usage_reporters: UsageReporterRegistry,
    ) -> None:
        self.session = session
        self.bridges = tuple(bridges)
        self.usage_reporters = usage_reporters

    @cached_property
    def session_id(self) -> str:
        return self.session.session_id

    @cached_property
    def cwd_default(self) -> Path:
        cwd = Path(self.session.cwd)
        if local_run and cwd.resolve() != local_run.workspace:
            raise ValueError('Local sessions must use the prepared workspace')
        return cwd

    def after_compress(
        self,
        messages: list[ModelMessage],
        summarized: list[ModelMessage],
        summary: str,
    ) -> None:
        """

        Report and re-inject the context lost to compaction.

        """
        if not summarized:
            return

        self.model_traffic_logger.log_compaction(messages, summarized, summary)
        self.deps.after_compress()

    @cached_property
    def context_manager(self) -> AgentSummaryContextManager:
        return AgentSummaryContextManager(
            include_compact_tool=False,
            on_usage_update=self.session_usage_reporter.report,
            on_after_compress=self.after_compress,
        )

    @cached_property
    def session_usage_reporter(self) -> UsageReporter:
        return self.usage_reporters.for_session(self.session.session_id)

    @cached_property
    def deps(self) -> HarnessDeps:
        return self.deps_type(
            settings=self.settings,
            cwd_default=self.cwd_default,
            toolsets_classes=self.Toolsets,
            PathRead=self.PathRead,
            PathWrite=self.PathWrite,
            runtime=type(self),
            models=self.models,
            providers=self.providers,
            model=self.models.current.override if self.models.current else None,
            context_manager=self.context_manager,
            session=self.session,
        )

    @cached_property
    def bridge_capabilities(self) -> list[AbstractCapability]:
        return AgentBridgeBuilder(
            session=self.session,
            capability_bridges=self.bridges,
        ).build_capabilities()

    @cached_property
    def agent_capabilities(self) -> list[AbstractCapability]:
        return strip_none(
            *super().agent_capabilities,
            self.context_manager,
            *self.bridge_capabilities,
        )

    @cached_property
    def agent(self) -> Agent[HarnessDeps, str]:
        agent = Agent[HarnessDeps, str](
            model=self.deps.model,
            output_type=self.output,
            deps_type=self.deps_type,
            toolsets=[self.deps_type.get_toolset],
            capabilities=self.agent_capabilities,
            retries=self.retries,
        )
        InstructionRegistry.register(agent, type(self))
        agent.description = self.description
        return agent

    @cached_property
    def provider_startup(self) -> asyncio.Task:
        """

        Start provider sign-in and model discovery when the session opens.

        """
        return asyncio.create_task(self.start_session())

    async def start_session(self) -> None:
        await asyncio.gather(*(provider.startup(self.deps) for provider in self.providers))
        if profile := self.settings.profiles.name.get('default'):
            self.deps.apply_profile(profile)
            self.agent.model = self.deps.model
        self.restore_session()
        self.deps.notify_options()

    def restore_session(self) -> None:
        """

        Reapply the session's stored configuration values.

        """
        for config_id, value in self.session.config_values.items():
            if config_id in self.deps.options.name:
                self.deps.set_config_value(config_id, value)

    @cached_property
    def session_store(self) -> FileSessionStore:
        if local_run:
            return FileSessionStore(local_run.sessions)
        return FileSessionStore(self.settings.path.sessions)

    @cached_property
    def approval_bridge(self) -> ApprovalBridgeMetadata:
        from xah.toolsets.repl.approval import CellBridge

        return CellBridge(
            enable_persistent_choices=True,
            source=self.agent_source,
        )

    @cached_property
    def maps(self) -> ilist[type[ToolsetBase]]:
        """

        Toolset classes used to project tool calls for this session.

        """
        return ilist([Repl, *self.Toolsets])

    @cached_property
    def agent_source(self) -> SessionAgentSource[HarnessDeps]:
        return self.AgentSource(
            harness_type=type(self),
            settings=self.settings,
            usage_reporters=self.usage_reporters,
            capability_bridges=self.bridges,
            projection_maps=self.maps,
        )

    @cached_property
    def config_options_provider(self) -> ConfigOptionsProvider:
        return ConfigOptionsProvider(self.agent_source)

    @cached_property
    def adapter_config(self) -> AdapterConfig:
        from xah.commands.base import CommandsProvider

        selection = HarnessModelsProvider(self.agent_source, self.models)
        return AdapterConfig(
            agent_name=self.name,
            agent_title=self.title,
            approval_bridge=self.approval_bridge,
            slash_command_provider=CommandsProvider(
                agent_source=self.agent_source,
                command_types=self.command_types,
            ),
            capability_bridges=self.bridges,
            config_options_provider=self.config_options_provider,
            available_models=self.models,
            models_provider=selection,
            prompt_model_override_provider=selection,
            session_store=self.session_store,
            projection_maps=self.maps,
            tool_classifier=HarnessProjectionAwareToolClassifier(
                base_classifier=DefaultToolClassifier(),
                projection_maps=self.maps,
            ),
        )

    @cached_property
    def acp_agent(self) -> AgentAcp:
        return AgentAcp(
            self.agent_source,
            config=self.adapter_config,
            usage_reporters=self.usage_reporters,
        )

    @property
    def url(self) -> str:
        """

        Default URL.

        """
        url = f'http://{self.settings.host}:{self.settings.port}'
        return url

    def agent_factory(self, connection: ServerConnection) -> AgentAcp:
        """

        Build the ACP agent object for one incoming client connection.

        """
        del connection
        harness = type(self)(bridges=self.bridges, usage_reporters=self.usage_reporters)
        return harness.acp_agent

    @cached_property
    def settings(self) -> Settings:
        return self.Settings.instance

    async def serve(self) -> None:
        """

        Serve this harness over stdio or as a networked ACP endpoint.

        """
        if local_run:
            local_run.prepare_instructions(self.settings.path.agents_dir)
        if self.settings.stdio:
            import os
            import sys
            from contextlib import redirect_stdout

            from acp import run_agent
            from acp.core import DEFAULT_STDIO_BUFFER_LIMIT_BYTES
            from acp.stdio import stdio_streams

            # Reserve the original pipe for JSON-RPC. Redirect even cached stdout
            # handlers and child processes to stderr for this stdio process.
            protocol = os.fdopen(os.dup(sys.stdout.fileno()), 'wb', buffering=0)
            os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
            with redirect_stdout(protocol):
                reader, writer = await stdio_streams(limit=DEFAULT_STDIO_BUFFER_LIMIT_BYTES)
            return await run_agent(self.acp_agent, input_stream=writer, output_stream=reader)

        server = await serve_acp(
            self.agent_factory,
            host=self.settings.host,
            port=self.settings.port,
            options=TransportOptions(ping_timeout=600.0),
        )
        logger.info(f"{self.launch_message} at {self.url}")
        await serve_until_sigterm(server)

    @classmethod
    async def launch_async(cls) -> None:
        self = cls(usage_reporters=UsageReporterRegistry())
        await self.serve()

    @classmethod
    def launch_sync(cls) -> None:
        return asyncio.run(cls.launch_async())
