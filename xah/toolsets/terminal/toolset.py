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
        """

        Use the configured shell for new terminal commands.

        """
        self.shell = settings.shell
        super().__init__(settings=settings, cwd=cwd)

    @ccp
    def usage(cls) -> str:
        """

        Guidance on reading terminal logs without polling.

        """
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
            Run, status and send results expose metadata without printing the log.
            `result.terminal.transcript` reads the saved log on access; print a small slice to see it.
            For large logs, inspect `result.terminal.output_path` with `tool.{Files.get_name(Read)}`
            and a bounded range (negative offset for the tail), or search with `tool.{Files.get_name(Search)}`.

            - Use `tool.{cls.get_name(Send)}` to deliver input to a running terminal. A receipt confirms the write, not the process's response.
            - Wait for completion feedback or use `tool.{Utils.get_name(Sleep)}`. Don't repeatedly poll `tool.{status}`.
        """)

    @cp
    def terminals(self) -> ilist[Terminal]:
        """

        Live terminals managed by this toolset.

        """
        return ilist()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Terminal tools exposed by this toolset.

        """
        from xah.toolsets.terminal.status import Status
        from xah.toolsets.terminal.kill import Kill
        from xah.toolsets.terminal.send import Send

        return [Status, Kill, Send]
