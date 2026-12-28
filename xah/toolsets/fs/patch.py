from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING, Self

import mpatch
from pydantic import Field, model_validator
from pydantic.json_schema import SkipJsonSchema
from pydantic_ai import ModelRetry

from corio import Path, strings
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.fs.diff import Diff
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class FilePatchOutput(Output):
    """

    Files changed in one batch.

    """

    paths: Exposed[list[Path]]
    diffs: SkipJsonSchema[list[Diff]] = Field(default_factory=list, exclude=True, repr=False)

    @property
    def content(self) -> list[ProjectionContent]:
        blocks = [
            self.content_block(f'Patch applied. {diff.note}') if diff.is_oversized else diff.content
            for diff in self.diffs
        ]
        blocks.append(self.content_block(self.summary))
        return blocks

    @property
    def summary(self) -> str:
        count = strings.suffix_plural(len(self.paths), 'file')
        return f'Patched {count}'

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(path) for path in self.paths]


class Input(InputBase):
    """

    One patch covering one or more files.

    """

    patch: str = Field(description="Unified diff or Aider SEARCH/REPLACE blocks with relative file paths.")

    @cached_property
    def patches(self) -> list[mpatch.Patch]:
        return mpatch.parse_auto(self.patch)

    @property
    def title(self) -> str:
        paths = {item.file_path for item in self.patches}
        if not paths:
            return "Invalid patch"
        if len(paths) == 1:
            path, = paths
            return f"Patching `{path.name}`"
        count = strings.suffix_plural(len(paths), "file")
        return f"Patching {count}"

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(item.file_path) for item in self.patches]

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.code_block(self.patch, language='diff'))]


class Patch(Tool[Files], Input):
    """

    Create or modify text files in one atomic batch. Use relative paths and one
    format per call. Delete files directly by path without reading them first.
    Use filesystem operations rather than patches to rename, move or copy.

    For whole-line edits, repeat the Aider block for each change. Put the path
    alone on its own line, then <<<<<<< SEARCH on the next line. Include enough
    unchanged lines on both sides of ======= to distinguish repeated code:

    example.txt
    <<<<<<< SEARCH
    original line
    =======
    replacement line
    >>>>>>> REPLACE

    To create a file, use a unified diff with /dev/null as the old path:

    --- /dev/null
    +++ b/notes.txt
    @@ -0,0 +1,2 @@
    +First line
    +Second line

    """

    KIND = Kinds.EDIT

    @property
    def paths(self) -> list[Path]:
        permission = Permissions(Permissions.Write)
        return [permission.resolve(self.deps, self.cwd / item.file_path) for item in self.patches]

    @model_validator(mode='after')
    def resolve_paths(self) -> Self:
        if not self.paths:
            raise ValueError(
                "No changes parsed. Use a unified diff or put the path alone on a line "
                "followed by <<<<<<< SEARCH on the next line."
            )
        return self

    def snapshot(self, paths: list[Path]) -> dict[Path, str]:
        read_root = self.deps.options.name[Permissions.Read.__name__].value
        texts = {}
        for path in dict.fromkeys(paths):
            if path.is_relative_to(read_root) and path.resolve().is_relative_to(read_root):
                texts[path] = path.read_text() if path.is_file() else ''
        return texts

    @staticmethod
    def check_batch(batch: mpatch.BatchResult) -> None:
        errors = []
        for path, result in batch.results.items():
            if isinstance(result, str):
                errors.append(f"{path}: {result}")
                continue
            for failure in result.report.failures:
                errors.append(f"{path}, hunk {failure.hunk_index}: {failure.reason}")
            for index, hunk in enumerate(result.report.hunk_results, start=1):
                if hunk.status == 'Skipped':
                    errors.append(f"{path}, hunk {index}: not applied (skipped)")
            if result.report.all_applied_cleanly and result.diff == '':
                errors.append(f"{path}: patch would leave the file unchanged")
        if errors or not batch.all_applied_cleanly:
            raise ModelRetry(strings.trim('Patch did not apply cleanly.', *errors))

    async def run(self) -> FilePatchOutput:
        paths = self.paths
        root = self.deps.options.name[Permissions.Write.__name__].value
        # Keep the cached input paths relative to the session for previews and retries.
        patches = mpatch.parse_auto(self.patch)
        for item, path in zip(patches, paths, strict=True):
            item.file_path = path.relative_to(root)
        # A clean batch can contain skipped hunks or identical replacements.
        preview = mpatch.apply_patches_to_dir_atomic(patches, root, fuzz_factor=1.0, dry_run=True)
        self.check_batch(preview)
        before = self.snapshot(paths)
        batch = mpatch.apply_patches_to_dir_atomic(patches, root, fuzz_factor=1.0)
        self.check_batch(batch)
        after = self.snapshot(paths)
        diffs = [
            Diff(path=str(path), old_text=text, new_text=after[path])
            for path, text in before.items() if path in after
        ]
        return FilePatchOutput(paths=paths, diffs=diffs)
