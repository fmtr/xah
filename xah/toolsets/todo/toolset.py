from functools import cached_property

from corio.function import ccp

from corio import strings
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.todo.list import TODO_SYSTEM_PROMPT, TodoList


class Todo(Toolset):
    """

    Todo list tools.

    """

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Task-list tools exposed by this toolset.

        """
        from xah.toolsets.todo.create import Create
        from xah.toolsets.todo.read import Read
        from xah.toolsets.todo.remove import Remove
        from xah.toolsets.todo.update_status import UpdateStatus
        from xah.toolsets.todo.write import Write

        return [Read, Write, Create, UpdateStatus, Remove]

    @cached_property
    def list(self) -> TodoList:
        """

        The session's current todo list.

        """
        return TodoList()

    @ccp
    def usage(cls) -> str:
        """

        System prompt fragment describing when to use the todo tools.

        """
        names = [cls.get_name(tool) for tool in cls.Tools]
        tools = strings.join_natural(names, mask='`tool.{}`')
        return TODO_SYSTEM_PROMPT.format(tools=tools)
