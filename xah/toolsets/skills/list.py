from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import OutputString
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.skills.toolset import Skills


class Input(InputBase):
    @property
    def title(self) -> str:
        return 'Listing available skills'


class List(Tool[Skills], Input):
    """

    List skill IDs and short summaries. Use skills.load for full text.

    """

    KIND = Kinds.READ

    async def run(self) -> OutputString:
        text = self.toolset.render(sorted(self.toolset.ids), full=False)
        return OutputString(output=text)
