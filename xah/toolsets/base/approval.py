from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generic

from pydantic_ai import ApprovalRequired, ApprovalRequiredToolset, WrapperToolset
from pydantic_ai import RunContext
from pydantic_ai.toolsets import ToolsetTool
from pydantic_ai.tools import ToolDefinition

from xah.toolsets.base.common import DepsT

if TYPE_CHECKING:
    from xah.toolsets.base.tool import Validation


class ApprovalRequiredToolsetMetadata(
    ApprovalRequiredToolset[DepsT],
    Generic[DepsT],
):
    """

    Gate a toolset's tool calls behind xah validation and user approval.

    """

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[DepsT],
        tool: ToolsetTool[DepsT],
    ) -> Any:
        """

        Require approval before delegating to the framework tool call.

        """
        if not ctx.tool_call_approved:
            validation: Validation = await self.approval_required_func(
                ctx,
                tool.tool_def,
                tool_args,
            )
            if validation:
                raise ApprovalRequired(validation.model_dump())

        return await WrapperToolset.call_tool(
            self,
            name,
            tool_args,
            ctx,
            tool,
        )
