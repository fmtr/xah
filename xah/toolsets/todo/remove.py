from pydantic import Field
from pydantic_ai import ModelRetry

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.todo.list import TodoList
from xah.toolsets.todo.toolset import Todo


class Input(InputBase):
    """

    Identifier of the todo to delete.

    """

    todo_id: str = Field(description='ID of the task to remove.')

    @property
    def title(self) -> str:
        """

        Projected title naming the todo ID to delete.

        """
        return f'Removing todo `{self.todo_id}`'


class Remove(Tool[Todo], Input):
    """

    Remove one task by ID and return the remaining list in order.

    """

    KIND = Kinds.THINK

    async def run(self) -> TodoList:
        """

        Remove the addressed todo and return the remaining list.

        """
        tasks = self.toolset.list
        if self.todo_id not in tasks.items.id:
            raise ModelRetry(f'Todo with ID {self.todo_id!r} not found')
        tasks.items.remove(tasks.items.id[self.todo_id])
        tasks.feedback_state(self)
        return tasks
