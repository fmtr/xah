from functools import cached_property

import pytest
from acp.schema import ToolCallProgress, ToolCallStart
from cached_classproperty import cached_classproperty
from corio import Path, jsn
from pydantic import Field
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.options.base import Policies
from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Tool, ToolState
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.repl.expose import Exposed
from xah.toolsets.fs.read import Read
from xah.toolsets.fs.search import Search
from xah.toolsets.fs.toolset import Files
from xah.toolsets.repl.execute import Execute
from xah.toolsets.repl.toolset import Repl


class VaultOutput(Output):
    """

    Result of a vault call.

    """

    text: Exposed[str]


class WriteNote(Tool, InputBase):
    """

    Store text under a key.

    """

    key: str
    text: str

    @cached_classproperty
    def State(cls) -> type[ToolState]:
        class State(ToolState):
            notes: dict[str, str] = Field(default_factory=lambda: {'alpha': 'violet', 'beta': 'amber'})

        return State

    async def run(self) -> VaultOutput:
        store = self.toolset.state_for(WriteNote, WriteNote)
        store.notes[self.key] = self.text
        return VaultOutput(text=f'wrote {self.key}')


class ReadNote(Tool, InputBase):
    """

    Read the text stored under a key.

    """

    key: str

    async def run(self) -> VaultOutput:
        store = self.toolset.state_for(WriteNote, WriteNote)
        stored = store.notes.get(self.key, 'empty')
        return VaultOutput(text=f'read {stored}')


class Vault(Toolset):
    """

    Store short notes for the session.

    """

    POLICY = Policies.APPROVAL

    @classes
    def Tools(cls):
        return [WriteNote, ReadNote]


class CellSession:
    """

    Drive one ACP session whose model runs queued cells and echoes cell output.

    """

    def __init__(self, codes: list[str], toolsets: list[type[ToolsetBase]]):
        self.codes = list(codes)
        self.toolsets = toolsets
        self.client: BlackBoxHarness

    async def respond(self, messages, info):
        returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if returns:
            yield str(returns[-1].content)
            return
        code = self.codes.pop(0)
        call = DeltaToolCall(name=Repl.get_name(Execute), json_args=jsn.to_json({'code': code}))
        yield {0: call}

    async def start(self, cwd) -> None:
        respond = self.respond
        toolsets = self.toolsets

        class Runtime(HarnessAcp):
            @classes
            def Toolsets(cls):
                return toolsets

            @classes
            def Providers(cls):
                return []

            @property
            def stock_models(self):
                return [FunctionModel(stream_function=respond)]

            @cached_property
            def session_store(self):
                return MemorySessionStore()

        runtime = Runtime(usage_reporters=UsageReporterRegistry())
        self.client = BlackBoxHarness(adapter=runtime.acp_agent)
        await self.client.initialize()
        await self.client.new_session(cwd=str(cwd))

    async def prompt(self, text: str) -> str:
        start = len(self.client.agent_messages())
        await self.client.prompt_text(text)
        return ''.join(self.client.agent_messages()[start:])

    def prompted(self) -> list[dict]:
        return [request.raw_input or {} for request in self.client.permission_requests()]

    def declined_inputs(self) -> list[dict]:
        updates = self.client.updates_of_type(ToolCallProgress)
        failed = {update.tool_call_id for update in updates if update.status == 'failed'}
        starts = self.client.updates_of_type(ToolCallStart)
        return [start.raw_input or {} for start in starts if start.tool_call_id in failed]


