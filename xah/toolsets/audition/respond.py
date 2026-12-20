from pydantic import Field

from pydantic.json_schema import SkipJsonSchema

from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.audition.tool import AuditionTool, SessionInput
from xah.toolsets.base.projection.input import ProjectionRequestInput


class RespondInput(SessionInput):
    # Reserve the public request argument for the permission number, not ACP projection metadata.
    request: SkipJsonSchema[ProjectionRequestInput | None] = Field(
        default=None, validation_alias='_projection', validate_default=False, exclude=True,
    )
    request_number: int = Field(alias='request')
    option_id: str | None = None

    @property
    def title(self):
        return f'Answer permission #{self.request_number} in {self.id}'

    @property
    def detail(self):
        if self.option_id is None:
            return 'Dismiss without granting permission.'
        choice = self.inline_code(self.option_id)
        return f'Select {choice}'


class Respond(AuditionTool, RespondInput):
    """

    Answer a pending permission by request number and exact option_id. Omit option_id to dismiss.

    """

    async def run(self):
        self.controller.respond(self.request_number, self.option_id)
        output = AuditionOutput.summary(self.controller.summary())
        output.outcome = self.option_id or 'Dismissed'
        return output
