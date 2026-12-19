from dataclasses import replace

from corio import strings
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability, CapabilityOrdering
from pydantic_ai.messages import ModelRequest, SystemPromptPart
from pydantic_ai.models import ModelRequestContext

from xah.caps.context import AgentSummaryContextManager
from xah.constants import HARNESS_FEEDBACK
from xah.instructions.paths import Paths


class PathNotifications(AbstractCapability):
    """

    Append filesystem snapshots after compaction and before the model sees a request.

    """

    KEY = 'xah.filesystem'

    def get_ordering(self) -> CapabilityOrdering:
        return CapabilityOrdering(wrapped_by=[AgentSummaryContextManager])

    def get_instructions(self) -> str:
        return 'The latest filesystem permissions notification supersedes earlier ones.'

    async def before_model_request(
        self,
        ctx: RunContext,
        request_context: ModelRequestContext,
    ) -> ModelRequestContext:
        content = strings.trim(HARNESS_FEEDBACK, Paths.render(ctx))
        for message in reversed(ctx.messages):
            if not isinstance(message, ModelRequest) or not message.metadata:
                continue
            if self.KEY not in message.metadata:
                continue
            if message.metadata[self.KEY] == content:
                return request_context
            break

        # Consecutive requests are merged on replay, losing the second request's metadata.
        part = SystemPromptPart(content=content)
        for messages in (ctx.messages, request_context.messages):
            latest = messages[-1]
            metadata = {**(latest.metadata or {}), self.KEY: content}
            messages[-1] = replace(latest, parts=[*latest.parts, part], metadata=metadata)
            if ctx.messages is request_context.messages:
                break
        return request_context
