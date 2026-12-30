import asyncio
from types import SimpleNamespace
from typing import Annotated

import pytest
from pydantic import ValidationError
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.usage import RunUsage

from corio import Path
from corio.iterator import ilist
from xah.class_collections import classes
from xah.options.path import PathCwd, PathRead, PathWrite
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.tool import Tool, Validation, ValidationAbort
from xah.toolsets.fs.metadata import FileType, Metadata
from xah.toolsets.fs.mkdir import Mkdir
from xah.toolsets.fs.move import Move
from xah.toolsets.fs.patch import FilePatchOutput, Patch
from xah.toolsets.fs.read import Read
from xah.toolsets.fs.remove import Remove
from xah.toolsets.fs.search import Search
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files


def context(tmp_path):
    cwd = Path(tmp_path).resolve()
    toolset = Files()
    deps = SimpleNamespace(
        toolsets=ilist([toolset]),
        approval_bridge=None,
        settings=SimpleNamespace(path=SimpleNamespace(secrets=["**/.env"])),
        options=ilist([
            PathCwd.from_cwd(cwd=cwd, description="Working directory."),
            PathRead.from_cwd(cwd=cwd, description="Read path."),
            PathWrite.from_cwd(cwd=cwd, description="Write path."),
        ]),
    )
    return RunContext(deps=deps, model=None, usage=RunUsage())


def make(tool_class, ctx, **kwargs):
    return tool_class(ctx=ctx, toolset=ctx.deps.toolsets.cls[Files], **kwargs)


class ProjectPathsTool(Tool):
    project: Annotated[Path, Permissions(Permissions.Read)]
    paths: Annotated[
        list[Path],
        Permissions(Permissions.Read, must_exist=False, resolve_project=True),
    ]


def test_project_paths_resolve_from_project_and_allow_selectors(tmp_path):
    project = Path(tmp_path / "workspace")
    project_checks = project / "checks"
    cwd_checks = Path(tmp_path / "checks")
    project_checks.mkdir(parents=True)
    cwd_checks.mkdir()
    (project_checks / "test_cypress.py").touch()
    (cwd_checks / "test_cypress.py").touch()
    ctx = context(tmp_path)
    tool = ProjectPathsTool(
        ctx=ctx,
        toolset=ctx.deps.toolsets.cls[Files],
        project="workspace",
        paths=["checks/test_cypress.py::test_cypress"],
    )

    assert tool.paths == [project_checks / "test_cypress.py::test_cypress"]


def test_path_metadata_drives_resolution_and_permissions(tmp_path):
    ctx = context(tmp_path)
    tool = make(Mkdir, ctx, path="note.txt")
    metadata = next(metadata for metadata in type(tool).model_fields["path"].metadata if isinstance(metadata, Permissions))

    assert tool.path == Path(tmp_path / "note.txt").resolve()
    assert metadata.permission is Permissions.Write


@pytest.mark.parametrize(
    ("permission", "must_exist", "expected"),
    [
        (Permissions.Read, None, True),
        (Permissions.Write, None, False),
        (Permissions.Read, False, False),
        (Permissions.Write, True, True),
    ],
)
def test_permissions_set_must_exist_default_and_overrides(permission, must_exist, expected):
    metadata = Permissions(permission, must_exist=must_exist)

    assert metadata.must_exist is expected
    assert metadata.resolve_project is False


def test_search_defaults_to_the_current_working_directory(tmp_path):
    ctx = context(tmp_path)
    tool = make(Search, ctx)

    assert tool.path == Path(tmp_path)


@pytest.mark.parametrize("message", ["VALIDATION-ABORT-6C", ""])
def test_validation_abort_stops_remaining_validators(tmp_path, message):
    class Abort(Tool):
        async def validate(self):
            raise ValidationAbort(message)

    class Later(Tool):
        async def validate(self):
            pytest.fail("Validator called after abort")

    class Checked(Tool):
        @classes
        def Validators(cls):
            return [Abort, Later]

    tool = make(Checked, context(tmp_path))
    for validator in Checked.Validators:
        tool.toolset.states[Checked, validator] = validator.State()
    asyncio.run(tool.validate())

    assert tool.validation.abort
    assert tool.validation.messages.errors == ([message] if message else [])


