from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from pydantic_acp.projection import (
    _is_output_tool,
    _is_tool_call_part,
    _is_tool_return_part,
    build_tool_progress_update as acp_build_tool_progress_update,
    build_tool_start_update,
)
from pydantic_ai import ModelMessage, ModelResponse, RetryPromptPart
from pydantic_ai.messages import NativeToolReturnPart

from xah.toolsets.base.output import Output
from xah.toolsets.base.toolset import Toolset

if TYPE_CHECKING:
    from pathlib import Path

    from acp.schema import ToolCallProgress, ToolCallStart
    from pydantic_acp.projection import ProjectionMap, ToolClassifier
    from pydantic_acp.serialization import OutputSerializer
    from pydantic_ai.messages import ToolReturnPart

    from xah.harness.manager import ToolsetsManagerAgent


def build_tool_progress_update(
    part: ToolReturnPart | NativeToolReturnPart | RetryPromptPart,
    *,
    classifier: ToolClassifier,
    cwd: Path | None,
    known_start: ToolCallStart | None,
    projection_map: ProjectionMap | None,
    serializer: OutputSerializer,
    toolsets: ToolsetsManagerAgent,
) -> ToolCallProgress:
    """

    Build the ACP update for a tool result, reusing the toolset's own projection.

    """
    if not _is_tool_return_part(part):
        return acp_build_tool_progress_update(
            part,
            classifier=classifier,
            cwd=cwd,
            known_start=known_start,
            projection_map=projection_map,
            serializer=serializer,
        )

    toolset: Toolset | None = toolsets.for_tool(part.tool_name, default=None)
    if toolset is None:
        return acp_build_tool_progress_update(
            part,
            classifier=classifier,
            cwd=cwd,
            known_start=known_start,
            projection_map=projection_map,
            serializer=serializer,
        )

    if part.tool_call_id not in toolset.outputs.call_id:
        output = Output.from_result(part.content)
        part_with_output = replace(part, content=output)
        return acp_build_tool_progress_update(
            part_with_output,
            classifier=classifier,
            cwd=cwd,
            known_start=known_start,
            projection_map=projection_map,
            serializer=serializer,
        )

    output = toolset.outputs.call_id[part.tool_call_id]
    try:
        part_with_output = replace(part, content=output)
        return acp_build_tool_progress_update(
            part_with_output,
            classifier=classifier,
            cwd=cwd,
            known_start=known_start,
            projection_map=projection_map,
            serializer=serializer,
        )
    finally:
        toolset.outputs.remove(output)


def build_tool_updates(
    messages: list[ModelMessage],
    *,
    classifier: ToolClassifier,
    cwd: Path | None = None,
    known_starts: dict[str, ToolCallStart] | None = None,
    projection_map: ProjectionMap | None,
    serializer: OutputSerializer,
    toolsets: ToolsetsManagerAgent,
) -> list[ToolCallProgress | ToolCallStart]:
    """

    Rebuild the ACP tool-call updates for a message history.

    """
    known_call_starts = dict(known_starts or {})
    updates: list[ToolCallProgress | ToolCallStart] = []

    for message in messages:
        if isinstance(message, ModelResponse):
            for part in message.parts:
                if _is_tool_call_part(part):
                    if _is_output_tool(part.tool_name):
                        continue
                    if part.tool_call_id in known_call_starts:
                        continue
                    start_update = build_tool_start_update(
                        part,
                        classifier=classifier,
                        cwd=cwd,
                        projection_map=projection_map,
                    )
                    known_call_starts[part.tool_call_id] = start_update
                    updates.append(start_update)
                    continue
                if isinstance(part, NativeToolReturnPart):
                    if _is_output_tool(part.tool_name):
                        continue
                    updates.append(
                        build_tool_progress_update(
                            part,
                            classifier=classifier,
                            cwd=cwd,
                            known_start=known_call_starts.get(part.tool_call_id),
                            projection_map=projection_map,
                            serializer=serializer,
                            toolsets=toolsets,
                        )
                    )
            continue

        for part in message.parts:
            if _is_tool_return_part(part):
                if _is_output_tool(part.tool_name):
                    continue
                updates.append(
                    build_tool_progress_update(
                        part,
                        classifier=classifier,
                        cwd=cwd,
                        known_start=known_call_starts.get(part.tool_call_id),
                        projection_map=projection_map,
                        serializer=serializer,
                        toolsets=toolsets,
                    )
                )
                continue
            if (
                isinstance(part, RetryPromptPart)
                and part.tool_name is not None
                and not _is_output_tool(part.tool_name)
            ):
                updates.append(
                    build_tool_progress_update(
                        part,
                        classifier=classifier,
                        cwd=cwd,
                        known_start=known_call_starts.get(part.tool_call_id),
                        projection_map=projection_map,
                        serializer=serializer,
                        toolsets=toolsets,
                    )
                )

    return updates
