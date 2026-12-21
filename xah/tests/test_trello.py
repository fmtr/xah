from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.usage import RunUsage

from xah.settings import Settings
from xah.toolsets.trello.api import Api
from xah.toolsets.trello.settings import Trello
from xah.toolsets.trello.toolset import Trello as TrelloToolset


@pytest.fixture
def api():
    settings = Settings(_cli_parse_args=False, trello=Trello(
        url="https://trello.example.test/",
        key="test-key",
        token="test-token",
    ))
    ctx = RunContext(
        deps=SimpleNamespace(settings=settings),
        model=None,
        usage=RunUsage(),
    )
    toolset = TrelloToolset()
    return Api(ctx=ctx, toolset=toolset, endpoint="1/members/me")


@pytest.mark.asyncio
async def test_trello_api_rejects_absolute_endpoint_without_sending_request(api):
    api.endpoint = "https://api.trello.com/1/members/me"
    client = AsyncMock()

    with patch("corio.https.AsyncClient", return_value=client) as client_factory:
        with pytest.raises(ModelRetry):
            await api.run()

    client_factory.assert_not_called()
    client.request.assert_not_awaited()


def test_settings_default_to_public_trello_endpoint():
    assert Trello().url == 'https://api.trello.com'


@pytest.mark.asyncio
async def test_trello_api_uses_configured_url_and_credentials(api):
    response = MagicMock(status_code=200, text='{"id": "member-id"}')
    response.headers = {"content-type": "application/json"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    api.timeout = 15
    api.retries = 2
    with patch("corio.https.AsyncClient", return_value=client) as client_factory:
        result = await api.run()

    client_factory.assert_called_once_with(timeout=15, retries=2)

    assert result.body == {"id": "member-id"}
    assert result.headers == {}
    client.request.assert_awaited_once_with(
        method="GET",
        url="https://trello.example.test/1/members/me",
        headers={
            "Authorization": 'OAuth oauth_consumer_key="test-key", oauth_token="test-token"',
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        content=None,
        params={},
        follow_redirects=True,
    )
