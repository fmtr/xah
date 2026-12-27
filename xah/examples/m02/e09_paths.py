from typing import Annotated

from corio import Path
from xah import Exposed, Tool, classes
from xah.examples.m02.e02_toolset import UserFactsToolset
from xah.examples.m02.e03_harness import DemoHarness
from xah.toolsets.base.output import Output
from xah.toolsets.fs.permissions import Permissions


class CopyOutput(Output):
    target: Exposed[Path]  # (1)!


class CopyNote(Tool):
    """Copy one text note to a new file."""

    source: Annotated[Path, Permissions(Permissions.Read)]  # (2)!
    target: Annotated[Path, Permissions(Permissions.Write)]  # (3)!

    async def run(self) -> CopyOutput:
        text = self.source.read_text()
        with self.target.open('x') as note:  # (4)!
            note.write(text)
        return CopyOutput(target=self.target)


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
