import pytest
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah.examples.m05.e07_deepwiki import WikiWorkshop
from xah.tests.test_composition_examples import connect


async def read_outline(messages, info):
    for part in messages[-1].parts:
        if isinstance(part, ToolReturnPart):
            yield str(part.content)
            return
    assert 'read_wiki_structure' in {tool.name for tool in info.function_tools}
    yield {0: DeltaToolCall(name='read_wiki_structure', json_args='{"repoName":"pallets/click"}')}


@pytest.mark.asyncio
async def test_public_documentation_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    model = FunctionModel(stream_function=read_outline)
    client = await connect(WikiWorkshop, tmp_path, model)
    await client.prompt_text('List the Click documentation topics.')
    reply = ''.join(client.agent_messages())
    assert 'pallets/click' in reply
    assert 'Commands and Groups' in reply
    assert 'Help Formatting' in reply
