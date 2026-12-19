from collections import Counter
from pydantic import Field

from corio import strings
from corio.iterator import ilist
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
    items: ilist[TodoItem] = Field(default_factory=ilist)

    @property
    def summary(self) -> str:
        counts = Counter(todo.todo_status for todo in self.items)
        summary = strings.join((f"{counts[status]} {status}" for status in TodoStatus), sep=", ")
        return f"Summary: {summary}"

    @property
    def all_completed(self) -> bool:
        return bool(self.items) and all(
            todo.todo_status == TodoStatus.COMPLETED for todo in self.items
        )

    @property
    def agent(self) -> str:
        if not self.items:
            return "No todos in the list."

        numbered_items = strings.join(
            (f"{index}. {item.text}" for index, item in enumerate(self.items, 1)),
            sep="\n",
        )
        return strings.trim("Current todos:", numbered_items, self.summary)

    @property
    def content(self) -> list[ProjectionContent]:
        if not self.items:
            return [self.content_block("No todos in the list.")]

        content = [self.content_block(item.text) for item in self.items]
        content.append(self.content_block(self.summary))
        return content

    def feedback_state(self, tool: Tool) -> None:
        if not self.items:
            from xah.toolsets.todo.write import Write

            write = tool.toolset.get_name(Write)
            tool.feedback(f'No todos are currently defined. Use `{write}` to create tasks.')
            return
        if self.all_completed:
            tool.feedback("All tasks are completed; respond to the user.")
