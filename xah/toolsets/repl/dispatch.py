from __future__ import annotations

from asyncio import CancelledError
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from uuid import uuid4

from acp.schema import ToolCallProgress, ToolCallStart
from corio import Path
from pydantic_ai import ApprovalRequired, DeferredToolRequests, ToolApproved
from pydantic_ai.messages import ToolCallPart

from xah.toolsets.base.output import Output
from xah.toolsets.repl.approval import CellDeclined

if TYPE_CHECKING:
    from xah.toolsets.repl.execute import Execute


@dataclass
class Dispatcher:
    cell: Execute

    async def call(self, name: str, args: dict) -> Output:
        parameters = self.cell.toolset.catalog.parameters[name]
        if args.keys() - parameters:
            raise ValueError(f'Unexpected arguments for {name}')

        manager = self.cell.ctx.deps.toolsets
        owner = manager.for_tool(name)
        if owner not in manager.permitted:
            raise PermissionError(f'{name} disabled')
        session = self.cell.toolset.session
        call_id = f'{self.cell.call_id}:{uuid4().hex}'
        ctx = replace(
            self.cell.ctx, tool_name=name, tool_call_id=call_id,
            tool_call_approved=False, tool_call_metadata=None,
        )
        wrapper = owner.wrapper
        tool = (await wrapper.get_tools(ctx))[name]
        cwd = Path(session.cwd)
        projection = owner.project_start(name, cwd=cwd, raw_input=args)
        start = ToolCallStart(
            session_update='tool_call', tool_call_id=call_id,
            title=projection.title or name, kind=owner.get_tool(name).KIND.value,
            status='in_progress', raw_input=args,
            content=projection.content, locations=projection.locations,
        )
        end = ToolCallProgress(session_update='tool_call_update', tool_call_id=call_id, status='failed')
        await session.emit_update(start)
        try:
            try:
                output = await wrapper.call_tool(name, args, ctx, tool)
            except ApprovalRequired as error:
                request = DeferredToolRequests(
                    approvals=[ToolCallPart(name, args, tool_call_id=call_id)],
                    metadata={call_id: error.metadata},
                )
                decision = await session.resolve_deferred_approvals(request)
                if decision.cancelled:
                    raise CancelledError from error
                approved = decision.deferred_tool_results.approvals[call_id]
                if not isinstance(approved, ToolApproved):
                    end.title = f'Declined: {start.title}'
                    raise CellDeclined(f'{name} {args!r}') from error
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
            return output
        finally:
            try:
                if call_id in owner.instances.call_id:
                    await owner.after_decline(call_id)
            finally:
                await session.emit_update(end)
