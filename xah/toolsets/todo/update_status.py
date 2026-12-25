from __future__ import annotations

from typing import TYPE_CHECKING

from corio.function import ccp
from xah.class_collections import classes
from pydantic import Field
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool, ValidationAbort
from xah.toolsets.todo.constants import TodoStatus
from xah.toolsets.todo.item import TodoItem
from xah.toolsets.todo.toolset import Todo

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class Input(InputBase):
    todo_id: str = Field(description="ID of the todo to update.")
    status: TodoStatus = Field(description="New todo status.")

    @property
    def title(self) -> str:
        return f"Updating todo `{self.todo_id}` to `{self.status}`"

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(f"Todo {self.todo_id}: {self.status}")]

class UpdateStatus(Tool[Todo], Input):
    """

    Update one todo's status.

    """

    KIND = Kinds.THINK

    @classes
    def Validators(cls) -> list[type[Tool]]:
        return [ExistingTodo]

    @ccp
    def Output(cls) -> type[TodoItem]:
        return TodoItem

    async def run(self) -> TodoItem:
        todo = self.toolset.list.items.id[self.todo_id]
        todo.todo_status = self.status
        self.toolset.list.feedback_state(self)
        return todo


class ExistingTodo(UpdateStatus):
    async def validate(self) -> None:
        if self.todo_id not in self.toolset.list.items.id:
            raise ValidationAbort(f"Todo with ID '{self.todo_id}' not found")
