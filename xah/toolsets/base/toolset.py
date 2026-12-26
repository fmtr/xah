from __future__ import annotations

import traceback
from collections.abc import Awaitable, Callable
from functools import cached_property
from typing import Any, ClassVar, Generic

from cached_classproperty import cached_classproperty
from pydantic import ValidationError, ConfigDict
from pydantic_ai import ModelRetry, RunContext, Tool as PydanticTool, ToolFailed
from pydantic_ai.messages import InstructionPart, SystemPromptPart
from pydantic_ai.toolsets import FunctionToolset, ToolsetTool
from pydantic_ai.tools import ToolDefinition
from pydantic_acp.projection import ToolProjection
from acp.schema import ToolCallStatus

from corio import Path, strings
from corio.iterator import ilist
from xah.obs import logger
from xah.toolsets.base.approval import ApprovalRequiredToolsetMetadata
from xah.toolsets.base.common import DepsT, ToolsetBase
from xah.toolsets.base.common import ToolsetInfo as ToolsetInfo
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.output import (
    InvalidInputOutput,
    Output,
    OutputString,
    ProjectionErrorOutput,
)
from xah.toolsets.base.input import Input
from xah.toolsets.base.projection.input import ProjectionRequestInput
from xah.toolsets.base.projection.output import ProjectionRequestOutput
from xah.toolsets.base.tool import Tool, Validation


