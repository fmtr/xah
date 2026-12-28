import asyncio
import random
from functools import cached_property
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from corio import Path
from corio.iterator import ilist
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage

from xah.auth import AuthCard, AuthFlow, AuthTarget
from xah.caps.context import AgentSummaryContextManager
from xah.caps.notifications import Notifications
from xah.harness.deps import Feedback, HarnessAgentDeps, HarnessDeps
from xah.models import CatalogueModel
from xah.models.chatgpt import ChatGPT as ChatGPTProvider
from xah.models.openai import OpenAI
from xah.options.thinking import ThinkingEffort
from xah.settings import ChatGPT, PathAgent, Providers, Settings
from xah.toolsets.base.tool import Validation
from xah.toolsets.context.compact import Compaction
from xah.toolsets.todo.create import Create
from xah.toolsets.todo.constants import TodoStatus
from xah.toolsets.todo.item import TodoItem
from xah.toolsets.todo.list import TodoList
from xah.toolsets.todo.remove import Remove
from xah.toolsets.todo.toolset import Todo
from xah.toolsets.todo.update_status import UpdateStatus


def chatgpt_provider(tmp_path):
    settings = Settings(
        _cli_parse_args=False,
        path=PathAgent(home=Path(tmp_path)),
        providers=Providers(chatgpt=ChatGPT()),
    )
    return ChatGPTProvider(settings=settings)


def test_read_catalogue_data_entries_drive_windows_and_thinking(tmp_path):
    provider = chatgpt_provider(tmp_path)
    names = provider.read_catalogue({
        'data': [
            {
                'id': 'm1',
                'context_window': 4096,
                'supported_reasoning_levels': [{'effort': 'low'}, {'effort': 'high'}],
                'default_reasoning_level': 'low',
            },
            {'id': 'm2', 'context_window': 0},
            {'id': 'm3', 'context_window': '128k'},
            {'id': 'm4', 'context_window': True},
            {'id': 'm5'},
        ],
    })
    assert names == ['m1', 'm2', 'm3', 'm4', 'm5']
    assert provider.context_windows == {'m1': 4096}
    option = provider.thinking_option('m1')
    assert [choice.value for choice in option.options] == ['low', 'high']
    assert option.value == 'low'
    assert provider.thinking_option('m2') is None


def test_read_catalogue_models_entries_filter_visibility_and_rebuild_state(tmp_path):
    provider = chatgpt_provider(tmp_path)
    provider.read_catalogue({'data': [{'id': 'gone', 'context_window': 100}]})
    names = provider.read_catalogue({
        'models': [
            {'slug': 'kept', 'visibility': 'list', 'context_window': 20},
            {'slug': 'hidden', 'visibility': 'hide'},
        ],
    })
    assert names == ['kept']
    assert provider.context_windows == {'kept': 20}
    assert provider.thinking_option('gone') is None
    assert provider.thinking_options == {}


def test_read_catalogue_preserves_supported_previous_effort(tmp_path):
    provider = chatgpt_provider(tmp_path)
    payload = {
        'data': [
            {
                'id': 'm1',
                'supported_reasoning_levels': [{'effort': 'low'}, {'effort': 'high'}],
                'default_reasoning_level': 'low',
            },
        ],
    }
    provider.read_catalogue(payload)
    provider.thinking_option('m1').current_value = 'high'
    provider.read_catalogue(payload)
    assert provider.thinking_option('m1').value == 'high'
    provider.read_catalogue({
        'data': [
            {
                'id': 'm1',
                'supported_reasoning_levels': [{'effort': 'low'}],
                'default_reasoning_level': 'low',
            },
        ],
    })
    assert provider.thinking_option('m1').value == 'low'


@pytest.mark.parametrize('seed', [3, 91, 104729])
def test_read_catalogue_invariants_under_seeded_fuzzing(tmp_path, seed):
    rng = random.Random(seed)
    provider = chatgpt_provider(tmp_path)
    for _ in range(30):
        entries = []
        for index in range(rng.randint(0, 6)):
            entry = {'id': f'm{index}'}
            window = rng.choice([None, 0, -5, 128 * index + 1, 'big', True, 4096])
            if window is not None:
                entry['context_window'] = window
            if rng.random() < 0.5:
                entry['supported_reasoning_levels'] = [
                    {'effort': effort} for effort in rng.sample(['low', 'medium', 'high'], rng.randint(1, 3))
                ]
                if rng.random() < 0.5:
                    entry['supports_reasoning_effort_updates'] = rng.random() < 0.5
            entries.append(entry)
        names = provider.read_catalogue({'data': entries})
        assert names == [entry['id'] for entry in entries]
        for name, window in provider.context_windows.items():
            assert name in names
            assert type(window) is int and window > 0
        for entry in entries:
            advertised = bool(entry.get('supported_reasoning_levels')) and entry.get(
                'supports_reasoning_effort_updates', True,
            )
            option = provider.thinking_option(entry['id'])
            assert (option is not None) == bool(advertised)
            if option:
                assert option.supports(option.value)


