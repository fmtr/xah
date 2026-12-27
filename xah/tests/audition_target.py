import asyncio

from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from xah import classes
from xah.harness.base import Harness
from xah.toolsets.fs.toolset import Files


async def respond(messages, info):
    prompts = [part.content for message in messages for part in message.parts if isinstance(part, UserPromptPart) and part.content in ('one', 'two', 'read', 'pause', 'next')]
    if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
        yield 'returned'
    elif prompts[-1] == 'read':
        yield {0: DeltaToolCall(name='execute', json_args='{"code": "tool.files.read(path=\'note.md\')"}')}
    elif prompts[-1] == 'pause':
        yield 'started'
        await asyncio.Event().wait()
    else:
        yield '|'.join(prompts)


class Example(Harness):
    @classes
    def Providers(cls):
        return []

    @classes
    def Toolsets(cls):
        return [Files]

    @property
    def stock_models(self):
        return [FunctionModel(stream_function=respond, model_name=name) for name in ('blue', 'red')]


if __name__ == '__main__':
    Example.launch()
