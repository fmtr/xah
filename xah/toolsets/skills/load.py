from corio import strings
from corio.function import cp
from pydantic import Field

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.catalogue import LoadEntries


class Input(InputBase):
    skill_ids: list[str] = Field(min_length=1, description='Relevant skill IDs to load in one call.')

    @cp
    def title(self) -> str:
        names = strings.join_natural(self.skill_ids, mask='`{}`')
        return f'Loading skills {names}'


class Load(LoadEntries, Input):
    """

    Load the full text for one or more skills.

    """

    @property
    def requested_ids(self) -> list[str]:
        return self.skill_ids
