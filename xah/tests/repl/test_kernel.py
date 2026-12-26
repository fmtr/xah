from unittest import IsolatedAsyncioTestCase

from corio import dm

from xah.toolsets.repl.catalog import Catalog, Files, Utils
from xah.toolsets.repl.expose import Exposed
from xah.toolsets.repl.kernel import Kernel, MAX_OUTPUT, MAX_CALLS


class Result(dm.Base):
    path: Exposed[str]
    hidden: str = 'private-marker'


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

    async def test_discovery(self):
        assert await self.execute('tool.list()') == "['files', 'utils']"
        info = await self.execute('tool.files.info()')
        assert 'search(' in info and 'read(' in info and 'read_line(' in info
        assert not self.calls

    async def test_persistence(self):
        assert await self.execute("s = tool.files.search(include=['*.txt'], regex='a')") == ''
        assert await self.execute('tool.files.read(s.path, -3, limit=3).path') == 'sample.txt'
        assert self.calls == [
            ('files.search', dict(include=['*.txt'], exclude=[], regex='a', path=None)),
            ('files.read', dict(path='sample.txt', offset=-3, limit=3)),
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
        assert 'AttributeError' in await self.execute('tool.files.write()')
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
