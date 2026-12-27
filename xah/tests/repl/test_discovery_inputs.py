import re
from types import SimpleNamespace

import pytest
from corio import jsn
from pydantic_ai import RunContext, RunUsage

from xah.toolsets.repl.catalog import Catalog
from xah.toolsets.repl.kernel import Kernel
from xah.toolsets.todo.toolset import Todo


@pytest.mark.asyncio
async def test_todo_write_documents_input_aliases_and_round_trips_output_fields():
    todo = Todo()
    deps = SimpleNamespace(settings=SimpleNamespace(is_stacktrace_private_default=True))
    ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='sample')
    tools = await todo.get_tools(ctx)

    async def dispatch(name, args):
        return await todo.call_tool(name, args, ctx, tools[name])

    kernel = Kernel(Catalog([Todo]))
    try:
        info = await kernel.execute('tool.todo.write.info()', dispatch)
        schema_block = re.search(r'^\{\n.*?^\}$', info, re.MULTILINE | re.DOTALL)
        assert schema_block is not None, info
        schema = jsn.from_json(schema_block[0])
        items = schema['properties']['todos']['items']
        item_schema = schema['$defs'][items['$ref'].rsplit('/', 1)[-1]]
        assert set(item_schema['properties']) == {'id', 'content', 'status'}
        assert item_schema['required'] == ['content']
        status = item_schema['properties']['status']
        assert status['default'] == 'pending'
        statuses = schema['$defs'][status['$ref'].rsplit('/', 1)[-1]]['enum']
        assert set(statuses) == {'pending', 'in_progress', 'completed', 'blocked'}
        assert 'todo_content: str' in info
        assert 'todo_status: TodoStatus' in info

        result = await kernel.execute(
            """
item = tool.todo.write(todos=[{'content': 'Check draft', 'status': 'in_progress'}]).items[0]
entry = {'id': item.id, 'content': item.todo_content, 'status': item.todo_status}
new = tool.todo.write(todos=[entry]).items[0]
print(new.id == item.id, new.todo_content, new.todo_status)
""",
            dispatch,
        )
        assert result == 'True Check draft in_progress'
        projection = todo.project_progress(
            'todo.write',
            raw_input={'todos': [{'content': 'Check draft', 'status': 'in_progress'}]},
            raw_output=todo.list,
            serialized_output='',
            status='completed',
        )
        assert projection.status == 'completed'
        assert 'Check draft' in projection.content[0].content.text
    finally:
        await kernel.aclose()
