from typing import Annotated

from corio import Path
from xah import Tool, classes
from xah.examples.m02.e02_toolset import UserFactsToolset
from xah.examples.m02.e03_harness import DemoHarness
from xah.toolsets.fs.permissions import Permissions


class CopyNote(Tool):
    """Copy one text note to a new file."""

    source: Annotated[Path, Permissions(Permissions.Read)]  # (1)!
    target: Annotated[Path, Permissions(Permissions.Write)]  # (2)!

    async def run(self):
        text = self.source.read_text()
        with self.target.open('x') as note:  # (3)!
            note.write(text)
        return f'Created {self.target.name}.'


class NoteTools(UserFactsToolset):
    @classes
    def Tools(cls):
        return [CopyNote]


class NoteWorkshop(DemoHarness):
    instructions = 'Use the note tool to copy a text file when asked.'

    @classes
    def Toolsets(cls):
        return [NoteTools]


if __name__ == '__main__':
    NoteWorkshop.launch()
