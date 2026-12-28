from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import cached_property
from typing import TYPE_CHECKING, Any

import chatgpt_auth
import httpx
from pydantic_ai import ModelSettings
from pydantic_settings import CliSubCommand

from xah.auth import AuthTarget
from xah.commands.providers import Auth, ProviderCommand
from xah.models.openai import OpenAICompatible

if TYPE_CHECKING:
    from corio import Path

    from xah.harness.deps import HarnessDeps
    from xah.options.thinking import ThinkingEffort


class ChatGPTCommand(ProviderCommand):
    """

    Manage ChatGPT authentication and models.

    """

    NAME = 'chatgpt'
    auth: CliSubCommand[Auth]


class ChatGPTAuth(AuthTarget):
    """

    The sign-in state of one ChatGPT account.

    """

    def __init__(self, provider: ChatGPT) -> None:
        """

        Bind the sign-in state to its ChatGPT provider.

        """
        self.provider = provider

    async def connected(self) -> bool:
        """

        Check the stored ChatGPT credentials for a live session.

        """
        status = await asyncio.to_thread(chatgpt_auth.status, path=self.provider.credentials_path)
        return status.connected

    async def login(self, show_url: Callable[[str], None]) -> None:
        """

        Reuse a valid token or run the browser sign-in flow.

        """
        try:
            await self.provider.access_token()
            return
        except chatgpt_auth.SignInRequiredError:
            replace = False
        except chatgpt_auth.ReauthorizationRequiredError:
            replace = True
        loop = asyncio.get_running_loop()
        await asyncio.to_thread(
            chatgpt_auth.login,
            path=self.provider.credentials_path,
            replace=replace,
            agent_name=self.provider.settings.paths.name,
            open_browser=lambda _: False,
            show_url=lambda url, _: loop.call_soon_threadsafe(show_url, url),
            **self.provider.login_options,
        )

    async def on_connected(self, deps: HarnessDeps) -> str:
        """

        Refresh the model catalogue after sign-in and report the count.

        """
        count = await deps.refresh_models(self.provider)
        return f'Connected. {count} ChatGPT models available in the picker.'


class ChatGPT(OpenAICompatible):
    """

    The ChatGPT subscription provider, signed in through chatgpt.com.

    """

    Command = ChatGPTCommand
    name = 'chatgpt'
    seeds = ()
    model_settings = ModelSettings(openai_store=False, openai_reasoning_summary='detailed')

    @cached_property
    def login_options(self) -> dict[str, int]:
        """

        Callback port and timeout for the browser sign-in.

        """
        return {
            'port': self.settings.providers.chatgpt.callback_port or 0,
            'timeout': self.settings.providers.chatgpt.callback_timeout,
        }

    @cached_property
    def Auth(self) -> ChatGPTAuth:
        """

        The sign-in state for this provider.

        """
        return ChatGPTAuth(self)

    @cached_property
    def credentials_path(self) -> Path:
        """

        File holding the ChatGPT session credentials.

        """
        return self.settings.path.home / self.settings.providers.chatgpt.credentials_path

    async def access_token(self) -> str:
        """

        Load a current API access token from the stored credentials.

        """
        credentials = await asyncio.to_thread(chatgpt_auth.Credentials.load, path=self.credentials_path)
        return await asyncio.to_thread(credentials.get_access_token)

    @cached_property
    def client_options(self) -> dict[str, Any]:
        """

        Provider options authenticating with the ChatGPT access token.

        """
        return {'api_key': self.access_token}

    async def startup(self, deps: HarnessDeps) -> None:
        """

        Refresh the catalogue at harness start when already signed in.

        """
        if await self.Auth.connected():
            await deps.refresh_models(self)

    async def discover(self) -> list[str]:
        """

        Fetch the model catalogue with the current access token.

        """
        token = await self.access_token()
        async with httpx.AsyncClient() as client:
            response = await client.get('https://api.openai.com/v1/models', headers={'Authorization': f'Bearer {token}'})
        response.raise_for_status()
        return self.read_catalogue(response.json())

    @cached_property
    def thinking_options(self) -> dict[str, ThinkingEffort]:
        """

        Per-model thinking-effort options learned from the catalogue.

        """
        return {}

    def thinking_option(self, name: str) -> ThinkingEffort | None:
        """

        Return the thinking-effort option declared for a model, if any.

        """
        return self.thinking_options.get(name)

    def read_catalogue(self, payload: dict[str, Any]) -> list[str]:
        """

        Extract model names, thinking options, and context windows from a catalogue payload.

        """
        from xah.options.thinking import ThinkingEffort

        options = {}
        if 'data' in payload:
            entries = payload['data']
            key = 'id'
        else:
            entries = [model for model in payload['models'] if model['visibility'] == 'list']
            key = 'slug'
        self.context_windows.clear()
        names = []
        for entry in entries:
            name = entry[key]
            names.append(name)
            option = ThinkingEffort.from_catalogue(entry, self.thinking_option(name))
            if option:
                options[name] = option
            window = entry.get('context_window')
            if type(window) is int and window > 0:
                self.context_windows[name] = window
        self.thinking_options = options
        return names
