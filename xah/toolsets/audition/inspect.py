from pydantic import Field

from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.audition.status import Event, View
from xah.toolsets.audition.tool import AuditionTool, SessionInput, Wait


class InspectInput(SessionInput):
    id: str | None = None
    view: View = View.SUMMARY
    turn: int | None = Field(default=None, ge=1)
    cursor: int | None = Field(default=None, ge=0)
    wait: Wait = 0

    @property
    def title(self):
        if not self.id:
            return 'List auditions'
        title = f'Inspect {self.id} · {self.view}'
        if self.turn:
            title += f' · turn {self.turn}'
        return title

    @property
    def detail(self):
        if not self.id:
            return 'Check session states and active turns.'
        cursor = self.cursor or 0
        return f'Cursor: {cursor} · Wait: {self.wait:g}s'


class Inspect(AuditionTool, InspectInput):
    """

    Omit id to list auditions. Summary includes partial answer and permissions. History pages five
    turns; tools/events page twenty records. Pass returned cursor in the same view for more. Wait
    for activity or specify turn (1-based) for completion. Read transcript JSONL for full details.

    """

    @classmethod
    def event_line(cls, event):
        data = event['data']
        kind = event['kind']
        if kind.startswith(Event.TOOL_CALL):
            name = data.get('title') or data['tool_call_id']
            status = data.get('status', '')
            payload = data.get('raw_output') or data.get('raw_input') or ''
            data = f'{name} · {status} · {payload}'
        preview = cls.preview(str(data), limit=240)
        return f'#{event["cursor"]} {kind}: {preview}'

    async def run(self):
        if not self.id:
            result = [run.identity for run in self.toolset.runs.values()]
            lines = [f'{run["id"]} · {run["status"]} · {run["project"]}' for run in result]
            details = '\n'.join(lines) or 'No auditions yet.'
            return AuditionOutput(result=result, outcome=str(len(result)), details=details)
        result = await self.controller.inspect(self.view, self.turn, self.cursor, self.wait)
        if self.view == View.SUMMARY:
            return AuditionOutput.summary(result)
        if self.view == View.CONFIG:
            details = AuditionOutput.settings(result['options']) or 'No ACP options available.'
            return AuditionOutput(result=result, outcome=result['status'], details=details)
        if self.view == View.HISTORY:
            lines = [AuditionOutput.conversation(turn) for turn in result['history']]
        else:
            lines = [self.event_line(event) for event in result['events']]
        outcome = f'Cursor {result["cursor"]}/{result["total"]}'
        details = '\n'.join(lines) or 'No matching records.'
        return AuditionOutput(result=result, outcome=outcome, details=details)
