from xah.class_collections import classes
from xah.toolsets.base.toolset import Toolset


class Acp(Toolset):
    """

    Launch trusted external ACP applications for management with Subagent tools.

    """

    @classes
    def Tools(cls):
        from xah.toolsets.acp.launch import Launch

        return [Launch]
