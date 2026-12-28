import asyncio

import pytest

from xah.toolsets.fs.read import Read
from xah.toolsets.fs.toolset import Files
from xah.toolsets.utils.toolset import Utils
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.kernel import Kernel
from xah.toolsets.web.request import Response
from xah.toolsets.web.toolset import Web


@pytest.mark.asyncio
async def test_cancel_stops_loop_and_next_cell_works():
    kernel = Kernel(Catalog([Files, Utils]))
    calls = []

    async def cancel(name, args):
        calls.append(name)
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await kernel.execute('for i in range(3): tool.files.read("note")', cancel)
    assert calls == ['files.read']
    notice, result = (await kernel.execute('6 * 7', cancel)).rsplit('\n', 1)
    assert notice and result == '42'
    await kernel.aclose()


@pytest.mark.asyncio
async def test_cancel_in_flight_web_request_then_replay_source_scan():
    code = (
        "def srcz(p): return tool.web.request(url='https://raw.githubusercontent.com/zed-industries/zed/main/crates/'"
        "+p,include_headers=False).body\n"
        "az=srcz('acp_thread/src/acp_thread.rs');print(len(az),az[:80]);"
        "print([(i+1,l.strip()) for i,l in enumerate(az.splitlines()) if 'raw_input' in l][:22])"
    )
    kernel = Kernel(Catalog([Web]))
    started = asyncio.Event()
    calls = []
    body = '    let value = 42;\n' * 8000 + '    raw_input\n' * 24

    async def request(name, args):
        calls.append((name, args))
        if len(calls) == 1:
            started.set()
            await asyncio.Future()
        return Response(status_code=200, headers={}, body=body)

    try:
        task = asyncio.create_task(kernel.execute(code, request))
        await asyncio.wait_for(started.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        notice, result = (await kernel.execute(code, request)).split('\n', 1)
        assert notice
        matches = [(i, 'raw_input') for i in range(8001, 8023)]
        assert result == f'{len(body)} {body[:80]}\n{matches}'
        assert await kernel.execute('len(az)', request) == str(len(body))
        assert len(calls) == 2
        assert calls[0] == calls[1]
        name, args = calls[0]
        assert name == 'web.request'
        assert args['url'].endswith('/crates/acp_thread/src/acp_thread.rs')
        assert args['include_headers'] is False
    finally:
        await kernel.aclose()
