from pydantic_acp import SlashCommandResult

from xah import Exposed, Tool, Toolset, classes
from xah.commands.base import Command
from xah.examples.m05.e01_options import Scope, ScopeWorkshop, ScopedNotes, ScopedRecall
from xah.toolsets.base.output import Output


class Everyone(Command):
    """Switch the notebook lookup to show everyone's facts."""

    async def run(self):
        self.deps.set_config_value(Scope.get_name(ScopedNotes.name), 'everyone')  # (1)!
        await self.deps.update_config()  # (2)!
        return SlashCommandResult(text='Notebook scope is now everyone.')


class SampleOutput(Output):
    person: Exposed[str]


class RecordSample(Tool):
    """Record that Ari collects postcards."""

    async def run(self) -> SampleOutput:
        notebook = self.ctx.deps.toolsets.all.cls[ScopedNotes]
        notebook.state_for(ScopedRecall, ScopedRecall).facts['Ari'] = 'collects postcards'  # (3)!
        return SampleOutput(person='Ari')


class Samples(Toolset):
    @classes
    def Tools(cls):
        return [RecordSample]


class ScopeChangeWorkshop(ScopeWorkshop):
    @classes
    def Toolsets(cls):
        return [ScopedNotes, Samples]

    @classes
    def Commands(cls):
        return [*ScopeWorkshop.Commands, Everyone]


if __name__ == '__main__':
    ScopeChangeWorkshop.launch()