def test_notifications_deliver_feedback_once_per_request():
    feedback = Feedback()
    feedback.notify('first-note')
    feedback.notify('first-note')
    feedback.notify('second-note')
    messages = [ModelRequest(parts=[UserPromptPart('older')]), ModelRequest(parts=[UserPromptPart('latest')])]
    original = messages[-1]
    ctx = RunContext(deps=SimpleNamespace(feedback=feedback), model=None, usage=RunUsage())
    ctx.messages = messages
    request_context = SimpleNamespace(messages=[*messages])
    cap = Notifications()
    assert cap.get_instructions()
    returned = asyncio.run(cap.before_model_request(ctx, request_context))
    assert returned is request_context
    assert not feedback and not feedback.ready.is_set()
    delivered = [part.content for part in request_context.messages[-1].parts[1:]]
    assert len(delivered) == 2
    assert 'first-note' in delivered[0] and 'second-note' in delivered[1]
    # The latest message is replaced, never mutated, in both message lists.
    assert len(original.parts) == 1
    assert messages[-1] is not original and len(messages[-1].parts) == 3
    assert request_context.messages[-1] is not original


def test_notifications_share_list_when_context_is_request():
    feedback = Feedback()
    feedback.notify('shared-note')
    messages = [ModelRequest(parts=[UserPromptPart('only')])]
    ctx = RunContext(deps=SimpleNamespace(feedback=feedback), model=None, usage=RunUsage())
    ctx.messages = messages
    request_context = SimpleNamespace(messages=messages)
    asyncio.run(Notifications().before_model_request(ctx, request_context))
    assert len(messages[0].parts) == 2
    assert isinstance(messages[0].parts[1], SystemPromptPart)


def test_notifications_without_feedback_pass_request_through():
    request_context = SimpleNamespace(messages=[])
    ctx = RunContext(deps=SimpleNamespace(feedback=Feedback()), model=None, usage=RunUsage())
    assert asyncio.run(Notifications().before_model_request(ctx, request_context)) is request_context


def test_feedback_queue_dedupes_and_tracks_ready():
    feedback = Feedback()
    assert not feedback.ready.is_set()
    feedback.notify('alpha')
    feedback.notify('alpha')
    part = SystemPromptPart(content='beta')
    feedback.notify(part)
    feedback.notify(part)
    assert len(feedback) == 2
    assert feedback.ready.is_set()
    feedback.clear()
    assert not feedback and not feedback.ready.is_set()


class StubTarget(AuthTarget):
    def __init__(self, connected=False, login_error=None, connect_error=None):
        self._connected = connected
        self.login_error = login_error
        self.connect_error = connect_error
        self.login_calls = 0

    async def connected(self):
        if self.connect_error:
            raise self.connect_error
        return self._connected

    async def login(self, show_url):
        self.login_calls += 1
        if self.login_error:
            raise self.login_error
        self._connected = True


def make_session():
    """A stub ACP session that records the card updates an AuthCard emits."""
    client = SimpleNamespace(session_update=AsyncMock())
    return SimpleNamespace(
        client=client,
        session_id='sample-session',
        emit_update=AsyncMock(),
        updates=[],
    )


@pytest.mark.asyncio
async def test_auth_flow_status_tracks_pending_failure_and_connection():
    target = StubTarget(connected=False)
    flow = AuthFlow(target)
    assert await flow.status() == 'Not connected.'
    target._connected = True
    assert await flow.status() == 'Connected.'
    flow.failure = 'Sign-in failed (RuntimeError).'
    assert await flow.status() == 'Sign-in failed (RuntimeError).'
    release = asyncio.Event()

    class Hanging(StubTarget):
        async def login(self, show_url):
            await release.wait()

    flow = AuthFlow(Hanging())
    card = AuthCard(make_session(), 'Sample')
    await flow.start(card, None)
    assert await flow.status() == 'Login pending.'
    assert await flow.start(card, None) == (
        'Sign-in is already in progress. See the open sign-in card.'
    )
    release.set()
    await flow.task


@pytest.mark.asyncio
async def test_auth_flow_run_reports_login_and_refresh_failures():
    target = StubTarget(login_error=RuntimeError('no route'))
    flow = AuthFlow(target)
    card = AuthCard(make_session(), 'Sample')
    await flow.run(card, None)
    assert flow.failure == 'Sign-in failed (RuntimeError).'
    assert await flow.status() == flow.failure

    class BadRefresh(StubTarget):
        async def on_connected(self, deps):
            raise ValueError('catalogue down')

    flow = AuthFlow(BadRefresh())
    card = AuthCard(make_session(), 'Sample')
    await flow.run(card, None)
    assert flow.failure == 'Signed in, but the catalogue refresh failed (ValueError).'


