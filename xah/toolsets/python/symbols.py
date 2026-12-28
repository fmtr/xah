from collections.abc import Iterator
from typing import ClassVar

from pydantic import Field

from corio.function import ccp
from xah.toolsets.python.analysis import AnalysisOutput, AnalysisTool, SymbolInput, SymbolLocation


class Input(SymbolInput):
    """

    Exact name to search for, or a qualified symbol to resolve.

    """

    action: ClassVar[str] = "Finding symbols"
    symbol: str = Field(
        description="An exact unqualified name to find throughout the workspace, or a qualified symbol to resolve.",
    )


class SymbolsOutput(AnalysisOutput):
    """

    Declarations matching the requested name.

    """

    result_label = "symbol"


class Symbols(AnalysisTool, Input):
    """

    Find Python declarations by name across the selected project and installed editable checkouts.

    """

    @ccp
    def Output(cls) -> type[SymbolsOutput]:
        """

        Output model for matching declarations.

        """
        return SymbolsOutput

    def analyze(self) -> SymbolsOutput:
        """

        Collect matching declarations into the output.

        """
        return self.result(self.find())

    def find(self) -> Iterator[SymbolLocation]:
        """

        Resolve qualified symbols or search workspace roots by name.

        """
        if "." in self.symbol:
            for name in self.resolve_symbol(self.symbol):
                yield SymbolLocation.from_name(name, excerpt=True)
            return

        seen = set()
        for root in self.roots:
            for name in self.jedi_project(root).search(self.symbol, all_scopes=True):
                path = name.module_path
                point = path, name.line, name.column
                if path is None or not path.is_relative_to(root) or point in seen:
                    continue
                if not self.visible(name) or path.is_relative_to(self.environment.venv):
                    continue
                seen.add(point)
                yield SymbolLocation.from_name(name, excerpt=True)
