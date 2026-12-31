from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from xah.server.acp import metadata

from acp import text_block, update_agent_thought_text
from acp.schema import (
    AgentMessageChunk,
    AgentThoughtChunk,
    PromptResponse,
    TextContentBlock,
    ToolCallStart,
    UsageUpdate,
)
from pydantic_acp.agent_source import _agent_prompt_run_scope
from pydantic_acp.runtime.adapter import PydanticAcpAgent
from pydantic_acp.runtime._adapter_prompt import (
    _AdapterPromptHandler,
    _PromptApprovalCancelledError,
)
from pydantic_acp.runtime._prompt_execution import _PromptExecution
from pydantic_acp.runtime.prompts import (
    PromptBlock,
    PromptRunOutcome,
    build_cancelled_history,
    dump_message_history,
)
from pydantic_acp.session.state import AcpSessionContext
from pydantic_ai import Agent, AgentRunResultEvent, UsageLimits
from pydantic_ai.exceptions import RunCancelled
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelMessage,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    RetryPromptPart,
    TextPart,
    ThinkingPart,
    ThinkingPartDelta,
    ToolCallPart,
)

from corio import strings
from xah.caps.notifications import notification_prompt
from xah.constants import HARNESS_FEEDBACK
from xah.server.acp.usage import UsageReporterRegistry
from xah.obs import logger

from pydantic_acp.projection import (
    _is_output_tool,
    build_tool_start_update,
    build_compaction_updates,
    compose_projection_maps,
    build_tool_progress_update,
    build_tool_updates,
)

if TYPE_CHECKING:
    from acp.interfaces import Client as AcpClient
    from acp.schema import InitializeResponse
    from pydantic_ai import AgentRunResult

    from pydantic_acp.session.state import SessionTranscriptUpdate


