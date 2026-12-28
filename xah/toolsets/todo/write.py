from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import Field

from corio import strings
from corio.function import ccp
from corio.iterator import ilist
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.todo.item import TodoItem
from xah.toolsets.todo.list import TodoList
from xah.toolsets.todo.toolset import Todo

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent
    from xah.toolsets.base.toolset import Toolset


class Input(InputBase):
    """

    Complete replacement list for the todo list.

    """

    todos: list[TodoItem] = Field(description="Complete replacement todo list.")

    @property
    def title(self) -> str:
        """

        Projected title counting the replacement todos.

        """
        item_count = strings.suffix_plural(len(self.todos), "todo")
        return f"Replacing todo list with {item_count}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        One line describing the replacement size.

        """
        item_count = strings.suffix_plural(len(self.todos), "item")
        return [self.content_block(f"Replace todo list with {item_count}")]


class Write(Tool[Todo], Input):
    """

    Replace the full todo list, including initial status metadata.

    """

    KIND = Kinds.THINK

    @ccp
    def Output(cls) -> type[TodoList]:
        """

        Output class holding the replaced list.

        """
        return TodoList

    @classmethod
    def usage(cls, toolset: type[Toolset]) -> str:
        """

        Code-mode guidance on the alias difference between input and output keys.

        """
        write = f'tool.{toolset.get_name(cls)}'
        return strings.trim(f"""
            Use `content` and `status` as input keys. Read `todo_content` and
            `todo_status` on the returned items. Each write replaces the full list.

            Example (replaces the list with one item, then writes it back):
                result = {write}(todos=[{{"content": "Check draft", "status": "in_progress"}}])
                item = result.items[0]
                entry = {{"id": item.id, "content": item.todo_content, "status": item.todo_status}}
                {write}(todos=[entry])
            """)

    async def run(self) -> TodoList:
        """

        Replace the list and return it with state feedback.

        """
        self.toolset.list.items = ilist(self.todos)
        self.toolset.list.feedback_state(self)
        return self.toolset.list
