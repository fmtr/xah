from __future__ import annotations

from typing import TYPE_CHECKING

from corio.function import ccp
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool

from xah.toolsets.todo.list import TodoList
from xah.toolsets.todo.toolset import Todo

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class Input(InputBase):
    """

    Marker input for reading the todo list.

    """

    @property
    def title(self) -> str:
        """

        Fixed title for a list read.

        """
        return "Reading todos"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Single line describing the read.

        """
        return [self.content_block("Read current todo list")]


class Read(Tool[Todo], Input):
    """

    Read the current todo list and task IDs.

    """

    KIND = Kinds.THINK

    @ccp
    def Output(cls) -> type[TodoList]:
        """

        Output class holding the current list.

        """
        return TodoList

    async def run(self) -> TodoList:
        """

        Return the current list with state feedback.

        """
        self.toolset.list.feedback_state(self)
        return self.toolset.list