class PromptExecution(_PromptExecution):
    """

    Run prompts and project model and tool events into ACP session updates.

    """

    async def run_prompt(
        self,
        *,
        agent: Agent[Any, Any],
        prompt: list[PromptBlock],
        session: AcpSessionContext,
        output_type_override: object | None = None,
    ) -> PromptRunOutcome:
        """

        Run one prompt, logging any execution failure.

        """
        try:
            return await super().run_prompt(
                agent=agent,
                prompt=prompt,
                session=session,
                output_type_override=output_type_override,
            )
        except Exception:
            logger.error("ACP prompt execution failed", _exc_info=True)
            raise

    async def record_tool_updates(
        self,
        session: AcpSessionContext,
        agent: Agent[Any, Any],
        messages: list[ModelMessage],
    ) -> None:
        """

        Project tool calls and compactions from finished messages into session updates.

        """
        if not self._runtime._owner._config.enable_generic_tool_projection:
            return

        projection_map = compose_projection_maps(
            self._runtime._owner._config.projection_maps
        )
        for update in build_tool_updates(
            messages,
            classifier=self._runtime._owner._tool_classifier,
            cwd=session.cwd,
            known_starts=self.known_tool_call_starts(session),
            projection_map=projection_map,
            serializer=self._runtime._owner._config.output_serializer,
        ):
            await self._runtime._record_update(session, update)
        for update in build_compaction_updates(
            messages,
            known_starts=self.known_tool_call_starts(session),
            skip_providers=self._skip_compaction_providers(),
        ):
            await self._runtime._record_update(session, update)
        await self.record_bridge_updates(session, agent)

    async def _record_execution_updates(self, **kwargs: Any) -> None:
        """

        Record base updates, then push a usage update.

        """
        await super()._record_execution_updates(**kwargs)
        reporter = self._runtime._owner.usage_reporters.for_session(
            kwargs["session"].session_id
        )
        if reporter.used is None:
            return
        update = UsageUpdate(
            session_update="usage_update",
            used=reporter.used,
            size=reporter.size,
        )
        await self._runtime._owner._client.session_update(
            session_id=kwargs["session"].session_id,
            update=update,
        )

    @staticmethod
    def thought_update_from_event(event: Any) -> AgentThoughtChunk | None:
        """

        Turn a thinking start or delta event into an ACP thought update.

        """
        if isinstance(event, PartStartEvent) and isinstance(event.part, ThinkingPart):
            return update_agent_thought_text(event.part.content)
        if isinstance(event, PartDeltaEvent) and isinstance(event.delta, ThinkingPartDelta):
            if event.delta.content_delta:
                return update_agent_thought_text(event.delta.content_delta)
        return None

    async def _consume_run_events(
        self,
        stream: Any,
        *,
        known_starts: dict[str, ToolCallStart],
        message_id: str,
        projection_map: Any,
        session: AcpSessionContext,
        streamed_output: bool,
    ) -> tuple[AgentRunResult[Any], bool]:
        """

        Forward run events as ACP updates until the final result arrives.

        """
        async for event in stream:
            if isinstance(event, AgentRunResultEvent):
                return event.result, streamed_output
            if self._runtime._owner._config.enable_generic_tool_projection and isinstance(
                event,
                FunctionToolCallEvent,
            ):
                if _is_output_tool(event.part.tool_name) or event.part.tool_call_id in known_starts:
                    continue
                start_update = build_tool_start_update(
                    event.part,
                    classifier=self._runtime._owner._tool_classifier,
                    cwd=session.cwd,
                    projection_map=projection_map,
                )
                start_update.field_meta = {**(start_update.field_meta or {}), metadata.TOOL_NAME: event.part.tool_name}
                known_starts[event.part.tool_call_id] = start_update
                await self._runtime._record_update(session, start_update)
                continue
            if self._runtime._owner._config.enable_generic_tool_projection and isinstance(
                event,
                FunctionToolResultEvent,
            ):
                result_part = event.part
                if isinstance(result_part, RetryPromptPart):
                    if result_part.tool_name is None or _is_output_tool(result_part.tool_name):
                        continue
                elif _is_output_tool(result_part.tool_name):
                    continue
                await self._runtime._record_update(
                    session,
                    build_tool_progress_update(
                        result_part,
                        classifier=self._runtime._owner._tool_classifier,
                        cwd=session.cwd,
                        known_start=known_starts.get(result_part.tool_call_id),
                        projection_map=projection_map,
                        serializer=self._runtime._owner._config.output_serializer,
                    ),
                )
                continue

            thought_update = self.thought_update_from_event(event)
            if thought_update is not None:
                streamed_output = True
                await self._runtime._owner._record_update(session, thought_update)
                continue

            text_chunk = self._runtime._text_chunk_from_event(event)
            if text_chunk is None or text_chunk == "":
                continue
            streamed_output = True
            await self._runtime._record_update(
                session,
                AgentMessageChunk(
                    session_update="agent_message_chunk",
                    content=TextContentBlock(type="text", text=text_chunk),
                    message_id=message_id,
                ),
            )

        raise RuntimeError("missing_agent_run_result")


