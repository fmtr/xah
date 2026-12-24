import asyncio
import sys
from functools import cached_property

import pytest
from corio import Path, dm
from corio.iterator import ilist
from pydantic_ai import ModelRetry
from pydantic_ai.messages import UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah.class_collections import classes
from xah.harness.base import Harness
from xah.harness.deps import HarnessAgentDeps
from xah.models import CatalogueModel
from xah.harness.controller.status import Status
from xah.toolsets.fs.permissions import Permissions


class Total(dm.Base):
    value: int


class CountingHarness(Harness):
    @classes
    def Instructions(cls):
        return []

    @classes
    def Toolsets(cls):
        return []

    @classes
    def Providers(cls):
        return []

    @cached_property
    def output(self):
        return Total

    @staticmethod
    async def respond(messages, info):
        numbers = [
            int(part.content)
            for message in messages
            for part in message.parts
            if isinstance(part, UserPromptPart) and part.content.isdecimal()
        ]
        tool, = info.output_tools
        output = Total(value=sum(numbers))
        yield {0: DeltaToolCall(name=tool.name, json_args=output.model_dump_json())}

    @cached_property
    def models(self):
        model = CatalogueModel(model_id='test:sum', name='Sum', override=FunctionModel(stream_function=self.respond))
        return ilist([model])


@pytest.fixture
def parent(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])
    return HarnessAgentDeps(cwd_default=Path(tmp_path))


@pytest.mark.asyncio
async def test_spawn_inherits_selected_catalogue_id(parent):
    class MultipleModels(CountingHarness):
        @cached_property
        def models(self):
            models = super().models
            other = FunctionModel(stream_function=self.respond)
            models.append(CatalogueModel(model_id='other:sum', name='Other', override=other))
            return models

    source = await MultipleModels.spawn(parent)
    deps = source.harness.agent_source[0].deps
    deps.select_model(deps.models.model_id['other:sum'])
    child = await MultipleModels.spawn(deps)
    session = child.harness.agent_source[0]
    assert session.models.current.model_id == 'other:sum'
    assert session.agent.model is session.models.current.override
    assert session.agent.model is not deps.model
    await child.close()

    with pytest.raises(ValueError, match='other:sum'):
        await CountingHarness.spawn(deps)
    await source.close()


def test_in_process_acp_retains_structured_turns(parent):
    async def run():
        child = await CountingHarness.spawn(parent)
        notifications = []
        child.notify = notifications.append
        for number in ('7', '5'):
            turn = child.send(number)
            assert child.status == Status.RUNNING
            await child.worker
            assert turn.status == Status.COMPLETED
            assert isinstance(turn.output, Total)
        await child.close()
        assert child.status == Status.CLOSED
        assert notifications == child.turns
        assert [turn.output for turn in child.turns] == [Total(value=7), Total(value=12)]

    asyncio.run(run())


def test_cancel_before_start_and_reuse(parent):
    async def run():
        child = await CountingHarness.spawn(parent)
        cancelled = child.send('10')
        with pytest.raises(ValueError):
            child.send('99')
        await child.cancel()
        assert cancelled.status == Status.CANCELLED
        assert cancelled.output is None
        next_turn = child.send('3')
        await child.worker
        assert next_turn.output == Total(value=3)
        await child.close()

    asyncio.run(run())


def test_parent_grants(parent):
    cwd = parent.cwd_default
    folder = cwd / 'nested'
    folder.mkdir()
    (cwd / 'link').symlink_to(cwd.parent)
    for path in (Path('..'), cwd.parent, Path('link')):
        for key in ('read', 'write'):
            with pytest.raises(ValueError):
                asyncio.run(CountingHarness.spawn(parent, **{key: path}))

    async def run():
        child = await CountingHarness.spawn(parent, read=Path('nested'))
        deps = child.harness.agent_source[0].deps
        assert deps.options.name['PathRead'].value == folder
        assert deps.options.name['PathWrite'].value == cwd
        with pytest.raises(ModelRetry):
            await child.configure({'PathRead': '/'})
        with pytest.raises(ValueError):
            Permissions(Permissions.Read).resolve(deps, cwd)
        parent.options.name['PathWrite'].current_value = 'nested'
        with pytest.raises(ValueError):
            Permissions(Permissions.Write).resolve(deps, cwd / 'outside')
        await child.close()

    asyncio.run(run())
