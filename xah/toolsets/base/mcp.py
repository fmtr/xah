from __future__ import annotations

from asyncio import Lock, timeout
from typing import TYPE_CHECKING, Any, ClassVar

from cached_classproperty import cached_classproperty
from corio import Path
from corio.function import cp
from fastmcp import Client
from fastmcp.client.auth import OAuth
from pydantic import ConfigDict
from pydantic_ai.mcp import MCPToolset

from xah.obs import logger
from xah.options import base as options
from xah.toolsets.base.common import ToolsetBase

if TYPE_CHECKING:
    from pydantic_ai import RunContext
    from pydantic_ai.toolsets import ToolsetTool


class NonInteractiveOAuth(OAuth):
    """Allow stored credentials and refresh, but never open a sign-in prompt."""

    async def redirect_handler(self, authorization_url: str) -> None:
        """

        Refuse interactive sign-in instead of opening a browser.

        """
        raise RuntimeError("Interactive MCP sign-in is not supported during tool use.")


class ToolsetMCP(ToolsetBase, MCPToolset):
    """

    An MCP toolset configured through harness settings.

    """

    model_config = ConfigDict(ignored_types=(cached_classproperty,))
    POLICY: ClassVar[str] = options.Policies.FULL

    URL: ClassVar[Any]
    ID: ClassVar[str | None] = None
    CLIENT_OPTIONS: ClassVar[dict[str, Any]] = {}
    TOOLSET_OPTIONS: ClassVar[dict[str, Any]] = {}

    @cp
    def client(self) -> Client:
        """

        Build the MCP client for this server's URL and options.

        """
        options = self.CLIENT_OPTIONS.copy()
        if options.get("auth") == "oauth":
            options["auth"] = NonInteractiveOAuth()
        return Client(self.URL, **options)

    @cp
    def discovery_lock(self) -> Lock:
        """

        Serialize tool discovery for this server.

        """
        return Lock()

    async def discover_tools(self, ctx: RunContext) -> dict[str, ToolsetTool]:
        """

        Fetch the server's tools, tolerating transport failures.

        """
        try:
            async with timeout(5), self.discovery_lock:
                return await self.get_tools(ctx)
        except Exception as error:
            # Transport failures can surface as task-group exception groups.
            logger.warning(f"{self.name} MCP discovery failed ({type(error).__name__}).")
            return {}

    def __init__(
        self,
        settings: Any = None,
        cwd: Path | None = None,
    ) -> None:
        """

        Wrap the configured MCP client as a toolset.

        """
        del cwd
        self.settings = settings
        super().__init__(
            self.client,
            id=self.name,
            **self.TOOLSET_OPTIONS,
        )
