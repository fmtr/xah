from __future__ import annotations

import re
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
    location_lines: SkipJsonSchema[list[list[int]]] = Field(exclude=True, repr=False)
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
        return [
            self.tool_location(path, line=line)
            for path, lines in zip(self.paths, self.location_lines, strict=True)
            for line in lines
        ]


class Input(InputBase):
    """

    One patch covering one or more files.

    """

    patch: str = Field(description="Raw unified diff with relative paths, file headers and counted hunks.")

    @cached_property
    def patches(self) -> list[mpatch.Patch]:
        # TODO(mpatch): auto-detection can execute a fenced example inside a replacement.
        # Require a raw diff from the start, not a diff extracted from a larger message.
        if not self.patch.startswith(('--- ', 'diff --git ')):
            return []
        return mpatch.parse_patches(self.patch)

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
        return [
            self.tool_location(item.file_path, line=self.preview_line(hunk))
            for item in self.patches
            for hunk in item.hunks
        ]

    @staticmethod
    def leading_context(hunk: mpatch.Hunk) -> int:
        for index, line in enumerate(hunk.lines):
            if line.startswith(('+', '-')):
                return index
        return 0

    @classmethod
    def preview_line(cls, hunk: mpatch.Hunk) -> int:
        # An insertion with no source lines starts after the header's line number.
        start = hunk.old_start_line or 0
        if not hunk.match_block:
            return start
        return max(0, start - 1) + cls.leading_context(hunk)

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.code_block(self.patch, language='diff'))]


class Patch(Tool[Files], Input):
    """

    Create or modify text files in one atomic batch. Supply only a raw unified
    diff, without Markdown fences or explanatory text. Use relative paths and
    accurate hunk counts. Copy context and removed lines exactly, including
    whitespace. Use filesystem operations to delete, rename, move or copy.

    --- a/notes.txt
    +++ b/notes.txt
    @@ -1,2 +1,2 @@
     # Schedule
    -Deadline: Friday
    +Deadline: Monday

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
            raise ValueError('Supply a raw unified diff with --- and +++ file headers and @@ hunks.')
        self.check_hunks()
        return self

    def check_hunks(self) -> None:
        # TODO(mpatch): 1.8.1 accepts truncated deletions and drops malformed later hunks.
        # Count the original lines: mpatch trims blank context and groups hunks by file.
        lines = iter(self.patch.splitlines())
        count = 0
        needs_hunk = False
        for line in lines:
            if line.startswith('--- '):
                if needs_hunk or not next(lines, '').startswith('+++ '):
                    raise ValueError('Expected a pair of unified diff file headers followed by a hunk.')
                needs_hunk = True
                continue
            if line.startswith(('diff --git ', 'index ', 'new file mode ', 'deleted file mode ', r'\ No newline at end of file')):
                continue
            match = re.fullmatch(r'@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@.*', line)
            if not match:
                raise ValueError('Expected a unified diff hunk header.')
            needs_hunk = False
            count += 1
            old, new = map(int, match.groups('1'))
            while old or new:
                body = next(lines, '')
                if body == r'\ No newline at end of file':
                    continue
                if not body.startswith((' ', '-', '+')):
                    raise ValueError('Incomplete unified diff hunk.')
                old -= body[0] != '+'
                new -= body[0] != '-'
                if old < 0 or new < 0:
                    raise ValueError('Incorrect unified diff line counts.')
        if needs_hunk or not count or count != sum(len(item.hunks) for item in self.patches):
            raise ValueError('Not all requested hunks were parsed.')

    @staticmethod
    def hunk_diff(path: Path, hunk: mpatch.Hunk) -> Diff:
        old_text = ''.join(f'{line}\n' for line in hunk.match_block)
        new_text = ''.join(f'{line}\n' for line in hunk.replace_block)
        return Diff(path=str(path), old_text=old_text, new_text=new_text)

    @staticmethod
    def check_batch(batch: mpatch.BatchResult, patches: list[mpatch.Patch]) -> None:
        expected = {item.file_path.as_posix(): item.hunks for item in patches}
        errors = []
        for path, result in batch.results.items():
            if isinstance(result, str):
                errors.append(f"{path}: {result}")
                continue
            for failure in result.report.failures:
                errors.append(f"{path}, hunk {failure.hunk_index}: {failure.reason}")
            # TODO(mpatch): fuzz_factor=0 still accepts wildcard and whitespace matches.
            # Check the actual source lines, not just the reported success flag.
            for index, hunk in enumerate(result.report.hunk_results, start=1):
                if hunk.status == 'Skipped':
                    errors.append(f"{path}, hunk {index}: not applied (skipped)")
                elif hunk.status == 'Applied' and hunk.replaced_lines != expected[path][index - 1].match_block:
                    errors.append(f"{path}, hunk {index}: source lines differ from the requested context")
            if result.report.all_applied_cleanly and result.diff == '':
                errors.append(f"{path}: patch would leave the file unchanged")
        if errors or not batch.all_applied_cleanly:
            raise ModelRetry(strings.trim('Patch did not apply cleanly.', *errors))

    async def run(self) -> FilePatchOutput:
        paths = self.paths
        root = self.deps.options.name[Permissions.Write.__name__].value
        # Keep the cached input paths relative to the session for previews and retries.
        patches = mpatch.parse_patches(self.patch)
        for item, path in zip(patches, paths, strict=True):
            item.file_path = path.relative_to(root)
        # A clean batch can contain skipped hunks or identical replacements.
        preview = mpatch.apply_patches_to_dir_atomic(patches, root, fuzz_factor=0.0, dry_run=True)
        self.check_batch(preview, patches)
        read_root = self.deps.options.name[Permissions.Read.__name__].value
        batch = mpatch.apply_patches_to_dir_atomic(patches, root, fuzz_factor=0.0)
        self.check_batch(batch, patches)
        diffs = []
        location_lines = []
        for item, path in zip(patches, paths, strict=True):
            if path.is_relative_to(read_root) and path.resolve().is_relative_to(read_root):
                diffs.extend(self.hunk_diff(path, hunk) for hunk in item.hunks)
            result = batch.results[item.file_path.as_posix()]
            lines = [
                applied.location_start + self.leading_context(hunk)
                for hunk, applied in zip(item.hunks, result.report.hunk_results, strict=True)
            ]
            location_lines.append(lines)
        return FilePatchOutput(paths=paths, diffs=diffs, location_lines=location_lines)
