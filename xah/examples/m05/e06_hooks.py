from cached_classproperty import cached_classproperty
from pydantic import Field
from pydantic_acp import SlashCommandResult

from xah import classes
from xah.commands.base import Command
from xah.examples.m02.e06_validators import CheckedAge, CheckedFacts, CheckedHarness
from xah.toolsets.base.tool import ToolState
from xah.toolsets.context.toolset import Context


class ObservedAge(CheckedAge):
    @cached_classproperty
    def State(cls):
        class State(ToolState):
            decisions: list[str] = Field(default_factory=list)
            latest: str = 'none'

            def after_compress(self):
                self.latest = 'none'  # (3)!

        return State

    async def after_approval(self):
        self.state.decisions.append('allowed')  # (1)!
        self.state.latest = 'allowed'

    async def after_decline(self):
        self.state.decisions.append('declined')  # (2)!
        self.state.latest = 'declined'


class Decisions(Command):
    """Show the session's lookup decisions."""

    async def run(self):
        group = self.deps.toolsets.all.cls[ObservedFacts]
        state = group.state_for(ObservedAge, ObservedAge)
        history = ', '.join(state.decisions) or 'none'
        return SlashCommandResult(text=f'History: {history}. Latest: {state.latest}.')


class ObservedFacts(CheckedFacts):
    Command = Decisions  # (4)!

    @classes
    def Tools(cls):
        return [ObservedAge]


class HookWorkshop(CheckedHarness):
    @classes
    def Toolsets(cls):
        return [ObservedFacts, Context]


if __name__ == '__main__':
    HookWorkshop.launch()
