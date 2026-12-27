from functools import cached_property

from pydantic import Field

from xah import Exposed, classes
from xah.examples.m02.e07_state import NotebookTools, Recall
from pydantic_settings import CliSubCommand
from xah.toolsets.base.output import Output

from xah.examples.m04.e01_facts import Facts
from xah.examples.m04.e02_people import Add, People
from xah.examples.m04.e03_recall import RecallWorkshop
from xah.options.base import Select


class Scope(Select):
    pass


class ScopedRecallOutput(Output):
    scope: Exposed[str] = Field(description="The scope option in effect for the lookup.")
    facts: Exposed[dict[str, str]] = Field(description="Recorded facts included in the result.")  # (1)!


class ScopedRecall(Recall):
    async def run(self) -> ScopedRecallOutput:
        scope = self.toolset.options.cls[Scope]  # (2)!
        if scope.value == 'one':
            fact = self.state.facts.get(self.person)
            facts = {self.person: fact} if fact else {}  # (3)!
        else:
            facts = dict(self.state.facts)  # (4)!
        return ScopedRecallOutput(scope=scope.value, facts=facts)


class ScopedNotes(NotebookTools):
    @classes
    def Tools(cls):
        return [ScopedRecall]

    @cached_property
    def options(self):
        scope = Scope.from_values(  # (5)!
            self.name,
            values=['one', 'everyone'],
            value='one',
            description='Whose facts to show',
        )
        options = super().options  # (6)!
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
