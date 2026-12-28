from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from corio import Path, strings
from pydantic import Field
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import OutputString
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.context.toolset import Context


class Input(InputBase):
    """

    Continuation summary replacing older conversation history.

    """

    @property
    def title(self) -> str:
        """

        Projected title for the compaction call.

        """
        return "Compacting conversation"

    summary: str = Field(
        description=strings.trim("""
            Carefully provide a 500–1,000-word continuation summary containing all information a
            fresh agent needs to continue this work effectively. Organize it with clear headings
            and unordered lists rather than one wall of text.

            Compaction may be requested by either the user or the harness. Treat the request to
            compact as a control instruction, not as task context:
            do not propagate the compaction request itself into the summary.
            Summarize the underlying work and state needed to continue.

            ## Session state
            - Do not copy todo lists, skill texts or tool inventories. Cell variables persist.
              The handoff adds the history path, a reminder to read the todo list for existing tasks and
              previously loaded skill IDs for optional reloading. Skill bodies may be discarded.
            - Preserve decisions and constraints needed to continue even without reloading.

            ## Cover
            - The original request, background and motivation, goals, and constraints.
            - Decisions and the reasons for them; completed work and the current state; remaining
              tasks, blockers, assumptions, and next steps.

            ## Avoid recency bias
            - Start with a short **Original goal and scope** section. State the user's overarching
              objective and retain every material dimension and constraint from the original request,
              especially when it contains multiple asks.
            - Do not let the latest subtask, action, or completed result define the overall task.
              Describe recent work as one step within the original scope, and retain earlier context
              needed to continue the broader work.
            - Drop or narrow an original requirement only when a later user message explicitly
              changes it; state that scope change in the summary.

            ## Preserve exact references
            - Include references that may be hard to rediscover: URLs; repository and file paths;
              branch and commit IDs; terminal and session IDs; research IDs; search IDs; document
              IDs; task or issue IDs; tool names; commands and results; and relevant configuration.
            - Keep identifiers verbatim. Do not omit details merely because they seem obvious in
              the current thread; this summary replaces older conversation history, so those
              details may otherwise be lost.
        """),
    )


@dataclass(frozen=True)
class Compaction:
    """

    Summary text with the archive path and cell that produced it.

    """

    summary: str
    archive_path: Path
    cell_id: str | None = None


class Compact(Tool[Context], Input):
    """

    Replace older conversation history with an agent-written summary. Call alone.

    """

    KIND = Kinds.THINK

    async def run(self) -> OutputString:
        """

        Archive history, append recovery hints and request compaction.

        """
        from xah.toolsets.skills.load import Load
        from xah.toolsets.skills.toolset import Skills
        from xah.toolsets.todo.read import Read
        from xah.toolsets.todo.toolset import Todo

        deps = self.ctx.deps
        directory = deps.cwd_default / deps.settings.path.home.name / 'compaction'
        timestamp = datetime.now(UTC).strftime('%Y%m%dT%H%M%S.%fZ')
        archive = directory / f'{self.ctx.conversation_id}-{timestamp}.json'
        archive = archive.resolve()
        sections = [self.summary, f"""
            ## Full pre-compaction history
            Search or read `{archive}` for earlier conversation details.
        """]
        for toolset in deps.toolsets.permitted:
            if isinstance(toolset, Todo) and toolset.list.items:
                read = toolset.get_name(Read)
                sections.append(f'Call `{read}` to recover the current task list and IDs.')
            if isinstance(toolset, Skills) and toolset.loaded_ids:
                load = toolset.get_name(Load)
                ids = strings.join_natural(sorted(toolset.loaded_ids), mask='`{}`')
                sections.append(f'Previously loaded skills: {ids}. Reload as needed with `{load}`.')

        summary = strings.trim(*sections)
        cell_id = self.ctx.tool_call_metadata['cell_id']
        deps.context_manager.request_compaction(Compaction(summary, archive, cell_id))
        return OutputString(output=summary)
