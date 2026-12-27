from __future__ import annotations

import asyncio
from functools import cached_property
from typing import TYPE_CHECKING, Annotated, Any, ClassVar

from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Constants, Path, dm, strings
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files as FilesToolset

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from corio.iterator import ilist
    from corio.path.search import Contents, Files, SearchResult

    from xah.toolsets.base.projection.base import ProjectionContent


class SearchFile(dm.Base):
    path: Exposed[Path]
    size: Exposed[int]


class SearchMatch(dm.Base):
    line_number: Exposed[int]
    line_text: Exposed[str]


class SearchMatchGroup(dm.Base):
    path: Exposed[Path]
    matches: Exposed[list[SearchMatch]]


class SearchOutput(Output):
    truncated: Exposed[bool] = Field(
        default=False,
        description="Whether the result cap cut off further results.",
    )

    @property
    def summary(self) -> str:
        raise NotImplementedError

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.summary)]


class SearchFilesOutput(SearchOutput):
    path: Exposed[Path]
    root: Exposed[Path]
    files: Exposed[list[SearchFile]]

    @property
    def title(self) -> str:
        count = strings.suffix_plural(len(self.files), "result")
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {count}"

    @property
    def summary(self) -> str:
        if not self.files:
            return f"No files found in {self.path}"

        lines = []
        for file in self.files:
            lines.extend((str(file.path), f"{file.size}b"))
        return strings.join(lines, sep="\n")

    @property
    def paths(self) -> Exposed[list[Path]]:
        """

        Matching paths relative to the search root.

        """
        return [file.path for file in self.files]

    def largest(self, n: int = 10) -> Exposed[list[SearchFile]]:
        """

        Return the n largest matching files, biggest first.

        """
        return sorted(self.files, key=lambda file: file.size, reverse=True)[:n]


class SearchContentOutput(SearchOutput):
    root: Path
    pattern: Exposed[str]
    groups: Exposed[list[SearchMatchGroup]]

    @property
    def title(self) -> str:
        match_count = sum(len(group.matches) for group in self.groups)
        count = strings.suffix_plural(match_count, "result")
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {count}"

    @property
    def summary(self) -> str:
        if not self.groups:
            return f"No matches for '{self.pattern}'"

        groups = []
        for group in self.groups:
            lines = [str(group.path)]
            lines.extend(
                f"{match.line_number}:{match.line_text[:100]}"
                for match in group.matches
            )
            groups.append(strings.join(lines, sep="\n"))
        return strings.join(groups, sep="\n-\n")

    @property
    def paths(self) -> Exposed[list[Path]]:
        """

        Paths with matches, relative to the search root.

        """
        return [group.path for group in self.groups]

    @property
    def locations(self) -> list[ToolCallLocation]:
        locations = []
        for group in self.groups:
            path = self.root / group.path
            for match in group.matches:
                locations.append(self.tool_location(path, line=match.line_number - 1))
        return locations


class SearcherBase:
    """

    Run one ripgrep search and convert its results into a tool output.

    """

    MAX_RESULTS: ClassVar[int] = 100
    SEARCH_TIMEOUT: ClassVar[int] = 30

    def __init__(self, tool: Search) -> None:
        self.tool = tool

    @cached_property
    def search_root(self) -> Path:
        if self.tool.path.is_dir():
            return self.tool.path
        return self.tool.path.parent

    @cached_property
    def search_kwargs(self) -> dict[str, Any]:
        search_kwargs = dict(no_ignore=True, hidden=True)
        root = self.search_root.resolve()
        roots = [root.as_posix().lstrip('/'), root.relative_to(Path.cwd(), walk_up=True).as_posix()]
        globs = []
        for prefix, patterns in [('', self.tool.include), ('!', self.tool.exclude)]:
            for pattern in patterns:
                glob = pattern if '/' in pattern else f'**/{pattern}'
                for base in roots:
                    scoped = glob if base in ('', '.') else f'**/{base}/{glob}'
                    globs.append(prefix + scoped)
        if globs:
            search_kwargs['globs'] = globs
        return search_kwargs

    def report_result_cap(self) -> None:
        self.tool.feedback(strings.trim(f"""
            Search hit the {self.MAX_RESULTS}-result cap; some results were omitted.
            Use a more precise search. Use exclude globs to reduce unwanted results.
        """))

    async def run(self) -> SearchOutput:
        try:
            search = asyncio.to_thread(self.search_method, **self.search_args)
            results = await asyncio.wait_for(search, timeout=self.SEARCH_TIMEOUT)
        except (TimeoutError, ValueError) as error:
            message = str(error) or "Search took too long. Narrow the search and try again."
            raise ModelRetry(message) from error

        return self.output(results)

    @property
    def search_method(self) -> Files | Contents:
        raise NotImplementedError

    @property
    def search_args(self) -> dict[str, Any]:
        raise NotImplementedError

    def output(self, results: ilist[Path] | ilist[SearchResult]) -> SearchOutput:
        raise NotImplementedError


