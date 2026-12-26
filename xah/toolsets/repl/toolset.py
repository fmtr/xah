from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from xah.class_collections import classes
from xah.options import base as options
from xah.toolsets.base.toolset import Toolset

if TYPE_CHECKING:
    from pydantic_acp import AcpSessionContext

    from xah.toolsets.repl.catalog import Catalog
    from xah.toolsets.repl.kernel import Kernel


class Repl(Toolset):
    """

    Persistent Python cells that call nested tools.

    """

    IS_MANAGEMENT = True
    POLICY = options.Policy.Policies.AUTO

    session: AcpSessionContext
    """ACP session used to publish nested tool calls and resolve approvals."""

    catalog: Catalog
    """Cell-facing tool catalogue generated from the harness's namespace toolsets."""

    async def close_session(self) -> None:
        kernel = self.__dict__.pop('kernel', None)
        if kernel is not None:
            await kernel.aclose()
        await super().close_session()

    @classes
    def Tools(cls):
        from xah.toolsets.repl.execute import Execute

        return [Execute]

    @cached_property
    def kernel(self) -> Kernel:
        from xah.toolsets.repl.kernel import Kernel

        return Kernel(self.catalog)
