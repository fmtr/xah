from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.usage import RunUsage

from xah.settings import Settings
from xah.toolsets.ha.api import Api
from xah.toolsets.ha.settings import HomeAssistant
from xah.toolsets.ha.toolset import HomeAssistant as HomeAssistantToolset


@pytest.fixture
def api():
    settings = Settings(_cli_parse_args=False, ha=HomeAssistant(
        url="http://homeassistant.local:8123",
        token="test-token",
    ))
    ctx = RunContext(
        deps=SimpleNamespace(settings=settings),
        model=None,
        usage=RunUsage(),
    )
    toolset = HomeAssistantToolset()
    return Api(ctx=ctx, toolset=toolset, endpoint="/api/states")


@pytest.mark.asyncio
async def test_home_assistant_api_rejects_absolute_endpoint_without_sending_request(api):
    api.endpoint = "https://homeassistant.local/api/states"
    client = AsyncMock()

    with patch("corio.https.AsyncClient", return_value=client) as client_factory:
        with pytest.raises(ModelRetry):
            await api.run()

    client_factory.assert_not_called()
    client.request.assert_not_awaited()


def test_settings_include_home_assistant():
    settings = Settings(_cli_parse_args=False)

    assert isinstance(settings.ha, HomeAssistant)


@pytest.mark.asyncio
async def test_home_assistant_api_uses_configured_url_and_headers(api):
    response = MagicMock(status_code=200, text='{"state": "on"}')
    response.headers = {"content-type": "application/json"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    with patch("corio.https.AsyncClient", return_value=client) as client_factory:
        result = await api.run()

    client_factory.assert_called_once_with(timeout=10.0, retries=0)

    assert result.body == {"state": "on"}
    assert result.headers == {}
    client.request.assert_awaited_once_with(
        method="GET",
        url="http://homeassistant.local:8123/api/states",
        headers={
            "Authorization": "Bearer test-token",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        content=None,
        params={},
        follow_redirects=True,
    )
