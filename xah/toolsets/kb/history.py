from typing import ClassVar

from corio import dm
from corio.function import ccp

from xah.toolsets.base.exposure import Exposed


class ResearchHistory(dm.Base):
    """

    Identifier and description of one knowledge collection.

    """

    id: Exposed[str]
    desc: Exposed[str]


class ApprovalMixin(dm.Base):
    """

    Metadata shared by fixed collections that may require approval.

    """

    APPROVAL: ClassVar[bool] = False

    @ccp
    def history(cls) -> ResearchHistory:
        """

        Listing entry describing this fixed collection.

        """
        return ResearchHistory(id=cls.name, desc=cls.description)
