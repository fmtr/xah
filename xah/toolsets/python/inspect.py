from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Self

from jedi.api.classes import Name

from corio import strings
from corio.function import ccp
from xah.toolsets.base.tool import Kinds
from xah.toolsets.python.analysis import AnalysisOutput, AnalysisTool, PythonObjectType, SymbolInput, SymbolLocation

if TYPE_CHECKING:
    from acp.schema import ContentToolCallContent


class Input(SymbolInput):
    action: ClassVar[str] = "Inspecting"


class Definition(SymbolLocation):
    start_line: int | None
    end_line: int | None
    signatures: list[str]
    documentation: str
    members: list[str]

    @classmethod
    def from_definition(cls, name: Name) -> Self:
        location = SymbolLocation.from_name(name)
        start_line = end_line = None
        if start := name.get_definition_start_position():
            start_line = start[0]
        if end := name.get_definition_end_position():
            end_line = end[0]
        members = []
        if location.kind in {PythonObjectType.CLASS, PythonObjectType.MODULE}:
            members = sorted({member.name for member in name.defined_names() if not member.name.startswith("_")})
        signatures = []
        if location.kind in {PythonObjectType.CLASS, PythonObjectType.FUNCTION, PythonObjectType.METHOD}:
            signatures = [signature.to_string() for signature in name.get_signatures()]
        return cls(
            **location.model_dump(),
            start_line=start_line,
            end_line=end_line,
            signatures=signatures,
            documentation=name.docstring(raw=True),
            members=members,
        )


class InspectOutput(AnalysisOutput):
    result_label = "definition"
    matches: list[Definition]

    def match_content(self, match: Definition) -> ContentToolCallContent:
        sections = [match.summary]
        if match.start_line is not None and match.end_line is not None:
            sections.append(f"Lines: {match.start_line}–{match.end_line}")
        if match.signatures:
            signatures = strings.join(match.signatures, sep="\n")
            sections.append(self.code_block(signatures, language="python"))
        if match.documentation:
            sections.append(match.documentation)
        if match.members:
            members = strings.join_natural(match.members, mask="`{}`")
            sections.append(f"Public declarations: {members}")
        return self.content_block(strings.trim(*sections))


class Inspect(AnalysisTool, Input):
    """

    Inspect a qualified Python symbol for its definition, signature, docs, and public declarations.

    """

    KIND = Kinds.READ

    @ccp
    def Output(cls) -> type[InspectOutput]:
        return InspectOutput

    def analyze(self) -> InspectOutput:
        definitions = (Definition.from_definition(name) for name in self.resolve_symbol(self.symbol))
        return self.result(definitions, empty_message="No definition found in this scope.")
