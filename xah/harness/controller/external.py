from __future__ import annotations

import asyncio
import os
from contextlib import AsyncExitStack
from typing import Self

from acp import spawn_agent_process
from acp.schema import PromptResponse
from corio import Path
from pydantic import JsonValue
from pydantic_core import to_json

from xah.server.acp.local import RUN_DIR, LocalRun

from xah.harness.controller.base import Controller, Turn
from xah.harness.controller.status import Event, Status


class ExternalController(Controller[str]):
    """

    Own a trusted ACP subprocess and collect its streamed text over stdio.

    """

    @classmethod
    async def start(cls, command: list[str], workspace: Path, *, cwd: Path | None = None,
                    call_id: str | None = None, run: LocalRun | None = None) -> Self:
        """

        Spawn the agent process and open its ACP session.

        """
        self = cls()
        environment = os.environ.copy()
        environment.pop(RUN_DIR, None)
        async with AsyncExitStack() as stack:
            self.transcript = None
            log = None
            if run:
                self.transcript = stack.enter_context(run.transcript.open('ab', buffering=0))
                log = stack.enter_context(run.log.open('wb'))
                if workspace == run.workspace:
                    environment[RUN_DIR] = str(run.directory)
            transport = spawn_agent_process(self, *command, cwd=cwd, env=environment, transport_kwargs={'stderr': log})
            self.connection, self.process = await stack.enter_async_context(transport)
            await self.open_session(workspace, call_id)
            self.resources = stack.pop_all()
        return self

    @property
    def status(self) -> Status:
        """

        Report disconnected when the subprocess has exited.

        """
        if not self.closed and self.process.returncode is not None:
            return Status.DISCONNECTED
        return super().status

    @property
    def output(self) -> str:
        """

        The agent's streamed text for the current turn.

        """
        return ''.join(self.chunks)

    def send(self, message: str) -> Turn[str]:
        """

        Start a turn and reset the streamed-chunk buffer.

        """
        turn = super().send(message)
        self.chunks: list[str] = []
        self.message_id: str | None = None
        self.prompt_started = False
        return turn

    async def prompt(self, message: str) -> PromptResponse:
        """

        Send the prompt and record the request and response events.

        """
        self.prompt_started = True
        self.record('prompt', message)
        response = await super().prompt(message)
        self.record('result', response.model_dump(mode='json', exclude_none=True))
        return response

    def record(self, kind: str, data: JsonValue) -> None:
        """

        Record a session event and mirror it into the run transcript.

        """
        super().record(kind, data)
        if self.transcript:
            self.transcript.write(to_json(self.events[-1]) + b'\n')
        if kind == Event.AGENT_MESSAGE_CHUNK and data['content']['type'] == 'text':
            message_id = data.get('message_id')
            if message_id and self.message_id and message_id != self.message_id:
                self.chunks.append('\n\n')
            self.message_id = message_id or self.message_id
            self.chunks.append(data['content']['text'])

    async def cancel(self) -> None:
        """

        Cancel the in-flight prompt or the unstarted worker task.

        """
        if self.status != Status.RUNNING:
            return
        if self.prompt_started:
            await self.connection.cancel(session_id=self.session_id)
            self.dismiss()
        else:
            self.worker.cancel()
        await asyncio.gather(self.worker, return_exceptions=True)

    async def disconnect(self) -> None:
        """

        Close the subprocess transport and attached log files.

        """
        await self.resources.aclose()
