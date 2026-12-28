from __future__ import annotations

import asyncio
from abc import abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from acp import PROTOCOL_VERSION
from acp.helpers import SessionUpdate, text_block
from acp.interfaces import Client
from acp.schema import (
    AllowedOutcome, AvailableCommandsUpdate, ConfigOptionUpdate, DeniedOutcome, PermissionOption,
    RequestPermissionResponse, SessionConfigOptionBoolean, SessionConfigOptionSelect,
    ToolCallUpdate, UsageUpdate,
)
from acpremote import connect_remote_agent
from corio import Path
from pydantic import JsonValue

if TYPE_CHECKING:
    from typing import Any

    from acp.client.connection import ClientSideConnection
    from acp.schema import PromptResponse
    from acpremote.client import RemoteClientConnection


type Options = dict[str, str | bool]


@dataclass
class Permission:
    """

    One pending tool-call approval awaiting a client choice.

    """

    call: ToolCallUpdate
    options: list[PermissionOption]
    answer: asyncio.Future[str | None]

    @property
    def details(self) -> dict[str, JsonValue]:
        """

        JSON-safe snapshot of the pending call and its options.

        """
        return dict(call=self.call.model_dump(mode='json', exclude_none=True), options=[
            option.model_dump(mode='json') for option in self.options
        ])


class InteractiveClient(Client):
    """

    One remote ACP session. No client filesystem or terminal capabilities.

    """

    def __init__(self) -> None:
        """

        Initialize empty session state for the client.

        """
        self.config: list[SessionConfigOptionSelect | SessionConfigOptionBoolean] = []
        self.commands: list[dict[str, JsonValue]] = []
        self.pending: dict[int, Permission] = {}
        self.on_permission: Callable[[int], None] | None = None
        self.requests = 0
        self.session_id: str | None = None
        self.remote: RemoteClientConnection | None = None
        self.connection: ClientSideConnection

    @abstractmethod
    def record(self, kind: str, data: JsonValue) -> None:
        """

        Emit one session event to the client's transport.

        """
        ...

    async def connect(self, url: str, workspace: Path) -> None:
        """

        Open the remote websocket and start a session rooted at the workspace.

        """
        self.remote = await connect_remote_agent(self, url)
        self.connection = self.remote.connection
        await self.open_session(workspace)

    async def open_session(self, workspace: Path) -> None:
        """

        Initialize the protocol and create the session the client drives.

        """
        from acp.schema import (
            BooleanConfigOptionCapabilities, ClientCapabilities, ClientSessionCapabilities,
            SessionConfigOptionsCapabilities,
        )

        options = SessionConfigOptionsCapabilities(boolean=BooleanConfigOptionCapabilities())
        capabilities = ClientCapabilities(session=ClientSessionCapabilities(config_options=options))
        await self.connection.initialize(protocol_version=PROTOCOL_VERSION, client_capabilities=capabilities)
        session = await self.connection.new_session(cwd=str(workspace), mcp_servers=[])
        self.session_id = session.session_id
        self.config = session.config_options or []
        self.record('session', session.model_dump(mode='json', exclude_none=True))

    async def configure(self, options: Options) -> None:
        """

        Apply each session config option to the remote session.

        """
        for key, value in options.items():
            result = await self.connection.set_config_option(
                session_id=self.session_id, config_id=key, value=value,
            )
            self.config = result.config_options
            self.record('configured', result.model_dump(mode='json', exclude_none=True))

    async def prompt(self, message: str) -> PromptResponse:
        """

        Send one user message to the remote session.

        """
        return await self.connection.prompt(session_id=self.session_id, prompt=[text_block(message)])

    async def session_update(
        self,
        session_id: str,
        update: SessionUpdate | ConfigOptionUpdate | UsageUpdate,
        **kwargs: Any,
    ) -> None:
        """

        Fold a session update into local state and record it.

        """
        data = update.model_dump(mode='json', exclude_none=True)
        if isinstance(update, ConfigOptionUpdate):
            self.config = update.config_options
        elif isinstance(update, AvailableCommandsUpdate):
            self.commands = data['available_commands']
        self.record(update.session_update, data)

    async def request_permission(
        self,
        session_id: str,
        tool_call: ToolCallUpdate,
        options: list[PermissionOption],
        **kwargs: Any,
    ) -> RequestPermissionResponse:
        """

        Queue the approval request and wait for the client's chosen option.

        """
        self.requests += 1
        key = self.requests
        permission = Permission(tool_call, options, asyncio.get_running_loop().create_future())
        self.pending[key] = permission
        self.record('permission', dict(request=key, **permission.details))
        try:
            if self.on_permission:
                self.on_permission(key)
            choice = await permission.answer
        finally:
            del self.pending[key]
        if choice is None:
            return RequestPermissionResponse(outcome=DeniedOutcome(outcome='cancelled'))
        return RequestPermissionResponse(outcome=AllowedOutcome(outcome='selected', option_id=choice))

    def respond(self, key: int, choice: str | None) -> None:
        """

        Answer a pending permission request with an advertised option id.

        """
        request = self.pending.get(key)
        if not request or request.answer.done():
            raise ValueError('No such pending permission')
        if choice is not None and choice not in [option.option_id for option in request.options]:
            raise ValueError('Select an advertised option_id')
        request.answer.set_result(choice)
        self.record('response', dict(request=key, choice=choice))

    def dismiss(self) -> None:
        """

        Cancel every permission request the client has not answered.

        """
        for key, permission in self.pending.items():
            if not permission.answer.done():
                self.respond(key, None)
