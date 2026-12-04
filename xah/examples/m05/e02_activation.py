from pydantic_acp import SlashCommandResult

from xah import Tool, Toolset, classes
from xah.commands.base import Command
from xah.examples.m05.e01_options import ScopeWorkshop, ScopedNotes, ScopedRecall
from xah.toolsets.management.toolset import Management


class OpenNotebook(Command):
    """Make the notebook tools available in this session."""

    async def run(self):
        for group in (ScopedNotes, Samples):
            self.deps.toolsets.all.cls[group].activated = True  # (1)!
        await self.deps.update_config()
        return SlashCommandResult(text='Notebook enabled.')


class RecordSample(Tool):
    """Record that Ari collects postcards."""

    async def run(self):
        notebook = self.ctx.deps.toolsets.all.cls[ScopedNotes]
        notebook.state_for(ScopedRecall, ScopedRecall).facts['Ari'] = 'collects postcards'  # (2)!
        return 'Sample saved.'


class Samples(Toolset):
    @classes
    def Tools(cls):
        return [RecordSample]


class ActivationWorkshop(ScopeWorkshop):
    @classes
    def Toolsets(cls):
        return [Management, ScopedNotes, Samples]

    @classes
    def Commands(cls):
        return [OpenNotebook]


if __name__ == '__main__':
    ActivationWorkshop.launch()