@pytest.mark.asyncio
async def test_patch_completion_projects_native_diffs(tmp_path, monkeypatch):
    from xah.toolsets.fs.patch import Patch

    monkeypatch.setattr('sys.argv', ['workshop'])
    root = Path(tmp_path).resolve()
    first = root / 'first.txt'
    first.write_text('header\nbefore\ngap\nlast\n')
    large = root / 'large.txt'
    prefix = 'z' * 15_000 + '\n'
    large.write_text(prefix + 'old\n')
    removed = root / 'removed.txt'
    removed.write_text('obsolete\n')
    patch = """--- a/first.txt
+++ b/first.txt
@@ -1,2 +1,3 @@
 header
-before
+after
+extra
@@ -4 +5 @@
-last
+final
--- /dev/null
+++ b/new.txt
@@ -0,0 +1 @@
+created
--- a/large.txt
+++ b/large.txt
@@ -2 +2 @@
-old
+saved
--- a/removed.txt
+++ /dev/null
@@ -1 +0,0 @@
-obsolete
"""
    code = f'tool.{Files.get_name(Patch)}(patch={patch!r})'
    session = CellSession([code], [Files])
    await session.start(root)
    try:
        await session.prompt('Apply changes.')
        starts = session.client.updates_of_type(ToolCallStart)
        start, = [call for call in starts if call.raw_input == {'patch': patch}]
        updates = session.client.updates_of_type(ToolCallProgress)
        end, = [call for call in updates if call.tool_call_id == start.tool_call_id and call.status == 'completed']
        diffs = [(item.path, item.old_text, item.new_text) for item in end.content if item.type == 'diff']
        assert large.read_text() == prefix + 'saved\n'
        assert [loc.line for loc in start.locations if loc.path == str(first)] == [1, 3]
        assert [(loc.path, loc.line) for loc in end.locations] == [
            (str(first), 1), (str(first), 4), (str(root / 'new.txt'), 0), (str(large), 1), (str(removed), 0),
        ]
        assert diffs == [
            (str(first), 'header\nbefore\n', 'header\nafter\nextra\n'),
            (str(first), 'last\n', 'final\n'),
            (str(root / 'new.txt'), '', 'created\n'),
            (str(large), 'old\n', 'saved\n'),
            (str(removed), 'obsolete\n', ''),
        ]
    finally:
        await session.client.close_session()


@pytest.mark.asyncio
async def test_acp_budget_renewal(tmp_path, monkeypatch):
    from xah.toolsets.repl.kernel import LIMITS, MAX_CALLS

    monkeypatch.setattr('sys.argv', ['workshop'])
    monkeypatch.setitem(LIMITS, 'max_suspensions', MAX_CALLS + 1)
    (Path(tmp_path) / 'sample').write_text('violet')
    read = Files.get_name(Read)
    session = CellSession([
        f"saved = tool.{read}('sample')",
        'saved.text',
        f"tool.{read}('sample').text",
    ], [Files])
    await session.start(tmp_path)
    try:
        await session.prompt('Store a result.')
        assert 'NameError' in await session.prompt('Check the expired binding.')
        assert 'violet' in await session.prompt('Read again.')
    finally:
        await session.client.close_session()


@pytest.mark.asyncio
async def test_search_paths_across_acp_cells(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    root = Path(tmp_path) / 'basket'
    root.mkdir()
    (root / 'empty').mkdir()
    (root / 'apple').write_text('crimson')
    (root / '.pear').write_text('gold')
    search = Files.get_name(Search)
    read = Files.get_name(Read)
    session = CellSession([
        f"found = tool.{search}(path='basket', include=['./*'])\nfound.paths",
        f"tool.{read}(path=found.files[0].path).text",
        f"tool.{search}(path='basket', exclude=[], regex='gold').paths",
    ], [Files])
    await session.start(tmp_path)
    try:
        assert 'basket/empty' in await session.prompt('List folders.')
        assert 'crimson' in await session.prompt('Read the visible file.')
        assert 'basket/.pear' in await session.prompt('Find the hidden match.')
    finally:
        await session.client.close_session()


@pytest.mark.asyncio
async def test_large_nested_call_preserves_data_without_sending_large_frames(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])

    class Archive(Vault):
        POLICY = Policies.AUTO

    session = CellSession([
        "tool.archive.write_note(key='a', text='123456789abcdef\\n' * 499999)",
        "data = tool.archive.read_note(key='a').text; print(len(data))",
    ], [Archive])
    await session.start(tmp_path)
    try:
        await session.prompt('Store the large note.')
        assert str(5 + 16 * 499999) in await session.prompt('Measure the note.')
        updates = session.client.tool_updates()
        assert all(len(u.model_dump_json().encode()) < 1_048_576 for u in updates)
    finally:
        await session.client.close_session()


