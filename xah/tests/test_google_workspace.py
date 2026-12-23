import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import pytest
from mcp.shared.auth import OAuthToken

from cryptography.fernet import Fernet
from fastmcp import Client
from key_value.aio.stores.memory import MemoryStore
from pydantic import SecretStr

from xah.toolsets.gw.gmail import Gmail
from xah.toolsets.gw.settings import GmailScope, GoogleWorkspace


def settings(tmp_path, **workspace_options):
    return SimpleNamespace(
        path=SimpleNamespace(home=tmp_path),
        paths=SimpleNamespace(name="synthetic-agent"),
        google_workspace=GoogleWorkspace(
            client_id=SecretStr("synthetic-client-id"),
            client_secret=SecretStr("synthetic-client-secret"),
            callback_port=32145,
            callback_timeout=90,
            **workspace_options,
        ),
    )


def test_google_workspace_settings_keep_oauth_credentials_secret():
    configured = GoogleWorkspace(
        client_id="synthetic-client-id",
        client_secret="synthetic-client-secret",
    )

    assert str(configured.client_id) == "**********"
    assert str(configured.client_secret) == "**********"
    assert configured.callback_port is None


def test_gmail_uses_static_google_oauth_with_modify_by_default(tmp_path):
    toolset = Gmail(settings=settings(tmp_path))
    auth = toolset.client.transport.auth

    assert isinstance(toolset.client, Client)
    assert toolset.URL == "https://gmailmcp.googleapis.com/mcp/v1self"
    assert auth._client_id == "synthetic-client-id"
    assert auth._client_secret == "synthetic-client-secret"
    assert auth._scopes == ["https://www.googleapis.com/auth/gmail.modify"]
    assert auth._callback_port == 32145
    assert auth._callback_timeout == 90


@pytest.mark.asyncio
async def test_login_requests_only_read_access_and_persists_session(tmp_path):
    config = settings(
        tmp_path,
        token_encryption_key=Fernet.generate_key().decode(),
        scopes=[GmailScope.READONLY],
    )
    target = Gmail(settings=config).Auth
    oauth = target.client.transport.auth
    client = AsyncMock(spec=Client)
    client.transport = SimpleNamespace(auth=oauth)
    target.client = client
    links = []

    async def authorize(name, arguments):
        assert (name, arguments) == ("list_labels", {})
        await oauth.redirect_handler(
            "https://example.invalid/auth?scope=read+write&state=a%2Bb&code_challenge=xyz"
        )
        token = OAuthToken(access_token="synthetic-token", token_type="Bearer")
        await oauth.token_storage_adapter.set_tokens(token)

    client.call_tool.side_effect = authorize
    await target.login(links.append)

    link, = links
    query = parse_qs(urlsplit(link).query)
    assert query["scope"] == ["https://www.googleapis.com/auth/gmail.readonly"]
    assert query["access_type"] == ["offline"]
    assert query["state"] == ["a+b"]
    assert query["code_challenge"] == ["xyz"]
    assert await Gmail(settings=config).Auth.connected()
    modify_config = settings(
        tmp_path,
        token_encryption_key=config.google_workspace.token_encryption_key,
    )
    assert not await Gmail(settings=modify_config).Auth.connected()
    assert oauth.show_url is None


@pytest.mark.asyncio
async def test_login_rejects_success_without_tokens(tmp_path):
    target = Gmail(settings=settings(tmp_path)).Auth
    client = AsyncMock(spec=Client)
    client.transport = target.client.transport
    target.client = client
    with pytest.raises(RuntimeError):
        await target.login([].append)
    assert not await target.connected()
    assert client.transport.auth.show_url is None


def test_gmail_persists_tokens_encrypted_when_a_key_is_configured(tmp_path):
    toolset = Gmail(settings=settings(tmp_path, token_encryption_key=Fernet.generate_key().decode()))

    async def store_and_load():
        key = "https://gmailmcp.googleapis.com/mcp/v1self/client_info"
        await toolset.token_storage.put(key, {"value": "private-token-data"})
        return await toolset.token_storage.get(key)

    stored = asyncio.run(store_and_load())
    token_directory = tmp_path / "google_workspace" / "gmail" / "tokens"
    token_files = [path for path in token_directory.rglob("*") if path.is_file()]

    assert stored == {"value": "private-token-data"}
    assert token_files
    assert all("private-token-data" not in path.read_text() for path in token_files)
    assert toolset.gmail_dir == tmp_path / "google_workspace" / "gmail"


def test_gmail_uses_memory_token_storage_without_an_encryption_key(tmp_path):
    toolset = Gmail(settings=settings(tmp_path))

    assert isinstance(toolset.token_storage, MemoryStore)
