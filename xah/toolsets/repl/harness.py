from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.toolsets.repl.approval import CellBridge
from xah.toolsets.repl.catalog import Catalog, Files, Utils
from xah.toolsets.repl.toolset import Repl

if TYPE_CHECKING:
    from xah.harness.deps import HarnessDeps
    from xah.toolsets.base.common import ToolsetBase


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
        return [Repl, Files, Utils]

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
        return deps
