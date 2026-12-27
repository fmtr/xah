from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from corio.function import cp
from corio.iterator import ilist
from corio.tools import Empty
from pydantic_ai.toolsets import CombinedToolset

from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.mcp import ToolsetMCP
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.repl.toolset import Repl

if TYPE_CHECKING:
    from xah.harness.deps import HarnessAgentDeps, HarnessDeps


@dataclass
class ToolsetsManagerAgent:
    parent: HarnessAgentDeps

    @cp
    def all(self) -> ilist[ToolsetBase]:
        return ilist(
            cls(settings=self.parent.settings, cwd=self.parent.cwd_default)
            for cls in self.parent.toolsets_classes
        )

    @cp
    def regular(self) -> ilist[Toolset]:
        return ilist(toolset for toolset in self.all if isinstance(toolset, Toolset))

    @cp
    def mcp(self) -> ilist[ToolsetMCP]:
        return ilist(toolset for toolset in self.all if isinstance(toolset, ToolsetMCP))

    @property
    def permitted(self) -> ilist[ToolsetBase]:
        from xah.options.base import Policy

        return ilist(toolset for toolset in self.all if toolset.options.cls[Policy].enabled)

    @cp
    def repl(self) -> Repl:
        repl = Repl()
        repl.manager = self
        repl.session = None
        return repl

    @cp
    def owners(self) -> dict[str, Toolset]:
        return {name: owner for owner in [self.repl, *self.regular] for name in owner.tools}

    def for_tool(self, tool_name: str, default: Toolset | None | type[Empty] = Empty) -> Toolset | None:
        if default is Empty:
            return self.owners[tool_name]
        return self.owners.get(tool_name, default)

    @property
    def combined(self) -> CombinedToolset:
        return CombinedToolset([self.repl])


@dataclass
class ToolsetsManager(ToolsetsManagerAgent):
    parent: HarnessDeps

    @cp
    def repl(self) -> Repl:
        repl = super().repl
        repl.session = self.parent.session
        return repl

    @property
    def combined(self) -> CombinedToolset:
        return CombinedToolset([self.repl.wrapper])
