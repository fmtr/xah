from tokenize import open as open_python_source
from typing import Annotated, ClassVar

from acp.schema import ToolCallLocation
from parso import split_lines
from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Path
from corio.function import ccp
from xah.toolsets.base.tool import Kinds
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.python.analysis import AnalysisInput, AnalysisOutput, AnalysisTool, SymbolLocation


class Input(AnalysisInput):
    """

    Source file, line and column of the name to resolve.

    """

    action: ClassVar[str] = "Going to definition of"
    file: Annotated[Path, Permissions(Permissions.Read, resolve_project=True)] = Field(
        description="Python source file relative to the selected project.",
    )
    line: int = Field(ge=1, description="One-based line of the name to resolve.")
    column: int = Field(ge=0, description="Zero-based character column within the name.")

    @property
    def target(self) -> str:
        """

        File position of the name being resolved.

        """
        return f"{self.file.name}:{self.line}:{self.column}"

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the name being resolved.

        """
        path = (self.project or Path('.')) / self.file
        return [self.tool_location(path, line=self.line)]


class DefinitionOutput(AnalysisOutput):
    """

    Declarations found for the name at the requested position.

    """

    result_label = "definition"


class Definition(AnalysisTool, Input):
    """

    Go to the declaration of a Python name at a source location, following imports.

    """

    KIND = Kinds.READ

    @ccp
    def Output(cls) -> type[DefinitionOutput]:
        """

        Output model for found definitions.

        """
        return DefinitionOutput

    def analyze(self) -> DefinitionOutput:
        """

        Goto the declaration at the requested file position.

        """
        with open_python_source(self.file) as source:
            code = source.read()
        lines = split_lines(code)
        if self.line > len(lines):
            raise ModelRetry(f'Line {self.line} is outside `{self.file.name}` (lines 1–{len(lines)}).')
        last_column = len(lines[self.line - 1])
        if self.column > last_column:
            raise ModelRetry(f'Column {self.column} is outside line {self.line} of `{self.file.name}` (columns 0–{last_column}).')

        script = self.script(self.project, path=self.file, code=code)
        names = script.goto(self.line, self.column, follow_imports=True, follow_builtin_imports=True)
        matches = (SymbolLocation.from_name(name, excerpt=True) for name in names if self.visible(name))
        return self.result(matches, empty_message="No definition found at this location in this scope.")
