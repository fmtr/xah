from __future__ import annotations

from enum import StrEnum, auto
from functools import cached_property
from typing import TYPE_CHECKING, Any, ClassVar, Generic, Self, TypeVar

from cached_classproperty import cached_classproperty
from pydantic import ConfigDict, Field, InstanceOf, model_validator
from pydantic.json_schema import SkipJsonSchema

from pydantic_ai import RunContext
from pydantic_ai.messages import SystemPromptPart

from corio import Path, dm, strings
from corio.function import ccp, cp
from corio.iterator import ilist
from corio.strings import get_docstring
from xah.class_collections import classes
from xah.options.base import Policies, Policy
from xah.options.path import PathCwd
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.fs.permissions import Permissions

if TYPE_CHECKING:
    from xah.harness.deps import HarnessAgentDeps
    from xah.toolsets.base.toolset import Toolset


class Kinds(StrEnum):
    """

    Action a tool performs, used for policy and approval decisions.

    """

    READ = auto()
    EDIT = auto()
    DELETE = auto()
    MOVE = auto()
    SEARCH = auto()
    THINK = auto()
    FETCH = auto()
    SWITCH_MODE = auto()
    OTHER = auto()


class ToolState(dm.Base):
    """

    Serializable state shared by instances of one tool class.

    """

    def after_compress(self) -> None:
        """

        Rebuild anything compaction dropped from the conversation.

        """


class MessageList(ilist[str]):
    """

    Validation messages that render as one block.

    """

    @property
    def text(self) -> str:
        """

        Join the messages into one block.

        """
        return "\n".join(self)


class Messages(dm.Base):
    """

    Validation messages grouped by how they reach the agent.

    """

    approval: MessageList = Field(default_factory=MessageList)
    decline: MessageList = Field(default_factory=MessageList)
    errors: MessageList = Field(default_factory=MessageList)
    warnings: MessageList = Field(default_factory=MessageList)


class ValidationAbort(Exception):
    """

    Signal that validation must stop and report an error.

    """


class Validation(dm.Base):
    """

    Result of validating one tool call, including whether approval is required.

    """

    messages: Messages = Field(default_factory=Messages)
    approval: bool = False
    requestable: bool = Field(default=False, exclude_if=lambda value: not value)
    abort: bool = False

    def __bool__(self) -> bool:
        """

        Truth when the call requires approval.

        """
        return self.approval


ToolsetT = TypeVar("ToolsetT", bound=ToolsetBase)
"""Toolset class a tool is registered by, so ``self.toolset`` resolves concretely."""


