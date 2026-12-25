import asyncio

import pytest
from pydantic_ai import RunContext, RunUsage

from xah.harness.deps import HarnessAgentDeps
from xah.toolsets.utils.sleep import Sleep
from xah.toolsets.utils.toolset import Utils


@pytest.fixture
def ctx():
    return RunContext(deps=HarnessAgentDeps(), model=None, usage=RunUsage())


@pytest.mark.asyncio
async def test_sleep_wakes_for_feedback(ctx):
    sleep = Sleep(ctx=ctx, toolset=Utils(), seconds=60)
    async with asyncio.timeout(2):
        waiting = asyncio.create_task(sleep.run())
        await asyncio.sleep(0)
        assert not waiting.done()
        Utils.feedback(ctx, 'ready')
        await waiting
        await sleep.run()
        assert len(ctx.deps.feedback) == 1

    ctx.deps.feedback.clear()
    start = asyncio.get_running_loop().time()
    await Sleep(ctx=ctx, toolset=Utils(), seconds=0.05).run()
    assert asyncio.get_running_loop().time() - start >= 0.045


@pytest.mark.asyncio
async def test_sleep_propagates_cancel(ctx):
    sleep = Sleep(ctx=ctx, toolset=Utils(), seconds=60)
    waiting = asyncio.create_task(sleep.run())
    await asyncio.sleep(0)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting


def test_sleep_rejects_negative_durations(ctx):
    with pytest.raises(ValueError):
        Sleep(ctx=ctx, toolset=Utils(), seconds=-0.1)
