from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar, Self

from acp.schema import SessionConfigSelectOption
from pydantic_acp import AdapterModel

from xah.options.base import Select


class ModelSelect(Select):
    """

    A select option holding the model used for one purpose.

    """

    DEFAULT: ClassVar[str] = "default"
    PURPOSE: ClassVar[str]

    @classmethod
    def from_value(cls, name: str, value: str | None = None) -> Self:
        """

        Build the option offering the main agent's model plus every known model.

        """
        if value is None:
            value = cls.DEFAULT

        return cls.from_values(
            name=name,
            values=[cls.DEFAULT],
            value=value,
            description=f"Model used by {cls.PURPOSE}. Defaults to the main agent's model.",
            category="tools",
        )

    def on_models_changed(self, models: Sequence[AdapterModel]) -> None:
        """

        Rebuild the choices, falling back to the default when it disappears.

        """
        if self.value not in {model.model_id for model in models}:
            self.current_value = self.DEFAULT
        self.options = [
            SessionConfigSelectOption(value=self.DEFAULT, name="Default (main agent)"),
            *(
                SessionConfigSelectOption(value=model.model_id, name=model.model_id)
                for model in models
            ),
        ]
