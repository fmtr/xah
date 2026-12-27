from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

import pytest
from corio import Path, dm
from pydantic_monty import Monty, MontyRuntimeError

from xah.toolsets.fs.edit import FileEditOutput
from xah.toolsets.fs.metadata import FileType, MetadataOutput
from xah.toolsets.fs.mkdir import MkdirOutput
from xah.toolsets.fs.move import MoveOutput
from xah.toolsets.fs.read import FileReadOutput, ReadLineData
from xah.toolsets.fs.read_line import ReadLineOutput
from xah.toolsets.fs.remove import RemoveOutput
from xah.toolsets.fs.search import (
    SearchContentOutput, SearchFile, SearchFilesOutput, SearchMatch, SearchMatchGroup,
)
from xah.toolsets.fs.write import FileWriteOutput
from xah.toolsets.utils.sleep import SleepOutput
from xah.toolsets.utils.time import TimeOutput
from xah.toolsets.repl.expose import Exposed, wrap


class Entry(dm.Base):
    path: Exposed[Path]
    secret: Annotated[str, 'unrelated'] = 'hidden'

    @property
    def parent(self) -> Exposed[Path]:
        return self.path.parent

    @property
    def restricted(self) -> str:
        raise AssertionError('Forbidden getter ran')

    def read(self, key: Exposed[str]) -> str:
        raise AssertionError('Forbidden method ran')


class Catalog(dm.Base):
    entries: Exposed[list[list[Entry]]]

    @property
    def first(self) -> Exposed[Entry]:
        return self.entries[0][0]

    def row(self, index: int) -> Exposed[list[Entry]]:
        return self.entries[index]


class Index(dm.Base):
    entries: Exposed[dict[str, Entry]]
    plain: Exposed[dict[str, str]] = {}

    def by_key(self, key: str) -> Exposed[dict[str, Entry]]:
        return {key: self.entries[key]}


def mapped(code: str):
    index = Index(
        entries={'a': Entry(path=Path('books/a')), 'b': Entry(path=Path('maps/b'))},
        plain={'key': 'value'},
    )
    with Monty() as pool, pool.checkout() as session:
        return session.feed_run(code, inputs={'index': wrap(index)})


def test_mapped_values():
    assert mapped("index.entries['a'].path") == 'books/a'
    assert mapped("index.entries['b'].parent") == 'maps'
    assert mapped("index.plain['key']") == 'value'
    assert mapped('sorted(index.entries)') == ['a', 'b']
    assert mapped("index.by_key(key='b')['b'].path") == 'maps/b'


@pytest.mark.parametrize('code', [
    "index.entries['a'].secret",
    "index.entries['a'].restricted",
    "index.by_key(key='a')['a'].secret",
    'index.model_dump()',
])
def test_mapped_members_are_denied(code: str):
    with pytest.raises(MontyRuntimeError) as error:
        mapped(code)
    assert isinstance(error.value.exception(), AttributeError)


def run(code: str):
    catalog = Catalog(entries=[[Entry(path=Path('books/a'))], []])
    with Monty() as pool, pool.checkout() as session:
        return session.feed_run(code, inputs={'catalog': wrap(catalog)})


def test_nested_values():
    assert run('catalog.entries[0][0].path') == 'books/a'
    assert run('catalog.first.parent') == 'books'
    assert run('catalog.row(index=0)[0].path') == 'books/a'
    assert run('catalog.row(1)') == []


@pytest.mark.parametrize('code', [
    'catalog.entries[0][0].secret',
    'catalog.first.restricted',
    'catalog.row(0)[0].read("key")',
    'catalog.model_dump()',
])
def test_unmarked_members_are_denied(code: str):
    with pytest.raises(MontyRuntimeError) as error:
        run(code)
    assert isinstance(error.value.exception(), AttributeError)