def test_patch_applies_unified_diff_to_multiple_files(tmp_path):
    root = Path(tmp_path).resolve()
    first = root / "z.txt"
    second = root / "a.txt"
    first.write_text("header\na+b\n")
    second.write_text("東京\n")
    patch = """--- a/z.txt
+++ b/z.txt
@@ -2 +2 @@
-a+b
+a*b
--- a/a.txt
+++ b/a.txt
@@ -1 +1 @@
-東京
+大阪
"""
    tool = make(Patch, context(root), patch=patch)
    assert tool.model_dump() == {"patch": patch}
    assert tool.paths == [first, second]
    assert all(isinstance(path, Path) for path in tool.paths)
    assert first.read_text() == "header\na+b\n"
    assert second.read_text() == "東京\n"

    result = asyncio.run(tool.run())

    assert isinstance(result, FilePatchOutput)
    assert result.paths == [first, second]
    assert [(item.old_text, item.new_text) for item in result.content if item.type == 'diff'] == [
        ('a+b\n', 'a*b\n'), ('東京\n', '大阪\n'),
    ]
    assert first.read_text() == "header\na*b\n"
    assert second.read_text() == "大阪\n"


def test_patch_unified_diff_creates_and_deletes_files(tmp_path):
    root = Path(tmp_path).resolve()
    created = root / "new.txt"
    deleted = root / "old.txt"
    deleted.write_text("obsolete\n")
    patch = """--- /dev/null
+++ b/new.txt
@@ -0,0 +1,2 @@
+one
+two
--- a/old.txt
+++ /dev/null
@@ -1 +0,0 @@
-obsolete
"""
    tool = make(Patch, context(root), patch=patch)
    assert tool.paths == [created, deleted]
    assert not created.exists()
    assert deleted.exists()

    result = asyncio.run(tool.run())

    assert result.paths == [created, deleted]
    assert created.read_text() == "one\ntwo\n"
    assert not deleted.exists()


def test_patch_unmatched_second_hunk_leaves_both_files_unchanged(tmp_path):
    first = Path(tmp_path) / "first.txt"
    second = Path(tmp_path) / "second.txt"
    first.write_text("before\n")
    second.write_text("unrelated\n")
    patch = """--- a/first.txt
+++ b/first.txt
@@ -1 +1 @@
-before
+after
--- a/second.txt
+++ b/second.txt
@@ -1 +1 @@
-missing
+replacement
"""
    tool = make(Patch, context(tmp_path), patch=patch)
    with pytest.raises(ModelRetry) as error:
        asyncio.run(tool.run())

    assert second.name in error.value.message
    assert first.name not in error.value.message
    assert first.read_text() == "before\n"
    assert second.read_text() == "unrelated\n"


def test_patch_sibling_and_local_batch(tmp_path):
    root = Path(tmp_path).resolve()
    cwd = root / 'app'
    cwd.mkdir()
    sibling = root / 'library'
    sibling.mkdir()
    target = sibling / 'note.txt'
    target.write_text('old\n')
    ctx = context(cwd)
    ctx.deps.options.cls[PathWrite].current_value = str(root)
    patch = '--- a/../library/note.txt\n+++ b/../library/note.txt\n@@ -1 +1 @@\n-old\n+new\n'
    tool = make(Patch, ctx, patch=patch)
    assert asyncio.run(tool.run()).paths == [target]
    assert target.read_text() == 'new\n'
    assert tool.paths == [target]

    local = cwd / 'local.txt'
    local.write_text('one\n')
    batch = """--- a/local.txt
+++ b/local.txt
@@ -1 +1 @@
-one
+two
--- a/../library/note.txt
+++ b/../library/note.txt
@@ -1 +1 @@
-stale
+final
"""
    with pytest.raises(ModelRetry):
        asyncio.run(make(Patch, ctx, patch=batch).run())
    assert local.read_text() == 'one\n'
    assert target.read_text() == 'new\n'
    result = asyncio.run(make(Patch, ctx, patch=batch.replace('-stale', '-new')).run())
    assert result.paths == [local, target]
    # The sibling was writable but outside the read grant.
    assert [item.path for item in result.content if item.type == 'diff'] == [str(local)]
    assert local.read_text() == 'two\n'
    assert target.read_text() == 'final\n'


@pytest.mark.parametrize('path', ['../../outside', '../link'])
def test_patch_rejects_escape_from_write_root(tmp_path, path):
    root = Path(tmp_path) / 'workspace'
    cwd = root / 'app'
    cwd.mkdir(parents=True)
    outside = root.parent / 'outside'
    outside.write_text('old\n')
    (root / 'link').symlink_to(outside)
    ctx = context(cwd)
    ctx.deps.options.cls[PathWrite].current_value = str(root)
    patch = f'--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n'
    with pytest.raises(ValidationError):
        make(Patch, ctx, patch=patch)
    assert outside.read_text() == 'old\n'


