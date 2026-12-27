from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from xah.class_collections import classes
from xah.options import base as options
from xah.toolsets.base.toolset import Toolset

if TYPE_CHECKING:
    from pydantic_acp import AcpSessionContext

    from xah.harness.manager import ToolsetsManagerAgent
    from xah.toolsets.repl.catalog import Catalog
    from xah.toolsets.repl.kernel import Kernel


class Repl(Toolset):
    """

    Persistent Python cells that call nested tools.

    """

    @classmethod
    def get_name(cls, tool_class):
        # Provider function names cannot contain dots.
        return tool_class.suffix

    POLICY = options.Policy.Policies.AUTO

    session: AcpSessionContext | None
    """ACP session used to publish nested tool calls and resolve approvals."""

    manager: ToolsetsManagerAgent

    @cached_property
    def catalog(self) -> Catalog:
        from xah.toolsets.repl.catalog import Catalog

        return Catalog([type(owner) for owner in self.manager.permitted])

    _configured: tuple[type, ...] | None = None

    def invalidate_catalog(self) -> None:
        self._configured = None

    async def prepare(self, ctx) -> None:
        from xah.toolsets.repl.catalog import Catalog

        permitted = self.manager.permitted
        configured = tuple(type(owner) for owner in permitted)
        if configured == self._configured:
            return
        catalog = Catalog(configured)
        for owner in self.manager.mcp:
            if owner in permitted:
                catalog.add_remote(owner, await owner.get_tools(ctx))
        self.catalog = catalog
        self.kernel.catalog = catalog
        self._configured = configured

    async def call_tool(self, name, tool_args, ctx, tool) -> str:
        result = await super().call_tool(name, tool_args, ctx, tool)
        return result.output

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
