from typing import Annotated, ClassVar

from acp.schema import ToolCallLocation
from pydantic import Field

from corio import Path
from corio.function import ccp
from xah.toolsets.base.tool import Kinds
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.python.analysis import AnalysisInput, AnalysisOutput, AnalysisTool, SymbolLocation


class Input(AnalysisInput):
    action: ClassVar[str] = "Going to definition of"
    file: Annotated[Path, Permissions(Permissions.Read, resolve_project=True)] = Field(
        description="Python source file relative to the selected project.",
    )
    line: int = Field(ge=1, description="One-based line of the name to resolve.")
    column: int = Field(ge=0, description="Zero-based character column within the name.")

    @property
    def target(self) -> str:
        return f"{self.file.name}:{self.line}:{self.column}"

    @property
    def locations(self) -> list[ToolCallLocation]:
        path = (self.project or Path('.')) / self.file
        return [self.tool_location(path, line=self.line)]


class DefinitionOutput(AnalysisOutput):
    result_label = "definition"


class Definition(AnalysisTool, Input):
    """

    Go to the declaration of a Python name at a source location, following imports.

    """

    KIND = Kinds.READ

    @ccp
    def Output(cls) -> type[DefinitionOutput]:
        return DefinitionOutput

    def analyze(self) -> DefinitionOutput:
        script = self.script(self.project, path=self.file)
        names = script.goto(self.line, self.column, follow_imports=True, follow_builtin_imports=True)
        matches = (SymbolLocation.from_name(name, excerpt=True) for name in names if self.visible(name))
        return self.result(matches, empty_message="No definition found at this location in this scope.")