class SearcherFiles(SearcherBase):
    @cached_property
    def search_method(self) -> Files:
        return self.tool.path.search.files

    @cached_property
    def search_args(self) -> dict[str, Any]:
        return {"max_count": self.MAX_RESULTS + 1, **self.search_kwargs}

    def output(self, entries: ilist[Path]) -> SearchFilesOutput:
        root = self.tool.cwd
        files = [
            SearchFile(path=entry.resolve().relative_to(root, walk_up=True), size=entry.stat().st_size)
            for entry in entries[:self.MAX_RESULTS]
        ]

        truncated = len(entries) > self.MAX_RESULTS
        if truncated:
            self.report_result_cap()

        return SearchFilesOutput(path=self.tool.path, root=root, files=files, truncated=truncated)


class SearcherContent(SearcherBase):
    @cached_property
    def search_method(self) -> Contents:
        return self.tool.path.search.contents

    @cached_property
    def search_args(self) -> dict[str, Any]:
        return {
            "patterns": [self.tool.regex],
            "max_total": self.MAX_RESULTS + 1,
            **self.search_kwargs,
        }

    def output(self, results: ilist[SearchResult]) -> SearchContentOutput:
        groups = []
        displayed = 0
        truncated = False
        for result in results:
            remaining = self.MAX_RESULTS - displayed
            if remaining == 0:
                truncated = True
                break

            matches = result.matches[:remaining]
            groups.append(
                SearchMatchGroup(
                    path=result.path.resolve().relative_to(self.tool.cwd, walk_up=True),
                    matches=[
                        SearchMatch(
                            line_number=match.line_number,
                            line_text=match.line_text,
                        )
                        for match in matches
                    ],
                )
            )
            displayed += len(matches)
            if len(result.matches) > remaining:
                truncated = True
                break

        if truncated:
            self.report_result_cap()

        return SearchContentOutput(
            root=self.tool.cwd,
            pattern=self.tool.regex,
            groups=groups,
            truncated=truncated,
        )


class Input(InputBase):
    include: list[str] = Field(
        default_factory=list,
        description=strings.trim("""
            Include files matching any of these globs (not regex). Omit for all files.
            ["*.py", "*.pyi"] matches filenames at any depth. Globs with / start at the search path:
            src/*.py matches direct children, while src/**/*.py also searches subdirectories.
        """),
    )
    exclude: list[str] = Field(
        default_factory=list,
        description=strings.trim("""
            Exclude files matching any of these globs, even if included. Omit for no exclusions.
            Do not prefix with !. Use ["*.tmp", "build/**", "**/.venv/**"] to skip temporary files
            anywhere, the top-level build directory and virtual environments at any depth.
        """),
    )
    regex: str | None = Field(
        default=None,
        min_length=1,
        description="Regex to search **inside** files. Omit it to list paths only.",
    )
    path: Annotated[Path | None, Permissions(Permissions.Read)] = Field(
        default=None,
        description="Directory or file to search.",
    )

    @property
    def title(self) -> str:
        glob = self.preview(', '.join(self.include), limit=20)
        regex = self.preview(self.regex or "", limit=20)

        if self.path and self.include and self.regex:
            mask = "Searching `{path}` for `{glob}` containing `{regex}`"
        elif self.path and self.include:
            mask = "Searching `{path}` for `{glob}`"
        elif self.path and self.regex:
            mask = "Searching `{path}` for `{regex}`"
        elif self.path:
            mask = "Listing `{path}`"
        elif self.include and self.regex:
            mask = "Searching for `{glob}` containing `{regex}`"
        elif self.include:
            mask = "Searching for `{glob}`"
        elif self.regex:
            mask = "Searching for `{regex}`"
        else:
            mask = "Searching files"

        return mask.format(path=self.path, glob=glob, regex=regex)

    @property
    def locations(self) -> list[ToolCallLocation] | None:
        return [self.tool_location(self.path)] if self.path else None


class Search(Tool[FilesToolset], Input):
    """

    Search for files or file contents.

    """

    KIND = Kinds.SEARCH

    async def run(self) -> SearchOutput:
        searcher_class = SearcherContent if self.regex else SearcherFiles
        searcher = searcher_class(self)
        return await searcher.run()