def test_patch_rejects_skipped_hunk_even_with_a_nonempty_diff(tmp_path):
    import mpatch

    path = tmp_path / 'sample.txt'
    original = 'before\nmiddle\nend\n'
    path.write_text(original)
    patch = """--- a/sample.txt
+++ b/sample.txt
@@ -1 +1 @@
-before
+after
@@ -3 +3 @@
 end
"""
    # The second hunk contains only context. The first makes the overall diff nonempty.
    preview = mpatch.apply_patches_to_dir_atomic(
        mpatch.parse_patches(patch), tmp_path, fuzz_factor=0.0, dry_run=True,
    )
    result = preview.results[path.name]
    assert preview.all_applied_cleanly
    assert result.diff
    assert [hunk.status for hunk in result.report.hunk_results] == ['Applied', 'Skipped']

    tool = make(Patch, context(tmp_path), patch=patch)
    with pytest.raises(ModelRetry) as error:
        asyncio.run(tool.run())
    assert path.name in error.value.message
    assert path.read_text() == original


def test_patch_noop_rejects_entire_batch(tmp_path):
    first = tmp_path / 'first.txt'
    second = tmp_path / 'second.txt'
    first.write_text('before\n')
    second.write_text('same\n')
    patch = """--- a/first.txt
+++ b/first.txt
@@ -1 +1 @@
-before
+after
--- a/second.txt
+++ b/second.txt
@@ -1 +1 @@
-same
+same
"""
    tool = make(Patch, context(tmp_path), patch=patch)
    with pytest.raises(ModelRetry) as error:
        asyncio.run(tool.run())
    assert second.name in error.value.message
    assert first.read_text() == 'before\n'
    assert second.read_text() == 'same\n'


@pytest.mark.parametrize('extra', [0, 1])
def test_patch_preview_limit_does_not_affect_write(tmp_path, extra):
    path = Path(tmp_path) / 'sample.txt'
    prefix_text = 'x' * (Threshold.DIFF_CHARS // 2 - 3 + extra)
    prefix = prefix_text + '\n'
    path.write_text(prefix + 'a\n')
    patch = f"""--- a/sample.txt
+++ b/sample.txt
@@ -1,2 +1,2 @@
 {prefix_text}
-a
+b
"""
    result = asyncio.run(make(Patch, context(tmp_path), patch=patch).run())
    assert path.read_text() == prefix + 'b\n'
    assert result.paths == [path]
    preview, summary = result.content
    assert summary.content.text == result.summary
    if extra:
        assert preview.type == 'content'
        assert str(path) in preview.content.text
    else:
        assert preview.type == 'diff'
        assert preview.new_text == path.read_text()


def test_env_file_requires_approval(tmp_path):
    Path(tmp_path / ".env").write_text("KEY=value\n")
    ctx = context(tmp_path)
    tool = make(Read, ctx, path=".env")
    tool.validation = Validation()

    asyncio.run(tool.validate())

    assert tool.validation.approval
    approval_messages = tool.validation.messages.approval

    assert len(approval_messages) == 1
    assert str(Path(tmp_path / ".env").resolve()) in approval_messages[0]


def test_metadata_reads_file_and_directory_details(tmp_path):
    ctx = context(tmp_path)
    file_path = Path(tmp_path / "note.txt")
    file_path.write_text("hello")
    directory_path = Path(tmp_path / "folder")
    directory_path.mkdir()

    file_tool = make(Metadata, ctx, path="note.txt")
    file_metadata = asyncio.run(file_tool.run())
    directory_metadata = asyncio.run(make(Metadata, ctx, path="folder").run())

    assert file_metadata.file_type is FileType.FILE
    assert file_metadata.path == file_path.resolve()
    assert file_metadata.size_bytes == 5
    assert file_metadata.owner
    assert file_metadata.owner_id == file_path.stat().st_uid
    assert file_metadata.group
    assert file_metadata.group_id == file_path.stat().st_gid
    assert len(file_metadata.permissions) == 9
    assert file_metadata.modified_at.tzinfo is not None
    assert directory_metadata.file_type is FileType.DIRECTORY
    assert directory_metadata.size_bytes == directory_path.stat().st_size


@pytest.mark.parametrize(
    ("tool_class", "path_field", "extra_fields"),
    [
        pytest.param(Metadata, "path", {}, id="metadata"),
        pytest.param(Search, "path", {}, id="search"),
        pytest.param(Move, "source", {"target": "next.dat"}, id="move-source"),
    ],
)
def test_read_permission_rejects_missing_paths(
    tmp_path,
    tool_class,
    path_field,
    extra_fields,
):
    ctx = context(tmp_path)
    kwargs = {path_field: "absent.dat", **extra_fields}

    with pytest.raises(ValidationError) as error:
        make(tool_class, ctx, **kwargs)

    missing_path = str(Path(tmp_path / "absent.dat").resolve())
    message = Files.validation_error_message(error.value)

    assert missing_path in message
    assert not message.startswith(":")


def test_metadata_requires_read_permission(tmp_path):
    ctx = context(tmp_path)

    with pytest.raises(ValidationError):
        make(Metadata, ctx, path="../outside.txt")


def test_toolset_publishes_class_model_schemas(tmp_path):
    ctx = context(tmp_path)
    toolset = ctx.deps.toolsets.cls[Files]
    tools = asyncio.run(toolset.get_tools(ctx))
    schema = Patch.model_json_schema()
    patch_name = toolset.get_name(Patch)

    assert set(tools) == {toolset.get_name(tool) for tool in type(toolset).Tools}
    assert tools[patch_name].tool_def.parameters_json_schema == schema
    assert schema["required"] == ["patch"]
    assert schema["properties"]["patch"]["type"] == "string"


def test_read_rejects_offset_beyond_file_length(tmp_path):
    path = Path(tmp_path / "short.txt")
    path.write_text("one\ntwo\n")
    ctx = context(tmp_path)
    tool = make(Read, ctx, path="short.txt", offset=2)

    with pytest.raises(ModelRetry):
        asyncio.run(tool.run())


def test_remove_rejects_a_missing_path(tmp_path):
    ctx = context(tmp_path)

    with pytest.raises(ModelRetry):
        asyncio.run(make(Remove, ctx, path="absent.txt").run())


def test_read_preserves_whitespace(tmp_path):
    path = Path(tmp_path / "normal.txt")
    path.write_text("    indented\n\t tabbed\ntrailing spaces  \n")
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="normal.txt").run())

    assert result.text == "    indented\n\t tabbed\ntrailing spaces  "
    assert [line.number for line in result.lines] == [1, 2, 3]


