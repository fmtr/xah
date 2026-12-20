from pydantic import Field

from xah.toolsets.audition.status import View
from xah.toolsets.audition.tool import AuditionTool, Wait


class Inspect(AuditionTool):
    """

    Omit id to list auditions. Summary includes partial answer and permissions. History pages five
    turns; tools/events page twenty records. Pass returned cursor in the same view for more. Wait
    for activity or specify turn (1-based) for completion. Read transcript JSONL for full details.

    """

    id: str | None = None
    view: View = View.SUMMARY
    turn: int | None = Field(default=None, ge=1)
    cursor: int | None = Field(default=None, ge=0)
    wait: Wait = 0

    async def run(self):
        if not self.id:
            return [run.identity for run in self.toolset.runs.values()]
        return await self.controller.inspect(self.view, self.turn, self.cursor, self.wait)
