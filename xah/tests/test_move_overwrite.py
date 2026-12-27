from dataclasses import replace

import pytest
from corio import Path
from pydantic_ai import ApprovalRequired, ModelRetry

from xah.options.base import Policies, Policy
from xah.tests.test_fs_adversarial import context
from xah.toolsets.fs.move import Move
from xah.toolsets.fs.toolset import Files


@pytest.fixture
def move_call(tmp_path):
    ctx = context(tmp_path)
    ctx.deps.settings.is_stacktrace_private_default = True
    files = ctx.deps.toolsets.cls[Files]
    name = files.get_name(Move)
    ctx = replace(ctx, tool_call_id="transfer", tool_name=name)

    async def call(*, approved=False, call_id=ctx.tool_call_id, **kwargs):
        call_ctx = replace(ctx, tool_call_id=call_id, tool_call_approved=approved)
        tools = await files.wrapper.get_tools(call_ctx)
        return await files.wrapper.call_tool(
            name, {"source": "source", "target": "target", **kwargs}, call_ctx, tools[name],
        )

    return files, ctx, call


@pytest.mark.asyncio
@pytest.mark.parametrize("is_copy", [False, True])
async def test_existing_file_requires_explicit_overwrite_and_approval(tmp_path, move_call, is_copy):
    files, ctx, call = move_call
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"incoming")
    target.write_bytes(b"keep me")
    alias = tmp_path / "alias"
    alias.hardlink_to(target)

    with pytest.raises(ModelRetry):
        await call(is_copy=is_copy)
    assert target.read_bytes() == b"keep me"

    with pytest.raises(ApprovalRequired) as pending:
        await call(is_copy=is_copy, overwrite=True)
    assert pending.value.metadata["messages"]["approval"]
    assert target.read_bytes() == b"keep me"
    await files.after_decline(ctx.tool_call_id)
    assert target.read_bytes() == b"keep me"
    assert source.read_bytes() == b"incoming"
    assert not files.instances

    # FULL adds no blanket prompt, but does not bypass explicit replacement approval.
    files.options.cls[Policy].current_value = Policies.FULL
    with pytest.raises(ApprovalRequired):
        await call(is_copy=is_copy, overwrite=True)
    with pytest.raises(ModelRetry):
        await call(is_copy=is_copy, overwrite=True, approved=True, call_id="different-transfer")
    assert target.read_bytes() == b"keep me"
    assert source.read_bytes() == b"incoming"

    result = await call(is_copy=is_copy, overwrite=True, approved=True)
    assert result.target == Path(target)
    assert target.read_bytes() == b"incoming"
    assert alias.read_bytes() == b"keep me"
    assert source.exists() is is_copy


@pytest.mark.asyncio
@pytest.mark.parametrize("is_copy", [False, True])
@pytest.mark.parametrize("destination", ["empty-directory", "populated-directory", "dangling-link"])
async def test_overwrite_never_replaces_directories_or_links(tmp_path, move_call, is_copy, destination):
    _, _, call = move_call
    source, target = tmp_path / "source", tmp_path / "target"
    if destination == "dangling-link":
        source.write_bytes(b"incoming")
        target.symlink_to("missing")
    else:
        source.mkdir()
        (source / "incoming").write_bytes(b"incoming")
        target.mkdir()
        if destination == "populated-directory":
            (target / "keep").write_bytes(b"keep me")

    with pytest.raises(ModelRetry):
        await call(is_copy=is_copy, overwrite=True)
    if destination == "dangling-link":
        assert target.readlink().name == "missing"
        assert not (tmp_path / "missing").exists()
        assert source.read_bytes() == b"incoming"
    else:
        assert target.is_dir()
        expected = {"keep": b"keep me"} if destination == "populated-directory" else {}
        assert {item.name: item.read_bytes() for item in target.iterdir()} == expected
        assert (source / "incoming").read_bytes() == b"incoming"


@pytest.mark.asyncio
@pytest.mark.parametrize("is_copy", [False, True])
@pytest.mark.parametrize("replace_entry", [False, True])
async def test_approval_does_not_cover_a_changed_destination(tmp_path, move_call, is_copy, replace_entry):
    _, _, call = move_call
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"incoming")
    target.write_bytes(b"old")
    with pytest.raises(ApprovalRequired):
        await call(is_copy=is_copy, overwrite=True)

    if replace_entry:
        other = tmp_path / "other"
        other.write_bytes(b"independent change")
        other.replace(target)
    else:
        target.write_bytes(b"independent change")
    with pytest.raises(ModelRetry):
        await call(is_copy=is_copy, overwrite=True, approved=True)
    assert target.read_bytes() == b"independent change"
    assert source.read_bytes() == b"incoming"


@pytest.mark.asyncio
@pytest.mark.parametrize("is_copy", [False, True])
async def test_blanket_approval_does_not_cover_a_newly_occupied_target(tmp_path, move_call, is_copy):
    files, _, call = move_call
    files.options.cls[Policy].current_value = Policies.APPROVAL
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"incoming")
    with pytest.raises(ApprovalRequired):
        await call(is_copy=is_copy, overwrite=True)

    target.write_bytes(b"arrived while waiting")
    with pytest.raises(ModelRetry):
        await call(is_copy=is_copy, overwrite=True, approved=True)
    assert target.read_bytes() == b"arrived while waiting"
    assert source.read_bytes() == b"incoming"
