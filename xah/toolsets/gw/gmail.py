from __future__ import annotations

from collections.abc import Callable
from typing import ClassVar
from urllib.parse import parse_qs, urlencode, urlsplit

from corio import Path
from corio.function import cp
from corio.logs import logger
from cryptography.fernet import Fernet
from fastmcp import Client
from fastmcp.client.auth import OAuth
from key_value.aio.stores.memory import MemoryStore
from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1KeySanitizationStrategy,
)
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper
from pydantic_settings import CliSubCommand

from xah.auth import AuthTarget
from xah.commands.providers import Auth, ServiceCommand
from xah.toolsets.base.mcp import ToolsetMCP


class GoogleWorkspaceOAuth(OAuth):
    """

    Persist the authorization URL while the user completes sign-in.

    """

    show_url: Callable[[str], None] | None = None

    def __init__(
        self,
        *,
        auth_url_path: Path,
        client_name: str,
        client_id: str | None,
        client_secret: str | None,
        scopes: list[str],
        callback_port: int | None,
        callback_timeout: float,
        token_storage: MemoryStore | FernetEncryptionWrapper,
    ) -> None:
        self.requested_scope = " ".join(scopes)
        self.auth_url_path = auth_url_path
        super().__init__(
            client_name=client_name,
            client_id=client_id,
            client_secret=client_secret,
            scopes=scopes,
            callback_port=callback_port,
            callback_timeout=callback_timeout,
            token_storage=token_storage,
        )

    async def redirect_handler(self, authorization_url: str) -> None:
        # MCP discovery supplies all acceptable scopes, not just the one we need.
        url = urlsplit(authorization_url)
        params = parse_qs(url.query)
        params.update(scope=[self.requested_scope], access_type=["offline"])
        authorization_url = url._replace(query=urlencode(params, doseq=True)).geturl()
        if self.show_url is not None:
            logger.info("Sending Google sign-in link to the active session")
            self.show_url(authorization_url)
            return
        self.auth_url_path.write_text(authorization_url)
        logger.info(f"Google Workspace authorization URL written to {self.auth_url_path}")

    async def callback_handler(self) -> tuple[str, str | None]:
        callback = await super().callback_handler()
        self.auth_url_path.unlink(missing_ok=True)
        return callback


class GmailAuth(AuthTarget):
    """

    The sign-in state of the Gmail MCP client.

    """

    def __init__(self, client: Client) -> None:
        self.client = client

    async def connected(self) -> bool:
        storage = self.client.transport.auth.token_storage_adapter
        return await storage.get_tokens() is not None

    async def login(self, show_url: Callable[[str], None]) -> None:
        auth = self.client.transport.auth
        auth.show_url = show_url
        try:
            async with self.client:
                # Google accepts MCP pings without authentication.
                await self.client.call_tool("list_labels", {})
            if not await self.connected():
                raise RuntimeError("Gmail authentication did not save an OAuth token.")
        finally:
            auth.show_url = None


class GmailCommand(ServiceCommand):
    """

    Manage Gmail MCP authentication.

    """

    NAME = "gmail"
    auth: CliSubCommand[Auth]

    @property
    def component(self) -> Gmail:
        return self.deps.toolsets.all.cls[Gmail]


class Gmail(ToolsetMCP):
    """

    Connect to Google's Gmail MCP server.

    """

    Command = GmailCommand
    URL: ClassVar[str] = "https://gmailmcp.googleapis.com/mcp/v1self"

    @cp
    def google_workspace_dir(self) -> Path:
        directory = self.settings.path.home / "google_workspace"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @cp
    def gmail_dir(self) -> Path:
        directory = self.google_workspace_dir / "gmail"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @cp
    def token_storage(self) -> MemoryStore | FernetEncryptionWrapper:
        token_key = self.settings.google_workspace.token_encryption_key
        if token_key is None:
            return MemoryStore()

        # Do not reuse a token granted for a different set of scopes.
        scopes = self.settings.google_workspace.scopes
        scope_key = "+".join(sorted({scope.name.lower() for scope in scopes}))
        token_directory = self.gmail_dir / "tokens" / scope_key
        token_directory.mkdir(parents=True, exist_ok=True)
        storage = FileTreeStore(
            data_directory=token_directory,
            key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(token_directory),
        )
        return FernetEncryptionWrapper(
            storage,
            fernet=Fernet(token_key.get_secret_value().encode()),
        )

    @cp
    def Auth(self) -> GmailAuth:
        return GmailAuth(self.client)

    @cp
    def client(self) -> Client:
        settings = self.settings.google_workspace
        client_id = settings.client_id
        client_secret = settings.client_secret
        auth = GoogleWorkspaceOAuth(
            auth_url_path=self.gmail_dir / "auth_url.txt",
            client_name=self.settings.paths.name,
            client_id=client_id.get_secret_value() if client_id is not None else None,
            client_secret=(
                client_secret.get_secret_value() if client_secret is not None else None
            ),
            scopes=[scope.value for scope in settings.scopes],
            callback_port=settings.callback_port,
            callback_timeout=settings.callback_timeout,
            token_storage=self.token_storage,
        )
        return Client(self.URL, auth=auth)
