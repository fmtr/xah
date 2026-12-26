import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from corio import Path


@pytest.mark.asyncio
async def test_session_close_releases_kernel():
    harness = code_harness()
    source = harness.agent_source
    runtime = source.get_runtime(harness.session)
    repl = runtime.deps.toolsets.all.name[Repl.name]
    kernel = repl.kernel

    async def no_calls(name, args):
        pytest.fail(name)

    assert await kernel.execute('n = 42; n', no_calls) == '42'
    await source.close_session(harness.session)
    assert kernel._session is None
    assert harness.session.session_id not in source.session_id
    await source.close_session(harness.session)

from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.fs.toolset import Files
from xah.toolsets.utils.toolset import Utils
from xah.toolsets.repl.harness import CodeHarness
from xah.toolsets.repl.toolset import Repl


def code_harness(cwd=None):
    session = SimpleNamespace(
        cwd=cwd or Path.cwd(),
        session_id='test-session',
    )
    runtime = CodeHarness(
        session=session,
        usage_reporters=UsageReporterRegistry(),
    )
    with patch.object(sys, 'argv', [sys.argv[0]]):
        runtime.settings
    return runtime


def test_agent_sees_only_the_repl():
    toolsets = code_harness().deps.toolsets

    assert toolsets.is_managed
    assert [toolset.name for toolset in toolsets.agent] == [Repl.name]
    assert {toolset.name for toolset in toolsets.permitted} == {Repl.name, Files.name, Utils.name}


def test_nested_tools_resolve_for_dispatch():
    toolsets = code_harness().deps.toolsets

    assert toolsets.for_tool('Files-Read') is toolsets.all.name[Files.name]
    assert toolsets.for_tool('Files-Search') is toolsets.all.name[Files.name]
    assert toolsets.for_tool('Files-ReadLine') is toolsets.all.name[Files.name]
    assert toolsets.for_tool('Files-Edit') is toolsets.all.name[Files.name]
    assert toolsets.for_tool('Utils-Time') is toolsets.all.name[Utils.name]


def test_repl_receives_the_session():
    runtime = code_harness()

    assert runtime.deps.toolsets.all.name[Repl.name].session is runtime.session


def test_kernel_and_dispatch_share_the_configured_catalogue():
    runtime = code_harness()
    repl = runtime.deps.toolsets.all.name[Repl.name]

    assert repl.catalog is runtime.catalog
    assert sorted(runtime.catalog.names.values()) == [
        'Files-Edit', 'Files-Read', 'Files-ReadLine', 'Files-Search', 'Utils-Time',
    ]
    assert runtime.catalog.parameters['Files-ReadLine'] == {'path', 'line_number', 'offset', 'limit'}


def test_cells_address_nested_tools_by_dotted_name():
    bootstrap = code_harness().catalog.bootstrap

    for method in ('read', 'read_line', 'search', 'edit', 'time'):
        assert f'{method} = _Call' in bootstrap
    for method in ('metadata', 'write', 'move', 'mkdir', 'remove'):
        assert f'{method} = _Call' not in bootstrap


@pytest.mark.asyncio
async def test_nested_results_are_not_externalized(tmp_path):
    from pydantic_ai import RunContext, RunUsage

    runtime = code_harness(Path(tmp_path))
    files = runtime.deps.toolsets.all.name[Files.name]
    ctx = RunContext(deps=runtime.deps, model=None, usage=RunUsage(), tool_call_id='large', tool_call_approved=True)
    tool = (await files.wrapper.get_tools(ctx))['Files-Read']
    text = ('x' * 200 + '\n') * 400
    (tmp_path / 'sample').write_text(text)
    with patch.object(files, 'externalize_output', side_effect=AssertionError):
        result = await files.wrapper.call_tool('Files-Read', {'path': 'sample', 'limit': 500}, ctx, tool)
    assert result.text == text.rstrip()
