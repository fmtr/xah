from typing import ClassVar

from corio import strings
from xah.class_collections import classes

from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class Context(Toolset):
    """

    Manage the conversation context.

    """

    COMPACTION_REQUIRED_MESSAGE: ClassVar[str] = strings.trim("""
        URGENT: Context usage is {usage:.0%}. Stop the current task.
        Read the {toolset_name} summary requirements via tool.{tool_name}.info().
        Then call tool.{tool_name}(summary=...) alone in a cell. Do not continue until
        compaction is complete.
    """)

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Context management tools exposed by this toolset.

        """
        from xah.toolsets.context.compact import Compact

        return [Compact]
