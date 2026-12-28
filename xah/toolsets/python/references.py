from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, ClassVar

from jedi.api.classes import Name
from pydantic import Field

from corio import Path
from corio.function import ccp
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.python.analysis import AnalysisOutput, AnalysisTool, SymbolInput, SymbolLocation

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class Input(SymbolInput):
    """

    Qualified symbol whose uses are searched.

    """

    action: ClassVar[str] = "Finding uses of"


class ReferencesOutput(AnalysisOutput):
    """

    Uses found for the target, plus the declarations searched from.

    """

    result_label = "reference"
    definitions: Exposed[list[SymbolLocation]] = Field(
        default_factory=list,
        description="Declarations of the target symbol that the uses were searched from.",
    )

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the searched-from targets, then the base matches.

        """
        definitions = [self.content_block(f"Target: {match.summary}") for match in self.definitions]
        return [*definitions, *super().content]


class References(AnalysisTool, Input):
    """

    Find statically resolvable uses of a qualified Python symbol, excluding the target declaration.

    """

    @ccp
    def Output(cls) -> type[ReferencesOutput]:
        """

        Output model for found references.

        """
        return ReferencesOutput

    def analyze(self) -> ReferencesOutput:
        """

        Search workspace roots for uses of the symbol's declarations.

        """
        definitions = self.resolve_symbol(self.symbol)
        anchors = [name for name in definitions if name.module_path and name.line and name.column is not None]
        empty_message = "No statically resolvable uses found."
        if not anchors:
            empty_message = "No source declaration found for this symbol in this scope."
        result = self.result(self.find(anchors), empty_message=empty_message)
        result.definitions = [SymbolLocation.from_name(name) for name in definitions]
        return result

    def find(self, anchors: list[Name]) -> Iterator[SymbolLocation]:
        """

        Yield deduplicated uses across roots, excluding the anchors.

        """
        seen = {(name.module_path, name.line, name.column) for name in anchors}
        for root in self.roots:
            for name in self.references_in(root, anchors):
                point = name.module_path, name.line, name.column
                if point in seen:
                    continue
                seen.add(point)
                yield SymbolLocation.from_name(name, excerpt=True)

    def references_in(self, root: Path, anchors: list[Name]) -> Iterator[Name]:
        """

        Collect visible references to each anchor within one root.

        """
        for anchor in anchors:
            script = self.script(root, path=anchor.module_path)
            for name in script.get_references(anchor.line, anchor.column, include_builtins=False):
                path = name.module_path
                if path and path.is_relative_to(root) and self.visible(name):
                    yield name
