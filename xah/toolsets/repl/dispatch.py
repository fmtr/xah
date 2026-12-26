from dataclasses import replace
from uuid import uuid4

from acp.schema import ToolCallProgress, ToolCallStart
from corio import Path
from pydantic_acp import AcpSessionContext
from asyncio import CancelledError
from pydantic_ai import ApprovalRequired, DeferredToolRequests, ToolApproved
from pydantic_ai.messages import ToolCallPart

from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Tool


async def dispatch(cell: Tool, tool_name: str, args: dict) -> Output:
    parameters = cell.toolset.catalog.parameters[tool_name]
    if args.keys() - parameters:
        raise ValueError(f'Unexpected arguments for {tool_name}')

    manager = cell.ctx.deps.toolsets
    files = manager.for_tool(tool_name)
    if files not in manager.permitted:
        raise PermissionError(f'{tool_name} disabled')
    session: AcpSessionContext = cell.toolset.session
    call_id = f'{cell.call_id}:{uuid4().hex}'
    ctx = replace(
        cell.ctx,
        tool_name=tool_name,
        tool_call_id=call_id,
        tool_call_approved=False,
        tool_call_metadata=None,
    )
    wrapper = files.wrapper
    tool = (await wrapper.get_tools(ctx))[tool_name]
    files.enable_output_capture()
    cwd = Path(session.cwd)
    projection = files.project_start(tool_name, cwd=cwd, raw_input=args)
    start = ToolCallStart(
        session_update='tool_call',
        tool_call_id=call_id,
        title=projection.title or tool_name,
        kind=files.get_tool(tool_name).KIND.value,
        status='in_progress',
        raw_input=args,
        content=projection.content,
        locations=projection.locations,
    )
    end = ToolCallProgress(
        session_update='tool_call_update', tool_call_id=call_id, status='failed',
    )
    await session.emit_update(start)
    try:
        # The wrapper returns agent text; capture retains the structured result.
        try:
            await wrapper.call_tool(tool_name, args, ctx, tool)
        except ApprovalRequired as error:
            request = DeferredToolRequests(
                approvals=[ToolCallPart(tool_name, args, tool_call_id=call_id)],
                metadata={call_id: error.metadata},
            )
            decision = await session.resolve_deferred_approvals(request)
            if decision.cancelled:
                raise CancelledError from error
            approved = decision.deferred_tool_results.approvals[call_id]
            if not isinstance(approved, ToolApproved):
                from xah.toolsets.repl.approval import CellDeclined
                end.title = f'Declined: {start.title}'
                raise CellDeclined(f'{tool_name} {args!r}') from error
            await wrapper.call_tool(tool_name, args, replace(ctx, tool_call_approved=True), tool)
        output = files.outputs.call_id[call_id]
        result = files.project_progress(
            tool_name,
            cwd=cwd,
            raw_input=args,
            raw_output=output,
            serialized_output=output.serialized_text,
            status='completed',
        )
        end = ToolCallProgress(
            session_update='tool_call_update',
            tool_call_id=call_id,
            status=result.status or 'completed',
            title=result.title,
            content=result.content,
            locations=result.locations,
        )
        return output
    except ApprovalRequired as error:
        raise PermissionError(f'{tool_name} requires approval') from error
    finally:
        try:
            if call_id in files.outputs.call_id:
                files.outputs.remove(files.outputs.call_id[call_id])
            if call_id in files.instances.call_id:
                await files.after_decline(call_id)
        finally:
            await session.emit_update(end)
