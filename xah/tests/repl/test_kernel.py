from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from corio import dm

from xah.toolsets.fs.read import Read
from xah.toolsets.fs.read_line import ReadLine
from xah.toolsets.fs.search import Search
from xah.toolsets.fs.toolset import Files
from xah.toolsets.utils.time import Time
from xah.toolsets.utils.toolset import Utils
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.expose import Exposed
from xah.toolsets.repl.kernel import Kernel, LIMITS, MAX_OUTPUT, MAX_CALLS, MAX_CODE


NESTED = [Read, ReadLine, Search, Time]
READ = f"tool.{Files.get_name(Read)}"


class Result(dm.Base):
    path: Exposed[str]
    hidden: str = 'private-marker'

    @property
    def name(self) -> Exposed[str]:
        return self.path.upper()


class TestKernel(IsolatedAsyncioTestCase):
    def setUp(self):
        self.kernel = Kernel(Catalog([Files, Utils]))
        self.addAsyncCleanup(self.kernel.aclose)
        self.calls = []

    async def dispatch(self, name, args):
        self.calls.append((name, args))
        if args.get('path') == 'bad':
            raise ValueError('bad-marker')
        return Result(path='sample.txt')

    async def execute(self, code):
        return await self.kernel.execute(code, self.dispatch)

    async def test_long_session_retains_values_and_dispatches_each_call_once(self):
        await self.execute(f'seen = []; first = {READ}("first")')
        for batch in range(34):
            result = await self.execute(
                f'for i in range(30): seen.append({READ}(str(len(seen))).path)'
            )
            assert not result, (batch, result)
        assert await self.execute('first.name') == 'SAMPLE.TXT'
        assert await self.execute('len(seen), first.path') == "(1020, 'sample.txt')"
        assert await self.execute(f'{READ}("verify").path') == 'sample.txt'
        assert [args['path'] for _, args in self.calls] == ['first', *map(str, range(1020)), 'verify']

    async def test_checkout_warns_then_resets_between_cells_without_replaying(self):
        with patch.dict(LIMITS, max_suspensions=70):
            kernel = Kernel(self.kernel.catalog)
            self.addAsyncCleanup(kernel.aclose)
            cell = f'for i in range(20): {READ}("once")'
            warning = await kernel.execute('saved = 41\n' + cell, self.dispatch)
            assert '50' in warning
            result = await kernel.execute(cell + '\nsaved + 1', self.dispatch)
            assert result.endswith('42')
            assert 'NameError' in await kernel.execute('saved', self.dispatch)
            assert (await kernel.execute(f'{READ}("verify").path', self.dispatch)).endswith('sample.txt')
            assert [args['path'] for _, args in self.calls] == ['once'] * 40 + ['verify']

    async def test_lazy_access_can_exhaust_checkout_mid_cell(self):
        with patch.dict(LIMITS, max_suspensions=40):
            kernel = Kernel(self.kernel.catalog)
            self.addAsyncCleanup(kernel.aclose)
            result = await kernel.execute(
                f'item = {READ}("once")\nfor i in range(50): value = item.name', self.dispatch,
            )
            assert 'Cell stopped: suspension budget reached' in result
            assert (await kernel.execute('6 * 7', self.dispatch)).endswith('42')
            assert len(self.calls) == 1

    async def test_discovery(self):
        assert await self.execute('tool.list()') == "['files', 'utils']"
        info = await self.execute('tool.files.info()')
        assert 'search(' in info and 'read(' in info and 'read_line(' in info
        assert 'def read(path: Path, offset: int = 0, limit: int = 50) -> FileReadOutput' in info
        detail = await self.execute('tool.files.read.info()')
        assert 'tool.files.read(path: Path, offset: int = 0, limit: int = 50) -> FileReadOutput' in detail
        assert 'limit > 0; limit <= 500' in detail
        assert 'fields: path: Path, lines: list[ReadLineData]' in detail
        assert 'ReadLineData fields: number: int, text: str' in detail
        assert not self.calls

    async def test_unregistered_groups_stay_out_of_the_cell(self):
        assert 'AttributeError' in await self.execute('tool.shell.run("a")')
        assert 'AttributeError' in await self.execute('tool.python')
        assert not self.calls

    async def test_persistence(self):
        assert await self.execute(f"s = tool.{Files.get_name(Search)}(include=['*.txt'], regex='a')") == ''
        assert await self.execute(f'{READ}(s.path, -3, limit=3).path') == 'sample.txt'
        assert self.calls == [
            (Files.get_name(Search), dict(include=['*.txt'], exclude=['.*'], regex='a', path=None)),
            (Files.get_name(Read), dict(path='sample.txt', offset=-3, limit=3)),
        ]
        assert 'AttributeError' in await self.execute('s.hidden')
        for expression in ('s', '[s]', 'print(s)'):
            rendered = await self.execute(expression)
            assert rendered and 'private-marker' not in rendered

    async def test_read_line_is_callable(self):
        assert await self.execute("tool.files.read_line('note', 3, offset=5).path") == 'sample.txt'
        name, args = self.calls[0]
        assert name == 'files.read_line'
        assert set(args) == {'path', 'line_number', 'offset', 'limit'}
        assert args['path'] == 'note' and args['line_number'] == 3 and args['offset'] == 5

    async def test_current_dispatch_and_isolation(self):
        async def replacement(name, args):
            assert name == 'files.read'
            return Result(path='alternate.txt')

        await self.execute("saved = tool.files.read('first')")
        result = await self.kernel.execute('tool.files.read(saved.path).path', replacement)
        assert result == 'alternate.txt'
        other = Kernel(Catalog([Files, Utils]))
        self.addAsyncCleanup(other.aclose)
        assert 'NameError' in await other.execute('saved', self.dispatch)

    async def test_last_expression(self):
        assert await self.execute("s = 'α'; (s +\n 'β') # note") == 'αβ'
        assert await self.execute('print(0)\nNone') == '0'
        assert await self.execute('False') == 'False'

    async def test_display_and_errors(self):
        assert await self.execute('x = 8\nprint(x)\ndisplay(9)\nx + 2') == '8\n9\n10'
        assert 'SyntaxError' in await self.execute('x =')
        assert 'ZeroDivisionError' in await self.execute('1/0')
        assert 'bad-marker' in await self.execute("tool.files.read('bad')")
        assert await self.execute('x') == '8'
        assert 'TypeError' in await self.execute('tool.files.patch()')
        assert self.calls == [('files.read', dict(path='bad', offset=0, limit=50))]

    async def test_plain_text_results_stay_strings(self):
        async def text(name, args):
            return 'plain note'

        assert await self.kernel.execute("v = tool.utils.time()\nv.upper()", text) == 'PLAIN NOTE'

    async def test_limits(self):
        text = await self.execute(f"print('a' * {MAX_OUTPUT + 1})")
        assert len(text) <= MAX_OUTPUT and text.startswith('aaaa')
        assert 'RuntimeError' in await self.execute(f'for i in range({MAX_CALLS + 1}): tool.files.search()')
        assert len(self.calls) == MAX_CALLS
        assert 'TimeoutError' in await self.execute('while True: pass')
        assert await self.execute('6 * 7') == '42'

    async def test_code_length_boundary(self):
        fits = 'stored = 9\n' + '#' * (MAX_CODE - len('stored = 9\n'))
        assert len(fits) == MAX_CODE
        assert await self.execute(fits) == ''
        assert await self.execute('stored') == '9'

        too_long = "rejected = tool.files.read(path='sample.txt')".ljust(MAX_CODE + 1)
        assert 'ValueError' in await self.execute(too_long)
        assert 'NameError' in await self.execute('rejected')
        assert await self.execute('stored') == '9'
        assert not self.calls
