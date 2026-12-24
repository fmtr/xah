import asyncio
from types import SimpleNamespace
from venv import EnvBuilder

import pytest
from pydantic import ValidationError
from pydantic_ai import ModelRetry

from corio import Path, strings
from xah.tests.test_python_tools import context, make
from xah.toolsets.python.definition import Definition
from xah.toolsets.python.inspect import Inspect
from xah.toolsets.python.references import References
from xah.toolsets.python.symbols import Symbols
from xah.toolsets.python.toolset import Python


@pytest.fixture
def workspace(tmp_path):
    cwd = Path(tmp_path)
    project = cwd / 'garden'
    project.mkdir()
    editable = cwd / 'pottery'
    editable.mkdir()
    source = editable / 'ceramics.py'
    source.write_text(strings.trim('''
        class Bowl:
            def glaze(self, color: str):
                """Coat the bowl."""
                return color
    '''))
    (editable / 'workshop.py').write_text(strings.trim('''
        from ceramics import Bowl
        Bowl().glaze("amber")
    '''))
    (project / 'display.py').write_text(strings.trim('''
        from ceramics import Bowl
        Bowl().glaze("blue")

        class Tile:
            def glaze(self): pass
        Tile().glaze()
    '''))
    environment = project / '.venv'
    EnvBuilder().create(environment)
    sites, = environment.glob('lib/python*/site-packages')
    metadata = sites / 'pottery-1.0.dist-info'
    metadata.mkdir()
    (metadata / 'direct_url.json').write_text(f'{{"url": "{editable.as_uri()}", "dir_info": {{"editable": true}}}}')
    (sites / 'pottery.pth').write_text(str(editable) + '\n')
    (sites / 'stock.py').write_text('class Palette: pass\n')
    return SimpleNamespace(ctx=context(cwd), project=project, editable=editable, source=source, sites=sites)


def analyze(workspace, tool, **inputs):
    return asyncio.run(make(tool, workspace.ctx, project='garden', **inputs).run())


@pytest.mark.parametrize('state', ['missing', 'empty-directory', 'redirect'])
@pytest.mark.parametrize(('tool', 'inputs'), [
    (Inspect, {'symbol': 'display.Tile'}),
    (Symbols, {'symbol': 'Tile'}),
    (References, {'symbol': 'display.Tile'}),
    (Definition, {'file': 'display.py', 'line': 2, 'column': 0}),
])
def test_analysis_reports_unusable_environment(tmp_path, state, tool, inputs):
    project = tmp_path / 'garden'
    project.mkdir()
    (project / 'display.py').write_text('class Tile: pass\nTile()\n')
    marker = project / '.venv'
    if state == 'empty-directory':
        marker.mkdir()
    if state == 'redirect':
        external = tmp_path / 'external'
        EnvBuilder().create(external)
        marker.write_text(f'{external}\n')
    request = make(tool, context(Path(tmp_path)), project='garden', **inputs)
    asyncio.run(request.validate())
    message, = request.validation.messages.errors
    assert str(marker) in message
    assert not request.validation.abort


def test_inspect_projects_definition_and_observes_source_edits(workspace):
    args = {'project': 'garden', 'symbol': 'ceramics.Bowl.glaze'}
    result = analyze(workspace, Inspect, symbol=args['symbol'])
    match, = result.matches
    assert (match.path, match.line, match.documentation) == (workspace.source, 2, 'Coat the bowl.')
    assert result.agent.model_dump(mode='json')['matches'][0]['kind'] == 'method'
    assert match.start_line == 2
    assert match.end_line == 4
    assert match.signatures == ['glaze(self, color: str)']
    assert result.agent.model_dump()['matches'][0]['documentation'] == 'Coat the bowl.'

    start = Python.project_start('Python-Inspect', cwd=workspace.project.parent, raw_input=args)
    assert start.locations == []
    assert start.content
    end = Python.project_progress(
        'Python-Inspect', cwd=workspace.project.parent, raw_input=args,
        raw_output=result, serialized_output=result.serialized_text, status='completed',
    )
    assert end.locations[0].line == 2
    assert 'Coat the bowl.' in end.content[1].content.text

    workspace.source.write_text(workspace.source.read_text().replace('Coat the bowl.', 'Finish the bowl.'))
    changed = analyze(workspace, Inspect, symbol=args['symbol'])
    assert changed.matches[0].documentation == 'Finish the bowl.'
    assert len(workspace.ctx.deps.toolsets.cls[Python].environments) == 1


