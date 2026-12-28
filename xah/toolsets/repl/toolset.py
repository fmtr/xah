from __future__ import annotations

import asyncio
from functools import cached_property
from typing import TYPE_CHECKING, Any

from xah.class_collections import classes
from xah.options import base as options
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.toolset import Toolset

if TYPE_CHECKING:
    from acp.schema import ToolCallStatus
    from corio import Path
    from pydantic_acp import AcpSessionContext
    from pydantic_acp.projection import ToolProjection
    from pydantic_ai import RunContext
    from pydantic_ai.toolsets import ToolsetTool

    from xah.harness.manager import ToolsetsManagerAgent
    from xah.toolsets.base.common import ToolsetBase
    from xah.toolsets.base.tool import Tool
    from xah.toolsets.repl.catalog import Catalog
    from xah.toolsets.repl.kernel import Kernel


class Repl(Toolset):
    """

    Persistent Python cells that call nested tools.

    """

    @classmethod
    def get_name(cls, tool_class: type[Tool]) -> str:
        """

        Return the dot-free name a nested tool is exposed as in the cell.

        """
        # Provider function names cannot contain dots.
        return tool_class.suffix

    @classmethod
    def project_progress(
        cls,
        tool_name: str,
        *,
        cwd: Path | None = None,
        raw_input: Any = None,
        raw_output: Any = None,
        serialized_output: str,
        status: ToolCallStatus,
    ) -> ToolProjection | None:
        """

        Project only the execute tool, keeping other tools unprojected.

        """
        if tool_name != 'execute':
            return None

        from xah.toolsets.repl.execute import ExecuteOutput

        # Keep the model-facing result a string while ACP displays literal text.
        return super().project_progress(
            tool_name, cwd=cwd, raw_input=raw_input,
            raw_output=ExecuteOutput(output=serialized_output),
            serialized_output=serialized_output, status=status,
        )

    POLICY = options.Policy.Policies.AUTO

    session: AcpSessionContext | None
    """ACP session used to publish nested tool calls and resolve approvals."""

    manager: ToolsetsManagerAgent

    @cached_property
    def catalog(self) -> Catalog:
        """

        Build a catalog from the currently permitted toolsets and MCP groups.

        """
        from xah.toolsets.repl.catalog import Catalog

        permitted = self.manager.permitted
        catalog = Catalog([type(owner) for owner in permitted])
        for owner in self.manager.mcp:
            if owner in permitted:
                catalog.add_remote(owner, None)
        return catalog

    @cached_property
    def _remote_tools(self) -> dict[str, dict[str, ToolsetTool]]:
        """

        Cache of discovered tools per remote group, filled by prepare.

        """
        return {}

    _configured: tuple[tuple[type[ToolsetBase], ...], frozenset[str], frozenset[str]] | None = None

    def invalidate_catalog(self) -> None:
        """

        Drop cached remote tools and the configured-catalog marker.

        """
        self.__dict__.pop("_remote_tools", None)
        self._configured = None

    async def prepare(self, ctx: RunContext, code: str) -> Catalog:
        """

        Resolve requested remote groups before taking the kernel lock.

        """
        from xah.toolsets.repl.catalog import Catalog

        requested = Catalog.requested_namespaces(code) if len(code) <= Threshold.CELL_CODE_CHARS else set()
        permitted = self.manager.permitted
        remotes = [owner for owner in self.manager.mcp if owner in permitted]
        cache = self._remote_tools
        pending = [
            owner for owner in remotes
            if owner.prefix.removesuffix(".") in requested and owner.name not in cache
        ]
        failures: set[str] = set()
        if pending:
            results = await asyncio.gather(*(owner.discover_tools(ctx) for owner in pending))
            for owner, tools in zip(pending, results, strict=True):
                if tools:
                    cache.setdefault(owner.name, tools)
                else:
                    failures.add(owner.name)

        # Recheck policy and cache after awaiting remote servers. Never publish revoked groups.
        permitted = self.manager.permitted
        classes = tuple(type(owner) for owner in permitted)
        remotes = [owner for owner in self.manager.mcp if owner in permitted]
        resolved = frozenset(owner.name for owner in remotes if owner.name in self._remote_tools)
        failed = frozenset(owner.name for owner in remotes if owner.name in failures) - resolved
        configured = (classes, resolved, failed)
        if configured != self._configured:
            catalog = Catalog(classes)
            for owner in remotes:
                tools = {} if owner.name in failed else self._remote_tools.get(owner.name)
                catalog.add_remote(owner, tools)
            self.catalog = catalog
            self._configured = configured
        return self.catalog

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: RunContext, tool: ToolsetTool) -> str:
        """

        Return the plain output string from the wrapped tool result.

        """
        result = await super().call_tool(name, tool_args, ctx, tool)
        return result.output

    async def close_session(self) -> None:
        """

        Close the kernel before closing the session.

        """
        kernel = self.__dict__.pop('kernel', None)
        if kernel is not None:
            await kernel.aclose()
        await super().close_session()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Code-mode tools exposed by this toolset.

        """
        from xah.toolsets.repl.execute import Execute

        return [Execute]

    @cached_property
    def kernel(self) -> Kernel:
        """

        Monty kernel bound to this toolset's catalog.

        """
        from xah.toolsets.repl.kernel import Kernel

        return Kernel(self.catalog)
