import asyncio
from unittest.mock import AsyncMock

from corio.iterator import ilist
from pydantic_ai import RunContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage
from xah.harness.deps import HarnessDeps
from xah.models import CatalogueModel
from xah.toolsets.web.option import ResearchModel
from xah.toolsets.web.research import Depth, Research
from xah.toolsets.web.toolset import Web


def test_catalogue_refresh_preserves_valid_pin_and_resets_missing_model():
    main = CatalogueModel.from_model(TestModel())
    extra = CatalogueModel(model_id='sample:extra', name='extra', override=TestModel())
    deps = HarnessDeps(models=ilist([main]), model=main.override, toolsets_classes=[Web])
    web = deps.toolsets.all.cls[Web]
    option = web.options.cls[ResearchModel]
    assert [choice.value for choice in option.options] == ['default', main.model_id]

    class Provider:
        name = 'sample'
        discover = AsyncMock(return_value=['extra'])

        def build(self, name):
            return extra

    provider = Provider()
    asyncio.run(deps.refresh_models(provider))
    assert option.options[-1].value == extra.model_id
    deps.set_config_value(option.id, extra.model_id)
    ctx = RunContext(deps=deps, model=deps.model, usage=RunUsage())
    research = Research(ctx=ctx, toolset=web, depth=Depth.QUICK, prompt='lookup')
    assert research.harness.model is extra.override
    assert deps.model is main.override
    choices = option.options
    assert deps.options.id[option.id] is option
    assert option.options is choices
    asyncio.run(deps.refresh_models(provider))
    assert option.value == extra.model_id
    provider.discover.return_value = []
    asyncio.run(deps.refresh_models(provider))
    assert option.value == 'default'
    research = Research(ctx=ctx, toolset=web, depth=Depth.QUICK, prompt='lookup')
    assert research.harness.model is main.override
