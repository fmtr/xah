from xah.toolsets.base.output import OutputString
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.skills.toolset import Skills


class List(Tool[Skills]):
    """

    List skill IDs and short summaries. Use skills.load for full text.

    """

    KIND = Kinds.READ

    async def run(self) -> OutputString:
        text = self.toolset.render(sorted(self.toolset.ids), full=False)
        return OutputString(output=text)
