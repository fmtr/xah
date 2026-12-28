from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class HomeAssistant(Toolset):
    """

    Interact with the configured Home Assistant API.

    """

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Home Assistant tools exposed by this toolset.

        """
        from xah.toolsets.ha.api import Api
        from xah.toolsets.ha.authenticate import Authenticate
        from xah.toolsets.ha.websocket import WebSocket

        return [Api, WebSocket, Authenticate]