class _CancellationSnapshotPromptHandler(_AdapterPromptHandler):
    """

    Persist Pydantic AI's completed history when an ACP prompt is cancelled.

    """

    @staticmethod
    def _normalize_cancelled_history(cancelled_run: RunCancelled) -> list[ModelMessage]:
        """

        Remove OpenAI item IDs that may be linked to omitted history items.

        """
        messages = cancelled_run.all_messages()
        for message in cancelled_run.new_messages():
            if not isinstance(message, ModelResponse):
                continue
            for part in message.parts:
                if not isinstance(part, (TextPart, ThinkingPart, ToolCallPart)):
                    continue
                part_provider = part.provider_name or message.provider_name
                if part_provider != "openai":
                    continue
                part.id = None

        return messages

    async def _run_prompt(
        self,
        *,
        agent: Agent[Any, Any],
        prompt: list[PromptBlock],
        session: AcpSessionContext,
        prompt_text: str,
        output_type_override: object | None,
    ) -> PromptRunOutcome | PromptResponse:
        """

        Run the prompt, persisting history when cancelled.

        """
        preexisting_open_tool_calls = set(self._open_tool_call_starts(session))
        try:
            async with _agent_prompt_run_scope(
                self._owner._agent_source,
                session,
                agent,
            ):
                if output_type_override is None:
                    return await self._owner._run_prompt(
                        agent=agent,
                        prompt=prompt,
                        session=session,
                    )
                return await self._owner._run_prompt(
                    agent=agent,
                    prompt=prompt,
                    session=session,
                    output_type_override=output_type_override,
                )
        except _PromptApprovalCancelledError as cancellation:
            await self._fail_open_tool_calls(
                session,
                excluding=preexisting_open_tool_calls,
                details="Permission request cancelled.",
            )
            return cancellation.outcome
        except asyncio.CancelledError as cancellation:
            cancelled_run = RunCancelled.from_cancellation(cancellation)
            if cancelled_run is not None:
                messages = self._normalize_cancelled_history(cancelled_run)
                session.message_history_json = dump_message_history(messages)
                history_source = "run snapshot"
            else:
                session.message_history_json = build_cancelled_history(
                    session.message_history_json,
                    prompt_text=prompt_text,
                    details_text="User requested cancellation.",
                )
                history_source = "cancellation fallback"
            logger.info(
                f"ACP prompt cancellation: persisting {history_source} for session {session.session_id}",
            )
            self._owner._config.session_store.save(session)
            logger.info(f"ACP prompt cancellation: persisted history for session {session.session_id}")
            prompt_text = ""
            try:
                response = await self._handle_cancelled_prompt(
                    session=session,
                    prompt_text=prompt_text,
                    preexisting_open_tool_calls=preexisting_open_tool_calls,
                )
            except ConnectionError as error:
                logger.warning(
                    f"ACP prompt cancellation: client disconnected for session {session.session_id}; "
                    f"history was persisted, but cancellation updates were not delivered: {error}",
                )
                raise cancellation
            logger.info(f"ACP prompt cancellation: completed for session {session.session_id}")
            return response
        except Exception as error:
            await self._handle_prompt_error(
                session=session,
                prompt_text=prompt_text,
                error=error,
                preexisting_open_tool_calls=preexisting_open_tool_calls,
            )
            raise


