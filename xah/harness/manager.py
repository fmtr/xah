from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

from corio.function import cp
from corio.iterator import ilist
from corio.tools import Empty
from pydantic_ai.toolsets import CombinedToolset

from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.mcp import ToolsetMCP
from xah.toolsets.base.toolset import Toolset

if TYPE_CHECKING:
    from xah.harness.deps import HarnessAgentDeps


@dataclass
class ToolsetsManagerAgent:
    """

    Instantiate and select the toolsets available to one agent.

    """

    parent: HarnessAgentDeps

    @cp
    def classes(self) -> Sequence[type[ToolsetBase]]:
        return self.parent.toolsets_classes

    @cp
    def all(self) -> ilist[ToolsetBase]:
        """

        Build every declared toolset, activating only the management set by default.

        """
        has_management = any(cls.IS_MANAGEMENT for cls in self.classes)
        toolsets = []
        for toolset_class in self.classes:
            activated = not has_management or toolset_class.IS_MANAGEMENT
            toolsets.append(
                toolset_class(
                    settings=self.parent.settings,
                    cwd=self.parent.cwd_default,
                    activated=activated,
                )
            )

        return ilist(toolsets)

    @cp
    def regular(self) -> ilist[Toolset]:
        return ilist(toolset for toolset in self.all if isinstance(toolset, Toolset))

    @cp
    def mcp(self) -> ilist[ToolsetMCP]:
        return ilist(toolset for toolset in self.all if isinstance(toolset, ToolsetMCP))

    @property
    def is_managed(self) -> bool:
        """

        Report whether a management toolset controls the other toolsets.

        """
        return any(toolset.IS_MANAGEMENT for toolset in self.permitted)

    @property
    def activated(self) -> ilist[ToolsetBase]:
        return ilist(toolset for toolset in self.all if toolset.activated)

    @property
    def permitted(self) -> ilist[ToolsetBase]:
        """

        Toolsets whose policy is not disabled.

        """
        from xah.options.base import Policy

        return ilist(
            toolset
            for toolset in self.all
            if toolset.options.cls[Policy].enabled
        )

    @property
    def agent(self) -> ilist[ToolsetBase]:
        """

        Toolsets actually registered on the agent for the current policy state.

        """
        permitted = self.permitted
        if not self.is_managed:
            return permitted
        return ilist(toolset for toolset in permitted if toolset.activated)

    @property
    def regular_agent(self) -> ilist[Toolset]:
        return ilist(toolset for toolset in self.agent if isinstance(toolset, Toolset))

    def for_tool(
        self,
        tool_name: str,
        default: Toolset | None | type[Empty] = Empty,
    ) -> Toolset | None:
        """

        Find a registered tool's owner independently of model visibility.

        """
        for toolset in self.regular:
            if tool_name in toolset.tools:
                return toolset
        if default is not Empty:
            return default
        raise KeyError(tool_name)

    @property
    def combined(self) -> CombinedToolset:
        return CombinedToolset(self.agent)


@dataclass
class ToolsetsManager(ToolsetsManagerAgent):
    """

    Toolset manager for a harness that routes calls through approval wrappers.

    """

    @property
    def wrapped(self) -> ilist[Toolset]:
        return ilist(toolset.wrapper for toolset in self.regular_agent)

    @property
    def combined(self) -> CombinedToolset:
        toolsets = [toolset.as_acp_toolset() for toolset in self.agent]
        return CombinedToolset(toolsets)