@pytest.mark.asyncio
async def test_auth_target_defaults_and_card_transient_routing():
    target = AuthTarget()
    assert await target.on_connected(None) == 'Connected.'
    with pytest.raises(NotImplementedError):
        await target.connected()
    with pytest.raises(NotImplementedError):
        await target.login(lambda url: None)

    session = make_session()
    card = AuthCard(session, 'Sample')
    await card.open()
    opening = session.emit_update.await_args.args[0]
    assert opening.status == 'in_progress' and opening.title == 'Sample: checking sign-in'
    await card.update('completed', 'done', transient=True)
    forwarded = session.client.session_update.await_args.kwargs
    assert forwarded['session_id'] == 'sample-session'
    assert forwarded['update'].status == 'completed'
    await card.update('failed', 'broken')
    assert session.emit_update.await_args_list[-1].args[0].status == 'failed'


def test_chatgpt_on_connected_reports_refreshed_count():
    provider = ChatGPTProvider(None)
    deps = SimpleNamespace(refresh_models=AsyncMock(return_value=3))
    message = asyncio.run(provider.Auth.on_connected(deps))
    assert message == 'Connected. 3 ChatGPT models available in the picker.'
    assert deps.refresh_models.await_args.args[0] is provider


class ThinkingProvider(OpenAI):
    name = 'fakeprov'

    @cached_property
    def thinking_options(self):
        from acp.schema import SessionConfigSelectOption

        return {
            'm1': ThinkingEffort.from_choices(
                [SessionConfigSelectOption(value='low', name='low')], 'low',
            ),
        }

    def thinking_option(self, name):
        return self.thinking_options.get(name)


def make_deps(tmp_path, **fields):
    settings = Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path)))
    return HarnessDeps(settings=settings, cwd_default=Path(tmp_path), **fields)


def test_deps_model_id_prefers_catalogue_then_run_model(tmp_path):
    deps = make_deps(tmp_path)
    assert deps.model_id is None
    run_model = CatalogueModel.from_model(TestModel())
    deps.model = run_model
    assert deps.model_id == run_model.model_id
    entry = ThinkingProvider(settings=Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path)))).build('m1')
    deps.models = ilist([entry])
    assert deps.model_id == 'fakeprov:m1'


def test_deps_thinking_for_current_model_and_options(tmp_path):
    provider = ThinkingProvider(settings=Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path))))
    entry = provider.build('m1')
    deps = make_deps(tmp_path, models=ilist([entry]), providers=ilist([provider]))
    assert deps.thinking_for(None) is None
    assert deps.models.current is entry
    deps.select_model(entry)
    assert deps.thinking is provider.thinking_options['m1']
    assert deps.thinking_for(entry) is provider.thinking_options['m1']
    assert deps.thinking_for(CatalogueModel.from_model(TestModel())) is None
    option_ids = [option.id for option in deps.options]
    assert 'ThinkingEffort' in option_ids
    assert len(option_ids) == len(deps.base_options) + 1


def test_deps_refresh_models_selects_first_when_none_active(tmp_path):
    provider = ThinkingProvider(settings=Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path))))

    class LocalCatalogue(ThinkingProvider):
        async def discover(self):
            return ['m1', 'm1', 'm2']

    provider = LocalCatalogue(settings=Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path))))
    deps = make_deps(tmp_path, providers=ilist([provider]))
    assert deps.models.current is None
    count = asyncio.run(deps.refresh_models(provider))
    assert count == 2
    assert [entry.model_id for entry in deps.models] == ['fakeprov:m1', 'fakeprov:m2']
    assert deps.models.current is deps.models[0]
    assert deps.model is deps.models.current.override
    assert deps.model_id == 'fakeprov:m1'


def test_compaction_exchange_removal_and_dangling_response():
    manager = AgentSummaryContextManager()
    messages = [
        ModelRequest(parts=[UserPromptPart('keep')]),
        ModelResponse(parts=[ToolCallPart('compact', {}, tool_call_id='cell-1')]),
        ModelRequest(parts=[ToolReturnPart('compact', 'done', tool_call_id='cell-1')]),
    ]
    kept = manager._without_compact_tool_exchange(messages, 'cell-1')
    assert [type(message) for message in kept] == [ModelRequest]
    assert manager._without_compact_tool_exchange(messages, None) is messages

    trailing = [
        ModelRequest(parts=[UserPromptPart('keep')]),
        ModelResponse(parts=[TextPart('note'), ToolCallPart('compact', {}, tool_call_id='cell-1')]),
    ]
    kept = manager._without_compact_tool_exchange(trailing, 'cell-1')
    assert [type(message) for message in kept] == [ModelRequest]


