import asyncio

import pytest

from xah.toolsets.repl.catalog import Catalog, Files, Utils
from xah.toolsets.repl.kernel import Kernel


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
