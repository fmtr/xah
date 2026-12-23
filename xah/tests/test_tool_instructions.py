import pytest
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.messages import InstructionPart

from xah.class_collections import classes
from xah.toolsets.web.research import HarnessResearch, Research
from xah.toolsets.web.toolset import Web


@pytest.mark.asyncio
async def test_tool_instructions_follow_registration():
    class Investigation(Research):
        pass

    class Catalogue(Web):
        @classes
        def Tools(cls):
            return [Investigation]

        async def get_instructions(self, ctx):
            return [InstructionPart(content='catalogue'), *await super().get_instructions(ctx)]

    ctx = RunContext(deps=None, model=None, usage=RunUsage())
    catalogue = Catalogue()
    general, specific = await catalogue.get_instructions(ctx)
    assert general.content == 'catalogue'
    assert catalogue.get_name(Investigation) in specific.content
    search_only, _ = HarnessResearch.Toolsets
    assert await search_only().get_instructions(ctx) == []
