import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from corio import Path
from pydantic_ai import RunContext, RunUsage

from xah.harness.base import HarnessAcp
from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.fs.toolset import Files


@pytest.fixture
def harness(tmp_path):
    session = SimpleNamespace(cwd=Path(tmp_path), session_id='test-session')
    runtime = HarnessAcp(session=session, usage_reporters=UsageReporterRegistry())
    with patch.object(sys, 'argv', [sys.argv[0]]):
        runtime.settings
    return runtime


@pytest.mark.asyncio
async def test_session_close_releases_kernel(harness):
    source = harness.agent_source
    runtime = source.get_runtime(harness.session)
    kernel = runtime.deps.toolsets.repl.kernel

    async def no_calls(name, args):
        pytest.fail(name)

    assert await kernel.execute('n = 42; n', no_calls) == '42'
    await source.close_session(harness.session)
    assert kernel._session is None
    assert harness.session.session_id not in source.session_id
    await source.close_session(harness.session)


@pytest.mark.asyncio
async def test_only_execute_visible_and_all_permitted_tools_callable(harness):
    manager = harness.deps.toolsets
    ctx = RunContext(deps=harness.deps, model=None, usage=RunUsage())
    assert set(await manager.combined.get_tools(ctx)) == {'execute'}
    assert manager.repl.session is harness.session
    catalog = manager.repl.catalog
    names = {name for owner in manager.permitted for name in owner.tools}
    assert set(catalog.names.values()) == names
    assert catalog.parameters['files.patch'] == {'patch'}
    assert names.isdisjoint({'files.edit', 'files.write'})
    assert catalog.parameters['files.read_line'] == {'path', 'line_number', 'offset', 'limit'}
    assert manager.for_tool('files.read') is manager.all.cls[Files]


@pytest.mark.asyncio
async def test_nested_results_are_not_externalized(harness, tmp_path):
    files = harness.deps.toolsets.all.cls[Files]
    ctx = RunContext(deps=harness.deps, model=None, usage=RunUsage(), tool_call_id='large', tool_call_approved=True)
    tool = (await files.wrapper.get_tools(ctx))['files.read']
    text = ('x' * 200 + '\n') * 400
    (tmp_path / 'sample').write_text(text)
    result = await files.wrapper.call_tool('files.read', {'path': 'sample', 'limit': 500}, ctx, tool)
    assert result.text == text.rstrip()
