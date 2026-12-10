from xah.class_collections import classes
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.ha.api import Api
from xah.toolsets.ha.authenticate import Authenticate
from xah.toolsets.ha.websocket import WebSocket


class HomeAssistant(Toolset):
    """

    Interact with the configured Home Assistant API.

    """

    @classes
    def Tools(cls):
        return [Api, WebSocket, Authenticate]
