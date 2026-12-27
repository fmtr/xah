import pytest

from xah.class_collections import classes
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.kernel import Kernel
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.research import HarnessResearch, Research
from xah.toolsets.web.toolset import Web


@pytest.mark.asyncio
async def test_usage_follows_registration_in_code_mode():
    class Investigation(Research):
        pass

    class Catalogue(Web):
        @classes
        def Tools(cls):
            return [Investigation]

    class Processes(Terminals):
        pass

    search_only, _ = HarnessResearch.Toolsets
    kernel = Kernel(Catalog([Processes, Catalogue, search_only]))
    try:
        group = await kernel.execute('print(tool.processes.info())', None)
        assert f'tool.{Processes.get_name(Status)}' in group
        assert Processes.usage in group
        guidance = Investigation.usage(Catalogue)
        assert Catalogue.get_name(Investigation) in guidance
        for code in ['tool.catalogue.info()', 'tool.catalogue.investigation.info()']:
            assert guidance in await kernel.execute(f'print({code})', None)
        assert Research.usage(Web) not in await kernel.execute('print(tool.web.info())', None)
    finally:
        await kernel.aclose()
