import asyncio
import sys

import pytest
from corio import Path
from pydantic_ai import ModelRetry, RunContext, RunUsage
from pydantic_core import from_json

from xah.harness.deps import HarnessAgentDeps
from xah.tests.test_acp_structured import CountingHarness
from corio.hash import get_hash_readable
from pydantic import ValidationError
from xah.toolsets.subagent.close import Close
from xah.toolsets.subagent.inspect import Inspect
from xah.toolsets.subagent.result import Result
from xah.toolsets.subagent.send import Send
from xah.toolsets.subagent.start import Start
from xah.toolsets.subagent.status import Status
from xah.toolsets.subagent.toolset import Subagent


def test_read_grant_validation(tmp_path):
    root = Path(tmp_path)
    (root / 'data').mkdir()
    deps = HarnessAgentDeps(cwd_default=root, toolsets_classes=[Subagent])
    deps.options.name['PathRead'].current_value = 'data'
    ctx = RunContext(deps=deps, model=None, usage=RunUsage())
    args = dict(ctx=ctx, toolset=deps.toolsets.all.name['Subagent'])
    assert Start(**args).read is None
    assert Start(**args, read='data').read == root / 'data'
    with pytest.raises(ValidationError):
        Start(**args, read='.')


def test_background_and_followup(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])
    monkeypatch.setattr(Start, 'Harness', CountingHarness)
    notifications = []
    monkeypatch.setattr(Start, 'feedback', lambda self, message: notifications.append(message))
    from xah.toolsets.utils.toolset import Utils

    deps = HarnessAgentDeps(cwd_default=Path(tmp_path), toolsets_classes=[Subagent, Utils])
    utils = deps.toolsets.all.cls[Utils]
    utils.activated = False
    ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='sample-call')
    registry = deps.toolsets.all.name['Subagent']

    async def run():
        start = Start(ctx=ctx, toolset=registry, prompt='7', wait=0)
        response = from_json(await start.run())
        assert utils.activated
        key = response['id']
        args = dict(ctx=ctx, toolset=registry, id=key)
        assert key == get_hash_readable(ctx.tool_call_id, length=4)
        agent = registry.agents.id[key]
        await agent.worker
        assert len(notifications) == 1
        assert key in notifications[0]
        reply = await Send(**args, message='5').run()
        assert from_json(reply)['output'] == {'value': 12}
        assert from_json(await Result(**args, turn=1).run())['output'] == {'value': 7}
        assert from_json(await Inspect(**args).run())['total'] == 2
        assert len(notifications) == 1
        await Close(**args).run()
        assert not from_json(await Status(ctx=ctx, toolset=registry).run())
        with pytest.raises(ModelRetry):
            await Result(**args).run()

    asyncio.run(run())
