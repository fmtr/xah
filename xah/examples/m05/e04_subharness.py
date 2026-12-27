from xah import Exposed, Harness, Tool, Toolset, classes
from xah.examples.m05.e03_mcp import StationWorkshop
from xah.toolsets.base.output import Output


class ReportOutput(Output):
    report: Exposed[str]


class StationReport(Tool):
    """Ask the station assistant for a temperature report."""

    async def run(self) -> ReportOutput:
        child = StationWorkshop.from_parent(self.ctx.deps)  # (1)!
        result = await child.agent.run('Read the station temperature and report it in Celsius.', deps=child.deps)  # (2)!
        return ReportOutput(report=result.output)


class Reports(Toolset):
    @classes
    def Tools(cls):
        return [StationReport]


class ReportWorkshop(Harness):
    instructions = 'Use the report tool for station questions.'

    @classes
    def Toolsets(cls):
        return [Reports]


if __name__ == '__main__':
    ReportWorkshop.launch()
