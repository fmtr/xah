from functools import cached_property

from corio.iterator import ilist
from xah.class_collections import classes
from xah.options import base as options
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.shell.option import AdversaryModel


class Shell(Toolset):
    """

    Shell execution tools.

    """

    POLICY = options.Policy.Policies.REQUESTABLE

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Shell tools exposed by this toolset.

        """
        from xah.toolsets.shell.run import Run

        return [Run]

    @cached_property
    def options(self) -> ilist[options.Select]:
        """

        Default options plus the adversary model selection.

        """
        selections = ilist(super().options)
        selections.append(AdversaryModel.from_value(name=self.name))
        return selections
