import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from xah.toolsets.repl.approval import CellDeclined
from xah.toolsets.fs.read import Read
from xah.toolsets.fs.toolset import Files
from xah.toolsets.utils.toolset import Utils
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.kernel import Kernel, MAX_OUTPUT, TRUNCATED


class TestReset(IsolatedAsyncioTestCase):
    def setUp(self):
        self.kernel = Kernel(Catalog([Files, Utils], [Read]))
        self.addAsyncCleanup(self.kernel.aclose)
        self.notice = '<reset-marker>'
        self.enterContext(patch('xah.toolsets.repl.kernel.RESET_NOTICE', self.notice))

    async def dispatch(self, name, args):
        assert name == 'Files-Read'
        if args['path'] == 'blocked':
            raise CellDeclined('denial-marker')
        raise asyncio.CancelledError

    async def test_cancel_delivers_once_even_with_full_output(self):
        await self.kernel.execute('saved = 17', self.dispatch)
        with self.assertRaises(asyncio.CancelledError):
            await self.kernel.execute("tool.files.read('pending')", self.dispatch)

        result = await self.kernel.execute(f"print('z' * {MAX_OUTPUT})", self.dispatch)
        assert len(result) <= MAX_OUTPUT
        assert result.count(self.notice) == 1
        assert 'zzzz' in result and result.endswith(TRUNCATED)
        missing = await self.kernel.execute('saved', self.dispatch)
        assert 'NameError' in missing and self.notice not in missing

    async def test_timeout_after_full_output_notifies_immediately(self):
        code = f"""print('z' * {MAX_OUTPUT})
while True: pass"""
        result = await self.kernel.execute(code, self.dispatch)
        assert len(result) <= MAX_OUTPUT
        assert 'TimeoutError' in result and self.notice in result
        assert result.endswith(TRUNCATED)
        assert await self.kernel.execute('3 + 4', self.dispatch) == '7'

    async def test_decline_notifies_immediately(self):
        result = await self.kernel.execute("tool.files.read('blocked')", self.dispatch)
        assert self.notice in result and 'denial-marker' in result
        assert await self.kernel.execute('3 + 4', self.dispatch) == '7'

    async def test_ordinary_error_preserves_state_without_notice(self):
        await self.kernel.execute('saved = 17', self.dispatch)
        result = await self.kernel.execute('1 / 0', self.dispatch)
        assert 'ZeroDivisionError' in result and self.notice not in result
        assert await self.kernel.execute('saved', self.dispatch) == '17'
