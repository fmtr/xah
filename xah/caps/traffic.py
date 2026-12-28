from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic_ai import ModelMessagesTypeAdapter, RunContext
from pydantic_ai.capabilities import AbstractCapability, WrapModelRequestHandler
from pydantic_ai.messages import (
    FunctionToolResultEvent,
    InstructionPart,
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
)
from pydantic_ai.models import ModelRequestContext
from pydantic_deep import DeepAgentDeps

from corio import logs, yml
from corio.jsn import to_json
from xah.obs import logger

if TYPE_CHECKING:
    from collections.abc import AsyncIterable

    from pydantic_ai.messages import AgentStreamEvent


UNREADABLE_CHARACTER_PATTERN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ufeff]")


@dataclass(frozen=True)
class StructuredDataDeserializer:
    """

    Rebuild readable Python data from values serialized out of model messages.

    """

    value: Any

    @property
    def data(self) -> Any:
        """

        Return the decoded form of the wrapped value.

        """
        if self.is_binary:
            return self.binary_data
        if isinstance(self.value, dict):
            return {key: type(self)(value).data for key, value in self.value.items()}
        if isinstance(self.value, list | tuple):
            return [type(self)(value).data for value in self.value]
        if isinstance(self.value, str):
            return self.decoded_string
        return self.value

    @property
    def is_binary(self) -> bool:
        """

        Whether the wrapped value is an encoded binary payload.

        """
        return isinstance(self.value, dict) and self.value.get("kind") == "binary"

    @property
    def binary_data(self) -> dict[str, Any]:
        """

        Summarize a binary payload without its encoded content.

        """
        encoded = self.value["data"]
        byte_count = (len(encoded) * 3) // 4 - encoded.count("=")
        return {
            "kind": "binary",
            "media_type": self.value["media_type"],
            "bytes": byte_count,
            "identifier": self.value["identifier"],
        }

    @property
    def decoded_string(self) -> Any:
        """

        Return the JSON value the string encodes, decoded recursively.

        """
        value = self.value
        while isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return value

        if isinstance(value, dict | list):
            return type(self)(value).data
        return self.value


@dataclass(frozen=True)
class PartDeserializer:
    """

    Render one serialized message part as a compact, loggable dictionary.

    """

    source: dict[str, Any]

    fields: ClassVar[tuple[str, ...]] = ("content",)
    ignored_fields: ClassVar[frozenset[str]] = frozenset(
        {
            "id",
            "provider_details",
            "provider_name",
            "signature",
            "timestamp",
        }
    )

    @classmethod
    def from_source(cls, source: dict[str, Any]) -> PartDeserializer:
        """

        Select the deserializer registered for the part kind.

        """
        deserializer = cls.deserializers.get(source["part_kind"], GenericPartDeserializer)
        return deserializer(source)

    deserializers: ClassVar[dict[str, type[PartDeserializer]]]

    @property
    def kind(self) -> str:
        """

        The serialized part kind.

        """
        return self.source["part_kind"]

    @property
    def data(self) -> dict[str, Any]:
        """

        The compact dictionary form of this part.

        """
        data = {"kind": self.kind}
        data.update(self.selected_data)
        return data

    @property
    def selected_data(self) -> dict[str, Any]:
        """

        Decode the fields this deserializer keeps.

        """
        return {
            name: StructuredDataDeserializer(self.source[name]).data
            for name in self.fields
            if name in self.source
        }


@dataclass(frozen=True)
class ToolPartDeserializer(PartDeserializer):
    """

    Deserialize message parts that describe a tool invocation or its result.

    """

    fields: ClassVar[tuple[str, ...]] = ("tool_name", "tool_call_id")


@dataclass(frozen=True)
class ToolCallDeserializer(ToolPartDeserializer):
    """

    Deserialize a tool call together with its arguments.

    """

    fields: ClassVar[tuple[str, ...]] = (*ToolPartDeserializer.fields, "args")


@dataclass(frozen=True)
class ToolResultDeserializer(ToolPartDeserializer):
    """

    Deserialize a tool result together with its outcome and content.

    """

    fields: ClassVar[tuple[str, ...]] = (*ToolPartDeserializer.fields, "outcome", "content")


@dataclass(frozen=True)
class GenericPartDeserializer(PartDeserializer):
    """

    Deserialize any message part by keeping every field the base ignores.

    """

    @property
    def selected_data(self) -> dict[str, Any]:
        """

        Decode every field except the part kind and ignored metadata.

        """
        return {
            name: StructuredDataDeserializer(value).data
            for name, value in self.source.items()
            if name != "part_kind" and name not in self.ignored_fields
        }


PartDeserializer.deserializers = {
    "builtin-tool-call": ToolCallDeserializer,
    "builtin-tool-return": ToolResultDeserializer,
    "retry-prompt": ToolResultDeserializer,
    "tool-call": ToolCallDeserializer,
    "tool-return": ToolResultDeserializer,
}


