from functools import cached_property

from corio import strings
from pydantic_ai import RunContext
from pydantic_ai.messages import InstructionPart

from xah.toolsets.base.output import OutputString
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.base.toolset import Toolset


class Catalogue(Toolset):
    """

    Keep summaries in instructions and deliver full entries through tool results.

    """

    GUIDANCE = ''

    @cached_property
    def loaded_ids(self) -> set[str]:
        return set()

    @property
    def ids(self) -> set[str]:
        raise NotImplementedError

    def render(self, ids: list[str], *, full: bool) -> str:
        raise NotImplementedError

    async def get_instructions(self, ctx: RunContext) -> list[InstructionPart]:
        if not self.ids:
            return []
        loader = next(tool for tool in self.Tools if issubclass(tool, LoadEntries))
        load = self.get_name(loader)
        body = self.render(sorted(self.ids), full=False)
        text = strings.trim(
            f'## Available {self.name}',
            f'Summaries only. Use `{load}` to load full entries by ID.',
            self.GUIDANCE,
            body,
        )
        return [InstructionPart(content=text)]

    def after_compress(self) -> None:
        super().after_compress()
        self.loaded_ids.clear()


class LoadEntries(Tool[Catalogue]):
    KIND = Kinds.READ
    EXTERNALIZE_OUTPUT = False

    @property
    def requested_ids(self) -> list[str]:
        raise NotImplementedError

    async def validate(self) -> None:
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
        ids = list(dict.fromkeys(self.requested_ids))
        body = self.toolset.render(ids, full=True)
        self.toolset.loaded_ids.update(ids)
        return OutputString(output=body)
