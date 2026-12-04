from xah import classes
from xah.examples.m03.e03_providers import ConnectedWorkshop
from xah.examples.m02.e02_toolset import UserFactsToolset


class LookupWorkshop(ConnectedWorkshop):
    @classes
    def Toolsets(cls):
        return [UserFactsToolset]  # (1)!


if __name__ == '__main__':
    for toolset in LookupWorkshop.Toolsets:
        for tool in toolset.Tools:
            print(toolset.get_name(tool))  # (2)!
