from xah.class_collections import classes
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.utils.sleep import Sleep
from xah.toolsets.utils.time import Time


class Utils(Toolset):
    """

    Check local time or pause until feedback arrives or the timer expires.

    """

    @classes
    def Tools(cls):
        return [Sleep, Time]
