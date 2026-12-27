import pytest
from pydantic_ai import ModelRetry, ToolFailed

from xah.toolsets.todo.toolset import Todo
from xah.toolsets.web.research import HarnessResearch
from xah.toolsets.web.search import Search
from xah.options.base import Policies
from xah.tests.repl.test_cell_approval import CellSession, ReadNote, Vault


@pytest.mark.asyncio
async def test_requestable_switches_only_after_consent(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['sample'])
    monkeypatch.setattr(Vault, 'POLICY', Policies.REQUESTABLE)
    code = "tool.vault.read_note(key='alpha').text"
    session = CellSession([code, code, code], [Vault])
    await session.start(tmp_path)
    session.client.queue_permission_selected('reject_once')
    assert 'violet' not in await session.prompt('Decline')
    session.client.queue_permission_selected('allow_once')
    assert 'violet' in await session.prompt('Grant')
    assert 'violet' in await session.prompt('Repeat')
    assert session.prompted() == [{'key': 'alpha'}] * 2


@pytest.mark.asyncio
async def test_research_tools_in_cell(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['sample'])
    session = CellSession(['print(tool.list())', 'print(tool.web.info())'], HarnessResearch.Toolsets)
    await session.start(tmp_path)
    groups = await session.prompt('Groups')
    assert 'web' in groups and 'context' in groups and 'shell' not in groups
    details = await session.prompt('Search')
    assert Search.suffix in details and 'def research(' not in details


@pytest.mark.asyncio
async def test_incremental_todos(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['sample'])
    session = CellSession([
        "a = tool.todo.create(content='north')\nb = tool.todo.create(content='west', status='in_progress')\nprint(a.id != b.id)",
        "tool.todo.remove(todo_id='unknown')",
        "print([i.id for i in tool.todo.read().items] == [a.id, b.id])",
        "left = tool.todo.remove(todo_id=a.id)\nprint(len(left.items), left.items[0].id == b.id, left.items[0].todo_status)",
        "print(len(tool.todo.remove(todo_id=b.id).items))",
    ], [Todo])
    await session.start(tmp_path)
    assert await session.prompt('Create') == 'True'
    assert 'unknown' in await session.prompt('Reject')
    assert await session.prompt('Check') == 'True'
    assert await session.prompt('Remove') == '1 True in_progress'
    assert await session.prompt('Empty') == '0'


@pytest.mark.asyncio
@pytest.mark.parametrize('error', [ModelRetry, ToolFailed, RuntimeError])
@pytest.mark.parametrize('private', [False, True])
async def test_nested_errors(tmp_path, monkeypatch, error, private):
    async def fail(self) -> str:
        raise error('sample-marker')

    monkeypatch.setattr('sys.argv', ['sample'])
    monkeypatch.setattr(ReadNote, 'run', fail)
    monkeypatch.setattr(ReadNote, 'is_stacktrace_private', property(lambda self: private))
    session = CellSession(["n = 14\ntool.vault.read_note(key='x')", 'n'], [Vault])
    await session.start(tmp_path)
    session.client.queue_permission_selected('allow_once')
    response = await session.prompt('Fail')
    expected = ModelRetry if error is ModelRetry else ToolFailed
    assert response.startswith(f'Exception: {expected.__name__}: ')
    assert ('sample-marker' in response) == (error != RuntimeError or not private)
    assert ('Traceback' in response) == (error == RuntimeError and not private)
    assert await session.prompt('Recover') == '14'
