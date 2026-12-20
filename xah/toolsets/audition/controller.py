from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass

from acp.schema import SessionConfigOptionSelect, SessionConfigSelectGroup
from corio import Path
from pydantic import JsonValue, TypeAdapter
from xah.server.acp.client import InteractiveClient, Options

from xah.toolsets.audition.process import Application, Target
from xah.toolsets.audition.status import Event, Status, View


json_value = TypeAdapter(JsonValue)


@dataclass
class Turn:
    number: int
    message: str
    status: Status = Status.QUEUED
    text: str = ''
    error: str = ''
    result: JsonValue = None

    @property
    def summary(self):
        return dict(turn=self.number, message=self.message[:500], status=self.status,
                    assistant=self.text[-3000:], characters=len(self.text), error=self.error[:500], result=self.result)


class Controller(InteractiveClient):
    def __init__(self, root: Path, target: Target):
        super().__init__()
        self.app = Application(root, target)
        self.transcript = self.app.directory / 'events.jsonl'
        self.events = []
        self.turns: list[Turn] = []
        self.active: Turn | None = None
        self.changed = asyncio.Event()
        self.status = Status.STARTING
        self.worker: asyncio.Task | None = None
        self.monitor: asyncio.Task | None = None
        self.lock = asyncio.Lock()

    def record(self, kind: str, data: JsonValue):
        number = self.active.number if self.active else None
        if kind == Event.AGENT_MESSAGE_CHUNK and self.active:
            self.active.text += data['content'].get('text', '')
        event = dict(cursor=len(self.events) + 1, turn=number, kind=kind, data=data)
        self.events.append(event)
        with self.transcript.open('ab') as stream:
            stream.write(json_value.dump_json(event) + b'\n')
        self.changed.set()
        self.changed = asyncio.Event()

    async def launch(self, options: Options):
        try:
            async with asyncio.timeout(60):
                url = await self.app.start()
                await self.connect(url, self.app.workspace)
                await self.configure(options)
            self.status = Status.READY
            self.monitor = asyncio.create_task(self.watch())
        except BaseException:
            await self.close(Status.FAILED)
            raise

    async def watch(self):
        try:
            await self.remote.websocket.wait_closed()
        finally:
            if self.status == Status.READY:
                await self.close(Status.DISCONNECTED)

    def require_ready(self):
        if self.status != Status.READY:
            raise ValueError(f'Audition is {self.status}')

    async def configure(self, options: Options):
        async with self.lock:
            if self.status != Status.STARTING:
                self.require_ready()
            if self.active:
                raise ValueError('Configure between turns')
            await super().configure(options)

    async def submit(self, message: str, wait: float):
        async with self.lock:
            self.require_ready()
            turn = Turn(len(self.turns) + 1, message)
            self.turns.append(turn)
            self.record(Status.QUEUED, dict(number=turn.number, message=message))
            if not self.active:
                self.advance(turn)
        await self.wait(wait, turn)
        return self.summary(turn)

    def advance(self, turn: Turn):
        self.active = turn
        turn.status = Status.RUNNING
        self.record(Event.PROMPT, turn.message)
        self.worker = asyncio.create_task(self.run(turn))

    async def run(self, turn: Turn):
        try:
            if turn.status == Status.CANCELLING:
                turn.status = Status.CANCELLED
                return
            result = await self.prompt(turn.message)
            turn.result = result.model_dump(mode='json', exclude_none=True)
            turn.status = Status.CANCELLED if result.stop_reason == Status.CANCELLED else Status.COMPLETED
        except asyncio.CancelledError:
            turn.status = Status.INTERRUPTED
            raise
        except Exception as error:
            turn.status = Status.FAILED
            turn.error = repr(error)
        finally:
            self.dismiss()
            self.record(turn.status, turn.error or turn.result)
            self.active = None
            if self.status == Status.READY and turn.number < len(self.turns):
                self.advance(self.turns[turn.number])

    async def wait(self, seconds: float, turn: Turn | None = None):
        with suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                while self.active and all(item.answer.done() for item in self.pending.values()):
                    if turn and turn.status not in (Status.QUEUED, Status.RUNNING, Status.CANCELLING):
                        break
                    await self.changed.wait()
                    if not turn:
                        break

    async def cancel(self):
        if not self.active:
            raise ValueError('No active turn')
        turn = self.active
        turn.status = Status.CANCELLING
        self.record(Event.CANCEL, turn.number)
        await self.connection.cancel(session_id=self.session_id)
        if self.active is turn:
            self.dismiss()
        return self.summary(turn)

    async def close(self, status: Status = Status.CLOSED):
        async with self.lock:
            if self.status not in (Status.READY, Status.STARTING):
                return
            self.status = Status.CLOSING
            for turn in self.turns:
                if turn.status == Status.QUEUED:
                    turn.status = Status.DISCARDED
            try:
                async with asyncio.timeout(4):
                    if self.active:
                        await self.cancel()
                        await asyncio.shield(self.worker)
                    if self.session_id:
                        await self.connection.close_session(session_id=self.session_id)
            except Exception as error:
                self.record(Event.SHUTDOWN_ERROR, repr(error))
            finally:
                self.dismiss()
                if self.worker:
                    self.worker.cancel()
                    await asyncio.gather(self.worker, return_exceptions=True)
                await self.app.stop()
                if self.remote:
                    with suppress(Exception):
                        await asyncio.wait_for(self.remote.close(), 2)
                self.status = status
                if self.app.directory.exists():
                    self.record(status, self.app.process.returncode if self.app.process else None)

    @property
    def configuration(self):
        options = {}
        for option in self.config:
            values = []
            if isinstance(option, SessionConfigOptionSelect):
                for item in option.options:
                    if isinstance(item, SessionConfigSelectGroup):
                        values.extend(entry.value for entry in item.options)
                    else:
                        values.append(item.value)
            else:
                values = [True, False]
            options[option.id] = dict(current=option.current_value, choices=values)
        return options

    @property
    def identity(self):
        status = self.status
        if self.active:
            status = Status.PERMISSION if self.pending else self.active.status
        return dict(id=self.app.id, project=str(self.app.target.project), status=status,
                    workspace=str(self.app.workspace), transcript=str(self.transcript),
                    active=self.active.number if self.active else None, cursor=len(self.events))

    def summary(self, turn: Turn | None = None):
        pending = {str(key): item.details for key, item in self.pending.items() if not item.answer.done()}
        queued = [item.number for item in self.turns if item.status == Status.QUEUED]
        tools = [event['data'] for event in self.events if event['kind'].startswith(Event.TOOL_CALL)]
        recent = [dict(id=item['tool_call_id'], title=item.get('title', '')[:150], status=item.get('status'))
                  for item in tools[-4:]]
        if not turn and self.turns:
            turn = self.active or self.turns[-1]
        return dict(**self.identity, pending=pending, queued=queued, tools=recent,
                    selected=turn.summary if turn else None)

    async def inspect(self, view: View, number: int | None, cursor: int | None, wait: float):
        if number and number > len(self.turns):
            raise ValueError('Unknown turn')
        turn = self.turns[number - 1] if number else None
        if cursor is None or cursor >= len(self.events):
            await self.wait(wait, turn)
        if view == View.CONFIG:
            return dict(**self.identity, options=self.configuration)
        if view == View.SUMMARY:
            return self.summary(turn)
        if view == View.HISTORY:
            turns = [turn] if turn else self.turns
            offset = cursor or 0
            page = [item.summary for item in turns[offset:offset + 5]]
            return dict(history=page, cursor=offset + len(page), total=len(turns))
        page = []
        position = cursor or 0
        for event in self.events[position:]:
            position = event['cursor']
            if number and event['turn'] != number:
                continue
            if view == View.TOOLS and not event['kind'].startswith(Event.TOOL_CALL):
                continue
            page.append(event)
            if len(page) == 20:
                break
        return dict(events=page, cursor=position, total=len(self.events), transcript=str(self.transcript))
