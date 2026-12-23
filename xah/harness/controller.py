from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import cached_property
from typing import Self
from corio.hash import get_hash_readable

from acp.schema import DeniedOutcome, RequestPermissionResponse
from corio import Path
from corio.iterator import ilist
from pydantic import JsonValue
from pydantic_acp import MemorySessionStore

from xah.harness.base import HarnessAcp
from xah.harness.deps import HarnessAgentDeps
from xah.options.path import PathCwd, SelectPath
from xah.server.acp.client import InteractiveClient, Options
from xah.server.acp.thinking import ThinkingPromptExecution
from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.audition.status import Status
from xah.toolsets.fs.permissions import Permissions


@dataclass
class Turn[T]:
    number: int
    message: str
    status: Status = Status.RUNNING
    output: T | None = None
    error: str = ''


class Execution(ThinkingPromptExecution):
    async def run_prompt(self, **kwargs):
        outcome = await super().run_prompt(**kwargs)
        self.output = outcome.result.output
        return outcome


class Controller[T](InteractiveClient):
    """

    Own one in-process ACP session. Only completed turns publish native outputs.

    """

    def __init__(self):
        super().__init__()
        self.id: str
        self.turns: list[Turn] = []
        self.events = []
        self.worker: asyncio.Task | None = None
        self.notify: Callable[[Turn], None] | None = None
        self.process_result: Callable[[T], Awaitable[T]] | None = None
        self.closed = False

    @classmethod
    async def start(cls, runtime: type[HarnessAcp], parent: HarnessAgentDeps, *,
                    read: Path | None = None, write: Path | None = None, call_id: str | None = None) -> Self:
        cwd = parent.options.cls[PathCwd].value
        roots = {}
        for permission, requested in ((Permissions.Read, read), (Permissions.Write, write)):
            inherited = parent.options.name[permission.__name__].value
            target = inherited if requested is None else cwd / requested
            roots[permission.__name__] = Permissions(permission).resolve(parent, target)

        class Child(runtime):
            @cached_property
            def settings(self):
                return parent.settings

            @cached_property
            def session_store(self):
                return MemorySessionStore()

            @cached_property
            def command_types(self):
                return ilist()

            @cached_property
            def deps(self):
                deps = super().deps
                for option in deps.options:
                    if isinstance(option, SelectPath) and option.name in roots:
                        option.delegate(parent.options.name[option.name], roots[option.name])
                return deps

            async def start_session(self):
                # No user profile or restored session may override the delegated grants.
                await asyncio.gather(*(provider.startup(self.deps) for provider in self.providers))
                selected = next((m for m in self.models if m.override is parent.model), None)
                if selected:
                    self.deps.select_model(selected)
                    self.agent.model = self.deps.model

        self = cls()
        self.harness = Child(usage_reporters=UsageReporterRegistry())
        self.connection = self.harness.acp_agent
        self.connection.on_connect(self)
        self.execution = Execution(self.connection._prompt_runtime)
        self.connection._prompt_runtime._execution = self.execution
        await self.open_session(cwd)
        self.id = get_hash_readable(call_id or self.session_id, length=4)
        return self

    def record(self, kind: str, data: JsonValue):
        self.events.append(dict(turn=len(self.turns), kind=kind, data=data))

    async def request_permission(self, **kwargs):
        return RequestPermissionResponse(outcome=DeniedOutcome(outcome='cancelled'))

    @property
    def status(self) -> Status:
        if self.closed:
            return Status.CLOSED
        if self.worker and not self.worker.done():
            return Status.RUNNING
        return Status.READY

    async def configure(self, options: Options):
        if self.status != Status.READY:
            raise ValueError('Configure between turns')
        if options.keys() - {'model'}:
            raise ValueError('Only model selection is mutable; path grants are fixed at spawn')
        await super().configure(options)

    def send(self, message: str) -> Turn:
        if self.status != Status.READY:
            raise ValueError('Agent is not ready')
        turn = Turn(len(self.turns) + 1, message)
        self.turns.append(turn)
        self.worker = asyncio.create_task(self._run(turn))
        self.worker.add_done_callback(lambda worker: self._finished(turn, worker))
        return turn

    async def _run(self, turn: Turn):
        self.execution.output = None
        response = await super().prompt(turn.message)
        if response.stop_reason == 'end_turn':
            output = self.execution.output
            if self.process_result:
                output = await self.process_result(output)
            turn.output = output
            turn.status = Status.COMPLETED
        else:
            turn.status = Status.CANCELLED

    def _finished(self, turn: Turn, worker: asyncio.Task):
        if worker.cancelled():
            turn.status = Status.CANCELLED
        elif error := worker.exception():
            turn.error = repr(error)
            turn.status = Status.FAILED
        if self.notify:
            self.notify(turn)

    async def cancel(self):
        if self.status == Status.RUNNING:
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)

    async def close(self):
        await self.cancel()
        self.closed = True
        await self.connection.close_session(session_id=self.session_id)
