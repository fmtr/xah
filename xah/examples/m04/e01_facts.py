from pydantic import Field
from pydantic_acp import SlashCommandResult

from xah import classes
from xah.commands.base import Command
from xah.examples.m03.e04_toolsets import LookupWorkshop


class Facts(Command):
    """List the tools for looking up people."""

    limit: int = Field(default=5, ge=1, description='Maximum number of names to show.')  # (1)!

    async def run(self):
        names = [group.get_name(tool) for group in self.deps.toolsets_classes for tool in group.Tools]
        return SlashCommandResult(text=', '.join(names[:self.limit]))  # (2)!


class FactsWorkshop(LookupWorkshop):
    @classes
    def Commands(cls):
        return [Facts]


if __name__ == '__main__':
    FactsWorkshop.launch()
