import asyncio
import sys
from functools import cached_property
from types import SimpleNamespace

import pytest
from corio import Path
from corio.iterator import ilist
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.models.test import TestModel
from pydantic_core import from_json

from xah.class_collections import classes
from xah.harness.deps import HarnessDeps
from xah.models import CatalogueModel
from xah.toolsets.audition.status import Status
from xah.toolsets.kb.db import WebPage
from xah.toolsets.subagent.send import Send
from xah.toolsets.subagent.toolset import Subagent
from xah.toolsets.web.base import FetchResult, WebTool
from xah.toolsets.web.research import Depth, HarnessResearch, Research, ResearchOutput
from xah.toolsets.web.toolset import Web


@pytest.mark.asyncio
async def test_indexing_finishes_before_background_notification(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])
    model = TestModel(call_tools=[], custom_output_args=dict(urls=['https://example.org'], desc='sample'))
    entry = CatalogueModel.from_model(model)

    class Researcher(HarnessResearch):
        @classes
        def Providers(cls):
            return []

        @cached_property
        def models(self):
            return ilist([entry])

    from xah.toolsets.utils.toolset import Utils

    deps = HarnessDeps(cwd_default=Path(tmp_path), models=ilist([entry]), model=model, toolsets_classes=[Web, Subagent, Utils])
    registry = deps.toolsets.all.cls[Subagent]
    ctx = RunContext(deps=deps, model=model, usage=RunUsage(), tool_call_id='initial')
    history = ilist()
    kb = SimpleNamespace(history=history, client=object())
    started = asyncio.Event()
    release = asyncio.Event()
    notices = []

    async def fetch(self, urls):
        yield FetchResult(url=urls[0], title='sample', text='sample')

    async def build(*, data, client):
        assert client is kb.client
        started.set()
        await release.wait()

    monkeypatch.setattr(Research, 'Harness', Researcher)
    monkeypatch.setattr(Research, 'knowledgebase', kb)
    monkeypatch.setattr(Research, 'feedback', lambda self, message: notices.append(message))
    monkeypatch.setattr(WebTool, 'fetch', fetch)
    monkeypatch.setattr(WebPage, 'build', build)
    research = Research(ctx=ctx, toolset=deps.toolsets.all.cls[Web], depth=Depth.THOROUGH, prompt='first', wait=0)
    response = from_json(await research.run())
    agent = registry.agents.id[response['id']]
    async with asyncio.timeout(5):
        await started.wait()
    assert agent.status == Status.RUNNING
    assert agent.turns[0].output is None
    assert not notices
    release.set()
    await agent.worker
    assert isinstance(agent.turns[0].output, ResearchOutput)
    assert len(notices) == 1
    assert agent.turns[0].output.collection_id == research.collection_id
    reply = await Send(ctx=ctx, toolset=registry, id=agent.id, message='second').run()
    assert from_json(reply)['output']['collection_id'] == research.collection_id
    assert len(history) == 1
    assert history.id[research.collection_id].model_dump() == dict(id=research.collection_id, desc='sample')
    assert [turn.message for turn in agent.turns] == [research.agent_request, 'second']
    await registry.close_session()