def outputs() -> dict[str, dm.Base]:
    return {
        'read': FileReadOutput(
            path=Path('notes/a'),
            lines=[ReadLineData(number=1, text='alpha'), ReadLineData(number=12, text='beta')],
        ),
        'listing': SearchFilesOutput(
            path=Path('notes'),
            root=Path('root'),
            files=[SearchFile(path=Path('a'), size=7), SearchFile(path=Path('b'), size=99)],
        ),
        'hits': SearchContentOutput(
            root=Path('root'),
            pattern='alpha',
            groups=[SearchMatchGroup(path=Path('a'), matches=[SearchMatch(line_number=1, line_text='alpha')])],
        ),
        'line': ReadLineOutput(line_number=7, text='gamma', remaining=0),
        'edit': FileEditOutput(
            path=Path('notes/a'),
            old_text='alpha',
            new_text='beta',
            occurrence_count=2,
            location_line=4,
        ),
        'write': FileWriteOutput(path=Path('notes/a'), text='alpha\nbeta'),
        'meta': MetadataOutput(
            path=Path('notes/a'),
            file_type=FileType.DIRECTORY,
            size_bytes=4096,
            owner='owner',
            owner_id=1000,
            group='group',
            group_id=100,
            permissions='drwxr-xr-x',
            modified_at=datetime(2026, 3, 4, 5, 6, 7, tzinfo=timezone.utc),
        ),
        'move': MoveOutput(source=Path('notes/a'), target=Path('notes/b'), is_copy=True),
        'mkdir': MkdirOutput(path=Path('notes/c')),
        'remove': RemoveOutput(path=Path('notes/d'), item_type=FileType.SYMLINK),
        'sleep': SleepOutput(seconds=2.5, woke=True),
        'clock': TimeOutput(now=datetime(2026, 3, 4, 5, 6, 7, tzinfo=timezone.utc)),
    }


def probe(code: str):
    with Monty() as pool, pool.checkout() as session:
        return session.feed_run(code, inputs={key: wrap(value) for key, value in outputs().items()})


@pytest.mark.parametrize(('code', 'expected'), [
    ('read.path', 'notes/a'),
    ('read.text', 'alpha\nbeta'),
    ('read.lines[1].number', 12),
    ('listing.paths', ['a', 'b']),
    ('listing.largest(n=1)[0].size', 99),
    ('listing.files[0].path', 'a'),
    ('listing.truncated', False),
    ('hits.paths', ['a']),
    ('hits.groups[0].matches[0].line_text', 'alpha'),
    ('hits.truncated', False),
    ('line.line_number', 7),
    ('line.text', 'gamma'),
    ('line.remaining', 0),
    ('edit.location_line', 4),
    ('write.line_count', 2),
    ('meta.path', 'notes/a'),
    ('meta.file_type', 'directory'),
    ('meta.size_bytes', 4096),
    ('meta.permissions', 'drwxr-xr-x'),
    ('meta.modified_at.year', 2026),
    ('meta.modified_at.strftime("%m")', '03'),
    ('move.is_copy', True),
    ('move.target', 'notes/b'),
    ('mkdir.path', 'notes/c'),
    ('remove.item_type', 'symlink'),
    ('sleep.seconds', 2.5),
    ('sleep.woke', True),
    ('clock.now.strftime("%Y")', '2026'),
])
def test_real_outputs_expose_marked_members(code: str, expected):
    assert probe(code) == expected


@pytest.mark.parametrize('code', [
    'read.numbered',
    'read.title',
    'listing.title',
    'listing.summary',
    'hits.root',
    'hits.summary',
    'line.summary',
    'edit.summary',
    'write.text',
    'meta.owner_id',
    'meta.group_id',
    'meta.summary',
    'move.summary',
    'mkdir.summary',
    'remove.summary',
    'sleep.summary',
    'clock.summary',
    'hits.model_dump()',
])
def test_real_outputs_deny_unmarked_members(code: str):
    with pytest.raises(MontyRuntimeError) as error:
        probe(code)
    assert isinstance(error.value.exception(), AttributeError)
