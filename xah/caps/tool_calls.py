from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext

from xah.toolsets.repl.toolset import Repl


class ToolCallRetry(AbstractCapability):
    """

    Reject a text-only tool envelope instead of treating it as a completed answer.

    """

    async def after_model_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        if response.tool_calls or response.native_tool_calls:
            return response
        from xah.toolsets.repl.execute import Execute

        name = Repl.get_name(Execute)
        if name not in request_context.model_request_parameters.tool_defs:
            return response
        text = (response.text or '').strip()
        if text.startswith('<tool_call>') and text.endswith('</tool_call>'):
            raise ModelRetry(
                f'That XML was text, not an executed tool call. Use the structured {name} tool. '
                'Check tool.list() and the relevant .info() before calling an unfamiliar tool. '
                'Do not repeat operations already completed.'
            )
        return response
