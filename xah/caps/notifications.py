from contextvars import ContextVar
from dataclasses import dataclass, replace

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability, CapabilityOrdering
from pydantic_ai.messages import SystemPromptPart, UserPromptPart
from pydantic_ai.models import ModelRequestContext

from xah.caps.context import AgentSummaryContextManager


notification_prompt: ContextVar[str | None] = ContextVar('notification_prompt', default=None)



@dataclass
class Notifications(AbstractCapability):
    """

    Deliver queued session feedback to the model before each request.

    """

    def get_ordering(self) -> CapabilityOrdering:
        """

        Order this capability inside the context manager's wrapper.

        """
        return CapabilityOrdering(wrapped_by=[AgentSummaryContextManager])

    def get_instructions(self) -> str | None:
        """

        Return standing instructions about feedback precedence.

        """
        return 'The latest harness feedback supersedes earlier statements about the same state.'

    async def before_model_request(
        self,
        ctx: RunContext,
        request_context: ModelRequestContext,
    ) -> ModelRequestContext:
        """

        Append queued feedback to the latest message of each message list.

        """
        action = notification_prompt.get()
        if not ctx.deps.feedback and action is None:
            return request_context

        parts = ctx.deps.feedback.copy()
        ctx.deps.feedback.clear()

        for messages in (ctx.messages, request_context.messages):
            latest = messages[-1]
            existing = list(latest.parts)
            if action is not None:
                for index, part in enumerate(existing):
                    if isinstance(part, UserPromptPart) and part.content == action:
                        existing[index] = SystemPromptPart(content=action)
                        break
            messages[-1] = replace(latest, parts=[*existing, *parts])
            if ctx.messages is request_context.messages:
                break

        return request_context
