from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from pydantic_ai import RunContext, ToolFailed
from pydantic_ai.usage import RunUsage
from tavily import AsyncTavilyClient

from corio import https
from xah.toolsets.web.base import FetchResult
from xah.toolsets.web.fetch import Fetch
from xah.toolsets.web.research import HarnessResearch, Research
from xah.toolsets.web.request import Method, Request, Response
from xah.toolsets.web.search import Search
from xah.toolsets.web.toolset import Web
from xah.toolsets.web.websocket import WebSocket
from xah.toolsets.web.websocket_send import WebSocketSend


@pytest.fixture
def web():
    toolset = Web()
    toolset.client = AsyncMock()
    ctx = RunContext(deps=SimpleNamespace(), model=None, usage=RunUsage())
    return toolset, ctx


@pytest.mark.asyncio
async def test_fetch_url_returns_normalized_readable_markdown(web, monkeypatch):
    toolset, ctx = web
    result = SimpleNamespace(
        success=True,
        status_code=200,
        html="<html><body>visible</body></html>",
        error_message=None,
        markdown=SimpleNamespace(
            fit_markdown="Readable\n\n\ntext",
            raw_markdown="Raw markdown",
        ),
        metadata={"title": "Example page"},
    )
    crawler = SimpleNamespace(arun=AsyncMock(return_value=result))
    fetch = Fetch(ctx=ctx, toolset=toolset, urls=["https://example.test"])
    monkeypatch.setattr("xah.toolsets.web.base.is_blocked", lambda *_: (False, None))

    fetched = await fetch.fetch_url(crawler, "https://example.test")

    assert fetched == FetchResult(
        url="https://example.test",
        title="Example page",
        text="Readable\n\ntext",
    )
    crawler.arun.assert_awaited_once_with(
        "https://example.test",
        config=fetch.config,
    )


def test_web_provides_tavily_client():
    assert isinstance(Web().client, AsyncTavilyClient)


def test_web_exposes_fetch_research_request_and_websocket_tools():
    assert Web.Tools == [Fetch, Research, Request, WebSocket, WebSocketSend]


def test_request_methods_preserve_uppercase_values():
    assert [method.value for method in Method] == [
        "DELETE",
        "GET",
        "HEAD",
        "OPTIONS",
        "PATCH",
        "POST",
        "PUT",
    ]


