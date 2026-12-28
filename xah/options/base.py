from __future__ import annotations

from enum import auto
from typing import TYPE_CHECKING, Any, ClassVar, Self

from acp.schema import SessionConfigOptionSelect, SessionConfigSelectOption
from corio.enums import MapEnum

from xah.obs import logger

if TYPE_CHECKING:
    from corio.iterator import ilist
    from pydantic_acp import AdapterModel

    from xah.harness.deps import HarnessAgentDeps


class Policies(MapEnum):
    """

    Access levels that decide whether a tool is available and needs approval.

    """

    @staticmethod
    def _generate_next_value_(name: str, start: int, count: int, last_values: list[Any]) -> str:
        """

        Use the lowercase member name as the policy value.

        """
        return name.lower()

    DISABLED = auto(), "The tool is unavailable."
    REQUESTABLE = auto(), "Approve the first call to switch this toolset to Auto for this session."
    APPROVAL = auto(), "The tool is available with approval for every call."
    AUTO = auto(), "The tool is available, but warnings require approval."
    FULL = auto(), "The tool is available without approval."


class Select(SessionConfigOptionSelect):
    """

    A session configuration option the user picks from a list of values.

    """

    VISIBLE: ClassVar[bool] = True

    @property
    def value(self) -> str:
        """

        The option's current value.

        """
        return self.current_value

    def supports(self, value: str) -> bool:
        """

        Whether the value is one of this option's choices.

        """
        return any(choice.value == value for choice in self.options)

    def set_value(self, value: str, deps: HarnessAgentDeps) -> bool:
        """

        Apply the value when it is one of this option's choices.

        """
        if not self.supports(value):
            logger.warning(f'Skipping unsupported value for {self.id}: {value}')
            return False
        self.current_value = value
        self.notify(deps)
        return True

    def notify(self, deps: HarnessAgentDeps) -> None:
        """

        Announce the current value to the model.

        """

    def after_compress(self, deps: HarnessAgentDeps) -> None:
        """

        Restore what compaction dropped from the model's context.

        """

    def on_models_changed(self, models: ilist[AdapterModel]) -> None:
        """

        React to the model catalogue being refreshed.

        """
        pass

    def on_model_selected(self, model: AdapterModel) -> None:
        """

        React to the user selecting a model.

        """
        pass

    @property
    def enabled(self) -> bool:
        """

        Whether the policy permits the toolset to be used.

        """
        return self.value != Policies.DISABLED

    @property
    def approval(self) -> bool:
        """

        Whether calls still require approval under the current policy.

        """
        return self.current_value in (Policies.APPROVAL, Policies.REQUESTABLE)

    @classmethod
    def get_name(cls, name: str | None = None) -> str:
        """

        Build the option id from an optional toolset name and the option class.

        """
        if name is None:
            return cls.__name__

        return f"{name}/{cls.__name__}"

    @classmethod
    def from_values(
        cls,
        name: str | None = None,
        *,
        values: list[str],
        value: str,
        description: str | None,
        **fields: Any,
    ) -> Self:
        """

        Build a select option from raw values, using enum descriptions when present.

        """
        name = cls.get_name(name)
        choices = []
        for item in values:
            option_description = None
            if isinstance(item, MapEnum):
                option_description = item.description
            choices.append(
                SessionConfigSelectOption(
                    value=item,
                    name=item,
                    description=option_description,
                )
            )
        return cls(
            id=name,
            name=name,
            description=description,
            type="select",
            currentValue=value,
            options=choices,
            **fields,
        )


class Policy(Select):
    """

    A select option holding one of the tool access policies.

    """

    Policies: ClassVar[type[Policies]] = Policies
    VALUES: ClassVar[list[Policies]] = list(Policies)

    @classmethod
    def from_value(
        cls,
        name: str,
        value: str = Policies.APPROVAL,
        description: str | None = 'Tool access policy.',
    ) -> Self:
        """

        Build a policy option defaulting to approval-required access.

        """
        return cls.from_values(
            name=name,
            values=cls.VALUES,
            value=value,
            description=description,
        )
