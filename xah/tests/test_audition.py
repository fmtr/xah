import asyncio

import pytest
from corio import Path, strings

from xah.toolsets.audition.toolset import Audition
from xah.toolsets.audition.controller import Controller, json_value
from xah.toolsets.audition.process import Target
from xah.toolsets.audition.status import Status, View


@pytest.mark.asyncio
async def test_remote(tmp_path):
    root = Path(tmp_path)
    template = root / 'template'
    template.mkdir()
    note = template / 'note.md'
    note.write_text('amber')
    target = Target(Path.cwd(), template, 'xah.tests.audition_target')
    first = Controller(root, target)
    second = Controller(root, target)
    try:
        await asyncio.gather(first.launch({}), second.launch({}))
        assert first.app.id != second.app.id
        assert first.app.process.pid != second.app.process.pid
        assert 'model' in first.configuration
        choices = first.configuration['model']['choices']
        await first.configure({'model': choices[1], 'Files/Policy': 'approval'})
        assert first.configuration['model']['current'] == choices[1]
        assert second.configuration['model']['current'] != choices[1]
        (first.app.workspace / 'note.md').write_text('ruby')
        assert note.read_text() == (second.app.workspace / 'note.md').read_text() == 'amber'
        assert (await first.submit('one', 10))['selected']['assistant'] == 'one'
        assert (await first.submit('two', 10))['selected']['assistant'] == 'one|two'
        result = await first.submit('read', 10)
        assert result['pending'], result
        key, permission = next(iter(first.pending.items()))
        with pytest.raises(ValueError):
            first.respond(key, 'invalid')
        option = next(item for item in permission.options if item.kind == 'allow_once')
        first.respond(key, option.option_id)
        await first.inspect('summary', 3, None, 10)
        tools = await first.inspect('tools', 3, None, 0)
        assert 'ruby' in str(tools)
        assert not (await first.inspect('tools', 3, tools['cursor'], 0))['events']
        result = await first.submit('pause', 0.3)
        assert result['active'] == 4
        assert (await first.submit('next', 0))['queued'] == [5]
        await first.cancel()
        await first.inspect('summary', 5, None, 10)
        assert first.turns[3].status == 'cancelled'
        assert first.turns[4].text.endswith('next')
        await second.submit('pause', 0)
        await second.cancel()
        await second.inspect('summary', 1, None, 5)
        assert second.turns[0].status == 'cancelled'
        second.app.process.kill()
        await asyncio.wait_for(second.monitor, 10)
        assert second.status == 'disconnected'
    finally:
        await asyncio.gather(first.close(), second.close())
    assert first.app.process.returncode == 0
    assert not [event for event in first.events if event['kind'] == 'shutdown_error']
    assert first.transcript.exists() and first.app.workspace.exists()


def test_registration():
    from xah import Harness

    assert Harness.TOOLSETS.Audition is Audition
    assert len(Audition().tools) == 7


@pytest.mark.asyncio
async def test_failed_launch_reaps_process(tmp_path):
    client = Controller(Path(tmp_path), Target(Path.cwd(), module='xah.tests.audition_target'))
    with pytest.raises(Exception):
        await client.launch({'model': 'missing:model'})
    assert client.app.process.returncode is not None
    assert client.status == 'failed'


@pytest.mark.asyncio
async def test_launch_tool(tmp_path, monkeypatch):
    monkeypatch.setenv('XAH__PATH__AGENTS_DIR', '.brief')
    from types import SimpleNamespace

    from pydantic_ai import RunContext
    from pydantic_ai.usage import RunUsage
    from xah.harness.deps import HarnessAgentDeps
    from xah.settings import PathAgent
    from xah.toolsets.audition.launch import Launch
    from xah.toolsets.audition.prompt import Prompt

    root = Path(tmp_path)
    project = root / 'target'
    project.mkdir()
    metadata = {'project': {'name': 'demo', 'scripts': {'demo': 'demo:main'}}}
    (project / 'pyproject.toml').write_data(metadata)
    path = PathAgent(home=root / '.studio', venv=Path('custom-env'))
    environment = project / path.venv
    (environment / 'bin').mkdir(parents=True)
    for name in ('bin/python', 'pyvenv.cfg', 'lib'):
        (environment / name).symlink_to(Path.cwd() / '.venv' / name)
    entrypoint = strings.trim("""
        from xah.tests.audition_target import Example

        Example.launch()
    """)
    (environment / 'bin/demo').write_text(entrypoint)
    (project / '.brief').mkdir()
    (project / '.brief/AGENTS.md').write_text('violet')
    deps = HarnessAgentDeps(cwd_default=root, settings=SimpleNamespace(path=path))
    ctx = RunContext(deps=deps, model=None, usage=RunUsage())
    tools = Audition()
    try:
        result = await Launch(ctx=ctx, toolset=tools, project='target').run()
        session = json_value.validate_json(result.agent)
        workspace = Path(session['workspace'])
        assert workspace.is_relative_to(root / '.studio/auditions')
        assert (workspace / '.brief/AGENTS.md').read_text() == 'violet'
        answer = await Prompt(ctx=ctx, toolset=tools, id=session['id'], message='one').on_run()
        assert json_value.validate_json(answer.agent)['selected']['assistant'] == 'one'
        for tool, arguments, output, marker in [
            (Launch, dict(project='target'), result, session['workspace']),
            (Prompt, dict(id=session['id'], message='one'), answer, 'one'),
        ]:
            projection = tools.project_progress(
                tools.get_name(tool), raw_input=arguments, raw_output=output,
                serialized_output=output.agent, status='completed',
            )
            assert session['id'] in projection.title
            assert marker in projection.content[0].content.text
            assert projection.status == 'completed'
    finally:
        await tools.close_session()
