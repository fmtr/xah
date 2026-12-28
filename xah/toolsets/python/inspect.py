from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Self

from jedi.api.classes import Name
from pydantic import Field

from corio import strings
from corio.function import ccp
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.tool import Kinds
from xah.toolsets.python.analysis import AnalysisOutput, AnalysisTool, PythonObjectType, SymbolInput, SymbolLocation

if TYPE_CHECKING:
    from acp.schema import ContentToolCallContent


class Input(SymbolInput):
    """

    Qualified symbol whose definition and docs are requested.

    """

    action: ClassVar[str] = "Inspecting"


class Definition(SymbolLocation):
    """

    Declaration site with its body span, signatures, docstring and members.

    """

    start_line: Exposed[int | None] = Field(description="One-based first line of the definition body, when known.")
    end_line: Exposed[int | None] = Field(description="One-based last line of the definition body, when known.")
    signatures: Exposed[list[str]] = Field(description="Call signatures of the symbol.")
    documentation: Exposed[str] = Field(description="Docstring of the symbol.")
    members: Exposed[list[str]] = Field(description="Public declarations inside the symbol.")

    @classmethod
    def from_definition(cls, name: Name) -> Self:
        """

        Enrich a location with span, signatures, docs and members.

        """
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
    """

    Definitions found for the target symbol.

    """

    result_label = "definition"
    matches: Exposed[list[Definition]] = Field(description="Definitions found for the target.")

    def match_content(self, match: Definition) -> ContentToolCallContent:
        """

        Project a definition with its span, signatures, docs and members.

        """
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
        """

        Output model for inspected definitions.

        """
        return InspectOutput

    def analyze(self) -> InspectOutput:
        """

        Resolve the symbol and enrich each definition found.

        """
        definitions = (Definition.from_definition(name) for name in self.resolve_symbol(self.symbol))
        return self.result(definitions, empty_message="No definition found in this scope.")
