from uuid import uuid4

from pydantic import Field
from pydantic_ai_todo.types import TodoItem as UpstreamTodoItem

from corio import hash
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.todo.constants import TodoStatus


class TodoItem(Output):
    """

    Single task tracked by the todo tools.

    """

    id: Exposed[str] = Field(
        default_factory=lambda: hash.get_hash_readable(str(uuid4()), length=4),
        description=UpstreamTodoItem.model_fields["id"].description,
    )
    todo_content: Exposed[str] = Field(
        alias="content",
        description=UpstreamTodoItem.model_fields["content"].description,
    )
    todo_status: Exposed[TodoStatus] = Field(
        default=TodoStatus.PENDING,
        alias="status",
        description=UpstreamTodoItem.model_fields["status"].description,
    )

    @property
    def text(self) -> Exposed[str]:
        """

        Status icon, ID and content of the todo on one line.

        """
        return f"{self.todo_status.icon} [{self.id}] {self.todo_content}"

    @property
    def title(self) -> str:
        """

        Projected title naming the todo and its new status.

        """
        content_preview = self.preview(self.todo_content, limit=40)
        return f"Updated todo `{content_preview}` to `{self.todo_status}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The todo rendered on one line.

        """
        return [self.content_block(self.text)]
