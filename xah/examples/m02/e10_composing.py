from xah import classes
from xah.examples.m02.e01_tool import AgeTool
from xah.examples.m02.e02_toolset import UserFactsToolset
from xah.examples.m02.e03_harness import DemoHarness
from xah.examples.m02.e04_subclassing import PetTool


class Facts(UserFactsToolset):
    @classes
    def Tools(cls):
        return [AgeTool, PetTool]  # (1)!


class ComparisonHarness(DemoHarness):
    instructions = "Compare two users' ages and look up only the older user's pet in one cell. Report ties."

    @classes
    def Toolsets(cls):
        return [Facts]  # (2)!


if __name__ == "__main__":
    ComparisonHarness.launch()
