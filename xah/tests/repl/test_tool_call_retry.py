import pytest
from acp.schema import ToolCallStart
from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall

from xah.tests.repl.test_cell_approval import CellSession, Vault
from xah.toolsets.repl.execute import Execute
from xah.toolsets.repl.toolset import Repl


@pytest.mark.asyncio
@pytest.mark.parametrize('unknown', [True, False])
async def test_unexecuted_call_retries_with_real_cell(tmp_path, monkeypatch, unknown):
    monkeypatch.setattr('sys.argv', ['workshop'])
    requests = []

    class Session(CellSession):
        async def respond(self, messages, info):
            requests.append(messages[-1])
            if len(requests) == 1:
                if unknown:
                    yield {0: DeltaToolCall(name='missing_tool', json_args='{}')}
                else:
                    yield '<tool_call>{"name":"missing_tool","arguments":{}}</tool_call>'
                return
            if unknown and len(requests) == 2:
                yield {0: DeltaToolCall(name=Repl.get_name(Execute), json_args='{"code":"21 * 2"}')}
                return
            async for chunk in super().respond(messages, info):
                yield chunk

    session = Session(['21 * 2'], [Vault])
    await session.start(tmp_path)
    try:
        reply = await session.prompt('Calculate a value.')
        assert len(requests) == 3
        if unknown:
            failure, = [p for p in requests[1].parts if isinstance(p, ToolReturnPart)]
            assert failure.tool_name == 'missing_tool'
        else:
            retry, = [p for p in requests[1].parts if isinstance(p, UserPromptPart)]
            assert Repl.get_name(Execute) in retry.content
        assert reply.endswith('42')
        cells = session.client.updates_of_type(ToolCallStart)
        assert [call.raw_input for call in cells if call.raw_input] == [{'code': '21 * 2'}]
    finally:
        await session.client.close_session()
