from pydantic import Field

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.todo.constants import TodoStatus
from xah.toolsets.todo.item import TodoItem
from xah.toolsets.todo.toolset import Todo


class Input(InputBase):
    """

    Task text and initial status for the appended todo.

    """

    todo_content: str = Field(alias='content', min_length=1, description='Task to append.')
    status: TodoStatus = TodoStatus.PENDING

    @property
    def title(self) -> str:
        """

        Projected title previewing the task text.

        """
        return f'Creating todo `{self.preview(self.todo_content, limit=40)}`'


class Create(Tool[Todo], Input):
    """

    Append one task and return it with its generated ID.

    """

    KIND = Kinds.THINK

    async def run(self) -> TodoItem:
        """

        Append a uniquely identified todo and return it.

        """
        tasks = self.toolset.list
        item = TodoItem(content=self.todo_content, status=self.status)
        while item.id in tasks.items.id:
            item = TodoItem(content=self.todo_content, status=self.status)
        tasks.items.append(item)
        tasks.feedback_state(self)
        return item
