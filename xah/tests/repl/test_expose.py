from __future__ import annotations

from typing import Annotated

import pytest
from corio import Path, dm
from pydantic_monty import Monty, MontyRuntimeError

from xah.toolsets.fs.edit import FileEditOutput
from xah.toolsets.fs.read import FileReadOutput, ReadLineData
from xah.toolsets.fs.read_line import ReadLineOutput
from xah.toolsets.fs.search import (
    SearchContentOutput, SearchFile, SearchFilesOutput, SearchMatch, SearchMatchGroup,
)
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
            number_width=2,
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
        'line': ReadLineOutput(line_number=7, text='gamma'),
        'edit': FileEditOutput(
            path=Path('notes/a'),
            old_text='alpha',
            new_text='beta',
            occurrence_count=2,
            location_line=4,
        ),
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
    ('hits.paths', ['a']),
    ('hits.groups[0].matches[0].line_text', 'alpha'),
    ('line.line_number', 7),
    ('line.text', 'gamma'),
])
def test_real_outputs_expose_marked_members(code: str, expected):
    assert probe(code) == expected


@pytest.mark.parametrize('code', [
    'read.number_width',
    'read.agent',
    'listing.title',
    'listing.agent',
    'hits.root',
    'line.agent',
    'hits.model_dump()',
])
def test_real_outputs_deny_unmarked_members(code: str):
    with pytest.raises(MontyRuntimeError) as error:
        probe(code)
    assert isinstance(error.value.exception(), AttributeError)
