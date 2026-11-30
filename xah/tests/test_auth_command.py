from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from corio.iterator import ilist
from pydantic_settings import CliSubCommand

from xah.commands.base import CommandsProvider
from xah.commands.providers import Auth, ProviderCommand


class Sample(ProviderCommand):
    auth: CliSubCommand[Auth]


@pytest.mark.asyncio
@pytest.mark.parametrize(('argument', 'starts', 'checks'), [
    ('auth', 1, 0), ('auth login', 1, 0), ('auth status', 0, 1),
    ('auth unknown', 0, 0), ('--help', 0, 0),
])
async def test_auth_command_dispatch(argument, starts, checks):
    flow = SimpleNamespace(start=AsyncMock(return_value='link'), status=AsyncMock(return_value='state'))
    auth = SimpleNamespace(auth_flow=flow, on_connected=AsyncMock())
    owner = SimpleNamespace(name='sample', Auth=auth)
    deps = SimpleNamespace(providers=ilist([owner]))
    runtime = SimpleNamespace(deps=deps)
    source = SimpleNamespace(get_runtime=lambda _: runtime)
    commands = CommandsProvider(source, [Sample])
    request = SimpleNamespace(name='sample', argument=argument, session=None)
    await commands.handle_command(request)
    assert flow.start.await_count == starts
    assert flow.status.await_count == checks
