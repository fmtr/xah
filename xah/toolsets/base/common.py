from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Any, ClassVar, TypeVar

from acp.schema import ToolCallStatus
from cached_classproperty import cached_classproperty
from corio import Path, strings
from corio.function import ccp, cp
from corio.iterator import ilist
from corio.strings import get_docstring
from corio.tools import Empty
from pydantic_acp.projection import ToolProjection

from xah.class_collections import classes
from xah.options import base as options

if TYPE_CHECKING:
    from pydantic_acp import AdapterModel

    from xah.commands.base import Command
    from xah.toolsets.base.tool import Tool, ToolState


DepsT = TypeVar("DepsT", contravariant=True)
"""Agent dependency type a toolset is bound to, mirroring pydantic-ai's own parameter."""


@dataclass(kw_only=True)
class ToolsetInfo:
    """

    Agent-facing summary of a toolset and the tools it exposes.

    """

    name: str
    desc: str | None
    tools: list[str]

    @property
    def instruction(self) -> str:
        """

        Render the toolset block shown in the agent's available-toolsets list.

        """
        details = [f"Toolset ID: **{self.name}**", self.desc or ""]
        if self.tools:
            tool_names = strings.trim(*(f"- `{tool}`" for tool in self.tools))
            details.extend(("**Contains**", tool_names))
        return strings.trim(*details)


class ToolsetBase:
    """

    Shared manager-facing contract for regular and MCP toolsets.

    """

    Command: ClassVar[type[Command] | None] = None
    ID: ClassVar[str | None] = None
    DESCRIPTION: ClassVar[str | None] = None
    usage: ClassVar[str] = ''
    POLICY: ClassVar[str] = options.Policies.AUTO

    async def close_session(self) -> None:
        """

        Release resources retained across prompts when the ACP session ends.

        """

    @cached_classproperty
    def name(cls) -> str:
        """

        Toolset identifier used for naming and options.

        """
        return cls.ID or cls.__name__

    @cached_classproperty
    def description(cls) -> str | None:
        """

        Agent-facing description from the explicit field or class docstring.

        """
        if cls.DESCRIPTION:
            return cls.DESCRIPTION

        for base in cls.__mro__:
            if base is ToolsetBase:
                return None
            if description := get_docstring(base):
                return description

    @classes
    def Tools(cls) -> ilist[type[Tool]]:
        """

        Tool classes registered by this toolset.

        """
        return []

    @ccp
    def prefix(cls) -> str:
        """

        Name prefix applied to this toolset's tools.

        """
        return f'{strings.camel_to_snake(cls.name)}.'

    @classmethod
    def get_name(cls, tool_class: type[Tool]) -> str:
        """

        Return the registered, prefixed name of one of this toolset's tools.

        """
        return f"{cls.prefix}{tool_class.suffix}"

    @classmethod
    def get_suffix(cls, name: str) -> str:
        """

        Strip this toolset's prefix from a registered tool name.

        """
        return name.removeprefix(cls.prefix)

    @classmethod
    def get_tool(cls, name: str, default: Any = Empty) -> Any:
        """

        Resolve a tool class from its registered or bare name.

        Raises KeyError when the name is unknown and no default is given.

        """
        if name.startswith(cls.prefix):
            suffix = cls.get_suffix(name)
        elif '.' in name:
            if default is Empty:
                raise KeyError(name)
            return default
        else:
            suffix = name

        if default is Empty:
            return cls.Tools.suffix[suffix]
        return cls.Tools.suffix.get(suffix, default)

    @cp
    def states(self) -> dict[tuple[type[Tool], type[Tool]], ToolState]:
        """

        Build the per-tool-class state shared by every instance of a tool.

        """
        state_classes = []
        for tool_class in self.Tools:
            state_classes.append(((tool_class, tool_class), tool_class))
            state_classes.extend(
                ((tool_class, validator_class), validator_class)
                for validator_class in tool_class.Validators
            )

        return {
            state_key: state_class.State()
            for state_key, state_class in state_classes
        }

    def state_for(
        self,
        owner_class: type[Tool],
        state_class: type[Tool],
    ) -> ToolState:
        """

        Return the state shared by a tool or validator class within one owner.

        """
        return self.states[(owner_class, state_class)]

    @classmethod
    def project_start(
        cls,
        tool_name: str,
        *,
        cwd: Path | None = None,
        raw_input: Any = None,
    ) -> ToolProjection | None:
        """

        Project a tool-call start, unprojected by default.

        """
        return None

    @classmethod
    def project_progress(
        cls,
        tool_name: str,
        *,
        cwd: Path | None = None,
        raw_input: Any = None,
        raw_output: Any = None,
        serialized_output: str,
        status: ToolCallStatus,
    ) -> ToolProjection | None:
        """

        Project a tool-call result, unprojected by default.

        """
        return None

    @cp
    def info(self) -> ToolsetInfo:
        """

        Summary of the toolset and its tool names.

        """
        return ToolsetInfo(
            name=self.name,
            desc=self.description,
            tools=self.tool_names,
        )

    @property
    def tool_names(self) -> list[str]:
        """

        Registered names of the toolset's tools.

        """
        return []

    @cached_property
    def options(self) -> ilist[options.Select]:
        """

        Configuration options contributed by this toolset.

        """
        return ilist([
            options.Policy.from_value(
                name=self.name,
                value=self.POLICY,
                description=self.description,
            )
        ])

    def on_models_changed(self, models: ilist) -> None:
        """

        Forward a model-list change to the toolset's options.

        """
        for option in self.options:
            option.on_models_changed(models)

    def on_model_selected(self, model: AdapterModel) -> None:
        """

        Forward a model selection to the toolset's options.

        """
        for option in self.options:
            option.on_model_selected(model)

    def after_compress(self) -> None:
        """

        Rebuild anything compaction dropped from the conversation.

        """
        pass

    def as_acp_toolset(self) -> Any:
        """

        Adapt the toolset for the ACP runtime, identity by default.

        """
        return self
