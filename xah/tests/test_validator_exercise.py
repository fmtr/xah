import pytest
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import RunUsage

from xah.examples.m02.e06_validators import CheckedHarness
from xah.harness.deps import HarnessDeps


@pytest.mark.asyncio
async def test_blank_name_rejected_before_lookup():
    deps = HarnessDeps(toolsets_classes=CheckedHarness.Toolsets)
    group, = deps.toolsets.all
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage())
    definition = ToolDefinition(name='checked_facts.checked_age')
    with pytest.raises(ModelRetry):
        await group.validate(ctx, definition, {'user': ' '})
    result = await group.validate(ctx, definition, {'user': 'Sample Two'})
    assert not result.abort
    assert not result.messages.warnings
    with pytest.raises(ModelRetry):
        await group.validate(ctx, definition, {'user': '817'})
    warned = await group.validate(ctx, definition, {'user': ' Sample Three '})
    assert warned.messages.warnings and not warned.approval
    gated = await group.validate(ctx, definition, {'user': '*'})
    assert gated.approval and gated.messages.approval and gated.messages.decline
