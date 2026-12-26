from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.toolsets.repl.approval import CellBridge
from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.toolset import Repl

if TYPE_CHECKING:
    from xah.harness.deps import HarnessDeps
    from xah.toolsets.base.common import ToolsetBase
    from xah.toolsets.base.tool import Tool


class CodeHarness(HarnessAcp):
    """

    Code Mode: the agent sees only the REPL, whose cells call nested tools.

    """

    instructions = """
        Use the persistent Python REPL for workspace tasks.
        Discover nested tools with tool.list() and tool.files.info().
        """

    @classes
    def Toolsets(cls) -> list[type[ToolsetBase]]:
        from xah.toolsets.fs.toolset import Files
        from xah.toolsets.utils.toolset import Utils

        return [Repl, Files, Utils]

    @classes
    def Nested(cls) -> list[type[Tool]]:
        """

        Tools the cells may call, addressed as tool.<namespace>.<tool>.

        """
        from xah.toolsets.fs.edit import Edit
        from xah.toolsets.fs.read import Read
        from xah.toolsets.fs.read_line import ReadLine
        from xah.toolsets.fs.search import Search
        from xah.toolsets.utils.time import Time

        return [Read, ReadLine, Search, Edit, Time]

    @cached_property
    def catalog(self) -> Catalog:
        return Catalog.from_harness(type(self))

    @cached_property
    def approval_bridge(self):
        return CellBridge(enable_persistent_choices=True, source=self.agent_source)

    @cached_property
    def deps(self) -> HarnessDeps:
        deps = super().deps
        repl = deps.toolsets.all.name[Repl.name]
        repl.session = self.session
        repl.catalog = self.catalog
        for owner in self.catalog.toolsets:
            deps.toolsets.all.name[owner.name].structured_results = True
        return deps
