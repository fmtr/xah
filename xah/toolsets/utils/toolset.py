from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class Utils(Toolset):
    """

    Check local time or pause until feedback arrives or the timer expires.

    """

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Utility tools exposed by this toolset.

        """
        from xah.toolsets.utils.sleep import Sleep
        from xah.toolsets.utils.time import Time

        return [Sleep, Time]
