from xah import Harness, classes
from xah.toolsets.base.mcp import ToolsetMCP


class DeepWikiTools(ToolsetMCP):
    URL = 'https://mcp.deepwiki.com/mcp'  # (1)!


class WikiWorkshop(Harness):
    instructions = 'Use DeepWiki to look up documentation topics for public GitHub repositories.'

    @classes
    def Toolsets(cls):
        return [DeepWikiTools]  # (2)!


if __name__ == '__main__':
    WikiWorkshop.launch()
