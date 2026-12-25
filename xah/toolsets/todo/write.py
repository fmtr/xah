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


class Input(InputBase):
    todos: list[TodoItem] = Field(description="Complete replacement todo list.")

    @property
    def title(self) -> str:
        item_count = strings.suffix_plural(len(self.todos), "todo")
        return f"Replacing todo list with {item_count}"

    @property
    def content(self) -> list[ProjectionContent]:
        item_count = strings.suffix_plural(len(self.todos), "item")
        return [self.content_block(f"Replace todo list with {item_count}")]

class Write(Tool[Todo], Input):
    """

    Replace the full todo list, including initial status metadata.

    """

    KIND = Kinds.THINK

    @ccp
    def Output(cls) -> type[TodoList]:
        return TodoList

    async def run(self) -> TodoList:
        self.toolset.list.items = ilist(self.todos)
        self.toolset.list.feedback_state(self)
        return self.toolset.list