@pytest.mark.asyncio
async def test_oversized_permission_is_not_silently_approved(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    session = CellSession([
        "tool.vault.write_note(key='alpha', text='x' * 1100000)",
        "print(tool.vault.read_note(key='alpha').text)",
    ], [Vault])
    await session.start(tmp_path)
    try:
        session.client.queue_permission_selected('allow_once')
        await session.prompt('Request a large write.')
        assert not session.prompted()
        assert 'read violet' in await session.prompt('Check the original note.')
    finally:
        await session.client.close_session()


@pytest.mark.asyncio
async def test_cell_grant_covers_matching_calls_in_one_cell(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    first = "print(tool.vault.read_note(key='alpha').text, tool.vault.read_note(key='beta').text)"
    session = CellSession([first, "print(tool.vault.read_note(key='gamma').text)"], [Vault])
    await session.start(tmp_path)

    session.client.queue_permission_selected('allow_cell')
    reply = await session.prompt('Read two notes.')
    assert 'read violet read amber' in reply
    assert session.prompted() == [{'key': 'alpha'}]
    assert 'allow_cell' in session.client.permission_request_option_ids()[0]

    session.client.queue_permission_selected('allow_once')
    reply = await session.prompt('Read another note.')
    assert 'read empty' in reply
    assert session.prompted() == [{'key': 'alpha'}, {'key': 'gamma'}]


@pytest.mark.asyncio
async def test_cell_grant_is_keyed_by_tool_not_arguments(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    code = "tool.vault.read_note(key='alpha')\nprint(tool.vault.write_note(key='gamma', text='indigo').text)"
    session = CellSession([code], [Vault])
    await session.start(tmp_path)

    session.client.queue_permission_selected('allow_cell')
    session.client.queue_permission_selected('allow_once')
    reply = await session.prompt('Read then write.')
    assert 'wrote gamma' in reply
    assert session.prompted() == [{'key': 'alpha'}, {'key': 'gamma', 'text': 'indigo'}]


@pytest.mark.asyncio
async def test_allow_always_skips_prompts_in_later_cells(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    code = "print(tool.vault.read_note(key='alpha').text)"
    session = CellSession([code, code], [Vault])
    await session.start(tmp_path)

    session.client.queue_permission_selected('allow_always')
    assert 'read violet' in await session.prompt('Read a note.')
    assert session.prompted() == [{'key': 'alpha'}]
    assert 'read violet' in await session.prompt('Read it again.')
    assert session.prompted() == [{'key': 'alpha'}]


@pytest.mark.asyncio
async def test_declined_call_stops_the_cell_and_keeps_earlier_effects(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    session = CellSession([
        "saved = tool.vault.write_note(key='gamma', text='indigo')\nprint(tool.vault.read_note(key='gamma').text)",
        'print(saved.text)',
        "print(tool.vault.read_note(key='gamma').text)",
    ], [Vault])
    await session.start(tmp_path)

    session.client.queue_permission_selected('allow_once')
    session.client.queue_permission_selected('reject_once')
    reply = await session.prompt('Write then read a note.')
    assert 'read indigo' not in reply
    assert session.declined_inputs() == [{'key': 'gamma'}]

    reply = await session.prompt('Reuse the saved value.')
    assert 'NameError' in reply

    session.client.queue_permission_selected('allow_once')
    assert 'read indigo' in await session.prompt('Read the note back.')
