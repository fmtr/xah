from xah.class_collections import classes
from xah.options.base import Policies
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class Acp(Toolset):
    """

    Launch trusted external ACP applications for management with Subagent tools.

    """

    POLICY = Policies.APPROVAL

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        ACP tools exposed by this toolset.

        """
        from xah.toolsets.acp.launch import Launch

        return [Launch]
