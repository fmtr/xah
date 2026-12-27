from types import SimpleNamespace

import pytest
from corio.iterator import ilist
from pydantic_ai import RunContext
from pydantic_ai.usage import RunUsage
from xah.harness.deps import Feedback
from xah.toolsets.base.tool import Messages, Validation
from xah.toolsets.todo.constants import TodoStatus
from xah.toolsets.todo.item import TodoItem
from xah.toolsets.todo.read import Read
from xah.toolsets.todo.toolset import Todo
from xah.toolsets.todo.update_status import UpdateStatus
from xah.toolsets.todo.write import Write


def context():
    toolset = Todo()
    deps = SimpleNamespace(toolsets=ilist([toolset]), approval_bridge=None, feedback=Feedback())
    return RunContext(deps=deps, model=None, usage=RunUsage())


def test_todo_title_projection_shows_double_length_preview():
    text = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
    item = TodoItem(content=text)

    preview = item.title.split('`')[1]
    left, right = preview.split('…')
    assert 39 <= len(preview) <= 40
    assert abs(len(left) - len(right)) <= 1
    assert text.startswith(left) and text.endswith(right)


@pytest.mark.asyncio
async def test_instructions_are_independent_of_todo_items():
    ctx = context()
    toolset = ctx.deps.toolsets.cls[Todo]
    toolset.list.items.append(TodoItem(content="sample-marker"))
    assert 'sample-marker' not in Todo.usage
    assert all(Todo.get_name(tool) in Todo.usage for tool in Todo.Tools)
    assert not await toolset.get_instructions(ctx)


@pytest.mark.asyncio
async def test_read_returns_structured_items():
    ctx = context()
    toolset = ctx.deps.toolsets.cls[Todo]
    toolset.list.items.append(TodoItem(id="abc123", content="one"))
    output = await Read(ctx=ctx, toolset=toolset).run()

    assert output is toolset.list
    assert [item.id for item in output.items] == ["abc123"]
    assert "abc123" in output.items[0].text
    assert "one" in output.items[0].text
    assert len(output.content) == 2
    assert "abc123" in output.content[0].content.text
    assert "one" in output.content[0].content.text


@pytest.mark.asyncio
async def test_write_replaces_existing_todos_with_structured_output():
    ctx = context()
    todo_list = ctx.deps.toolsets.cls[Todo].list
    todo_list.items.append(TodoItem(id="stale", content="old item"))
    tool = Write(
        ctx=ctx,
        toolset=ctx.deps.toolsets.cls[Todo],
        todos=[TodoItem(id="new-item", content="one")],
    )
    tool.validation = Validation()
    await tool.validate()
    assert tool.validation.messages == Messages()

    output = await tool.run()

    assert output is todo_list
    assert [item.id for item in output.items] == ["new-item"]
    assert output.items[0].todo_content == "one"
    assert len(output.content) == 2
    assert "one" in output.content[0].content.text


@pytest.mark.asyncio
async def test_update_status_changes_the_existing_item():
    ctx = context()
    toolset = ctx.deps.toolsets.cls[Todo]
    toolset.list.items.append(TodoItem(id="abc123", content="one"))
    tool = UpdateStatus(
        ctx=ctx,
        toolset=toolset,
        todo_id="abc123",
        status=TodoStatus.COMPLETED,
    )

    output = await tool.run()

    assert output is toolset.list.items.id["abc123"]
    assert output.todo_status == TodoStatus.COMPLETED
    assert output.todo_content == "one"
    assert output.id == "abc123"
