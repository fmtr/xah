from xah.class_collections import classes
from xah.toolsets.base.toolset import Toolset

from xah.toolsets.ha.api import Api


class HomeAssistant(Toolset):
    """Interact with the configured Home Assistant API."""

    @classes
    def Tools(cls):
        return [Api]
