import asyncio
import sys
from functools import cached_property
from types import SimpleNamespace
from unittest.mock import patch

import chatgpt_auth
import httpx
import pytest
from corio import Path
from pydantic_acp import MemorySessionStore
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.models.test import TestModel
from pydantic_ai.tools import DeferredToolRequests, ToolDenied

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.models.chatgpt import ChatGPT
from xah.server.acp.server import (
    ApprovalBridgeMetadata,
    PermissionRequestContextMetadata,
    PermissionToolCallBuilderMetadata,
)
from xah.server.acp.usage import UsageReporterRegistry
from xah.settings import PathAgent, Settings
from xah.toolsets.base.tool import Messages, Tool, Validation
from xah.toolsets.base.toolset import Toolset


class Toolsets:
    def __init__(self):
        self.declined = []

    def for_tool(self, tool_name, default=None):
        return self

    async def after_decline(self, tool_call_id):
        self.declined.append(tool_call_id)


class DeclineTool(Tool):
    async def run(self):
        return "done"


class DeclineToolset(Toolset):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.declined = []

    @classes
    def Tools(cls):
        return [DeclineTool]

    async def after_decline(self, tool_call_id):
        self.declined.append(tool_call_id)


class Classifier:
    def classify(self, tool_name, raw_input):
        return "edit"

    def approval_policy_key(self, tool_name, raw_input):
        return (tool_name, tuple(sorted(raw_input)))


def test_permission_request_displays_approval_messages():
    approval_message = "This action needs approval because it accesses a protected file."
    context = PermissionRequestContextMetadata(
        session=SimpleNamespace(session_id="session", cwd=Path.cwd()),
        tool_call=ToolCallPart(
            tool_name="Files-Write",
            args={"path": "secret.txt"},
            tool_call_id="call-1",
        ),
        raw_input={"path": "secret.txt"},
        cwd=Path.cwd(),
        classifier=Classifier(),
        projection_map=None,
        metadata=Validation(
            messages=Messages(approval=[approval_message]),
        ),
    )

    update = PermissionToolCallBuilderMetadata().build_tool_call_update(context)

    assert update.content[-1].content.text == approval_message


def test_denial_returns_decline_diagnostic_to_model():
    class Client:
        async def request_permission(self, **kwargs):
            return SimpleNamespace(
                outcome=SimpleNamespace(outcome="selected", option_id="reject_once")
            )

    diagnostic = "DECLINE-DIAGNOSTIC-7F3A"
    requests = DeferredToolRequests(
        approvals=[
            ToolCallPart(
                tool_name="write_file",
                args={"path": "broken.py", "text": "def broken("},
                tool_call_id="call-1",
            )
        ],
        metadata={
            "call-1": {"messages": {"decline": [diagnostic]}},
        },
    )

    toolsets = Toolsets()

    async def resolve():
        source = SimpleNamespace(
            get_runtime=lambda session: SimpleNamespace(
                deps=SimpleNamespace(toolsets=toolsets)
            )
        )
        return await ApprovalBridgeMetadata(source=source).resolve_deferred_approvals(
            client=Client(),
            session=SimpleNamespace(session_id="session", cwd=Path.cwd()),
            requests=requests,
            classifier=Classifier(),
        )

    resolution = asyncio.run(resolve())
    result = resolution.deferred_tool_results.approvals["call-1"]
    assert isinstance(result, ToolDenied)
    assert diagnostic in result.message
    assert toolsets.declined == ["call-1"]


@pytest.mark.asyncio
@pytest.mark.parametrize('connected, fails', [(True, False), (True, True), (False, False)])
async def test_acp_session_requires_signed_in_provider_catalogue(tmp_path, monkeypatch, connected, fails):
    settings = Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path)))
    discovery_started = asyncio.Event()
    release_discovery = asyncio.Event()

    async def discover(self):
        assert connected
        discovery_started.set()
        await release_discovery.wait()
        if fails:
            raise httpx.ConnectError('synthetic connection failure')
        return ['first', 'preferred']

    class TestHarness(HarnessAcp):
        @classes
        def Providers(cls):
            return [ChatGPT]

        @cached_property
        def settings(self):
            return settings

        @cached_property
        def session_store(self):
            return MemorySessionStore()

        @property
        def stock_models(self):
            return (TestModel(),)

    monkeypatch.setattr(chatgpt_auth, 'status', lambda path: SimpleNamespace(connected=connected))
    monkeypatch.setattr(ChatGPT, 'discover', discover)
    agent = TestHarness(usage_reporters=UsageReporterRegistry()).acp_agent
    await agent.initialize(protocol_version=1)

    async with asyncio.TaskGroup() as tasks:
        async def start_session():
            if fails:
                with pytest.raises(httpx.ConnectError):
                    await agent.new_session(cwd=str(tmp_path), mcp_servers=[])
                return
            return await agent.new_session(cwd=str(tmp_path), mcp_servers=[])

        started = tasks.create_task(start_session())
        if connected:
            await asyncio.wait_for(discovery_started.wait(), 2)
            assert not started.done()
            release_discovery.set()

    if fails:
        return
    response = started.result()
    picker = next(option for option in response.config_options if option.id == 'model')
    assert {choice.value for choice in picker.options} == (
        {'test:test', 'chatgpt:first', 'chatgpt:preferred'} if connected else {'test:test'}
    )
    if connected:
        updated = await agent.set_config_option(
            session_id=response.session_id, config_id='model', value='chatgpt:preferred',
        )
        picker = next(option for option in updated.config_options if option.id == 'model')
        assert picker.current_value == 'chatgpt:preferred'


def test_sessionless_acp_agent_routes_declines_to_session_toolsets(tmp_path):
    session_store = MemorySessionStore()

    class TestXah(HarnessAcp):
        @classes
        def Toolsets(cls):
            return [DeclineToolset]

        @cached_property
        def session_store(self):
            return session_store

    with patch.object(sys, "argv", [sys.argv[0]]):
        harness = TestXah(usage_reporters=UsageReporterRegistry())
        assert harness.session is None
        agent = harness.acp_agent

    async def start_session():
        await agent.initialize(protocol_version=1)
        return await agent.new_session(cwd=str(tmp_path), mcp_servers=[])

    response = asyncio.run(start_session())
    session = session_store.get(response.session_id)

    assert response.session_id
    assert session.cwd == tmp_path.resolve()

    tool_name = DeclineToolset.get_name(DeclineTool)
    requests = DeferredToolRequests(
        approvals=[
            ToolCallPart(
                tool_name=tool_name,
                args={},
                tool_call_id="call-1",
            )
        ],
    )

    class Client:
        async def request_permission(self, **kwargs):
            return SimpleNamespace(
                outcome=SimpleNamespace(outcome="selected", option_id="reject_once")
            )

    async def deny_tool_call():
        return await agent._config.approval_bridge.resolve_deferred_approvals(
            client=Client(),
            session=session,
            requests=requests,
            classifier=agent._tool_classifier,
        )

    resolution = asyncio.run(deny_tool_call())
    runtime = harness.agent_source.get_runtime(session)
    toolset = runtime.deps.toolsets.all.cls[DeclineToolset]
    assert isinstance(resolution.deferred_tool_results.approvals["call-1"], ToolDenied)
    assert toolset.declined == ["call-1"]
