from typing import ClassVar

from pydantic_acp import SlashCommandResult
from pydantic_settings import CliSubCommand

from xah import classes
from xah.commands.base import Command
from xah.examples.m04.e01_facts import FactsWorkshop
from xah.examples.m02.e07_state import NotebookTools, Recall


class NotebookCommand(Command):
    NOTEBOOK: ClassVar[type[NotebookTools]] = NotebookTools
    LOOKUP: ClassVar[type[Recall]] = Recall

    @property
    def facts(self):
        notebook = self.deps.toolsets.all.cls[self.NOTEBOOK]
        return notebook.state_for(self.LOOKUP, self.LOOKUP).facts  # (1)!


class Add(NotebookCommand):
    """Remember one fact, replacing any earlier fact for this person."""

    name: str
    fact: str  # (2)!

    async def run(self):
        self.facts[self.name] = self.fact
        return SlashCommandResult(text=f'Saved a fact for {self.name}.')


class People(NotebookCommand):
    """Manage the session notebook."""

    add: CliSubCommand[Add]  # (3)!

    async def run(self):
        child = await self.run_subs()
        if child.ran:
            return child.result
        return SlashCommandResult(text=f'{len(self.facts)} people in the notebook.')


class PeopleWorkshop(FactsWorkshop):
    @classes
    def Toolsets(cls):
        return [NotebookTools]

    @classes
    def Commands(cls):
        return [*FactsWorkshop.Commands, People]


if __name__ == '__main__':
    PeopleWorkshop.launch()
