from unittest import IsolatedAsyncioTestCase

from corio import dm
from pydantic import Field
from xah.class_collections import classes
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.expose import Exposed
from xah.toolsets.repl.kernel import Kernel


class Marker(dm.Base):
    tag: Exposed[str]
    secret: str = 'nested-hidden'


class NoteOutput(Output):
    text: Exposed[str]
    markers: Exposed[list[Marker]] = []
    digest: str = 'private-marker'

    @property
    def agent(self) -> str:
        return self.text


class Note(Tool, InputBase):
    """

    Return the note stored under a key.

    """

    key: str
    count: int = Field(default=1, ge=1, le=10, description='How many notes to return.')

    async def run(self) -> NoteOutput:
        return NoteOutput(text=f'note for {self.key}', markers=[Marker(tag=self.key)])


class Notes(Toolset):
    """

    Store notes for the current session.

    """

    @classes
    def Tools(cls):
        return [Note]


class TestOrdinaryToolset(IsolatedAsyncioTestCase):
    """

    A plain toolset becomes a nested namespace without inheriting anything special.

    """

    def setUp(self):
        self.catalog = Catalog([Notes], [Note])
        self.kernel = Kernel(self.catalog)
        self.addAsyncCleanup(self.kernel.aclose)
        self.calls = []

    async def dispatch(self, name, args):
        self.calls.append((name, args))
        return NoteOutput(text=f'note for {args["key"]}')

    async def execute(self, code):
        return await self.kernel.execute(code, self.dispatch)

    async def test_agent_facing_names_are_unchanged(self):
        assert Notes.get_name(Note) == 'Notes-Note'
        assert Notes.get_suffix('Notes-Note') == 'Note'
        assert self.catalog.names['_invoke_0'] == 'Notes-Note'
        assert self.catalog.parameters['Notes-Note'] == {'key', 'count'}

    async def test_cells_call_the_tool_through_its_namespace(self):
        assert await self.execute('tool.list()') == "['notes']"
        assert await self.execute('tool.notes.note(key="k1").text') == 'note for k1'
        assert self.calls == [('Notes-Note', {'key': 'k1', 'count': 1})]

    async def test_info_documents_the_dotted_name(self):
        info = await self.execute('tool.notes.info()')
        assert 'def note(key: str, count: int = 1) -> NoteOutput' in info

    async def test_tool_info_is_generated_from_definitions(self):
        info = await self.execute('tool.notes.note.info()')
        assert 'tool.notes.note(key: str, count: int = 1) -> NoteOutput' in info
        assert 'count: int = 1 — How many notes to return. [count >= 1; count <= 10]' in info
        assert 'fields: text: str, markers: list[Marker]' in info
        assert 'Marker fields: tag: str' in info
        assert 'digest' not in info and 'secret' not in info

    async def test_unmarked_output_members_stay_hidden(self):
        assert 'AttributeError' in await self.execute('tool.notes.note(key="k1").digest')