@pytest.mark.asyncio
async def test_request_uses_http_defaults(web):
    toolset, ctx = web
    response = MagicMock(status_code=200, text='{"ok": true}')
    response.headers = {"content-type": "application/json"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    with patch("corio.https.AsyncClient", return_value=client):
        result = await Request(
            ctx=ctx,
            toolset=toolset,
            url="https://example.test/api",
        ).run()

    assert result == Response(
        status_code=200,
        headers={"content-type": "application/json"},
        body={"ok": True},
    )
    client.request.assert_awaited_once_with(
        method=Method.GET,
        url="https://example.test/api",
        headers={},
        content=None,
        params={},
        follow_redirects=True,
    )


@pytest.mark.asyncio
async def test_request_serializes_json_body_and_can_hide_headers(web):
    toolset, ctx = web
    response = MagicMock(status_code=201, text='{"created": true}')
    response.headers = {"Content-Type": "application/json; charset=utf-8", "X-Trace": "hidden"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    with patch("corio.https.AsyncClient", return_value=client):
        result = await Request(
            ctx=ctx,
            toolset=toolset,
            url="https://example.test/api",
            method=Method.POST,
            headers={"Content-Type": "application/json"},
            body={"name": "Ada"},
            include_headers=False,
        ).run()

    assert result == Response(status_code=201, headers={}, body={"created": True})
    client.request.assert_awaited_once_with(
        method=Method.POST,
        url="https://example.test/api",
        headers={"Content-Type": "application/json"},
        content='{"name": "Ada"}',
        params={},
        follow_redirects=True,
    )


@pytest.mark.asyncio
async def test_request_serializes_form_body_from_content_type(web):
    toolset, ctx = web
    response = MagicMock(status_code=200, text="ok")
    response.headers = {"content-type": "text/plain"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    with patch("corio.https.AsyncClient", return_value=client):
        await Request(
            ctx=ctx,
            toolset=toolset,
            url="https://example.test/form",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body={"name": "Ada Lovelace", "active": "true"},
        ).run()

    client.request.assert_awaited_once_with(
        method=Method.GET,
        url="https://example.test/form",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        content="name=Ada+Lovelace&active=true",
        params={},
        follow_redirects=True,
    )


@pytest.mark.asyncio
async def test_request_accepts_json_array_response(web):
    toolset, ctx = web
    response = MagicMock(status_code=200, text='[{"name": "default.nix"}]')
    response.headers = {"content-type": "application/json"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    with patch("corio.https.AsyncClient", return_value=client):
        result = await Request(
            ctx=ctx,
            toolset=toolset,
            url="https://api.github.com/repos/NixOS/nixpkgs/contents/pkgs/applications/networking/browsers/brave",
        ).run()

    assert result == Response(
        status_code=200,
        headers={"content-type": "application/json"},
        body=[{"name": "default.nix"}],
    )


@pytest.mark.asyncio
async def test_request_accepts_empty_json_response_body(web):
    toolset, ctx = web
    response = MagicMock(status_code=200, text="")
    response.headers = {"content-type": "application/json"}
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.return_value = response

    with patch("corio.https.AsyncClient", return_value=client):
        result = await Request(
            ctx=ctx,
            toolset=toolset,
            url="https://example.test/api",
            method=Method.HEAD,
        ).run()

    assert result == Response(
        status_code=200,
        headers={"content-type": "application/json"},
        body="",
    )


@pytest.mark.parametrize(
    "body",
    [
        [{"name": "default.nix"}],
        {"name": "default.nix"},
        "plain text",
        42,
        3.14,
        True,
        None,
    ],
)
def test_response_accepts_json_value_types(body):
    assert Response(status_code=200, headers={}, body=body).body == body


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [TimeoutError(), httpx.ReadTimeout("")])
async def test_request_reports_empty_timeout_details(web, error):
    toolset, ctx = web
    request = Request(ctx=ctx, toolset=toolset, url="https://example.test", method=Method.POST, timeout=2.5)
    with patch("corio.https.AsyncClient") as client:
        client.return_value.__aenter__.return_value.request.side_effect = error
        with pytest.raises(ToolFailed) as failure:
            await request.run()

    message = str(failure.value)
    assert type(error).__name__ in message
    assert request.method in message
    assert f"{request.timeout:g}s" in message
    assert failure.value.__cause__ is error


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("options", "attempts"),
    [({}, 1), ({"retries": 2, "timeout": 2.5}, 3), ({"method": Method.POST, "retries": 2}, 1)],
)
async def test_request_retry_budget(web, options, attempts):
    toolset, ctx = web
    request = Request(ctx=ctx, toolset=toolset, url="https://example.test", **options)
    with patch.object(httpx.AsyncHTTPTransport, "handle_async_request") as send, patch("httpx_retries.Retry.asleep"):
        send.side_effect = httpx.ConnectError("offline")
        with pytest.raises(ToolFailed, match="offline"):
            await request.run()

    assert send.await_count == attempts
    expected_timeout = options.get("timeout", https.AsyncClient.TIMEOUT)
    for attempt in send.await_args_list:
        assert attempt.args[0].extensions["timeout"]["read"] == expected_timeout


@pytest.mark.asyncio
async def test_request_reports_failures(web):
    toolset, ctx = web
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.request.side_effect = OSError("connection failed")

    with patch("corio.https.AsyncClient", return_value=client):
        with pytest.raises(ToolFailed, match="connection failed"):
            await Request(ctx=ctx, toolset=toolset, url="https://example.test").run()


@pytest.mark.asyncio
async def test_fetch_returns_all_url_failures(web, monkeypatch):
    toolset, ctx = web

    async def fetch(self, urls):
        for url in urls:
            yield FetchResult(url=url, error="The request timed out.")

    monkeypatch.setattr(Fetch, "fetch", fetch)

    results = await Fetch(
        ctx=ctx,
        toolset=toolset,
        urls=["https://example.test"],
    ).run()

    assert results.results == [
        FetchResult(url="https://example.test", error="The request timed out.")
    ]


@pytest.mark.asyncio
async def test_fetch_returns_successes_and_failures_together(web, monkeypatch):
    toolset, ctx = web

    async def fetch(self, urls):
        yield FetchResult(url=urls[0], title="Example", text="Readable text")
        yield FetchResult(url=urls[1], error="The page was blocked.")

    monkeypatch.setattr(Fetch, "fetch", fetch)

    results = await Fetch(
        ctx=ctx,
        toolset=toolset,
        urls=["https://example.test", "https://blocked.test"],
    ).run()

    assert results.results == [
        FetchResult(
            url="https://example.test",
            title="Example",
            text="Readable text",
        ),
        FetchResult(url="https://blocked.test", error="The page was blocked."),
    ]


def test_research_harness_exposes_only_search_and_compact():
    names = {tools.get_name(tool) for tools in HarnessResearch.Toolsets for tool in tools.Tools}
    assert names == {'Web-Search', 'Context-Compact'}


@pytest.mark.asyncio
async def test_search_uses_agent_friendly_defaults(web):
    toolset, ctx = web
    toolset.client.search.return_value = {"results": []}

    await Search(ctx=ctx, toolset=toolset, query="events").run()

    toolset.client.search.assert_awaited_once_with(
        query="events",
        search_depth="advanced",
        topic="general",
        max_results=5,
        include_answer="advanced",
        include_raw_content=False,
        include_images=False,
    )


@pytest.mark.asyncio
async def test_web_tools_report_search_failures(web):
    toolset, ctx = web
    toolset.client.search.side_effect = OSError("Name or service not known")

    with pytest.raises(ToolFailed, match="Name or service not known"):
        await Search(ctx=ctx, toolset=toolset, query="events").run()
