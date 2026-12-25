from types import SimpleNamespace

import pytest
from corio import Path
from corio.iterator import ilist
from pydantic_ai import ModelRetry, RunContext, ToolFailed
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, SystemPromptPart, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from xah.caps.notifications import Notifications
from xah.harness.deps import HarnessAgentDeps
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage

from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.fs.toolset import Files
from xah.toolsets.management.activate import Activate
from xah.toolsets.management.toolset import Management


@pytest.mark.asyncio
async def test_raise_errors_returns_method_result():
    toolset = Toolset()

    async def method(value):
        return value

    assert await toolset.raise_errors(method, "result") == "result"


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [ModelRetry("retry"), ToolFailed("failed")])
async def test_raise_errors_preserves_framework_errors(error):
    toolset = Toolset()

    async def method():
        raise error

    with pytest.raises(type(error)) as raised:
        await toolset.raise_errors(method)

    assert raised.value is error


@pytest.mark.asyncio
async def test_raise_errors_logs_and_wraps_unexpected_errors(monkeypatch):
    toolset = Toolset()
    logged = []
    monkeypatch.setattr(
        "xah.toolsets.base.toolset.logger.error",
        lambda message, **kwargs: logged.append((message, kwargs)),
    )

    async def method():
        raise ValueError("unexpected")

    with pytest.raises(ToolFailed) as raised:
        await toolset.raise_errors(method)

    assert logged == [("unexpected", {"_exc_info": True})]
    assert raised.value.__cause__ is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("is_private", "expected_message"),
    [(True, "Internal error"), (False, "ValueError: sample failure")],
)
async def test_tool_run_error_visibility_follows_tool_setting(is_private, expected_message):
    class RaisingTool(Tool):
        async def run(self):
            raise ValueError("sample failure")

    class RaisingToolset(Toolset):
        @classes
        def Tools(cls):
            return [RaisingTool]

    toolset = RaisingToolset()
    ctx = RunContext(
        deps=SimpleNamespace(
            settings=SimpleNamespace(is_stacktrace_private_default=is_private)
        ),
        model=TestModel(),
        usage=RunUsage(),
        tool_call_id="call-synthetic",
    )
    name = toolset.get_name(RaisingTool)
    tools = await toolset.get_tools(ctx)

    with pytest.raises(ToolFailed) as raised:
        await toolset.call_tool(name, {}, ctx, tools[name])

    assert expected_message in str(raised.value)
    assert raised.value.__cause__ is None
    if is_private:
        assert "sample failure" not in str(raised.value)
    else:
        assert "Traceback (most recent call last)" in str(raised.value)
    assert toolset.instances == []


def test_tool_stacktrace_privacy_can_be_overridden():
    class ExposedTool(Tool):
        @property
        def is_stacktrace_private(self) -> bool:
            return False

    toolset = Toolset()
    ctx = RunContext(
        deps=SimpleNamespace(
            settings=SimpleNamespace(is_stacktrace_private_default=True)
        ),
        model=TestModel(),
        usage=RunUsage(),
        tool_call_id="call-override",
    )
    tool = ExposedTool(ctx=ctx, toolset=toolset)

    assert tool.is_stacktrace_private is False


@pytest.mark.asyncio
async def test_management_instructions_list_toolsets_individually(tmp_path):
    settings = SimpleNamespace(path=SimpleNamespace(home=Path(".agent")))
    management = Management(settings=settings, cwd=Path(tmp_path))
    files = Files(settings=settings, cwd=Path(tmp_path), activated=True)

    class InactiveFiles(Files):
        pass

    inactive = InactiveFiles(settings=settings, cwd=Path(tmp_path), activated=False)
    ctx = RunContext(
        deps=SimpleNamespace(
            toolsets=SimpleNamespace(permitted=ilist([management, files, inactive]))
        ),
        model=TestModel(),
        usage=RunUsage(),
        tool_call_id="call-1",
    )

    instructions = await management.get_instructions(ctx)

    assert Management.get_tool("List", None) is None
    assert Management.get_tool("Activate") is Activate
    activate_name = management.get_name(Activate)
    available, = instructions
    assert not available.dynamic
    assert "Toolset ID: **Files**" in available.content
    assert "Toolset ID: **InactiveFiles**" in available.content
    assert "- `Read`" in available.content
    assert "- `Write`" in available.content
    assert activate_name in available.content
    assert 'Toolset ID: **Management**' not in available.content
    inactive.activated = True
    assert await management.get_instructions(ctx) == instructions


@pytest.mark.asyncio
async def test_session_feedback_survives_run_transition():
    deps = HarnessAgentDeps()
    requests = []
    contexts = []

    def respond(messages, info):
        parts = messages[-1].parts
        requests.append([part.content for part in parts[1:]])
        if len(requests) == 1:
            return ModelResponse(parts=[ToolCallPart('start', {})])
        return ModelResponse(parts=[TextPart('Done')])

    agent = Agent(FunctionModel(respond), capabilities=[Notifications()])

    @agent.tool
    async def start(ctx: RunContext) -> str:
        contexts.append(ctx)
        return 'Started'

    first = await agent.run('Start', deps=deps)
    Toolset.feedback(contexts[0], 'late-17')
    Toolset.feedback(contexts[0], SystemPromptPart(content='late-18'))
    assert contexts[0].deps is deps
    assert len(deps.feedback) == 2
    await agent.run('Other session', deps=HarnessAgentDeps())
    resumed = await agent.run('Continue', deps=deps, message_history=first.all_messages())
    await agent.run('Again', deps=deps, message_history=resumed.all_messages())
    assert requests[:3] == [[], [], []]
    first_notice, second_notice = requests[3]
    assert 'late-17' in first_notice
    assert 'late-18' in second_notice
    assert requests[4] == []