def test_run_compression_plan_none_and_reinject(tmp_path, monkeypatch):
    manager = AgentSummaryContextManager()
    messages = [ModelRequest(parts=[UserPromptPart('keep')])]
    manager._pending = Compaction('summary', tmp_path / 'history.json')
    monkeypatch.setattr(
        manager._summarization_processor, 'plan_compression',
        AsyncMock(return_value=None),
    )
    ctx = RunContext(deps=None, model=None, usage=RunUsage())
    assert asyncio.run(manager._run_compression(ctx, messages, None, force=False)) is messages

    reinjected = AgentSummaryContextManager(on_after_compress=lambda messages, changed, summary: 'REINJECT')
    reinjected._pending = Compaction('the-summary', tmp_path / 'nested' / 'history.json', cell_id=None)

    async def plan(messages, *, force):
        return SimpleNamespace(
            cutoff_index=0,
            system_parts=[SystemPromptPart(content='standing')],
            preserved_messages=[ModelRequest(parts=[UserPromptPart('preserved')])],
        )

    monkeypatch.setattr(reinjected._summarization_processor, 'plan_compression', plan)
    result = asyncio.run(reinjected._run_compression(ctx, [ModelRequest(parts=[UserPromptPart('old')])], None, force=True))
    assert reinjected.compression_count == 1
    assert (tmp_path / 'nested' / 'history.json').read_text(encoding='utf-8')
    first = result[0]
    assert isinstance(first, ModelRequest)
    assert [type(part) for part in first.parts] == [
        SystemPromptPart, UserPromptPart, UserPromptPart, SystemPromptPart,
    ]
    assert first.parts[-1].content == 'REINJECT'


def todo_context():
    toolset = Todo()
    deps = SimpleNamespace(toolsets=ilist([toolset]), approval_bridge=None, feedback=Feedback())
    return RunContext(deps=deps, model=None, usage=RunUsage())


@pytest.mark.asyncio
async def test_todo_create_retries_colliding_ids(monkeypatch):
    ctx = todo_context()
    toolset = ctx.deps.toolsets.cls[Todo]
    taken = TodoItem(content='existing')
    toolset.list.items.append(taken)

    import xah.toolsets.todo.item as item_module

    ids = iter([taken.id, 'fresh4id'])
    real_hash = item_module.hash.get_hash_readable

    def fake_hash(string, length=None):
        return next(ids, real_hash(string, length=length))

    monkeypatch.setattr(item_module, 'hash', SimpleNamespace(get_hash_readable=fake_hash))
    created = await Create(ctx=ctx, toolset=toolset, content='new task').run()
    assert created.id == 'fresh4id' != taken.id
    assert [item.id for item in toolset.list.items] == [taken.id, 'fresh4id']


@pytest.mark.asyncio
async def test_todo_remove_unknown_id_retries():
    ctx = todo_context()
    toolset = ctx.deps.toolsets.cls[Todo]
    from pydantic_ai import ModelRetry

    with pytest.raises(ModelRetry, match='not found'):
        await Remove(ctx=ctx, toolset=toolset, todo_id='nope').run()


@pytest.mark.asyncio
async def test_todo_update_status_validator_aborts_unknown_id():
    ctx = todo_context()
    toolset = ctx.deps.toolsets.cls[Todo]
    tool = UpdateStatus(ctx=ctx, toolset=toolset, todo_id='ghost', status=TodoStatus.COMPLETED)
    tool.validation = Validation()
    await tool.validate()
    assert tool.validation.abort
    assert tool.validation.messages.errors == ["Todo with ID 'ghost' not found"]
    assert tool.title == 'Updating todo `ghost` to `completed`'
    assert 'Todo ghost: completed' in tool.content[0].content.text


@pytest.mark.parametrize('seed', [17, 711])
def test_todo_list_summary_and_completion_invariants(seed):
    rng = random.Random(seed)
    statuses = list(TodoStatus)
    for _ in range(40):
        items = [
            TodoItem(content=f'task {index}', status=rng.choice(statuses))
            for index in range(rng.randint(0, 6))
        ]
        tasks = TodoList(items=ilist(items))
        counts = {status: 0 for status in statuses}
        for item in items:
            counts[item.todo_status] += 1
        assert tasks.summary == 'Summary: ' + ', '.join(f'{counts[status]} {status}' for status in statuses)
        assert tasks.all_completed == (
            bool(items) and all(item.todo_status == TodoStatus.COMPLETED for item in items)
        )
