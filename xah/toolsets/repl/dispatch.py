from __future__ import annotations

from asyncio import CancelledError
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from uuid import uuid4

from acp.schema import ToolCallProgress, ToolCallStart
from corio import Path
from pydantic_ai import ApprovalRequired, DeferredToolRequests, ToolApproved
from pydantic_ai.messages import ToolCallPart, ToolReturnPart
from pydantic_ai import RunContext

from xah.options.base import Policies, Policy
from xah.server.acp import metadata
from xah.server.acp.payload import ToolPayload
from xah.toolsets.base.output import Output
from xah.toolsets.repl.approval import CellDeclined

if TYPE_CHECKING:
    from xah.toolsets.repl.catalog import Catalog
    from xah.toolsets.repl.execute import Execute


@dataclass
class Dispatcher:
    """

    Route nested tool calls from one REPL cell and handle their approvals.

    """

    cell: Execute
    catalog: Catalog

    async def approve(self, ctx: RunContext, args: dict, metadata: dict, policy: Policy) -> None:
        """

        Resolve a nested call's approval through the ACP session.

        """
        session = self.cell.toolset.session
        if session is None:
            raise CellDeclined(f'{ctx.tool_name} requires an approval session')
        requestable = policy.value == Policies.REQUESTABLE
        metadata['requestable'] = requestable
        request = DeferredToolRequests(
            approvals=[ToolCallPart(ctx.tool_name, args, tool_call_id=ctx.tool_call_id)],
            metadata={ctx.tool_call_id: metadata},
        )
        decision = await session.resolve_deferred_approvals(request)
        if decision.cancelled:
            raise CancelledError
        approved = decision.deferred_tool_results.approvals[ctx.tool_call_id]
        if not isinstance(approved, ToolApproved):
            raise CellDeclined(f'{ctx.tool_name}: {approved.message}')
        if requestable:
            if policy.value != Policies.REQUESTABLE:
                raise CellDeclined('Policy changed while awaiting approval')
            policy.set_value(Policies.AUTO, ctx.deps)
            await ctx.deps.update_config()

    async def remote(self, ctx: RunContext, args: dict) -> str:
        """

        Call an MCP tool with permission checks and ACP progress updates.

        """
        tool = self.catalog.remote[ctx.tool_name]
        owner = tool.toolset
        if owner not in ctx.deps.toolsets.permitted:
            raise PermissionError(ctx.tool_name)
        session = self.cell.toolset.session
        if session is not None:
            start = ToolCallStart(
                session_update='tool_call', tool_call_id=ctx.tool_call_id,
                title=ctx.tool_name, kind='other', status='in_progress', raw_input=args,
                field_meta={metadata.TOOL_NAME: ctx.tool_name},
            )
            await session.emit_update(ToolPayload.display(start))
        end = ToolCallProgress(session_update='tool_call_update', tool_call_id=ctx.tool_call_id, status='failed')
        try:
            inputs = tool.args_validator.validate_python(args)
            if owner.options.cls[Policy].approval:
                await self.approve(ctx, args, {}, owner.options.cls[Policy])
                ctx = replace(ctx, tool_call_approved=True)
            result = await owner.call_tool(tool.tool_def.name, inputs, ctx, tool)
            text = ToolReturnPart(ctx.tool_name, result).model_response_str()
            end.raw_output = text
            end.status = 'completed'
            return text
        finally:
            if session is not None:
                await session.emit_update(ToolPayload.display(end))

    async def call(self, name: str, args: dict) -> Output | str:
        """

        Dispatch one nested tool call from the cell with approvals and projection.

        """
        manager = self.cell.ctx.deps.toolsets
        catalog = self.catalog
        session = self.cell.toolset.session
        call_id = f'{self.cell.call_id}:{uuid4().hex}'
        ctx = replace(
            self.cell.ctx, tool_name=name, tool_call_id=call_id,
            tool_call_approved=False, tool_call_metadata={'cell_id': self.cell.call_id},
        )
        if name in catalog.remote:
            return await self.remote(ctx, args)
        if args.keys() - catalog.parameters[name]:
            raise ValueError(f'Unexpected arguments for {name}')
        owner = manager.for_tool(name)
        if owner not in manager.permitted:
            raise PermissionError(f'{name} disabled')
        wrapper = owner.wrapper
        tool = (await wrapper.get_tools(ctx))[name]
        if session is None:
            try:
                return await wrapper.call_tool(name, args, ctx, tool)
            except ApprovalRequired as error:
                await owner.after_decline(call_id)
                raise CellDeclined(f'{name} requires an approval session') from error

        cwd = Path(session.cwd)
        projection = owner.project_start(name, cwd=cwd, raw_input=args)
        start = ToolCallStart(
            session_update='tool_call', tool_call_id=call_id,
            title=projection.title or name, kind=owner.get_tool(name).KIND.value,
            status='in_progress', raw_input=args,
            content=projection.content, locations=projection.locations,
            field_meta={metadata.TOOL_NAME: name},
        )
        end = ToolCallProgress(session_update='tool_call_update', tool_call_id=call_id, status='failed')
        await session.emit_update(ToolPayload.display(start))
        try:
            try:
                output = await wrapper.call_tool(name, args, ctx, tool)
            except ApprovalRequired as error:
                try:
                    await self.approve(ctx, args, error.metadata, owner.options.cls[Policy])
                except CellDeclined:
                    end.title = f'Declined: {start.title}'
                    raise
                output = await wrapper.call_tool(name, args, replace(ctx, tool_call_approved=True), tool)
            result = owner.project_progress(
                name, cwd=cwd, raw_input=args, raw_output=output,
                serialized_output='', status='completed',
            )
            end = ToolCallProgress(
                session_update='tool_call_update', tool_call_id=call_id,
                status=result.status or 'completed', title=result.title,
                content=result.content, locations=result.locations,
            )
            from xah.toolsets.terminal.base import TerminalOutput

            if isinstance(output, TerminalOutput):
                terminal = output.terminal
                end.field_meta = {
                    metadata.TERMINAL_ID: terminal.id,
                    metadata.TERMINAL_STATUS: terminal.status.value,
                    metadata.EXIT_CODE: terminal.exit_code,
                }
            return output
        finally:
            try:
                if call_id in owner.instances.call_id:
                    await owner.after_decline(call_id)
            finally:
                await session.emit_update(ToolPayload.display(end))
