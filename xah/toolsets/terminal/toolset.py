from __future__ import annotations

from typing import TYPE_CHECKING

from corio import Path, strings
from corio.function import ccp, cp
from corio.iterator import ilist
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset

from xah.toolsets.terminal.terminal import Terminal

if TYPE_CHECKING:
    from xah.settings import Settings


class Terminals(Toolset):
    """

    Start and manage background shell commands.

    """

    def __init__(self, settings: Settings, cwd: Path) -> None:
        self.shell = settings.shell
        super().__init__(settings=settings, cwd=cwd)

    @ccp
    def usage(cls) -> str:
        from xah.toolsets.fs.read import Read
        from xah.toolsets.fs.search import Search
        from xah.toolsets.fs.toolset import Files
        from xah.toolsets.terminal.send import Send
        from xah.toolsets.terminal.status import Status
        from xah.toolsets.utils.sleep import Sleep
        from xah.toolsets.utils.toolset import Utils

        status = cls.get_name(Status)
        return strings.trim(f"""
            Use `tool.{status}()` without a terminal ID to list current statuses.
            Pass `terminal_id=result.terminal.id` to refresh one process's status.
            Read `result.terminal.transcript` for small logs. For large or background logs:

            - Inspect `result.path` with `tool.{Files.get_name(Read)}` using a negative offset for the tail, or search with `tool.{Files.get_name(Search)}`.
            - Use `tool.{cls.get_name(Send)}` to interact with a running terminal.
            - Wait for completion feedback or use `tool.{Utils.get_name(Sleep)}`. Don't repeatedly poll `tool.{status}`.
        """)

    @cp
    def terminals(self) -> ilist[Terminal]:
        return ilist()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        from xah.toolsets.terminal.status import Status
        from xah.toolsets.terminal.kill import Kill
        from xah.toolsets.terminal.send import Send

        return [Status, Kill, Send]