def test_symbols_searches_each_workspace_root(workspace):
    result = analyze(workspace, Symbols, symbol='glaze')
    assert {(match.path, match.line) for match in result.matches} == {
        (workspace.source, 2), (workspace.project / 'display.py', 5),
    }


def test_references_disambiguates_methods_across_checkouts(workspace):
    result = analyze(workspace, References, symbol='ceramics.Bowl.glaze')
    assert [(match.path, match.line) for match in result.definitions] == [(workspace.source, 2)]
    assert {(match.path, match.line) for match in result.matches} == {
        (workspace.project / 'display.py', 2), (workspace.editable / 'workshop.py', 2),
    }
    assert all('Bowl().glaze' in match.excerpt for match in result.matches)


def test_definition_follows_import_at_project_relative_location(workspace):
    result = analyze(workspace, Definition, file='display.py', line=1, column=22)
    match, = result.matches
    assert (match.path, match.line) == (workspace.source, 1)
    assert 'empty_message' not in result.agent.model_dump(mode='json')

    start = Python.project_start('Python-Definition', cwd=workspace.project.parent, raw_input={
        'project': 'garden', 'file': 'display.py', 'line': 1, 'column': 22,
    })
    assert start.locations[0].path == str(workspace.project / 'display.py')
    assert start.locations[0].line == 1


@pytest.mark.parametrize(('line', 'column'), [(8, 0), (2, 50)])
def test_definition_retries_out_of_range_positions(workspace, line, column):
    with pytest.raises(ModelRetry):
        analyze(workspace, Definition, file='display.py', line=line, column=column)


def test_definition_accepts_blank_line(workspace):
    result = analyze(workspace, Definition, file='display.py', line=3, column=0)
    assert not result.matches


def test_inspect_does_not_use_annotated_fields_default_as_signature(workspace):
    settings = workspace.project / 'studio.py'
    settings.write_text(strings.trim('''
        class Studio:
            kiln: str | None = None
    '''))
    result = analyze(workspace, Inspect, symbol='studio.Studio.kiln')
    match, = result.matches
    assert (match.path, match.line) == (settings, 2)
    assert not match.signatures


def test_references_finds_module_variable_reads(workspace):
    workspace.source.write_text(strings.trim(workspace.source.read_text(), 'TEMPERATURE = 900'))
    reader = workspace.project / 'kiln.py'
    reader.write_text(strings.trim('''
        import ceramics
        setting = ceramics.TEMPERATURE
    '''))
    result = analyze(workspace, References, symbol='ceramics.TEMPERATURE')
    assert [(match.path, match.line) for match in result.matches] == [(reader, 2)]


def test_installed_dependency_opt_in(workspace):
    excluded = analyze(workspace, Inspect, symbol='stock.Palette')
    included = analyze(workspace, Inspect, symbol='stock.Palette', include_dependencies=True)
    assert not excluded.matches
    assert [match.path for match in included.matches] == [workspace.sites / 'stock.py']


@pytest.mark.parametrize('tool, symbol, missing', [
    (Inspect, 'ceramics.Bowl', 'ceramics.Missing'),
    (Symbols, 'glaze', 'missing_declaration'),
    (References, 'ceramics.Bowl.glaze', 'ceramics.Bowl.missing'),
])
def test_empty_message_is_serialized_only_for_empty_results(workspace, tool, symbol, missing):
    found = analyze(workspace, tool, symbol=symbol).agent.model_dump(mode='json')
    assert found['matches']
    assert 'empty_message' not in found

    empty = analyze(workspace, tool, symbol=missing).agent.model_dump(mode='json')
    assert not empty['matches']
    assert empty['empty_message']


def test_inspect_rejects_code_in_symbol(workspace):
    with pytest.raises(ValidationError):
        make(Inspect, workspace.ctx, project='garden', symbol='ceramics; import stock')
