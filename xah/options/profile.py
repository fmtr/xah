from typing import Self

from corio import dm
from pydantic import field_validator
from pydantic.alias_generators import to_snake


class Profile(dm.Base):
    name: str = 'default'
    options: dict[str, str]

    @staticmethod
    def key(option_id: str) -> str:
        return '_'.join(to_snake(part) for part in option_id.split('/'))

    @field_validator('options')
    @classmethod
    def normalize(cls, options: dict[str, str]) -> dict[str, str]:
        return {cls.key(key): value for key, value in options.items()}

    @classmethod
    def merge(cls, *profiles: Self) -> Self:
        options = {}
        for profile in profiles:
            options.update(profile.options)
        name = ' '.join(profile.name for profile in profiles)
        return cls(name=name, options=options)