class Toolset(ToolsetBase, FunctionToolset[DepsT], Generic[DepsT]):
    """

    Base class for a named group of framework-registered tools.

    """

    model_config = ConfigDict(ignored_types=(cached_classproperty,))

    MAX_INLINE_OUTPUT_LENGTH: ClassVar[int] = Threshold.INLINE_OUTPUT_CHARS

    @property
    def tool_names(self) -> list[str]:
        """

        List the bare names of every tool this toolset exposes.

        """
        return [tool_class.suffix for tool_class in self.Tools]

    async def get_instructions(self, ctx: RunContext[DepsT]) -> list[InstructionPart]:
        """

        Collect the tool-level instructions contributed by this toolset's tools.

        """
        return [part for tool in self.Tools for part in tool.get_instructions(self)]

    @classmethod
    def project_start(
        cls,
        tool_name: str,
        *,
        cwd: Path | None = None,
        raw_input: Any = None,
    ) -> ToolProjection | None:
        """

        Project a pending tool call from its raw arguments before it runs.

        """
        tool_class = cls.get_tool(tool_name, None)
        if tool_class is None:
            return None

        request = ProjectionRequestInput(
            tool_cls=tool_class,
            toolset_cls=cls,
            raw_input=raw_input,
            cwd=cwd,
        )
        input_class = tool_class.input or Input
        try:
            input = input_class.model_validate(raw_input)
        except ValidationError:
            invalid = InvalidInputOutput()
            invalid.request = request
            try:
                return invalid.projection
            except Exception as exception:
                return cls.projection_error(exception, request)
        input.request = request
        try:
            return input.projection
        except Exception as exception:
            return cls.projection_error(exception, request)

    @staticmethod
    def projection_error(
        exception: Exception,
        request: ProjectionRequestInput | ProjectionRequestOutput,
    ) -> ToolProjection:
        """

        Project a failed projection as an error the agent and UI can still see.

        """
        logger.error(f"Tool projection failed: {exception}", _exc_info=True)
        stack_trace = "".join(traceback.format_exception(exception))
        return ProjectionErrorOutput(stack_trace=stack_trace, request=request).projection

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

        Project a tool call's partial result while it is still running.

        """
        tool_class = cls.get_tool(tool_name, None)
        if tool_class is None:
            return None

        projection_request = ProjectionRequestInput(
            tool_cls=tool_class,
            toolset_cls=cls,
            raw_input=raw_input,
            cwd=cwd,
        )
        input_class = tool_class.input or Input
        try:
            input = input_class.model_validate(raw_input)
        except ValidationError:
            return None

        input.request = projection_request
        output = Output.from_result(raw_output)
        request = ProjectionRequestOutput(
            tool_cls=tool_class,
            toolset_cls=cls,
            raw_input=raw_input,
            input=input,
            cwd=cwd,
            serialized_output=serialized_output,
            status=status,
        )
        output.request = request
        try:
            return output.projection
        except Exception as exception:
            return cls.projection_error(exception, request)

    def __init__(self, activated: bool = True, **kwargs: Any) -> None:
        del kwargs
        self.activated = activated
        self.structured_results = False
        super().__init__(id=self.name)
        for tool_class in self.Tools:
            self.register(tool_class)

    @staticmethod
    def feedback(ctx: RunContext, message: str | SystemPromptPart) -> None:
        """

        Send an out-of-band note from a tool to the running harness.

        """
        ctx.deps.feedback.notify(message)

    async def raise_errors(
        self,
        method: Callable[..., Awaitable[Any]],
        *args: Any,
        is_stacktrace_private: bool = True,
    ) -> Any:
        """

        Run a tool hook, converting unexpected failures into tool failures.

        """
        try:
            return await method(*args)
        except (ModelRetry, ToolFailed):
            raise
        except Exception as exception:
            logger.error(str(exception), _exc_info=True)
            if is_stacktrace_private:
                raise ToolFailed("Internal error")
            stack_trace = "".join(traceback.format_exception(exception))
            raise ToolFailed(stack_trace)

    def register(self, tool_class: type[Tool]) -> None:
        """

        Register the framework-facing constructor for a tool class.

        """
        async def get_instance(
            ctx: RunContext[DepsT],
            **tool_args: Any,
        ) -> Tool:
            return self.instances.call_id[ctx.tool_call_id]

        pydantic_tool = PydanticTool.from_schema(
            function=get_instance,
            name=self.get_name(tool_class),
            description=tool_class.description,
            json_schema=tool_class.model_json_schema(),
            takes_ctx=True,
        )
        self.add_tool(pydantic_tool)

    def after_compress(self) -> None:
        """

        Compact every tool state after the conversation history is compressed.

        """
        for state in self.states.values():
            state.after_compress()

    @cached_property
    def wrapper(self) -> ApprovalRequiredToolsetMetadata[DepsT]:
        """

        Wrap this toolset so the framework requests approval before tool calls.

        """
        return ApprovalRequiredToolsetMetadata(self, self.validate)

    def as_acp_toolset(self) -> ApprovalRequiredToolsetMetadata[DepsT]:
        """

        Return the toolset object handed to the ACP agent.

        """
        return self.wrapper

    @cached_property
    def instances(self) -> ilist[Tool]:
        """

        Track the tool instances validated but not yet finished.

        """
        return ilist()

    @cached_property
    def outputs(self) -> ilist[Output] | None:
        """

        Collect this toolset's outputs when output capture is enabled.

        """
        return None

    def enable_output_capture(self) -> None:
        """

        Start recording this toolset's outputs for the current prompt.

        """
        if self.outputs is None:
            self.outputs = ilist()

    @staticmethod
    def validation_error_message(error: ValidationError) -> str:
        """

        Flatten a pydantic input error into one agent-readable message.

        """
        details = error.errors(
            include_context=False,
            include_input=False,
            include_url=False,
        )
        messages = []
        for detail in details:
            location = ".".join(str(part) for part in detail["loc"])
            description = detail["msg"]
            messages.append(strings.join((location, description), sep=": "))

        return strings.trim(*messages)

    def init_tool(
        self,
        ctx: RunContext[DepsT],
        tool_def: ToolDefinition,
        tool_args: dict[str, Any],
    ) -> Tool:
        """

        Build a tool instance from the framework's arguments, retrying bad input.

        """
        tool_class = self.get_tool(tool_def.name)
        try:
            instance = tool_class(
                ctx=ctx,
                toolset=self,
                state=self.state_for(tool_class, tool_class),
                **tool_args,
            )
        except ValidationError as error:
            raise ModelRetry(self.validation_error_message(error)) from error
        return instance

    async def validate(
        self,
        ctx: RunContext[DepsT],
        tool_def: ToolDefinition,
        tool_args: dict[str, Any],
    ) -> Validation:
        """

        Validate a tool call and retain the instance for the later tool call.

        """
        instance = self.init_tool(ctx, tool_def, tool_args)
        self.instances.append(instance)
        keep_instance = False
        try:
            await self.raise_errors(instance.validate)
            if instance.validation.messages.errors:
                raise ModelRetry(instance.validation.messages.errors.text)
            keep_instance = True
            return instance.validation
        finally:
            if not keep_instance:
                self.instances.remove(instance)

    async def after_approval(self, instance: Tool) -> None:
        """

        Run post-approval hooks once the user has approved a tool call.

        """
        await self.raise_errors(instance.after_approval)
        for validator in instance.validators:
            await self.raise_errors(validator.after_approval)

    async def after_decline(self, tool_call_id: str) -> None:
        """

        Run post-decline hooks and discard the declined tool instance.

        """
        instance = self.instances.call_id[tool_call_id]
        try:
            await self.raise_errors(instance.after_decline)
            for validator in instance.validators:
                await self.raise_errors(validator.after_decline)
        finally:
            self.instances.remove(instance)

    def externalize_output(self, output: Output, tool: Tool) -> Output:
        """

        Replace an oversized tool output with a reference to its artifact file.

        """
        if not tool.EXTERNALIZE_OUTPUT:
            return output

        serialized = output.serialized_text
        if len(serialized) <= self.MAX_INLINE_OUTPUT_LENGTH:
            return output

        directory = tool.ctx.deps.artifacts_dir
        directory.mkdirf()
        suffix = "txt" if isinstance(output, OutputString) else "json"
        artifact = directory / f"{tool.call_id}.{suffix}"
        artifact.write_text(serialized)
        from xah.toolsets.fs.toolset import Files

        message = strings.trim(f"""
            Tool completed successfully. Full output saved to: `{artifact}`
            Use `{Files.name}` tools to inspect its output.
        """)
        return OutputString(
            output=message,
            call_id=output.call_id,
            request=output.request,
        )

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[DepsT],
        tool: ToolsetTool[DepsT],
    ) -> Output:
        """

        Execute the retained tool instance after validation and approval.

        """
        if ctx.tool_call_id not in self.instances.call_id:
            await self.validate(ctx, tool.tool_def, tool_args)
        instance = self.instances.call_id[ctx.tool_call_id]
        try:
            instance = await super().call_tool(name, tool_args, ctx, tool)
            if ctx.tool_call_approved:
                await self.after_approval(instance)

            run_result = await self.raise_errors(
                instance.on_run,
                is_stacktrace_private=instance.is_stacktrace_private,
            )
        finally:
            self.instances.remove(instance)

        if instance.validation.messages.warnings:
            instance.feedback(
                strings.trim(
                    f"The {name} tool completed, but issued the following warnings. Avoid these issues in subsequent calls.",
                    instance.validation.messages.warnings.text,
                )
            )

        output = Output.from_result(run_result)
        output.call_id = ctx.tool_call_id
        if self.structured_results:
            return output
        output = self.externalize_output(output, instance)
        if self.outputs is not None:
            self.outputs.append(output)
        return output.agent