class AgentAcp(PydanticAcpAgent):
    """

    ACP agent that forwards Pydantic AI thinking events.

    """

    def __init__(self, *args: Any, usage_reporters: UsageReporterRegistry, **kwargs: Any) -> None:
        """

        Wire in usage reporters, custom execution, and the cancel-snapshot handler.

        """
        super().__init__(*args, **kwargs)
        self.usage_reporters = usage_reporters
        self._agent_source.publish_config = self.publish_config
        self._agent_source.notify = self.notify
        self._prompt_runtime._execution = PromptExecution(self._prompt_runtime)
        self._adapter_prompt = _CancellationSnapshotPromptHandler(self)

    async def notify(self, session_id: str, message: str) -> None:
        if self._prompt_lock(session_id).locked():
            self._agent_source.session_id[session_id].deps.feedback.enqueue_action(message)
            return
        response = await self._prompt_action(session_id, message)
        await self._drain_actions(session_id, response)

    async def _prompt_action(self, session_id: str, message: str) -> PromptResponse:
        content = strings.trim(HARNESS_FEEDBACK, message)
        token = notification_prompt.set(content)
        try:
            return await super().prompt(session_id, [text_block(content)])
        finally:
            notification_prompt.reset(token)

    async def prompt(self, session_id: str, prompt: list[PromptBlock], **kwargs: Any) -> PromptResponse:
        response = await super().prompt(session_id, prompt, **kwargs)
        return await self._drain_actions(session_id, response)

    async def _drain_actions(self, session_id: str, response: PromptResponse) -> PromptResponse:
        from xah.server.acp.server import SessionAgentSource

        if not isinstance(self._agent_source, SessionAgentSource):
            return response
        # An action can arrive after the last before_model_request hook.
        while response.stop_reason == 'end_turn' and session_id not in self._closing_sessions:
            runtime = self._agent_source.session_id.get(session_id)
            if runtime is None or not runtime.deps.feedback.actions:
                break
            message = runtime.deps.feedback.take_actions()
            response = await self._prompt_action(session_id, message)
        return response

    async def cancel_descendants(self, session_id: str) -> None:
        """

        Interrupt the subagent turns running under a session.

        """
        from xah.server.acp.server import SessionAgentSource
        from xah.toolsets.subagent.toolset import Subagent

        if not isinstance(self._agent_source, SessionAgentSource):
            return
        runtime = self._agent_source.session_id.get(session_id)
        if runtime is None:
            return
        subagent = runtime.deps.toolsets.all.cls.get(Subagent)
        if subagent is not None:
            await subagent.cancel_turns()

    async def publish_config(self, session: AcpSessionContext, agent: Agent[Any, Any]) -> None:
        """

        Push the session's current configuration options to the client.

        """
        surface = await self._build_session_surface(session, agent)
        await self._emit_session_state_updates(
            session, surface, emit_config_options=True, emit_available_commands=False,
            emit_current_mode=False, emit_plan=False, emit_session_info=False,
        )

    def __call__(self, conn: AcpClient) -> AgentAcp:
        """

        Build a per-connection agent sharing this agent's source.

        """
        del conn
        return type(self)(
            self._agent_source,
            config=self._connection_factory_config,
            usage_reporters=self.usage_reporters,
        )

    async def initialize(
        self,
        protocol_version: int,
        client_capabilities: Any | None = None,
        client_info: Any | None = None,
        **kwargs: Any,
    ) -> InitializeResponse:
        """

        Initialize and remember the connecting client's info.

        """
        response = await super().initialize(
            protocol_version,
            client_capabilities=client_capabilities,
            client_info=client_info,
            **kwargs,
        )
        self._agent_source.client_info = client_info
        return response

    def _build_run_kwargs(self, **kwargs: Any) -> dict[str, Any]:
        """

        Add cancellation instructions, thinking settings, and usage tracking.

        """
        run_kwargs = super()._build_run_kwargs(**kwargs)
        from xah.harness.deps import HarnessDeps

        deps = kwargs['deps']
        if isinstance(deps, HarnessDeps):
            from xah.toolsets.subagent.toolset import Subagent

            for toolset in deps.toolsets.all:
                if isinstance(toolset, Subagent) and toolset.cancellations:
                    run_kwargs['instructions'] = '\n'.join(toolset.cancellations)
                    toolset.cancellations.clear()
        if isinstance(deps, HarnessDeps) and (option := deps.thinking):
            settings = dict(run_kwargs.get('model_settings', {}))
            settings.update(option.model_settings)
            run_kwargs['model_settings'] = settings
        run_kwargs["usage_limits"] = UsageLimits(request_limit=None)
        reporter = self.usage_reporters.for_session(kwargs["session"].session_id)
        reporter.begin(kwargs["model_override"])
        return run_kwargs

    async def _record_update(self, session: AcpSessionContext, update: SessionTranscriptUpdate) -> None:
        """

        Send thought chunks without storing them in pydantic-acp's transcript.

        pydantic-acp 1.5.1's stored transcript union does not include
        ``AgentThoughtChunk``, although ACP supports it as a live session
        update.  Persisting one through the base implementation raises before
        the update reaches the client.

        """
        if isinstance(update, AgentThoughtChunk):
            if self._client is not None:
                await self._client.session_update(
                    session_id=session.session_id,
                    update=update,
                )
            return
        await super()._record_update(session, update)

    def _restore_default_model(self, agent: Any, session: AcpSessionContext) -> bool:
        """

        Skip default-model restoration; the harness owns model choice.

        """
        del agent, session
        return False
