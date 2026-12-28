from corio import strings
from pydantic import Field

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import OutputString
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.skills.toolset import Skills


class Input(InputBase):
    """

    Skill IDs to load in one call.

    """

    skill_ids: list[str] = Field(min_length=1, description='Relevant skill IDs to load in one call.')

    @property
    def title(self) -> str:
        """

        Projected title naming the requested skills.

        """
        names = strings.join_natural(map(self.inline_code, self.skill_ids))
        return f'Loading skills {names}'

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Requested skill ids as a block.

        """
        names = strings.join_natural(map(self.inline_code, self.skill_ids))
        return [self.content_block(f'Requested: {names}')]


class LoadOutput(OutputString):
    """

    Skill text returned, split into newly loaded and already loaded IDs.

    """

    loaded: list[str] = Field(exclude=True)
    already_loaded: list[str] = Field(exclude=True)

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Request plus loaded and already-loaded summaries.

        """
        sections = [*self.request.input.content]
        for label, ids in [('Loaded', self.loaded), ('Already loaded', self.already_loaded)]:
            names = strings.join_natural(map(self.inline_code, ids), if_empty='None')
            sections.append(self.content_block(f'{label}: {names}'))
        return sections


class Load(Tool[Skills], Input):
    """

    Return the full text of newly loaded skills and report any already loaded. Save the text for reuse.

    """

    KIND = Kinds.READ

    async def validate(self) -> None:
        """

        Report unknown skill ids as errors.

        """
        await super().validate()
        requested = set(self.skill_ids)
        unknown = requested - self.toolset.ids
        if unknown:
            names = strings.join_natural(sorted(unknown), mask=strings.MASK_QUOTE)
            self.validation.messages.errors.append(f'Unknown IDs: {names}. Check tool.skills.list().')

    async def run(self) -> OutputString:
        """

        Return full text for new skills and record them as loaded.

        """
        ids = dict.fromkeys(self.skill_ids)
        already_loaded = [key for key in ids if key in self.toolset.loaded_ids]
        loaded = [key for key in ids if key not in self.toolset.loaded_ids]
        body = self.toolset.render(loaded, full=True)
        if already_loaded:
            names = strings.join_natural(already_loaded, mask=strings.MASK_QUOTE)
            body = strings.trim(f'Already loaded: {names}.', body)
        self.toolset.loaded_ids.update(loaded)
        return LoadOutput(output=body, loaded=loaded, already_loaded=already_loaded)
