from __future__ import annotations

from asyncio import to_thread
from collections.abc import Iterable
from enum import StrEnum, auto
from functools import cached_property
from importlib.metadata import distributions
from itertools import islice
from keyword import iskeyword
from json import loads
from threading import Lock
from typing import TYPE_CHECKING, ClassVar, Self
from urllib.parse import unquote, urlsplit

import jedi
from acp.schema import ContentToolCallContent, ToolCallLocation
from jedi.api.classes import Name
from jedi.api.environment import Environment
from pydantic import Field, field_validator

from corio import Path, dm, strings
from xah.class_collections import classes
from xah.options.path import PathRead
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.python.project import EnsureVenv, ProjectInput
from xah.toolsets.python.toolset import Python

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class AnalysisInput(ProjectInput):
    """

    Options shared by the semantic navigation tools.

    """

    include_dependencies: bool = Field(
        default=False,
        description="Allow installed non-editable packages in resolution and qualified lookups. Workspace scans cover the project and its editable checkouts.",
    )
    action: ClassVar[str]

    @property
    def target(self) -> str:
        """

        Short description of what the analysis targets.

        """
        raise NotImplementedError

    @property
    def title(self) -> str:
        """

        Projected title combining the action, target and project.

        """
        return f"{self.action} `{self.target}` in `{self.project or '.'}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Explain the project and import scope of the analysis.

        """
        scope = "Project and editables"
        if self.include_dependencies:
            scope = f"{scope}, plus installed packages"
        text = strings.trim(f"""
            Project: {self.project or '.'}
            Import scope: {scope}
        """)
        return [self.content_block(text)]

    @property
    def locations(self) -> list[ToolCallLocation] | None:
        """

        Location of the analyzed project root.

        """
        return [self.tool_location(self.project or '.')]


class SymbolInput(AnalysisInput):
    """

    Module or qualified symbol a navigation tool starts from.

    """

    symbol: str = Field(
        description="Python module or qualified symbol, such as package.module.Class.method.",
    )

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, symbol: str) -> str:
        """

        Reject symbols that are not dotted Python identifiers.

        """
        parts = symbol.split(".")
        if not all(part.isidentifier() and not iskeyword(part) for part in parts):
            raise ValueError("Expected a Python name or dot-separated Python identifiers.")
        return symbol

    @property
    def target(self) -> str:
        """

        The symbol being analyzed.

        """
        return self.symbol


class PythonObjectType(StrEnum):
    """

    Kind of Python object a name resolves to.

    """

    MODULE = auto()
    CLASS = auto()
    FUNCTION = auto()
    METHOD = auto()
    STATEMENT = auto()
    PARAM = auto()
    PROPERTY = auto()
    INSTANCE = auto()
    OTHER = auto()

    @classmethod
    def from_name(cls, name: Name) -> Self:
        """

        Classify a Jedi name, refining functions into methods.

        """
        if name.type != cls.FUNCTION:
            return cls._value2member_map_.get(name.type, cls.OTHER)
        parent = name.parent()
        if parent and parent.type == cls.CLASS:
            return cls.METHOD
        return cls.FUNCTION


class SymbolLocation(dm.Base):
    """

    Declaration site of one Python symbol.

    """

    name: Exposed[str] = Field(description="Simple name of the symbol.")
    qualified_name: Exposed[str | None] = Field(description="Fully qualified dotted name of the symbol, when known.")
    kind: Exposed[PythonObjectType] = Field(description="Kind of the Python object.")
    path: Exposed[Path | None] = Field(description="File containing the declaration, when known.")
    line: Exposed[int | None] = Field(description="One-based line of the declaration, when known.")
    column: Exposed[int | None] = Field(description="Zero-based character column within the declaration line, when known.")
    is_stub: Exposed[bool] = Field(description="Whether the declaration comes from a stub file.")
    excerpt: Exposed[str] = Field(default="", description="Source line of the declaration, when an excerpt was requested.")

    @classmethod
    def from_name(cls, name: Name, *, excerpt: bool = False) -> Self:
        """

        Build a location from a Jedi name, optionally with its source line.

        """
        path = name.module_path
        if path is not None:
            path = Path(path)
        source_line = ""
        if excerpt:
            source_line = name.get_line_code().strip()[:240]
        return cls(
            name=name.name,
            qualified_name=name.full_name,
            kind=PythonObjectType.from_name(name),
            path=path,
            line=name.line,
            column=name.column,
            is_stub=name.is_stub(),
            excerpt=source_line,
        )

    @property
    def summary(self) -> str:
        """

        One-line description of the declaration and its location.

        """
        label = self.qualified_name or self.name
        text = f"{self.kind} `{label}`"
        if self.path is None:
            return text
        location = str(self.path)
        if self.line is not None:
            location = f"{location}:{self.line}"
        text = f"{text} — `{location}`"
        if self.is_stub:
            text = f"{text} (stub)"
        return text


class AnalysisOutput(Output):
    """

    Symbol locations found for a target within one project scope.

    """

    project: Exposed[Path] = Field(description="Project root the analysis ran against.")
    target: Exposed[str] = Field(description="Module or qualified symbol the analysis targeted.")
    roots: Exposed[list[Path]] = Field(description="Directories scanned for the analysis.")
    include_dependencies: Exposed[bool] = Field(description="Whether installed non-editable packages were in scope.")
    matches: Exposed[list[SymbolLocation]] = Field(description="Locations found for the target.")
    truncated: Exposed[bool] = Field(default=False, description="Whether the match list was cut at the result limit.")
    empty_message: Exposed[str | None] = Field(
        default=None,
        description="Explanation shown when no matches were found.",
        exclude_if=lambda message: message is None,
    )
    result_label: ClassVar[str]

    @property
    def title(self) -> str:
        """

        Result count title for the analyzed target.

        """
        count = strings.suffix_plural(len(self.matches), self.result_label)
        if self.truncated:
            count = f"First {count}"
        return f"{count.capitalize()} for `{self.target}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the workspace header and every match.

        """
        scope = strings.join_natural(self.roots, mask="`{}`")
        header = self.content_block(strings.trim(f"""
            {self.title}
            Workspace: {scope}
        """))
        if self.empty_message is not None:
            return [header, self.content_block(self.empty_message)]
        return [header, *(self.match_content(match) for match in self.matches)]

    def match_content(self, match: SymbolLocation) -> ContentToolCallContent:
        """

        Project one match with its optional source excerpt.

        """
        text = match.summary
        if match.excerpt:
            code = self.code_block(match.excerpt, language="python")
            text = strings.trim(text, code)
        return self.content_block(text)

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Deduplicated locations of the found matches.

        """
        points = dict.fromkeys((match.path, match.line) for match in self.matches if match.path)
        return [self.tool_location(path, line=line) for path, line in points]


class AnalysisEnvironment:
    """

    Jedi environment resolved once for a project virtualenv.

    """

    def __init__(self, venv: Path) -> None:
        """

        Create the Jedi environment for one virtualenv.

        """
        self.venv = venv
        self.environment: Environment = jedi.create_environment(venv, safe=False)

    @cached_property
    def import_paths(self) -> tuple[str, ...]:
        """

        Sys path reported by the environment.

        """
        return tuple(path for path in self.environment.get_sys_path() if path)

    @property
    def editable_roots(self) -> tuple[Path, ...]:
        """

        Source checkouts of editable installs in the environment.

        """
        installed = [path for path in self.import_paths if Path(path).name == "site-packages"]
        roots = []
        for distribution in distributions(path=installed):
            text = distribution.read_text("direct_url.json")
            if not text:
                continue
            source = loads(text)
            url = urlsplit(source["url"])
            if source.get("dir_info", {}).get("editable") and url.scheme == "file":
                roots.append(Path(unquote(url.path)).resolve())
        return tuple(dict.fromkeys(roots))


class AnalysisProject(jedi.Project):
    """

    Jedi project pinned to a selected environment and import path.

    """

    def __init__(self, root: Path, environment: Environment, paths: list[str]) -> None:
        """

        Pin the project to a root, environment and import path.

        """
        super().__init__(root, sys_path=paths, smart_sys_path=False)
        self.environment = environment

    def get_environment(self) -> Environment:
        """

        Return the pinned Jedi environment.

        """
        return self.environment


# Jedi's default Parso cache can mutate parse trees shared by separate calls.
ANALYSIS_LOCK = Lock()


class AnalysisTool(Tool[Python]):
    """

    Base running Jedi semantic analysis over the selected project scope.

    """

    KIND = Kinds.SEARCH
    MAX_MATCHES: ClassVar[int] = 30

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validator ensuring the project has a usable virtualenv.

        """
        return [EnsureVenv]

    @property
    def cwd(self) -> Path:
        """

        Analyze relative to the selected project root.

        """
        return self.project

    @cached_property
    def environment(self) -> AnalysisEnvironment:
        """

        Cached Jedi environment for the project virtualenv.

        """
        return self.toolset.analysis_environment(self.project)

    @cached_property
    def roots(self) -> list[Path]:
        """

        Readable workspace directories scanned by the analysis.

        """
        candidates = [self.project, *self.environment.editable_roots]
        return [path for path in dict.fromkeys(candidates) if self.can_read(path)]

    def can_read(self, path: Path) -> bool:
        """

        Whether the path lies inside the read permission boundary.

        """
        allowed = self.ctx.deps.options.name[PathRead.__name__].value
        return Path(path).resolve().is_relative_to(allowed)

    @cached_property
    def sys_path(self) -> list[str]:
        """

        Import path scoped to the workspace and optional dependencies.

        """
        local = [str(path) for root in self.roots for path in (root / "src", root) if path.is_dir()]
        for value in self.environment.import_paths:
            path = Path(value).resolve()
            if self.include_dependencies or self.in_workspace(path):
                local.append(value)
        return list(dict.fromkeys(local))

    def in_workspace(self, path: Path) -> bool:
        """

        Whether a path belongs to the project or an editable checkout.

        """
        if path.is_relative_to(self.environment.venv):
            return False
        return any(path.is_relative_to(root) for root in self.roots)

    def jedi_project(self, root: Path) -> jedi.Project:
        """

        Build a Jedi project pinned to this analysis' environment.

        """
        return AnalysisProject(root, self.environment.environment, self.sys_path)

    def script(self, root: Path, **kwargs: str | None) -> jedi.Script:
        """

        Create a Jedi script against the pinned project.

        """
        return jedi.Script(project=self.jedi_project(root), **kwargs)

    def visible(self, name: Name) -> bool:
        """

        Whether a result lies within the analysis' scope.

        """
        if name.module_path is None:
            return self.include_dependencies
        path = Path(name.module_path).resolve()
        if not self.can_read(path):
            return False
        if self.include_dependencies:
            return True
        return self.in_workspace(path)

    def resolve_symbol(self, symbol: str) -> list[Name]:
        """

        Resolve a qualified symbol by importing its longest importable prefix.

        """
        parts = symbol.split(".")
        for split in range(len(parts), 0, -1):
            module = ".".join(parts[:split])
            expression = ".".join(("_target", *parts[split:]))
            query = strings.trim(f"""
                import {module} as _target
                {expression}
            """)
            script = self.script(self.project, code=query)
            matches = script.goto(follow_imports=True, follow_builtin_imports=True)
            matches = [name for name in matches if name.line is None or name.module_path is not None]
            if matches:
                return [name for name in matches if self.visible(name)]
        return []

    async def run(self) -> AnalysisOutput:
        """

        Run the analysis off the event loop.

        """
        return await to_thread(self.analyze_serially)

    def analyze_serially(self) -> AnalysisOutput:
        """

        Run analyze under the shared Jedi lock.

        """
        with ANALYSIS_LOCK:
            return self.analyze()

    def analyze(self) -> AnalysisOutput:
        """

        Perform the subclass-specific Jedi query.

        """
        raise NotImplementedError

    def result(self, matches: Iterable[SymbolLocation], *, empty_message: str = "No matches found.") -> AnalysisOutput:
        """

        Cap matches at the result limit and build the output.

        """
        sample = list(islice(matches, self.MAX_MATCHES + 1))
        message = None
        if not sample:
            message = empty_message
        return self.Output(
            project=self.project,
            target=self.target,
            roots=self.roots,
            include_dependencies=self.include_dependencies,
            matches=sample[:self.MAX_MATCHES],
            truncated=len(sample) > self.MAX_MATCHES,
            empty_message=message,
        )
