from __future__ import annotations

import asyncio
from functools import cached_property
from typing import TYPE_CHECKING, Annotated, Any, ClassVar

from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Constants, Path, dm, strings, yml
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
    """

    One matching file and its size.

    """

    path: Exposed[Path]
    size: Exposed[int]


class SearchMatch(dm.Base):
    """

    One matching line and its text.

    """

    line_number: Exposed[int]
    line_text: Exposed[str]


class SearchMatchGroup(dm.Base):
    """

    All matches within one file.

    """

    path: Exposed[Path]
    matches: Exposed[list[SearchMatch]]


class SearchOutput(Output):
    """

    Shared result fields for file and content searches.

    """

    PREVIEW_RESULTS: ClassVar[int] = 100

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.code_block(self.summary, language='yaml'))]


class SearchFilesOutput(SearchOutput):
    """

    Matching files and directories for a glob search.

    """

    path: Exposed[Path]
    root: Exposed[Path]
    files: Exposed[list[SearchFile]]
    directories: Exposed[list[Path]]

    @property
    def title(self) -> str:
        """

        Projected title with the file-match count.

        """
        count = strings.suffix_plural(len(self.files) + len(self.directories), "result")
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {count}"

    @property
    def summary(self) -> str:
        """

        Preview matching directories and files with file sizes.

        """
        limit = max(self.PREVIEW_RESULTS // 2, self.PREVIEW_RESULTS - len(self.files))
        directories = [str(path) for path in self.directories[:limit]]
        remaining = self.PREVIEW_RESULTS - len(directories)
        files = [file.model_dump(mode='json') for file in self.files[:remaining]]
        total = len(self.files) + len(self.directories)
        return yml.to_yaml({'total': total, 'directories': directories, 'files': files}).rstrip()

    @property
    def paths(self) -> Exposed[list[Path]]:
        """

        All matching file and directory paths relative to the working directory.

        """
        return [file.path for file in self.files] + self.directories

    def largest(self, n: int = 10) -> Exposed[list[SearchFile]]:
        """

        Return the n largest matching files, biggest first.

        """
        return sorted(self.files, key=lambda file: file.size, reverse=True)[:n]


class SearchContentOutput(SearchOutput):
    """

    Matched lines grouped by file for a content search.

    """

    root: Path
    pattern: Exposed[str]
    groups: Exposed[list[SearchMatchGroup]]

    @property
    def title(self) -> str:
        """

        Projected title with the content-match count.

        """
        count = strings.suffix_plural(self.match_count, "result")
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {count}"

    @property
    def summary(self) -> str:
        """

        Matched lines grouped by file.

        """
        groups = []
        for group in self.preview_groups:
            matches = [
                {'line_number': match.line_number, 'line_text': self.preview(match.line_text, limit=240)}
                for match in group.matches
            ]
            groups.append({'path': str(group.path), 'matches': matches})
        return yml.to_yaml({'total': self.match_count, 'groups': groups}).rstrip()

    @property
    def match_count(self) -> int:
        return sum(len(group.matches) for group in self.groups)

    @property
    def preview_groups(self) -> list[SearchMatchGroup]:
        remaining = self.PREVIEW_RESULTS
        groups = []
        for group in self.groups:
            matches = group.matches[:remaining]
            groups.append(SearchMatchGroup(path=group.path, matches=matches))
            remaining -= len(matches)
            if not remaining:
                break
        return groups

    @property
    def paths(self) -> Exposed[list[Path]]:
        """

        File paths with matching content, relative to the working directory.

        """
        return [group.path for group in self.groups]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Locations of the previewed matches.

        """
        locations = []
        for group in self.preview_groups:
            path = self.root / group.path
            for match in group.matches:
                locations.append(self.tool_location(path, line=match.line_number - 1))
        return locations


class SearcherBase:
    """

    Run one ripgrep search and convert its results into a tool output.

    """

    SEARCH_TIMEOUT: ClassVar[int] = 30

    def __init__(self, tool: Search) -> None:
        """

        Run the search on behalf of the given tool instance.

        """
        self.tool = tool

    @cached_property
    def search_root(self) -> Path:
        """

        Directory the search walks.

        """
        if self.tool.path.is_dir():
            return self.tool.path
        return self.tool.path.parent

    @staticmethod
    def pattern(glob: str) -> str:
        if '/' not in glob:
            return f'**/{glob}'
        return glob.removeprefix('./')

    @cached_property
    def search_kwargs(self) -> dict[str, Any]:
        """

        Ripgrep options including scoped include/exclude globs.

        """
        search_kwargs = dict(no_ignore=True, hidden=True)
        root = self.search_root.resolve()
        roots = [root.as_posix().lstrip('/'), root.relative_to(Path.cwd(), walk_up=True).as_posix()]
        globs = []
        for prefix, patterns in [('', self.tool.include), ('!', self.tool.exclude)]:
            for pattern in patterns:
                glob = self.pattern(pattern)
                for base in roots:
                    scoped = f'/{glob}' if base in ('', '.') else f'**/{base}/{glob}'
                    globs.append(prefix + scoped)
        if globs:
            search_kwargs['globs'] = globs
        return search_kwargs

    async def run(self) -> SearchOutput:
        """

        Run the search with a timeout and convert its results.

        """
        try:
            search = asyncio.to_thread(self.search_method, **self.search_args)
            results = await asyncio.wait_for(search, timeout=self.SEARCH_TIMEOUT)
        except (TimeoutError, ValueError) as error:
            message = str(error) or "Search took too long. Narrow the search and try again."
            raise ModelRetry(message) from error

        return self.output(results)

    @property
    def search_method(self) -> Files | Contents:
        """

        Ripgrep entry point for this search kind.

        """
        raise NotImplementedError

    @property
    def search_args(self) -> dict[str, Any]:
        """

        Arguments for the ripgrep entry point.

        """
        raise NotImplementedError

    def output(self, results: ilist[Path] | ilist[SearchResult]) -> SearchOutput:
        """

        Convert raw search results into the tool output.

        """
        raise NotImplementedError


class SearcherFiles(SearcherBase):
    """

    Lists files whose names match the include/exclude globs.

    """

    @cached_property
    def search_method(self) -> Files:
        """

        Ripgrep file-name search.

        """
        return self.tool.path.search.files

    @cached_property
    def search_args(self) -> dict[str, Any]:
        """

        Arguments for the file-name search.

        """
        options = dict(self.search_kwargs, include_dirs=True)
        patterns = [self.pattern(glob) for glob in self.tool.include]
        if patterns and all('**' not in pattern for pattern in patterns):
            options['max_depth'] = max(pattern.count('/') for pattern in patterns) + 1
        return options

    def matches_directory(self, entry: Path) -> bool:
        # Ripgrep returns traversal directories even when they don't match an include.
        relative = entry.relative_to(self.search_root)
        if not relative.parts:
            return False
        if not self.tool.include:
            return True
        return any(relative.full_match(self.pattern(glob)) for glob in self.tool.include)

    def output(self, entries: ilist[Path]) -> SearchFilesOutput:
        """

        Build the file-list output.

        """
        root = self.tool.cwd
        files = []
        directories = []
        for entry in entries:
            path = entry.resolve().relative_to(root, walk_up=True)
            if not entry.is_dir():
                files.append(SearchFile(path=path, size=entry.stat().st_size))
            elif self.matches_directory(entry):
                directories.append(path)

        return SearchFilesOutput(path=self.tool.path, root=root, files=files, directories=directories)


class SearcherContent(SearcherBase):
    """

    Collects lines whose content matches the regex.

    """

    @cached_property
    def search_method(self) -> Contents:
        """

        Ripgrep content search.

        """
        return self.tool.path.search.contents

    @cached_property
    def search_args(self) -> dict[str, Any]:
        """

        Arguments for the content search.

        """
        return {
            "patterns": [self.tool.regex],
            **self.search_kwargs,
        }

    def output(self, results: ilist[SearchResult]) -> SearchContentOutput:
        """

        Group all matches by file.

        """
        groups = []
        for result in results:
            groups.append(
                SearchMatchGroup(
                    path=result.path.resolve().relative_to(self.tool.cwd, walk_up=True),
                    matches=[
                        SearchMatch(
                            line_number=match.line_number,
                            line_text=match.line_text,
                        )
                        for match in result.matches
                    ],
                )
            )

        return SearchContentOutput(
            root=self.tool.cwd,
            pattern=self.tool.regex,
            groups=groups,
        )


class Input(InputBase):
    """

    Glob and regex criteria for the search.

    """

    include: list[str] = Field(
        default_factory=list,
        description=strings.trim("""
            List files and directories recursively by default. Use ["./*"] for immediate children only.
            ["*.py", "*.pyi"] matches filenames at any depth. Globs with / start at the search path:
            src/*.py matches direct children, while src/**/*.py also searches subdirectories.
        """),
    )
    exclude: list[str] = Field(
        default=['.*'],
        description=strings.trim("""
            Omit to skip dotfiles and hidden directories at every depth. Pass [] to include them.
            A supplied list replaces the default and takes precedence over include.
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
        """

        Projected title describing the search criteria.

        """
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
        """

        Location of the explicit search path, if given.

        """
        return [self.tool_location(self.path)] if self.path else None


class Search(Tool[FilesToolset], Input):
    """

    List matching files and directories (including empty ones), or search file contents.

    """

    KIND = Kinds.SEARCH

    async def run(self) -> SearchOutput:
        """

        Run the content or file search matching the given criteria.

        """
        searcher_class = SearcherContent if self.regex else SearcherFiles
        searcher = searcher_class(self)
        return await searcher.run()
