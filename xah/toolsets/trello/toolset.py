from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class Trello(Toolset):
    """

    Interact with the configured Trello API.

    """

    @classes
    def Tools(cls) -> list[type[Tool]]:
        from xah.toolsets.trello.api import Api

        return [Api]
