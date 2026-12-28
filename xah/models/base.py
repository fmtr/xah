from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from pydantic_acp import AdapterModel
from pydantic_ai.models import Model

from xah.settings import Settings

if TYPE_CHECKING:
    from xah.commands.providers import ProviderCommand
    from xah.harness.deps import HarnessDeps
    from xah.options.thinking import ThinkingEffort


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogueModel(AdapterModel):
    """

    A model offered in the picker together with its compaction threshold.

    """

    CONTEXT_COMPACTION_THRESHOLD: float = 0.8

    @classmethod
    def from_model(cls, model: Model) -> CatalogueModel:
        """

        Wrap an existing model instance as a catalogue entry.

        """
        return cls(model_id=model.model_id, name=model.model_id, override=model)


@dataclass
class Provider:
    """

    One model provider, its settings and the catalogue it supplies.

    """

    Command: ClassVar[type[ProviderCommand] | None] = None
    settings: Settings
    name: ClassVar[str]
    seeds: ClassVar[tuple[str, ...]] = ()

    @property
    def is_available(self) -> bool:
        """

        Whether the provider is configured well enough to use.

        """
        return True

    def thinking_option(self, name: str) -> ThinkingEffort | None:
        """

        Return the thinking-effort option declared for a model, if any.

        """
        return None

    async def startup(self, deps: HarnessDeps) -> None:
        """

        Prepare the provider when the harness starts.

        """
        pass

    def build(self, name: str) -> CatalogueModel:
        """

        Build a usable catalogue model by name.

        """
        raise NotImplementedError

    async def discover(self) -> list[str]:
        """

        List the model names this provider offers.

        """
        return list(self.seeds)