@dataclass(frozen=True)
class MessageDeserializer:
    """

    Extract the loggable parts of serialized agent messages.

    """

    messages: list[ModelMessage]

    @property
    def serialized_messages(self) -> list[dict[str, Any]]:
        """

        The messages serialized to plain JSON-compatible dictionaries.

        """
        return ModelMessagesTypeAdapter.dump_python(self.messages, mode="json", exclude_none=True)

    @property
    def current_request_messages(self) -> list[dict[str, Any]]:
        """

        Return the trailing request messages still awaiting a model response.

        """
        current: list[dict[str, Any]] = []
        for message in reversed(self.serialized_messages):
            if message["kind"] == "response":
                break
            current.append(message)
        return list(reversed(current))

    @property
    def current_request_parts(self) -> list[dict[str, Any]]:
        """

        The deserialized parts of the pending request messages.

        """
        return self.parts(self.current_request_messages)

    @classmethod
    def parts(cls, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """

        Deserialize every part of the given serialized messages.

        """
        return [
            PartDeserializer.from_source(part).data
            for message in messages
            for part in message["parts"]
        ]


@dataclass(frozen=True)
class ResponseDeserializer(MessageDeserializer):
    """

    Expose the model side of a message exchange.

    """

    @property
    def response_parts(self) -> list[dict[str, Any]]:
        """

        The deserialized parts of the model's messages.

        """
        return self.parts(self.serialized_messages)


@dataclass(frozen=True)
class EventPartDeserializer:
    """

    Serialize a single run event part through the message adapter.

    """

    part: ModelRequestPart

    @property
    def data(self) -> dict[str, Any]:
        """

        Serialize the event part and deserialize it for logging.

        """
        message = ModelRequest(parts=[self.part])
        source = ModelMessagesTypeAdapter.dump_python([message], mode="json", exclude_none=True)[0]["parts"][0]
        return PartDeserializer.from_source(source).data


@dataclass(frozen=True)
class SetupSnapshot:
    """

    Capture the instructions and tools active for a model request.

    """

    instructions: dict[str, dict[str, Any]]
    tools: tuple[str, ...]

    @classmethod
    def from_context(cls, request_context: ModelRequestContext) -> SetupSnapshot:
        """

        Snapshot the instructions and tools of a model request.

        """
        parameters = request_context.model_request_parameters
        parts = parameters.instruction_parts or []
        instructions = InstructionDeserializer(parts)
        return cls(
            instructions=instructions.instructions,
            tools=tuple(sorted(parameters.tool_defs)),
        )

    def changes(self, previous: SetupSnapshot | None) -> dict[str, Any]:
        """

        Return the setup differences against a previous snapshot.

        """
        if previous is None:
            return self.initial_data
        changes: dict[str, Any] = {}
        changed_instructions = [
            instruction
            for key, instruction in self.instructions.items()
            if instruction != previous.instructions.get(key)
            and (instruction["content"] or previous.instructions.get(key, {}).get("content"))
        ]
        removed_instructions = [
            key
            for key, instruction in previous.instructions.items()
            if key not in self.instructions and instruction["content"]
        ]
        if changed_instructions:
            changes["instructions"] = changed_instructions
        if removed_instructions:
            changes["removed_instructions"] = removed_instructions
        if self.tools != previous.tools:
            changes["tools"] = list(self.tools)
        return changes

    @property
    def initial_data(self) -> dict[str, Any]:
        """

        Return the setup data to log when there is no previous snapshot.

        """
        data: dict[str, Any] = {}
        instructions = [
            instruction
            for instruction in self.instructions.values()
            if instruction["content"]
        ]
        if instructions:
            data["instructions"] = instructions
        if self.tools:
            data["tools"] = list(self.tools)
        return data


@dataclass(frozen=True)
class InstructionDeserializer:
    """

    Group serialized instruction parts by the source that emitted them.

    """

    parts: list[InstructionPart]

    @property
    def instructions(self) -> dict[str, dict[str, Any]]:
        """

        Map each instruction identifier to its merged content.

        """
        instructions: dict[str, dict[str, Any]] = {}
        for index, part in enumerate(self.parts):
            identifier = str(part.id) if part.id is not None else None
            key = identifier or f"unattributed:{index}"
            content = self.instruction_content(part)
            if identifier is None and not content:
                continue
            if key in instructions:
                previous_content = instructions[key]["content"]
                content = "\n\n".join(filter(None, (previous_content, content)))
            else:
                instructions[key] = {"content": ""}
                if part.id is not None:
                    instructions[key]["id"] = identifier
                    instructions[key]["source"] = str(part.id.source)
                if part.name is not None:
                    instructions[key]["name"] = part.name
            instructions[key]["content"] = content
        return instructions

    @staticmethod
    def instruction_content(part: InstructionPart) -> str:
        """

        Collapse runs of blank lines in the part's content.

        """
        return re.sub(r"\n{3,}", "\n\n", part.content).strip()


@dataclass
class SetupTracker:
    """

    Carry the last setup snapshot across the requests of one run.

    """

    snapshot: SetupSnapshot | None = None


@dataclass
class ModelTrafficLogger(AbstractCapability[DeepAgentDeps]):
    """

    Log agent setup, model requests, model responses and tool results as YAML.

    """

    label: str
    setup_tracker: SetupTracker = field(default_factory=SetupTracker)
    request_signature: str | None = None
    pending_event_parts: set[str] = field(default_factory=set)

    async def for_run(self, ctx: RunContext[DeepAgentDeps]) -> ModelTrafficLogger:
        """

        Create a fresh logger for a run, sharing the setup tracker.

        """
        return type(self)(label=self.label, setup_tracker=self.setup_tracker)

    @staticmethod
    def readable_payload(value: Any) -> Any:
        """

        Normalize escaped newlines and unreadable characters in a logged payload.

        """
        if isinstance(value, dict):
            return {key: ModelTrafficLogger.readable_payload(item) for key, item in value.items()}
        if isinstance(value, list):
            return [ModelTrafficLogger.readable_payload(item) for item in value]
        if not isinstance(value, str):
            return value

        if "\n" not in value and "\\n" in value:
            value = value.replace("\\r\\n", "\n").replace("\\n", "\n")

        value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
        value = "\n".join(line.rstrip() for line in value.split("\n"))
        return UNREADABLE_CHARACTER_PATTERN.sub("�", value)

    def log_payload(self, payload: dict[str, Any]) -> None:
        """

        Emit one normalized payload as a YAML log line.

        """
        payload = self.readable_payload(payload)
        message = yml.to_yaml({"agent": self.label, **payload})
        logger.info(logs.sanitize(message))

    def log_setup(self, request_context: ModelRequestContext) -> None:
        """

        Log setup changes since the previous request.

        """
        snapshot = SetupSnapshot.from_context(request_context)
        changes = snapshot.changes(self.setup_tracker.snapshot)
        self.setup_tracker.snapshot = snapshot
        if changes:
            self.log_payload({"event": "setup", **changes})

    def log_request(self, request_context: ModelRequestContext) -> None:
        """

        Log the request's unlogged parts once per distinct signature.

        """
        message = MessageDeserializer(request_context.messages)
        parts = self.unlogged_request_parts(message)
        signature = to_json(parts)
        if self.request_signature == signature:
            return
        self.request_signature = signature
        if parts:
            self.log_payload(
                {
                    "event": "model-request",
                    "model": request_context.model.model_id,
                    "messages": parts,
                }
            )

    def unlogged_request_parts(self, message: MessageDeserializer) -> list[dict[str, Any]]:
        """

        Return request parts that were not already logged as stream events.

        """
        parts: list[dict[str, Any]] = []
        for part in message.current_request_parts:
            signature = to_json(part)
            if signature in self.pending_event_parts:
                self.pending_event_parts.remove(signature)
                continue
            parts.append(part)
        return parts

    def log_response(self, response: ModelResponse, model_id: str) -> None:
        """

        Log the model's response parts.

        """
        message = ResponseDeserializer([response])
        self.log_payload(
            {
                "event": "model-response",
                "model": model_id,
                "messages": message.response_parts,
            }
        )

    def log_compaction(
        self,
        messages: list[ModelMessage],
        summarized: bool,
        summary: str | None,
    ) -> None:
        """

        Log the compacted messages when a summary was produced.

        """
        if not summarized:
            return

        self.log_payload(
            {
                "event": "context-compaction",
                "summary": summary,
                "messages": MessageDeserializer(messages).serialized_messages,
            }
        )

    async def wrap_model_request(
        self,
        ctx: RunContext[DeepAgentDeps],
        *,
        request_context: ModelRequestContext,
        handler: WrapModelRequestHandler,
    ) -> ModelResponse:
        """

        Log setup, request, and response around the wrapped model call.

        """
        self.log_setup(request_context)
        response = await handler(request_context)
        self.log_request(request_context)
        self.log_response(response, request_context.model.model_id)
        self.request_signature = None
        return response

    async def wrap_run_event_stream(
        self,
        ctx: RunContext[DeepAgentDeps],
        *,
        stream: AsyncIterable[AgentStreamEvent],
    ) -> AsyncIterable[AgentStreamEvent]:
        """

        Log tool results as they stream past.

        """
        async for event in stream:
            if isinstance(event, FunctionToolResultEvent):
                self.log_event_part(event)
            yield event

    def log_event_part(self, event: FunctionToolResultEvent) -> None:
        """

        Log a streamed event part unless it was already logged.

        """
        part = EventPartDeserializer(event.part).data
        signature = to_json(part)
        if signature in self.pending_event_parts:
            return
        self.pending_event_parts.add(signature)
        self.log_payload({"event": "tool-result", **part})