def test_read_rejects_lines_over_the_line_limit(tmp_path):
    path = Path(tmp_path / "massive.txt")
    path.write_text("x" * (Threshold.READ_LINE_CHARS + 1))
    ctx = context(tmp_path)
    tool = make(Read, ctx, path="massive.txt")

    with pytest.raises(ModelRetry) as error:
        asyncio.run(tool.run())

    assert "ReadLine" in str(error.value)


def test_read_skips_oversized_lines_outside_the_window(tmp_path):
    path = Path(tmp_path / "mixed.txt")
    path.write_text(f"{'y' * (1024 * 1024)}\nsecond\nthird\n")
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="mixed.txt", offset=1, limit=1).run())

    assert [line.number for line in result.lines] == [2]
    assert result.text == "second"


def test_read_negative_offsets_span_oversized_lines(tmp_path):
    path = Path(tmp_path / "tail.txt")
    path.write_text(f"{'z' * (1024 * 1024)}\none\ntwo\nthree\n")
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="tail.txt", offset=-2, limit=2).run())

    assert [line.number for line in result.lines] == [3, 4]
    assert result.text == "two\nthree"


def test_read_rejects_ranges_over_the_buffer_limit(tmp_path):
    line = "w" * 400
    path = Path(tmp_path / "wide.txt")
    path.write_text("\n".join(line for _ in range(400)))
    ctx = context(tmp_path)
    tool = make(Read, ctx, path="wide.txt", limit=400)

    with pytest.raises(ModelRetry) as error:
        asyncio.run(tool.run())

    assert "smaller limit" in str(error.value)


def test_read_returns_ranges_within_the_buffer_limit(tmp_path):
    line = "w" * 400
    line_count = Threshold.READ_BUFFER_CHARS // len(line)
    path = Path(tmp_path / "filled.txt")
    path.write_text("\n".join(line for _ in range(line_count)))
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="filled.txt", limit=line_count).run())

    assert len(result.lines) == line_count


def test_read_limit_bounds_the_returned_window(tmp_path):
    lines = [f"line {number}" for number in range(1, 101)]
    path = Path(tmp_path / "many.txt")
    path.write_text("\n".join(lines))
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="many.txt", offset=10, limit=3).run())

    assert [line.number for line in result.lines] == [11, 12, 13]
    assert result.text == "line 11\nline 12\nline 13"


def test_read_numbers_align_to_the_widest_line_number(tmp_path):
    lines = [f"row {number}" for number in range(1, 12)]
    path = Path(tmp_path / "wide.txt")
    path.write_text("\n".join(lines))
    ctx = context(tmp_path)

    result = asyncio.run(make(Read, ctx, path="wide.txt", offset=9, limit=2).run())

    assert result.numbered == "10:row 10\n11:row 11"
