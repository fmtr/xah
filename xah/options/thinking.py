from __future__ import annotations

from typing import Any, Self

from acp.schema import SessionConfigSelectOption

from xah.options.base import Select


class ThinkingEffort(Select):
    """

    A select option holding the reasoning effort requested from a model.

    """

    @classmethod
    def from_catalogue(cls, entry: dict[str, Any], previous: Self | None = None) -> Self | None:
        """

        Build the effort choices one model catalogue entry advertises.

        """
        levels = entry.get('supported_reasoning_levels', [])
        if not levels or not entry.get('supports_reasoning_effort_updates', True):
            return None

        choices = [
            SessionConfigSelectOption(value=level['effort'], name=level['effort'], description=level.get('description'))
            for level in levels
        ]
        option = cls.from_choices(choices, entry.get('default_reasoning_level'))
        if previous and option.supports(previous.value):
            option.current_value = previous.value
        return option

    @classmethod
    def from_choices(cls, choices: list[SessionConfigSelectOption], current: str | None = None) -> Self:
        """

        Offer the given efforts, keeping the provider default when none is current.

        """
        if current not in {choice.value for choice in choices}:
            current = 'default'
            choices.insert(0, SessionConfigSelectOption(value=current, name='Provider default'))
        name = cls.get_name()
        return cls(id=name, name=name, category='model', type='select', options=choices, current_value=current)

    @property
    def model_settings(self) -> dict[str, str]:
        """

        Model settings that request the selected effort.

        """
        if self.value == 'default':
            return {}
        return {'openai_reasoning_effort': self.value}
