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
from xah.toolsets.repl.catalog import Files, Utils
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


def test_hidden_namespace_tools_still_resolve_for_dispatch():
    toolsets = code_harness().deps.toolsets

    assert toolsets.for_tool('files.read') is toolsets.all.name[Files.name]
    assert toolsets.for_tool('files.search') is toolsets.all.name[Files.name]
    assert toolsets.for_tool('utils.time') is toolsets.all.name[Utils.name]


def test_repl_receives_the_session():
    runtime = code_harness()

    assert runtime.deps.toolsets.all.name[Repl.name].session is runtime.session


def test_read_line_resolves_for_dispatch():
    toolsets = code_harness().deps.toolsets

    assert toolsets.for_tool('files.read_line') is toolsets.all.name[Files.name]


def test_kernel_and_dispatch_share_the_configured_catalogue():
    runtime = code_harness()
    repl = runtime.deps.toolsets.all.name[Repl.name]

    assert repl.catalog is runtime.catalog
    assert sorted(runtime.catalog.names.values()) == [
        'files.read', 'files.read_line', 'files.search', 'utils.time',
    ]
    assert runtime.catalog.parameters['files.read_line'] == {'path', 'line_number', 'offset', 'limit'}
