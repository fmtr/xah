from types import SimpleNamespace

import pytest
from pydantic_acp.runtime.prompts import dump_message_history, load_message_history
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider

from xah.caps.paths import PathNotifications
from xah.options.path import PathCwd, PathRead, PathWrite


@pytest.mark.asyncio
async def test_snapshot_delivery_and_provider_prefix(tmp_path):
    from corio import Path

    root = Path(tmp_path)
    (root / 'output').mkdir()
    options = {key: key.from_cwd(cwd=root) for key in (PathCwd, PathRead, PathWrite)}
    deps = SimpleNamespace(options=SimpleNamespace(cls=options))
    requests = []
    instructions = []

    def respond(messages, info):
        requests.append(list(messages))
        instructions.append(info.instructions)
        if len(requests) == 1:
            return ModelResponse(parts=[ToolCallPart('change', {})])
        return ModelResponse(parts=[TextPart('Done')])

    agent = Agent(FunctionModel(respond), capabilities=[PathNotifications()])

    @agent.tool_plain
    async def change() -> str:
        options[PathWrite].current_value = 'output'
        return 'Changed'

    first = await agent.run('Start', deps=deps)
    history = load_message_history(dump_message_history(first.all_messages()))
    await agent.run('Continue', deps=deps, message_history=history)
    initial, updated, resumed = requests
    assert len(set(instructions)) == 1
    assert str(tmp_path) not in instructions[0]
    assert str(tmp_path) in initial[-1].parts[-1].content
    assert str(tmp_path / 'output') in updated[-1].parts[-1].content
    assert len(resumed) == len(updated) + 2
    assert len(resumed[-1].parts) == 1
    assert resumed[-1].parts[0].content == 'Continue'

    provider = OpenAIProvider(api_key='synthetic')
    chat = OpenAIChatModel('gpt-4o', provider=provider)
    responses = OpenAIResponsesModel('gpt-4o', provider=provider)
    params = ModelRequestParameters()
    original = await chat._map_messages(initial, params)
    changed = await chat._map_messages(updated, params)
    assert changed[:len(original)] == original
    assert changed[-1]['content'] == updated[-1].parts[-1].content
    _, original = await responses._map_messages(initial, {}, params)
    _, changed = await responses._map_messages(updated, {}, params)
    assert changed[:len(original)] == original
    assert changed[-1]['content'] == updated[-1].parts[-1].content
