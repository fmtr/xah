from typing import ClassVar

from corio import dm
from corio.function import ccp

from xah.toolsets.base.exposure import Exposed


class ResearchHistory(dm.Base):
    id: Exposed[str]
    desc: Exposed[str]


class ApprovalMixin(dm.Base):
    """

    Metadata shared by fixed collections that may require approval.

    """

    APPROVAL: ClassVar[bool] = False

    @ccp
    def history(cls) -> ResearchHistory:
        return ResearchHistory(id=cls.name, desc=cls.description)
