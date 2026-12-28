from collections import Counter
from pydantic import Field

from corio import strings
from corio.iterator import ilist
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.tool import Tool
from xah.toolsets.todo.constants import TodoStatus
from xah.toolsets.todo.item import TodoItem

TODO_SYSTEM_PROMPT = strings.trim("""
    ## Task Management

    Use {tools}. Keep exactly one task in progress.
""")


class TodoList(Output):
    """

    Ordered set of todos and their status summary.

    """

    items: Exposed[ilist[TodoItem]] = Field(default_factory=ilist, description="Current todo items in order.")

    @property
    def summary(self) -> Exposed[str]:
        """

        Count of todos in each status.

        """
        counts = Counter(todo.todo_status for todo in self.items)
        summary = strings.join((f"{counts[status]} {status}" for status in TodoStatus), sep=", ")
        return f"Summary: {summary}"

    @property
    def all_completed(self) -> Exposed[bool]:
        """

        Whether the list has items and every one is completed.

        """
        return bool(self.items) and all(
            todo.todo_status == TodoStatus.COMPLETED for todo in self.items
        )

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Each todo on its own line followed by the status summary.

        """
        if not self.items:
            return [self.content_block("No todos in the list.")]

        content = [self.content_block(item.text) for item in self.items]
        content.append(self.content_block(self.summary))
        return content

    def feedback_state(self, tool: Tool) -> None:
        """

        Queue harness feedback about the current list state.

        """
        if not self.items:
            from xah.toolsets.todo.write import Write

            write = tool.toolset.get_name(Write)
            tool.feedback(f'No todos are currently defined. Use `{write}` to create tasks.')
            return
        if self.all_completed:
            tool.feedback("All tasks are completed; respond to the user.")
