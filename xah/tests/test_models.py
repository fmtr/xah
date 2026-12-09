import asyncio
from types import SimpleNamespace

import pytest
from httpcore2 import ConnectError
from httpcore2._backends.auto import AutoBackend
from openai import APIConnectionError
from pydantic import ValidationError

from xah.auth import AuthTarget
from xah.caps.context import AgentSummaryContextManager

from corio import Path
from corio.iterator import ilist
from pydantic_ai.models.test import TestModel

from xah.harness.deps import HarnessDeps
from xah.models import CatalogueModel, OpenAI
from xah.models.chatgpt import ChatGPT as ChatGPTProvider
from xah.settings import ChatGPT, Connection, PathAgent, Providers, Settings


def test_chatgpt_provider_uses_configured_auth_settings(tmp_path):
    home = Path(tmp_path) / ".workspace"
    settings = Settings(
        _cli_parse_args=False,
        path=PathAgent(home=home),
        providers=Providers(chatgpt=ChatGPT(
            callback_port=4123,
            callback_timeout=67,
            credentials_path=Path("private/session.data"),
        )),
    )
    provider = ChatGPTProvider(settings=settings)

    assert provider.credentials_path == home / "private" / "session.data"
    assert provider.login_options == {"port": 4123, "timeout": 67}


@pytest.mark.asyncio
@pytest.mark.parametrize('retries', [0, 2])
@pytest.mark.parametrize('provider_type', [OpenAI, ChatGPTProvider])
async def test_model_backend_retries_failed_connections(monkeypatch, tmp_path, retries, provider_type):
    attempts = []

    async def refuse_connection(self, host, port, **kwargs):
        attempts.append(host)
        raise ConnectError('synthetic connection failure')

    async def skip_backoff(self, seconds):
        pass

    monkeypatch.setattr(AutoBackend, 'connect_tcp', refuse_connection)
    monkeypatch.setattr(AutoBackend, 'sleep', skip_backoff)
    monkeypatch.setenv('XAH__PROVIDERS__OPENAI__API_KEY', 'synthetic')
    monkeypatch.setenv('XAH__PROVIDERS__OPENAI__BASE_URL', 'https://models.invalid/v1')
    monkeypatch.setenv('NO_PROXY', 'models.invalid')
    settings = Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path)), providers={'connection': {'retries': retries}})
    provider = provider_type(settings=settings)
    options = {'api_key': 'synthetic', 'max_retries': 0}
    if provider_type is ChatGPTProvider:
        options['base_url'] = 'https://models.invalid/v1'
    async with provider.backend.client.with_options(**options) as client:
        with pytest.raises(APIConnectionError):
            await client.models.list()

    assert attempts == ['models.invalid'] * (1 + retries)


def test_connection_retries_default_to_zero_and_reject_negative_values():
    assert Connection().retries == 0
    with pytest.raises(ValidationError):
        Connection(retries=-1)


def test_catalogue_distinguishes_providers_without_changing_wire_name(monkeypatch, tmp_path):
    monkeypatch.setenv('XAH__PROVIDERS__OPENAI__API_KEY', 'synthetic')
    settings = Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path)))

    class Alternate(OpenAI):
        name = 'alternate'

    entries = [provider(settings=settings).build('shared') for provider in (OpenAI, Alternate)]
    assert [entry.name for entry in entries] == ['openai:shared', 'alternate:shared']
    assert all(entry.name == entry.model_id == entry.override.model_id for entry in entries)
    assert all(entry.override.model_name == 'shared' for entry in entries)


def test_refresh_preserves_active_model_and_stock_model(monkeypatch, tmp_path):
    monkeypatch.setenv('XAH__PROVIDERS__OPENAI__API_KEY', 'synthetic')

    class LocalCatalogue(OpenAI):
        async def discover(self):
            return ['second', 'second']

    settings = Settings(_cli_parse_args=False, path=PathAgent(home=Path(tmp_path)))
    provider = LocalCatalogue(settings=settings)
    active = provider.build('first')
    stock = TestModel()
    wrapped = CatalogueModel.from_model(stock)
    models = ilist([active, provider.build('obsolete'), wrapped])
    deps = HarnessDeps(models=models)
    asyncio.run(deps.refresh_models(provider))
    assert models.current is active
    assert wrapped.override is stock
    assert [entry.model_id for entry in models] == [active.model_id, stock.model_id, 'openai:second']


@pytest.mark.asyncio
async def test_auth_link_precedes_completion_and_duplicate_login_shares_task():
    release = asyncio.Event()
    refreshed = asyncio.Event()

    class Target(AuthTarget):
        calls = 0

        async def login(self, show_url):
            self.calls += 1
            show_url('https://service.invalid/consent')
            await release.wait()

        async def connected(self):
            return release.is_set()

    target = Target()
    from unittest.mock import AsyncMock
    from xah.auth import AuthCard

    sent = asyncio.Event()
    client = SimpleNamespace(session_update=AsyncMock(side_effect=lambda **_: sent.set()))
    session = SimpleNamespace(client=client, session_id='sample', emit_update=AsyncMock())
    card = AuthCard(session, 'Sample')
    target.on_connected = AsyncMock(side_effect=lambda deps: refreshed.set() or 'Connected.')
    await target.auth_flow.start(card, None)
    await asyncio.wait_for(sent.wait(), 1)
    link = client.session_update.await_args.kwargs['update']
    assert 'https://service.invalid/consent' in link.content[0].content.text
    assert await target.auth_flow.start(card, None)
    assert not refreshed.is_set()
    release.set()
    await target.auth_flow.task
    assert refreshed.is_set()
    opening, ending = [call.args[0] for call in session.emit_update.await_args_list]
    assert opening.tool_call_id == link.tool_call_id == ending.tool_call_id
    assert ending.status == 'completed'
    assert target.calls == 1


@pytest.mark.asyncio
async def test_context_switch_updates_reporter_and_compactor_budgets():
    manager = AgentSummaryContextManager()
    for window, expected in [(1000000, 1000000), (None, 200000), (8192, 8192)]:
        await manager.for_run(SimpleNamespace(model=SimpleNamespace(context_window=window)))
        assert manager._resolved_max_tokens == expected
        assert manager._summarization_processor.max_input_tokens == expected
