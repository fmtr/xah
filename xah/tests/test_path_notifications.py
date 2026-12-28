import pytest
from corio import Path
from pydantic_acp.runtime.prompts import dump_message_history, load_message_history
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider

from xah.caps.notifications import Notifications
from xah.harness.deps import HarnessDeps
from xah.options.path import PathCwd, PathRead, PathWrite


def notices(request):
    return [part.content for part in request.parts[1:]]


@pytest.mark.asyncio
async def test_path_notifications_delivery_and_provider_prefix(tmp_path):
    root = Path(tmp_path)
    (root / 'output').mkdir()
    deps = HarnessDeps(cwd_default=root)
    options = deps.options.cls
    requests = []
    instructions = []

    def respond(messages, info):
        requests.append(list(messages))
        instructions.append(info.instructions)
        if len(requests) == 1:
            return ModelResponse(parts=[ToolCallPart('change', {})])
        return ModelResponse(parts=[TextPart('Done')])

    agent = Agent(FunctionModel(respond), capabilities=[Notifications()])

    @agent.tool_plain
    async def change() -> str:
        options[PathWrite].set_value('output', deps)
        return 'Changed'

    deps.notify_options()
    first = await agent.run('Start', deps=deps)
    history = load_message_history(dump_message_history(first.all_messages()))
    await agent.run('Continue', deps=deps, message_history=history)
    initial, updated, resumed = requests
    assert len(set(instructions)) == 1
    assert str(tmp_path) not in instructions[0]

    assert len(notices(initial[-1])) == 3
    assert all(str(tmp_path) in notice for notice in notices(initial[-1]))
    assert len(notices(updated[-1])) == 1
    assert str(tmp_path / 'output') in notices(updated[-1])[0]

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


@pytest.mark.asyncio
async def test_each_path_option_queues_only_its_latest_value(tmp_path):
    root = Path(tmp_path)
    (root / 'area').mkdir()
    deps = HarnessDeps(cwd_default=root)
    deps.notify_options()
    assert len(deps.feedback) == 3

    deps.notify_options()
    assert len(deps.feedback) == 3

    deps.set_config_value(PathWrite.__name__, 'area')
    assert len(deps.feedback) == 3
    assert sum(str(root / 'area') in part.content for part in deps.feedback) == 1

    deps.set_config_value(PathRead.__name__, 'area')
    deps.set_config_value(PathCwd.__name__, 'area')
    assert len(deps.feedback) == 3
    assert all(str(root / 'area') in part.content for part in deps.feedback)


def test_restored_paths_replace_pending_profile_grants(tmp_path):
    from xah.options.profile import Profile

    root = Path(tmp_path).resolve()
    deps = HarnessDeps(cwd_default=root)
    deps.notify_options()
    deps.apply_profile(Profile(options={PathWrite.__name__: '/'}))
    for option in (PathWrite, PathRead):
        deps.set_config_value(option.__name__, '.')
    deps.notify_options()

    assert len(deps.feedback) == 3
    assert all(str(root) in part.content for part in deps.feedback)


def test_compaction_reannounces_selected_paths(tmp_path):
    deps = HarnessDeps(cwd_default=Path(tmp_path))
    deps.notify_options()
    deps.feedback.clear()

    deps.after_compress()

    assert len(deps.feedback) == 3
    assert deps.feedback.ready.is_set()
