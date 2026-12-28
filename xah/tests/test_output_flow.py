from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from acp.schema import ToolCallProgress, ToolCallStart
from corio import Path
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.models.test import TestModel

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.options.base import Policies, Policy
from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.base.input import Input
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.fs.toolset import Files


class ExampleOutput(Output):
    value: str


class ExampleTool(Tool, Input):
    async def run(self) -> ExampleOutput:
        return ExampleOutput(value='sample')


class HookedTool(ExampleTool):
    async def on_run(self) -> ExampleOutput:
        return ExampleOutput(value='hook')


class BrokenProjectionInput(Input):
    @property
    def projection(self):
        raise RuntimeError('projection failed')


class BrokenProjectionTool(Tool, BrokenProjectionInput):
    async def run(self) -> str:
        return 'unused'


class BrokenProjectionOutput(ExampleOutput):
    @property
    def projection(self):
        raise RuntimeError('output projection failed')


class ExampleToolset(Toolset):
    @classes
    def Tools(cls):
        return [ExampleTool, HookedTool, BrokenProjectionTool]


@pytest.mark.asyncio
@pytest.mark.parametrize('cls,expected', [(ExampleTool, 'sample'), (HookedTool, 'hook')])
async def test_toolset_returns_on_run_model(cls, expected):
    deps = SimpleNamespace(settings=SimpleNamespace(is_stacktrace_private_default=True))
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage(), tool_call_id='call-1')
    toolset = ExampleToolset()
    name = toolset.get_name(cls)
    tool = (await toolset.get_tools(ctx))[name]
    result = await toolset.call_tool(name, {}, ctx, tool)
    assert isinstance(result, ExampleOutput)
    assert result.model_dump() == {'value': expected}
    assert 'call_id' not in ExampleOutput.model_json_schema()['properties']
    projection = toolset.project_progress(
        name, raw_input={}, raw_output=result, serialized_output='', status='completed',
    )
    assert expected in projection.content[0].content.text


def test_projection_errors_preserve_call_and_status():
    name = ExampleToolset.get_name(BrokenProjectionTool)
    start = ExampleToolset.project_start(name, raw_input={})
    assert name in start.content[0].content.text
    assert 'RuntimeError: projection failed' in start.content[0].content.text
    progress = ExampleToolset.project_progress(
        name, raw_input={}, raw_output=BrokenProjectionOutput(value='result'),
        serialized_output='', status='completed',
    )
    assert progress.status == 'completed'
    assert name in progress.content[0].content.text
    assert 'RuntimeError: output projection failed' in progress.content[0].content.text


def test_invalid_input_projection_is_not_replaced_by_progress_validation():
    args = {'path': 'broken.py'}
    start = Files.project_start('files.patch', raw_input=args)
    progress = Files.project_progress(
        'files.patch', raw_input=args, raw_output=ExampleOutput(value='unused'),
        serialized_output='', status='failed',
    )
    assert 'broken.py' in start.content[0].content.text
    assert progress is None


@pytest.mark.asyncio
async def test_acp_patch_projects_input_diff_and_changed_file(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['xah'])
    session = SimpleNamespace(cwd=Path(tmp_path), session_id='test', emit_update=AsyncMock())
    harness = HarnessAcp(session=session, usage_reporters=UsageReporterRegistry())
    manager = harness.deps.toolsets
    manager.all.cls[Files].options.cls[Policy].current_value = Policies.FULL
    ctx = RunContext(deps=harness.deps, model=TestModel(), usage=RunUsage(), tool_call_id='cell')
    tools = await manager.combined.get_tools(ctx)
    patch = """--- /dev/null
+++ b/item.txt
@@ -0,0 +1 @@
+alpha
"""
    args = {'code': f"tool.files.patch(patch={patch!r})"}
    await manager.combined.call_tool('execute', args, ctx, tools['execute'])
    assert (tmp_path / 'item.txt').read_text() == 'alpha\n'
    start, progress = [call.args[0] for call in session.emit_update.await_args_list]
    assert isinstance(start, ToolCallStart)
    assert isinstance(progress, ToolCallProgress)
    assert start.tool_call_id == progress.tool_call_id != ctx.tool_call_id
    assert patch.strip() in start.content[0].content.text
    assert [location.path for location in progress.locations] == [str(tmp_path / 'item.txt')]
    assert progress.status == 'completed'
