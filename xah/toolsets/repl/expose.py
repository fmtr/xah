from annotationlib import Format
from functools import cache
from inspect import getmembers_static, isfunction
from pathlib import PurePath
from typing import Annotated, TypeVar, get_args, get_origin, get_type_hints

from corio import dm
from pydantic_monty import ClassInstance

from xah.toolsets.base.exposure import EXPOSED as _MARKER, Exposed


class _Instance(ClassInstance):
    """

    Monty wrapper that exposes only a model's marked surface.

    """

    def convert_value(self, name: str, value: object) -> object:
        """

        Wrap nested models, lists and dicts; render paths as text.

        """
        match value:
            case dm.Base():
                return wrap(value)
            case list():
                return [self.convert_value(name, item) for item in value]
            case dict():
                return {key: self.convert_value(name, item) for key, item in value.items()}
            case PurePath():
                return str(value)
            case _:
                return value


@cache
def _policy(cls: type[dm.Base]) -> tuple[list[str], list[str], list[str]]:
    """

    Split a model into exposed fields, properties and methods.

    """
    fields = [name for name, field in cls.model_fields.items() if _MARKER in field.metadata]
    properties = []
    methods = []
    for name, member in getmembers_static(cls):
        if isinstance(member, property):
            function = member.fget
            names = properties
        elif isinstance(member, (staticmethod, classmethod)) or isfunction(member):
            function = member.__func__ if isinstance(member, (staticmethod, classmethod)) else member
            names = methods
        else:
            continue

        hints = get_type_hints(function, include_extras=True, format=Format.FORWARDREF)
        annotation = hints.get('return')
        if get_origin(annotation) is Annotated and _MARKER in get_args(annotation)[1:]:
            names.append(name)

    return fields, properties, methods


def wrap(model: dm.Base) -> ClassInstance:
    """

    Wrap one model instance with its exposed surface.

    """
    fields, properties, methods = _policy(type(model))
    return _Instance(model, eager_attrs=fields, lazy_attrs=properties, allowed_methods=methods)
