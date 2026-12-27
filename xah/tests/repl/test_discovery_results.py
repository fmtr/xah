import pytest

from xah.toolsets.fs.toolset import Files
from xah.toolsets.python.run import PythonRunOutput
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.kernel import Kernel
from xah.toolsets.shell.toolset import Shell
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.websocket_send import WebSocketSendOutput


@pytest.mark.asyncio
async def test_result_discovery_only_lists_relevant_output_models():
    async def no_calls(name, args):
        pytest.fail(f'Discovery called {name}')

    kernel = Kernel(Catalog([Shell, Terminals, Files]))
    try:
        shell = await kernel.execute('tool.shell.run.info()', no_calls)
        assert '-> ShellOutput' in shell
        assert 'terminal: Terminal' in shell
        assert 'Terminal properties:' in shell
        assert 'TerminalOutput' not in shell
        assert PythonRunOutput.__name__ not in shell
        assert WebSocketSendOutput.__name__ not in shell

        statuses = await kernel.execute('tool.terminals.status.info()', no_calls)
        assert '-> StatusOutput | TerminalStatuses' in statuses
        assert 'TerminalStatuses fields: terminals:' in statuses
        assert 'ShellOutput' not in statuses

        search = await kernel.execute('tool.files.search.info()', no_calls)
        assert 'SearchFilesOutput fields:' in search
        assert 'SearchContentOutput fields:' in search
    finally:
        await kernel.aclose()
