from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar, Self

from acp.schema import SessionConfigSelectOption
from pydantic_acp import AdapterModel
from xah.options import base as options


class ResearchModel(options.Select):
    DEFAULT: ClassVar[str] = "default"

    @classmethod
    def from_value(cls, name: str, value: str | None = None) -> Self:
        if value is None:
            value = cls.DEFAULT

        return cls.from_values(
            name=name,
            values=[cls.DEFAULT],
            value=value,
            description="Model used by the Research tool. Defaults to the main agent's model.",
            category="tools",
        )

    def on_models_changed(self, models: Sequence[AdapterModel]) -> None:
        if self.value not in {model.model_id for model in models}:
            self.current_value = self.DEFAULT
        self.options = [
            SessionConfigSelectOption(value=self.DEFAULT, name="Default (main agent)"),
            *(
                SessionConfigSelectOption(value=model.model_id, name=model.model_id)
                for model in models
            ),
        ]
