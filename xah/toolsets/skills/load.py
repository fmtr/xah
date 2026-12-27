from corio import strings
from corio.function import cp
from pydantic import Field

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import OutputString
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.skills.toolset import Skills


class Input(InputBase):
    skill_ids: list[str] = Field(min_length=1, description='Relevant skill IDs to load in one call.')

    @cp
    def title(self) -> str:
        names = strings.join_natural(self.skill_ids, mask='`{}`')
        return f'Loading skills {names}'


class Load(Tool[Skills], Input):
    """

    Return the full text of the requested skills as one string. Save it for reuse.

    """

    KIND = Kinds.READ

    async def validate(self) -> None:
        await super().validate()
        requested = set(self.skill_ids)
        unknown = requested - self.toolset.ids
        loaded = requested & self.toolset.loaded_ids
        errors = self.validation.messages.errors
        if unknown:
            names = strings.join_natural(sorted(unknown), mask=strings.MASK_QUOTE)
            errors.append(f'Unknown IDs: {names}. Check tool.skills.list().')
        if loaded:
            names = strings.join_natural(sorted(loaded), mask=strings.MASK_QUOTE)
            errors.append(f'Already loaded: {names}. Request only new IDs.')

    async def run(self) -> OutputString:
        ids = list(dict.fromkeys(self.skill_ids))
        body = self.toolset.render(ids, full=True)
        self.toolset.loaded_ids.update(ids)
        return OutputString(output=body)
