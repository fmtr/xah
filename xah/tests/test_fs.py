import asyncio
from types import SimpleNamespace
from typing import Annotated

import pytest
from pydantic import ValidationError
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.usage import RunUsage

from corio import Path
from corio.iterator import ilist
from xah.options.path import PathCwd, PathRead, PathWrite
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.tool import Messages, Tool, Validation, ValidationAbort
from xah.toolsets.fs.edit import Edit, EditWarnings, ValidEdit
from xah.toolsets.fs.metadata import FileType, Metadata
from xah.toolsets.fs.move import Move
from xah.toolsets.fs.write import FileWriteOutput
from xah.toolsets.fs.read import Read
from xah.toolsets.fs.remove import Remove
from xah.toolsets.fs.search import Search
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files
from xah.toolsets.fs.write import Write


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
    tool = make(Edit, ctx, path="note.txt", old_text="a", new_text="b")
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


def test_ctx_is_validated_but_absent_from_schema_and_dump(tmp_path):
    ctx = context(tmp_path)
    tool = make(Write, ctx, path="note.txt", text="hello")

    schema = Write.model_json_schema()
    assert "ctx" not in schema["properties"]
    assert "validation" not in schema["properties"]
    assert "text" in schema["properties"]
    assert "content" not in schema["properties"]
    assert "ctx" not in tool.model_dump()
    assert "validation" not in tool.model_dump()
    assert schema["properties"]["path"]["type"] == "string"


def test_write_validate_and_run(tmp_path):
    ctx = context(tmp_path)
    tool = make(Write, ctx, path="nested/note.txt", text="hello\n")

    tool.validation = Validation()
    asyncio.run(tool.validate())
    assert tool.validation.messages == Messages()
    result = asyncio.run(tool.run())

    assert Path(tmp_path / "nested/note.txt").read_text() == "hello\n"
    assert result.path == Path(tmp_path / "nested/note.txt").resolve()
    assert result.line_count == 1


def test_validation_abort_records_message_and_skips_remaining_validators(
    tmp_path,
    monkeypatch,
):
    message = "VALIDATION-ABORT-6C"

    async def abort(self):
        raise ValidationAbort(message)

    later_validator_calls = []

    async def later(self):
        later_validator_calls.append(self)

    monkeypatch.setattr(ValidEdit, "validate", abort)
    monkeypatch.setattr(EditWarnings, "validate", later)
    tool = make(Edit, context(tmp_path), path="note.txt", old_text="a", new_text="b")

    asyncio.run(tool.validate())

    assert tool.validation.abort
    assert tool.validation.messages.errors == [message]
    assert later_validator_calls == []


def test_empty_validation_abort_stops_validation_without_adding_an_error(
    tmp_path,
    monkeypatch,
):
    async def abort(self):
        raise ValidationAbort()

    monkeypatch.setattr(ValidEdit, "validate", abort)
    tool = make(Edit, context(tmp_path), path="note.txt", old_text="a", new_text="b")

    asyncio.run(tool.validate())

    assert tool.validation.abort
    assert tool.validation.messages.errors == []


def test_permission_failure_occurs_during_model_validation(tmp_path):
    ctx = context(tmp_path)
    outside_path = tmp_path.parent / f"{tmp_path.name}-escape.txt"

    with pytest.raises(ValidationError):
        make(Write, ctx, path=f"../{tmp_path.name}-escape.txt", text="no")

    assert not outside_path.exists()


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
    schema = Write.model_json_schema()
    write_name = toolset.get_name(Write)

    assert set(tools) == {toolset.get_name(tool) for tool in type(toolset).Tools}
    assert tools[write_name].tool_def.parameters_json_schema == schema
    assert schema["properties"]["path"]["type"] == "string"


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


def test_edit_rejects_files_over_the_loaded_file_limit(tmp_path):
    path = Path(tmp_path / "huge.txt")
    path.write_text("a" * (Threshold.LOADED_FILE_BYTES + 1))
    ctx = context(tmp_path)
    tool = make(Edit, ctx, path="huge.txt", old_text="aaa", new_text="bbb")
    tool.validation = Validation()

    asyncio.run(tool.validate())

    assert tool.validation.abort
    assert "edit limit" in tool.validation.messages.errors[0]


def test_edit_rechecks_byte_limit_after_validation(tmp_path):
    path = Path(tmp_path / 'growing.txt')
    path.write_text('abc')
    tool = make(Edit, context(tmp_path), path='growing.txt', old_text='abc', new_text='xyz')
    tool.validation = Validation()
    asyncio.run(tool.validate())
    assert not tool.validation.abort
    grown = 'abc' + 'é' * (Threshold.LOADED_FILE_BYTES // 2)
    path.write_text(grown)
    with pytest.raises(ModelRetry):
        asyncio.run(tool.run())
    assert path.read_text() == grown


def test_write_warnings_skip_files_over_the_loaded_file_limit(tmp_path):
    body = "a" * (Threshold.LOADED_FILE_BYTES + 1)
    path = Path(tmp_path / "huge.txt")
    path.write_text(body)
    ctx = context(tmp_path)
    tool = make(Write, ctx, path="huge.txt", text=f"{body}extra")
    tool.validation = Validation()

    asyncio.run(tool.validate())

    assert tool.validation.messages == Messages()


def test_edit_output_projects_a_note_for_oversized_diffs(tmp_path):
    path = Path(tmp_path / "note.txt")
    path.write_text("old\n")
    ctx = context(tmp_path)
    tool = make(Edit, ctx, path="note.txt", old_text="old", new_text="n" * (Threshold.DIFF_CHARS + 1))

    result = asyncio.run(tool.run())

    assert result.content[0].type == "content"
    assert "projection limit" in result.content[0].content.text


def test_write_output_projects_a_note_for_oversized_diffs(tmp_path):
    ctx = context(tmp_path)
    tool = make(Write, ctx, path="big.txt", text="m" * (Threshold.DIFF_CHARS + 1))

    result = asyncio.run(tool.run())

    assert result.content[0].type == "content"
    assert "big.txt" in result.content[0].content.text
