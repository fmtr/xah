from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from pydantic_acp import AdapterModel
from pydantic_ai.models import Model

from xah.settings import Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogueModel(AdapterModel):
    CONTEXT_COMPACTION_THRESHOLD: float = 0.8

    @classmethod
    def from_model(cls, model: Model) -> CatalogueModel:
        return cls(model_id=model.model_id, name=model.model_id, override=model)


@dataclass
class Provider:
    Command: ClassVar = None
    settings: Settings
    name: ClassVar[str]
    seeds: ClassVar[tuple[str, ...]] = ()

    @property
    def is_available(self) -> bool:
        return True

    def thinking_option(self, name):
        return None

    async def startup(self, deps):
        pass

    def build(self, name: str) -> CatalogueModel:
        raise NotImplementedError

    async def discover(self) -> list[str]:
        return list(self.seeds)
