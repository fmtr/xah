from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from corio import Path
from pydantic_acp import SlashCommandRequest

from xah.commands.base import CommandsProvider
from corio.iterator import ilist
from pydantic_ai.models.test import TestModel
from xah.tests.test_base import harness
from xah.harness.base import Harness
from xah.harness.deps import HarnessDeps
from xah.options.profile import Profile
from xah.settings import Settings
from xah.toolsets.shell.toolset import Shell


def test_profile_settings(monkeypatch):
    monkeypatch.setenv('XAH__PROFILES__DEFAULT__SHELL_ADVERSARY_MODEL', 'demo:new')
    settings = Settings(_cli_parse_args=False, profiles={'default': {'PathRead': '/'}})
    assert isinstance(settings.profiles, ilist)
    assert isinstance(Settings(_cli_parse_args=False, profiles=[]).profiles, ilist)
    default = settings.profiles.name['default']
    assert default.options == {'shell_adversary_model': 'demo:new', 'path_read': '/'}
    override = Profile(name='other', options={'Shell/AdversaryModel': 'demo:other'})
    merged = Profile.merge(default, override)
    assert merged.options == {'shell_adversary_model': 'demo:other', 'path_read': '/'}
    assert default.options['shell_adversary_model'] == 'demo:new'


@pytest.mark.asyncio
async def test_profile_command(tmp_path):
    settings = Settings(_cli_parse_args=False, profiles={
        'first': {'Shell/Policy': 'full', 'PathRead': '/'},
        'second': {'Shell/Policy': 'disabled'},
        'bad': {'Shell/Policy': 'invalid'},
    })
    notify = AsyncMock()
    deps = HarnessDeps(settings=settings, cwd_default=Path(tmp_path), toolsets_classes=[Shell], _config_update=notify)
    runtime = SimpleNamespace(deps=deps)
    source = SimpleNamespace(get_runtime=lambda session: runtime)
    commands = CommandsProvider(source, Harness.Commands)

    async def run(names):
        request = SlashCommandRequest(name='profile', argument=names, raw_prompt=f'/profile {names}',
                                      session=object(), agent=SimpleNamespace())
        return await commands.handle_command(request)

    assert 'first' in (await run('')).text
    result = await run('first second')
    assert deps.options.id['Shell/Policy'].value == 'disabled', result.text
    assert deps.options.id['PathRead'].current_value == '/'
    await run('first unknown')
    notify.assert_awaited_once()
    deps.set_config_value('PathRead', '.')
    await run('first bad')
    assert deps.options.id['Shell/Policy'].value == 'disabled'
    assert deps.options.id['PathRead'].current_value == '/'
    assert notify.await_count == 2


@pytest.mark.asyncio
async def test_startup_profile_after_discovery(tmp_path):
    runtime = harness(Path(tmp_path))
    runtime.session.config_values = {'PathRead': '.'}
    runtime.settings = Settings(_cli_parse_args=False, profiles={'default': {
        'model': 'demo:late', 'Shell/AdversaryModel': 'demo:first', 'PathRead': '/',
    }})
    first = SimpleNamespace(model_id='demo:first', override=TestModel())
    late = SimpleNamespace(model_id='demo:late', override=TestModel())

    async def discover(deps):
        deps.models.append(late)
        deps.on_models_changed()

    runtime.models = ilist([first])
    runtime.providers = ilist([SimpleNamespace(name='demo', startup=discover, thinking_option=lambda name: None)])
    await runtime.provider_startup
    assert runtime.models.current is late
    assert runtime.agent.model is late.override
    assert runtime.deps.options.id['Shell/AdversaryModel'].value == 'demo:first'
    assert runtime.deps.options.id['PathRead'].current_value == '.'


@pytest.mark.asyncio
@pytest.mark.parametrize('invalid', [{'Missing': 'x'}, {'Shell/Policy': 'invalid'}, {'model': 'missing'}])
async def test_invalid_default_does_not_block_startup(tmp_path, invalid):
    runtime = harness(Path(tmp_path))
    runtime.session.config_values = {'PathRead': '/'}
    runtime.settings = Settings(_cli_parse_args=False, profiles={'default': {'PathWrite': '/', **invalid}})
    runtime.providers = ilist()
    await runtime.provider_startup
    assert runtime.deps.options.id['PathWrite'].current_value == '/'
    assert runtime.deps.options.id['PathRead'].current_value == '/'