class Tool(dm.Base, Generic[ToolsetT]):
    """

    One tool exposed to the model: its input, validation and run contract.

    """

    model_config = ConfigDict(arbitrary_types_allowed=True)
    KIND: ClassVar[Kinds] = Kinds.OTHER

    ctx: SkipJsonSchema[InstanceOf[RunContext]] = Field(exclude=True)
    toolset: SkipJsonSchema[ToolsetT] = Field(exclude=True)
    validation: SkipJsonSchema[InstanceOf[Validation]] = Field(
        default_factory=Validation,
        exclude=True,
    )

    @ccp
    def State(cls) -> type[ToolState]:
        """

        State class shared by every instance of this tool class.

        """
        return ToolState

    @ccp
    def input(cls) -> type[InputBase] | None:
        """

        Input model this tool declares, if any.

        """
        for base in cls.__mro__:
            if base is InputBase or issubclass(base, Tool):
                continue
            if issubclass(base, InputBase):
                return base
        return None

    state: SkipJsonSchema[InstanceOf[ToolState]] | None = Field(
        default=None,
        exclude=True,
    )

    @cp
    def call_id(self) -> str:
        """

        Identifier of the model's tool call.

        """
        return self.ctx.tool_call_id

    def model_post_init(self, __context: Any) -> None:
        """

        Attach the shared state object when none was supplied.

        """
        if self.state is None:
            self.state = self.State()

    NAME: ClassVar[str | None] = None
    DESCRIPTION: ClassVar[str | None] = None

    @cached_classproperty
    def suffix(cls) -> str:
        """

        Tool name without its toolset prefix.

        """
        return strings.camel_to_snake(cls.NAME or cls.__name__)

    @cached_classproperty
    def description(cls) -> str | None:
        """

        Agent-facing tool description taken from the class docstring.

        """
        if cls.DESCRIPTION:
            return cls.DESCRIPTION

        for base in cls.__mro__:
            if description := get_docstring(base):
                return description
        return None

    @classmethod
    def usage(cls, toolset: type[Toolset]) -> str:
        """

        Guidance for this registration in Code Mode discovery.

        """
        return ''

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Extra tool classes that validate this tool's call.

        """
        return []

    @cp
    def validators(self) -> ilist[Self]:
        """

        Instantiate this tool's validators sharing its validation and state.

        """
        validators = ilist()
        for validator_class in self.Validators:
            validator = validator_class.model_validate(self, from_attributes=True)
            validator.validation = self.validation
            validator.state = self.toolset.state_for(type(self), validator_class)
            validators.append(validator)
        return validators

    @cached_property
    def cwd(self) -> Path:
        """

        Working directory configured for the run.

        """
        return self.ctx.deps.options.cls[PathCwd].value

    @property
    def deps(self) -> HarnessAgentDeps:
        """

        Harness dependencies of the run performing this tool call.

        """
        return self.ctx.deps

    @model_validator(mode="after")
    def resolve_paths(self) -> Self:
        """

        Resolve every path field against its declared permissions.

        """
        for name, field in type(self).model_fields.items():
            for metadata in field.metadata:
                if not isinstance(metadata, Permissions):
                    continue
                raw = getattr(self, name)
                if raw is None and not metadata.default_to_cwd:
                    break
                value = self.resolve(raw, metadata)
                setattr(self, name, value)
                break
        return self

    def resolve(
        self,
        path: Path | list[Path] | None,
        metadata: Permissions,
    ) -> Path | list[Path]:
        """

        Resolve one path against the run's working directory and permissions.

        """
        if type(path) is list:
            return [self.resolve(item, metadata) for item in path]

        if metadata.resolve_project:
            cwd = self.project
        else:
            cwd = self.ctx.deps.options.cls[PathCwd].value

        checked = metadata.resolve(self.ctx.deps, Path(cwd) / Path(path or cwd))
        if metadata.preserve_input and path is not None:
            return path
        return checked

    @cached_property
    def name(self) -> str:
        """

        Registered tool name including its toolset prefix.

        """
        return self.toolset.get_name(type(self))

    @cached_property
    def policy(self) -> Policy:
        """

        Approval policy option for this toolset.

        """
        return self.toolset.options.cls[Policy]

    @cached_property
    def approval(self) -> bool:
        """

        Whether this policy requires approval for calls.

        """
        return self.policy.approval

    @cached_property
    def is_auto(self) -> bool:
        """

        Return whether the toolset uses automatic approval policy.

        """
        return self.policy.value == Policies.AUTO

    @property
    def is_stacktrace_private(self) -> bool:
        """

        Whether tool stack traces are hidden from the model by default.

        """
        return self.ctx.deps.settings.is_stacktrace_private_default

    @property
    def messages(self) -> MessageList:
        """

        Message list this tool should report problems into.

        """
        if self.is_auto:
            return self.validation.messages.errors

        return self.validation.messages.warnings

    def feedback(self, message: str | SystemPromptPart) -> None:
        """

        Send an out-of-band note about this call to the running harness.

        """
        from xah.toolsets.base.toolset import Toolset

        feedback = message if isinstance(message, str) else message.content
        feedback = strings.trim(
            f"{self.name} ({self.ctx.tool_call_id}) reported:",
            feedback,
        )
        Toolset.feedback(self.ctx, feedback)

    async def validate(self) -> None:
        """

        Run this tool's validators and record their approval and errors.

        """
        self.validation.approval = self.approval
        for validator in self.validators:
            try:
                await validator.validate()
            except ValidationAbort as exception:
                if message := str(exception):
                    self.validation.messages.errors.append(message)
                self.validation.abort = True
            if self.validation.abort:
                break

    async def run(self) -> Any:
        """

        Perform the tool call and return its raw result.

        """
        raise NotImplementedError

    async def on_run(self) -> Any:
        """

        Entry point that runs the tool; wrappers may override.

        """
        return await self.run()

    async def after_approval(self) -> None:
        """

        Apply side effects once the user has approved this call.

        """

    async def after_decline(self) -> None:
        """

        Undo preparation once the user has declined this call.

        """
