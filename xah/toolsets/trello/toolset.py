from xah.class_collections import classes
from xah.toolsets.base.toolset import Toolset

from xah.toolsets.trello.api import Api


class Trello(Toolset):
    """

    Interact with the configured Trello API.

    """

    @classes
    def Tools(cls):
        return [Api]
