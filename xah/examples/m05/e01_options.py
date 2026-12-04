from functools import cached_property

from xah import classes
from xah.examples.m02.e07_state import NotebookTools, Recall
from pydantic_settings import CliSubCommand

from xah.examples.m04.e01_facts import Facts
from xah.examples.m04.e02_people import Add, People
from xah.examples.m04.e03_recall import RecallWorkshop
from xah.options.base import Select


class Scope(Select):
    pass


class ScopedRecall(Recall):
    async def run(self):
        scope = self.toolset.options.cls[Scope]  # (1)!
        if scope.value == 'one':
            return await super().run()  # (2)!

        facts = self.state.facts
        lines = [f'{person}: {fact}' for person, fact in facts.items()]
        return '\n'.join(lines)  # (3)!


class ScopedNotes(NotebookTools):
    @classes
    def Tools(cls):
        return [ScopedRecall]

    @cached_property
    def options(self):
        scope = Scope.from_values(  # (4)!
            self.name,
            values=['one', 'everyone'],
            value='one',
            description='Whose facts to show',
        )
        options = super().options  # (5)!
        options.append(scope)
        return options


class ScopedAdd(Add):
    NOTEBOOK = ScopedNotes
    LOOKUP = ScopedRecall


class ScopedPeople(People):
    NAME = 'people'
    NOTEBOOK = ScopedNotes
    LOOKUP = ScopedRecall

    add: CliSubCommand[ScopedAdd]


class ScopeWorkshop(RecallWorkshop):
    @classes
    def Commands(cls):
        return [Facts, ScopedPeople]

    @classes
    def Toolsets(cls):
        return [ScopedNotes]


if __name__ == '__main__':
    ScopeWorkshop.launch()
