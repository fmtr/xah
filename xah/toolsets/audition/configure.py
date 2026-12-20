from pydantic import Field

from xah.server.acp.client import Options
from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.audition.tool import AuditionTool, SessionInput


class ConfigureInput(SessionInput):
    options: Options = Field(default_factory=dict)

    @property
    def title(self):
        if not self.options:
            return f'Check configuration of {self.id}'
        return f'Configure audition {self.id}'

    @property
    def detail(self):
        if not self.options:
            return 'Read effective ACP settings without changing them.'
        lines = [f'{key}: {value}' for key, value in self.options.items()]
        changes = '\n'.join(lines)
        return self.code_block(changes)


class Configure(AuditionTool, ConfigureInput):
    """

    Inspect or set advertised ACP options between turns. Applied in order, not atomically.

    """

    async def run(self):
        if self.options:
            await self.controller.configure(self.options)
        result = self.controller.configuration
        outcome = f'{len(result)} settings'
        details = AuditionOutput.settings(result) or 'No ACP options available.'
        return AuditionOutput(result=result, outcome=outcome, details=details)
