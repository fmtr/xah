from fastmcp import FastMCP

from xah import Harness, classes
from xah.toolsets.base.mcp import ToolsetMCP

server = FastMCP('station')  # (1)!


@server.tool  # (2)!
def station_temperature() -> int:
    """Read the toy station temperature in degrees Celsius."""
    return 18


class StationTools(ToolsetMCP):
    URL = server  # (3)!


class StationWorkshop(Harness):
    instructions = 'Use the station tool for temperature questions.'

    @classes
    def Toolsets(cls):
        return [StationTools]  # (4)!


if __name__ == '__main__':
    StationWorkshop.launch()
