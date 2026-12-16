from functools import cached_property

from corio import strings
from pydantic_ai import RunContext
from pydantic_ai.messages import InstructionPart

from xah.toolsets.base.output import OutputString
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.base.toolset import Toolset


class Catalogue(Toolset):
    """

    Present summaries until the session loads the corresponding full entries.

    """

    @cached_property
    def loaded_ids(self) -> set[str]:
        return set()

    @property
    def ids(self) -> set[str]:
        raise NotImplementedError

    def render(self, ids: list[str], *, full: bool) -> str:
        raise NotImplementedError

    async def get_instructions(self, ctx: RunContext) -> list[InstructionPart]:
        parts = []
        if self.loaded_ids:
            body = self.render(sorted(self.loaded_ids), full=True)
            text = strings.trim(f'## Loaded {self.name}', body)
            parts.append(InstructionPart(content=text, dynamic=True))
        available = self.ids - self.loaded_ids
        if available:
            load = self.get_name(self.get_tool('Load'))
            body = self.render(sorted(available), full=False)
            text = strings.trim(
                f'## Available {self.name}',
                f'Summaries only. Use `{load}` to load full entries by ID.',
                body,
            )
            parts.append(InstructionPart(content=text, dynamic=True))
        return parts


class LoadEntries(Tool):
    KIND = Kinds.READ

    @property
    def requested_ids(self) -> list[str]:
        raise NotImplementedError

    async def validate(self):
        await super().validate()
        requested = set(self.requested_ids)
        unknown = requested - self.toolset.ids
        loaded = requested & self.toolset.loaded_ids
        errors = self.validation.messages.errors
        if unknown:
            names = strings.join_natural(sorted(unknown), mask=strings.MASK_QUOTE)
            errors.append(f'Unknown IDs: {names}. Choose from Available {self.toolset.name}.')
        if loaded:
            names = strings.join_natural(sorted(loaded), mask=strings.MASK_QUOTE)
            errors.append(f'Already in context: {names}. Request only new IDs.')

    async def run(self) -> OutputString:
        self.toolset.loaded_ids.update(self.requested_ids)
        names = strings.join_natural(self.requested_ids, mask=strings.MASK_QUOTE)
        return OutputString(output=f'Loaded into context: {names}.')
