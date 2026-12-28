import asyncio
from corio.hash import get_hash_readable

import pytest
from corio import Path
from pydantic_ai import RunContext, RunUsage

from xah import Harness
from xah.options.base import Policies, Policy
from xah.harness.deps import HarnessAgentDeps
from xah.toolsets.acp.launch import Launch
from xah.toolsets.acp.toolset import Acp
from xah.toolsets.subagent.send import Send
from xah.toolsets.subagent.toolset import Subagent


@pytest.mark.asyncio
@pytest.mark.parametrize('policy, required', [
    (Policies.APPROVAL, True), (Policies.REQUESTABLE, True), (Policies.AUTO, False),
])
async def test_launch_uses_selected_policy(tmp_path, policy, required):
    deps = HarnessAgentDeps(cwd_default=Path(tmp_path), toolsets_classes=[Acp, Subagent])
    tools = deps.toolsets.all.cls[Acp]
    assert tools.options.cls[Policy].set_value(policy, deps)
    ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='launch')
    launch = Launch(ctx=ctx, toolset=tools, executable='sample')
    await launch.validate()
    assert launch.validation.approval is required


@pytest.mark.asyncio
async def test_launch(tmp_path, monkeypatch):
    assert Harness.TOOLSETS.Acp is Acp
    root = Path(tmp_path)
    monkeypatch.setenv('XAH__PATH__AGENTS_DIR', '.brief')
    (root / '.brief').mkdir()
    (root / '.brief/AGENTS.md').write_text('violet')
    template = root / 'template'
    template.mkdir()
    note = template / 'note.md'
    note.write_text('amber')
    deps = HarnessAgentDeps(cwd_default=root, toolsets_classes=[Acp, Subagent])
    registry = deps.toolsets.all.cls[Subagent]
    tools = deps.toolsets.all.cls[Acp]
    ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='launch')
    python = Path.cwd() / deps.settings.path.venv / 'bin/python'
    args = ['-m', 'xah.tests.audition_target', '--stdio']
    arguments = dict(executable=str(python), args=args, workspace_template='template')
    launch = Launch(ctx=ctx, toolset=tools, **arguments)
    await launch.validate()
    assert launch.validation.approval
    try:
        async with asyncio.timeout(30):
            result = await launch.run()
            assert result.id == get_hash_readable(ctx.tool_call_id, length=4)
            assert result.workspace == deps.agents_dir / result.id / 'workspace'
            assert (result.workspace / '.brief/AGENTS.md').read_text() == 'violet'
            assert (result.workspace / 'note.md').read_text() == 'amber'
            (result.workspace / 'note.md').write_text('ruby')
            assert note.read_text() == 'amber'
            answer = await Send(ctx=ctx, toolset=registry, id=result.id, message='one').run()
            assert answer.output == 'one'
            sent = registry.project_progress(
                registry.get_name(Send), raw_input=dict(id=result.id, message='one'), raw_output=answer,
                serialized_output=answer.serialized_text, status='completed',
            )
            assert [block.content.text for block in sent.content] == ['one', 'one']
            projection = tools.project_progress(
                tools.get_name(Launch), raw_input=arguments, raw_output=result,
                serialized_output=result.serialized_text, status='completed',
            )
            assert result.id in projection.title
            assert str(result.workspace) in projection.content[0].content.text
    finally:
        await registry.close_session()
    assert result.log.exists()
    assert 'one' in result.transcript.read_text()
