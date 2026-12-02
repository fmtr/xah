from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, ClassVar

from corio import Path, strings
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_acp.runtime.prompts import dump_message_history
from pydantic_ai_summarization import DEFAULT_CONTINUATION_PROMPT, async_count_tokens
from pydantic_deep import ContextManagerCapability

from xah.toolsets.context.compact import Compact
from xah.toolsets.context.toolset import Context


@dataclass
class AgentSummaryContextManager(ContextManagerCapability):
    DEFAULT_CONTEXT_WINDOW: ClassVar[int] = 200_000

    _requested_summary: str | None = field(default=None, init=False, repr=False)
    _compacted_at_threshold: bool = field(default=False, init=False, repr=False)

    def request_compact_with_summary(self, summary: str) -> None:
        self._requested_summary = summary
        self.request_compact()

    async def for_run(self, ctx: RunContext) -> "AgentSummaryContextManager":
        budget = self.max_tokens or ctx.model.context_window or self.DEFAULT_CONTEXT_WINDOW
        self._resolved_max_tokens = budget
        self._summarization_processor.max_input_tokens = budget
        return self

    async def before_model_request(self, ctx: RunContext, request_context: Any) -> Any:
        messages: list[ModelMessage] = request_context.messages
        max_tokens = self._resolved_max_tokens
        total = await async_count_tokens(self.token_counter, messages)
        usage = total / max_tokens

        if self.on_usage_update is not None:
            self.on_usage_update(usage, total, max_tokens)

        threshold = ctx.deps.models.current.CONTEXT_COMPACTION_THRESHOLD
        if usage < threshold:
            self._compacted_at_threshold = False

        if self._requested_summary is None and not self._compacted_at_threshold:
            if usage >= threshold:
                context_toolset = ctx.deps.toolsets.all.cls[Context]
                message = Context.COMPACTION_REQUIRED_MESSAGE.format(
                    usage=usage,
                    toolset_name=Context.name,
                    tool_name=Context.get_name(Compact),
                )
                context_toolset.feedback(ctx, message)

        force = self._compact_requested
        focus = self._compact_focus
        messages = await self._run_compression(ctx, messages, focus, force=force)

        if messages is not request_context.messages:
            new_total = await async_count_tokens(self.token_counter, messages)
            new_usage = new_total / max_tokens
            self._compacted_at_threshold = new_usage >= threshold
            ctx.messages[:] = messages
            if self.on_usage_update is not None:
                self.on_usage_update(new_usage, new_total, max_tokens)

        request_context.messages = messages
        self._requested_summary = None
        self._compact_requested = False
        self._compact_focus = None
        return request_context

    @property
    def _compact_tool_name(self) -> str:
        return Context.get_name(Compact)

    def _without_compact_tool_exchange(
        self,
        messages: list[ModelMessage],
    ) -> list[ModelMessage]:
        compact_tool_name = self._compact_tool_name
        compact_call_ids = {
            part.tool_call_id
            for message in messages
            if isinstance(message, ModelResponse)
            for part in message.parts
            if isinstance(part, ToolCallPart) and part.tool_name == compact_tool_name
        }
        if not compact_call_ids:
            return messages

        compacted: list[ModelMessage] = []
        for message in messages:
            if isinstance(message, ModelResponse):
                parts = [
                    part
                    for part in message.parts
                    if not (
                        isinstance(part, ToolCallPart)
                        and part.tool_name == compact_tool_name
                        and part.tool_call_id in compact_call_ids
                    )
                ]
            else:
                parts = [
                    part
                    for part in message.parts
                    if not (
                        isinstance(part, ToolReturnPart)
                        and part.tool_name == compact_tool_name
                        and part.tool_call_id in compact_call_ids
                    )
                ]
            if not parts:
                continue
            compacted.append(replace(message, parts=parts))

        # Removing a final compact-tool result can leave its response dangling.
        if compacted and isinstance(compacted[-1], ModelResponse):
            compacted.pop()

        return compacted

    def _archive_history(
        self,
        ctx: RunContext,
        messages: list[ModelMessage],
    ) -> Path:
        archive_directory = (
            ctx.deps.cwd_default
            / ctx.deps.settings.path.home.name
            / "compaction"
        )
        archive_directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        archive_path = archive_directory / f"{ctx.conversation_id}-{timestamp}.json"
        archive_path.write_text(dump_message_history(messages), encoding="utf-8")
        return archive_path.resolve()

    async def _run_compression(
        self,
        ctx: RunContext,
        messages: list[ModelMessage],
        focus: str | None,
        *,
        force: bool,
    ) -> list[ModelMessage]:
        summary = self._requested_summary
        if summary is None:
            return messages

        assert self._summarization_processor is not None
        plan = await self._summarization_processor.plan_compression(messages, force=force)
        if plan is None:
            return messages

        archive_path = self._archive_history(ctx, messages)
        archive_note = strings.trim(f"""
            ## Full pre-compaction history
            The complete model-message history before this compaction is at `{archive_path}`.
            Search or read this JSON file if earlier conversation details are needed.
        """)

        if self.on_before_compress is not None:
            self.on_before_compress(messages, plan.cutoff_index)

        summary = f"{summary}\n\n{archive_note}"
        summary_part = UserPromptPart(content=f"{DEFAULT_CONTINUATION_PROMPT}{summary}")
        continuation_part = UserPromptPart(
            content="The summary above is the current state. Continue the original task from here.",
        )
        preserved_messages = self._without_compact_tool_exchange(plan.preserved_messages)
        summary_message = ModelRequest(parts=[*plan.system_parts, summary_part, continuation_part])
        messages = [summary_message, *preserved_messages]
        self._compression_count += 1

        if self.on_after_compress is None:
            return messages

        reinject = self.on_after_compress(messages, True, summary)
        if not isinstance(reinject, str) or not messages:
            return messages

        first = messages[0]
        if not isinstance(first, ModelRequest):
            return messages

        messages[0] = ModelRequest(
            parts=[*first.parts, SystemPromptPart(content=reinject)],
            instructions=first.instructions,
        )
        return messages
