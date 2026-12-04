from __future__ import annotations

import asyncio
import multiprocessing
import os
import signal
import time
from pathlib import Path
from types import SimpleNamespace

from acp import PROTOCOL_VERSION
from acp.helpers import text_block
from acpremote import connect_remote_agent, serve_acp
from pydantic_acp import AdapterConfig, FileSessionStore
from pydantic_acp.runtime.prompts import load_message_history
from pydantic_acp.testing import RecordingACPClient
from pydantic_ai import Agent, ModelResponse
from pydantic_ai.messages import (
    ModelRequest,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import FunctionModel

from xah.server.acp.shutdown import serve_until_sigterm
from xah.server.acp.thinking import AgentAcp
from xah.server.acp.usage import UsageReporterRegistry


BASELINE_PROMPT = "Remember the completed synthetic checkpoint."
INTERRUPTED_PROMPT = "Record a synthetic checkpoint, then wait."


def _start_server_process(session_root: str, ready, waiting) -> None:
    async def respond(messages, _info):
        latest_prompt = next(
            part.content
            for message in reversed(messages)
            if isinstance(message, ModelRequest)
            for part in reversed(message.parts)
            if isinstance(part, UserPromptPart)
        )
        if latest_prompt == BASELINE_PROMPT:
            return ModelResponse(parts=[TextPart("baseline checkpoint complete")])
        if any(
            isinstance(part, ToolReturnPart) and part.tool_name == "record_checkpoint"
            for message in messages
            for part in message.parts
        ):
            return ModelResponse(
                parts=[ToolCallPart("wait_for_shutdown", {}, tool_call_id="wait-call")],
            )
        return ModelResponse(
            parts=[ToolCallPart("record_checkpoint", {}, tool_call_id="record-call")],
        )

    agent = Agent(FunctionModel(respond), output_type=str)

    @agent.tool_plain
    async def record_checkpoint() -> str:
        return "synthetic checkpoint recorded"

    @agent.tool_plain
    async def wait_for_shutdown() -> str:
        waiting.put("active")
        await asyncio.Event().wait()
        return "unreachable"

    class AgentSource:
        client_info = None

        async def get_agent(self, session):
            del session
            return agent

        async def get_deps(self, session, requested_agent):
            del session, requested_agent
            return None

        def get_runtime(self, session):
            del session
            return SimpleNamespace(deps=SimpleNamespace(toolsets=SimpleNamespace(all=[])))

    async def serve():
        adapter = AgentAcp(
            AgentSource(),
            config=AdapterConfig(
                session_store=FileSessionStore(Path(session_root)),
                enable_generic_tool_projection=False,
            ),
            usage_reporters=UsageReporterRegistry(),
        )
        server = await serve_acp(adapter, host="127.0.0.1", port=0)
        port = server.sockets[0].getsockname()[1]
        ready.put(port)
        await serve_until_sigterm(server)

    asyncio.run(serve())


def test_sigterm_saves_active_acp_history_to_real_session_file(tmp_path, capfd):
    context = multiprocessing.get_context("spawn")
    ready = context.Queue()
    waiting = context.Queue()
    session_root = tmp_path / "sessions"
    process = context.Process(
        target=_start_server_process,
        args=(str(session_root), ready, waiting),
    )
    process.start()

    async def exercise():
        remote = None
        active_prompt = None
        try:
            port = await asyncio.to_thread(ready.get, True, 30)
            client = RecordingACPClient()
            url = f"ws://127.0.0.1:{port}/acp/ws"
            remote = await connect_remote_agent(client, url)
            await remote.connection.initialize(protocol_version=PROTOCOL_VERSION)
            session = await remote.connection.new_session(cwd=str(tmp_path), mcp_servers=[])
            await remote.connection.prompt(
                session_id=session.session_id,
                prompt=[text_block(BASELINE_PROMPT)],
            )
            active_prompt = asyncio.create_task(
                remote.connection.prompt(
                    session_id=session.session_id,
                    prompt=[text_block(INTERRUPTED_PROMPT)],
                ),
            )
            await asyncio.to_thread(waiting.get, True, 30)
            shutdown_started = time.monotonic()
            os.kill(process.pid, signal.SIGTERM)
            await asyncio.to_thread(process.join, 10)
            shutdown_seconds = time.monotonic() - shutdown_started

            assert not process.is_alive(), "agent process did not stop after SIGTERM"
            assert process.exitcode == 0
            assert shutdown_seconds < 10, f"graceful shutdown took {shutdown_seconds:.2f}s"

            saved_session = FileSessionStore(session_root).get(session.session_id)
            assert saved_session is not None
            messages = load_message_history(saved_session.message_history_json)
            prompts = [
                part.content
                for message in messages
                if isinstance(message, ModelRequest)
                for part in message.parts
                if isinstance(part, UserPromptPart)
            ]
            assert BASELINE_PROMPT in prompts
            assert prompts.count(INTERRUPTED_PROMPT) == 1
            assert any(
                isinstance(part, ToolCallPart) and part.tool_call_id == "record-call"
                for message in messages
                for part in message.parts
            )
            assert any(
                isinstance(part, ToolReturnPart)
                and part.tool_call_id == "record-call"
                and part.content == "synthetic checkpoint recorded"
                for message in messages
                for part in message.parts
            )
            return session.session_id
        finally:
            if remote is not None:
                await asyncio.gather(remote.close(), return_exceptions=True)
            if active_prompt is not None:
                await asyncio.gather(active_prompt, return_exceptions=True)

    try:
        session_id = asyncio.run(exercise())
        captured = capfd.readouterr()
        logs = captured.out + captured.err
        assert "ACP shutdown: SIGTERM handler registered" in logs
        assert "ACP shutdown: SIGTERM received" in logs
        assert f"ACP prompt cancellation: persisted history for session {session_id}" in logs
        assert "ACP shutdown: server closed after active requests finished" in logs
    finally:
        if process.is_alive():
            os.kill(process.pid, signal.SIGKILL)
            process.join(timeout=10)
