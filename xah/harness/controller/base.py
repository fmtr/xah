from __future__ import annotations

import asyncio
from abc import abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from corio import Path
from corio.hash import get_hash_readable
from pydantic import JsonValue
from pydantic_ai import ModelRetry

from xah.options.path import PathCwd
from xah.server.acp.client import InteractiveClient, Options
from xah.harness.controller.activity import Activity
from xah.harness.controller.status import Status
from xah.toolsets.fs.permissions import Permissions


@dataclass
class Turn[T]:
    """

    One prompt sent through a controller session and its eventual result.

    """

    number: int
    message: str
    status: Status = Status.RUNNING
    output: T | None = None
    error: str = ''


class Controller[T](InteractiveClient):
    """

    Manage one ACP session and publish results only after a turn finishes.

    """

    def __init__(self) -> None:
        """

        Start with empty turn and event records.

        """
        super().__init__()
        self.id: str
        self.turns: list[Turn[T]] = []
        self.events: list[dict[str, JsonValue]] = []
        self.activity = Activity()
        self.worker: asyncio.Task | None = None
        self.notify: Callable[[Turn[T]], None] | None = None
        self.process_result: Callable[[T], Awaitable[T]] | None = None
        self.closed = False

    async def open_session(self, workspace: Path, call_id: str | None = None) -> None:
        """

        Open the ACP session and derive a short controller id.

        """
        await super().open_session(workspace)
        self.id = get_hash_readable(call_id or self.session_id, length=4)

    def record(self, kind: str, data: JsonValue) -> None:
        """

        Keep a session event against the turn that produced it.

        """
        event = dict(turn=len(self.turns), kind=kind, data=data)
        index = len(self.events)
        self.events.append(event)
        self.activity.record(event, index)

    @property
    def status(self) -> Status:
        """

        Current turn state of this controller session.

        """
        if self.closed:
            return Status.CLOSED
        if self.worker and not self.worker.done():
            return Status.RUNNING
        return Status.READY

    async def configure(self, options: Options) -> None:
        """

        Change the session's configurable options between turns.

        """
        if self.status != Status.READY:
            raise ModelRetry('Wait for the current turn to finish before configuring the agent.')
        if 'model' in options:
            options = options.copy()
            await self._apply_options({'model': options.pop('model')})
        if options:
            await self._apply_options(options)

    async def _apply_options(self, options: Options) -> None:
        """

        Validate option ids and values against the advertised config.

        """
        advertised = {option.id: option for option in self.config}
        for key, value in options.items():
            option = advertised.get(key)
            if option is None or key in {Permissions.Read.__name__, Permissions.Write.__name__, PathCwd.__name__}:
                raise ModelRetry(f'Cannot set {key}. Use Inspect with view=config for available options.')
            if option.type == 'select':
                choices = [choice.value for choice in option.options]
                if value not in choices:
                    allowed = ', '.join(choices)
                    raise ModelRetry(f'Invalid {key}: {value}. Allowed: {allowed}.')
            elif not isinstance(value, bool):
                raise ModelRetry(f'{key} requires a boolean.')
        await super().configure(options)

    def send(self, message: str) -> Turn[T]:
        """

        Start a background turn and return its pending turn record.

        """
        if self.status != Status.READY:
            raise ValueError('Agent is not ready')
        turn = Turn(len(self.turns) + 1, message)
        self.turns.append(turn)
        self.worker = asyncio.create_task(self._run(turn))
        self.worker.add_done_callback(lambda worker: self._finished(turn, worker))
        return turn

    @property
    @abstractmethod
    def output(self) -> T:
        """

        The accumulated result of the current turn.

        """
        ...

    async def _run(self, turn: Turn[T]) -> None:
        """

        Prompt the agent and record the turn's outcome.

        """
        response = await self.prompt(turn.message)
        if response.stop_reason == 'cancelled':
            turn.status = Status.CANCELLED
            return
        if response.stop_reason != 'end_turn':
            turn.status = Status.FAILED
            turn.error = response.stop_reason
            return
        output = self.output
        if self.process_result:
            output = await self.process_result(output)
        turn.output = output
        turn.status = Status.COMPLETED

    def _finished(self, turn: Turn[T], worker: asyncio.Task) -> None:
        """

        Finalize the turn after its worker ends and notify watchers.

        """
        if worker.cancelled():
            turn.status = Status.CANCELLED
        elif error := worker.exception():
            turn.error = repr(error)
            turn.status = Status.FAILED
        if self.notify:
            self.notify(turn)

    @abstractmethod
    async def cancel(self) -> None:
        """

        Stop the running turn, if any.

        """
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        """

        End the underlying ACP connection.

        """
        ...

    async def close(self) -> None:
        """

        Stop the running turn and end the ACP session.

        """
        self.notify = None
        await self.cancel()
        self.closed = True
        await self.disconnect()
