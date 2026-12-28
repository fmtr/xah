from __future__ import annotations

import inspect
from annotationlib import Format
from collections.abc import Iterator
from enum import Enum
from functools import cached_property
from types import UnionType
from typing import Annotated, get_args, get_origin, get_type_hints

from corio import dm, jsn, strings
from pydantic.fields import FieldInfo

from xah.toolsets.base.tool import Tool
from xah.toolsets.repl.expose import _policy


class Annotation:
    """

    A cell-facing type and the models reachable through its type arguments.

    """

    def __init__(self, hint: object) -> None:
        """

        Unwrap an annotated hint and keep its type arguments.

        """
        if get_origin(hint) is Annotated:
            hint = get_args(hint)[0]
        self.hint = hint
        self.args = [Annotation(arg) for arg in get_args(hint)]

    def __str__(self) -> str:
        """

        Render the type as cell-facing text.

        """
        if self.hint is type(None):
            return 'None'
        if isinstance(self.hint, type):
            return self.hint.__name__
        if not self.args:
            return str(self.hint)
        origin = get_origin(self.hint)
        if origin is UnionType:
            return ' | '.join(map(str, self.args))
        args = ', '.join(map(str, self.args))
        return f'{origin.__name__}[{args}]'

    @property
    def models(self) -> Iterator[type[dm.Base]]:
        """

        Yield models reachable through this type and its arguments.

        """
        if isinstance(self.hint, type) and issubclass(self.hint, dm.Base):
            yield self.hint
        for arg in self.args:
            yield from arg.models


class ResultInfo(Annotation):
    """

    Describe the exposed surface of a return type, including concrete variants.

    """

    def __init__(self, hint: object, output: type[dm.Base] | None) -> None:
        """

        Describe a return hint, substituting the concrete output model.

        """
        self.output = output
        super().__init__(self.narrow(hint))
        if get_origin(self.hint) is UnionType:
            self.args = [Annotation(self.narrow(arg.hint)) for arg in self.args]

    def narrow(self, hint: object) -> object:
        """

        Replace a base model hint with the configured output type.

        """
        if self.output is None or not isinstance(hint, type):
            return hint
        if issubclass(hint, dm.Base) and issubclass(self.output, hint):
            return self.output
        return hint

    @property
    def details(self) -> str:
        """

        Describe the return type and every reachable model surface.

        """
        roots = list(self.models)
        pending = roots.copy()
        variants = []
        while pending:
            model = pending.pop(0)
            # Configured outputs are exact; unconfigured bases can represent variants.
            if model is not self.output:
                pending.extend(model.__subclasses__())
            if any(_policy(model)):
                variants.append(model)

        lines = [f'Returns {self}:']
        seen = set()
        while variants:
            model = variants.pop(0)
            if model in seen:
                continue
            seen.add(model)
            prefix = '' if roots == [model] else f'{model.__name__} '
            info = ModelInfo(model)
            lines.extend(prefix + line for line in info.lines)
            variants.extend(info.nested)
        return '\n'.join(lines)


class ModelInfo:
    """

    Readable field, property and method view of one exposed model.

    """

    def __init__(self, model: type[dm.Base]) -> None:
        """

        Describe one exposed model's fields, properties and methods.

        """
        self.model = model
        self.lines: list[str] = []
        self.nested: list[type[dm.Base]] = []
        fields, properties, methods = _policy(model)
        self.attributes('fields', {name: Annotation(model.model_fields[name].annotation) for name in fields})
        getters = {name: getattr(model, name).fget for name in properties}
        self.attributes('properties', {
            name: Annotation(get_type_hints(fn, format=Format.FORWARDREF)['return'])
            for name, fn in getters.items()
        })
        for name in fields:
            self.describe(name, model.model_fields[name].description)
        for name, getter in getters.items():
            self.describe(name, getter.__doc__)
        for name in methods:
            self.method(name)

    def describe(self, name: str, description: str | None) -> None:
        """

        Append a one-line description for one attribute.

        """
        if description:
            text = ' '.join(description.split())
            self.lines.append(f'  {name}: {text}')

    def attributes(self, label: str, group: dict[str, Annotation]) -> None:
        """

        List a labelled group of annotated attributes and queue nested models.

        """
        if not group:
            return
        text = ', '.join(f'{name}: {hint}' for name, hint in group.items())
        self.lines.append(f'{label}: {text}')
        for hint in group.values():
            self.nested.extend(hint.models)

    def method(self, name: str) -> None:
        """

        Render one method signature with resolved annotations.

        """
        fn = getattr(self.model, name)
        hints = get_type_hints(fn, format=Format.FORWARDREF)
        result = Annotation(hints['return'])
        self.nested.extend(result.models)
        signature = inspect.signature(fn)
        parameters = []
        for parameter in signature.parameters.values():
            if parameter.name in ('self', 'cls'):
                continue
            if parameter.name in hints:
                hint = Annotation(hints[parameter.name])
                parameter = parameter.replace(annotation=str(hint))
            parameters.append(parameter)
        signature = signature.replace(parameters=parameters, return_annotation=str(result))
        rendered = signature.format(quote_annotation_strings=False)
        self.lines.append(f'method {name}{rendered}')
        self.describe(name, fn.__doc__)


class Parameter:
    """

    One public input shared by the Monty callable and both discovery views.

    """

    def __init__(self, name: str, field: FieldInfo) -> None:
        """

        Describe one tool argument from its pydantic field.

        """
        self.name = name
        self.field = field
        self.required = field.is_required()
        self.hint = Annotation(field.annotation)
        if not self.required:
            default = field.get_default(call_default_factory=True)
            self.default = default.value if isinstance(default, Enum) else default

    @property
    def declaration(self) -> str:
        """

        Keyword form, carrying the default when the argument is optional.

        """
        if self.required:
            return self.name
        return f'{self.name}={self.default!r}'

    @property
    def signature(self) -> str:
        """

        Annotated parameter form with its default.

        """
        text = f'{self.name}: {self.hint}'
        if self.required:
            return text
        return f'{text} = {self.default!r}'

    def details(self, schema: dict) -> str:
        """

        Render the signature plus schema bounds for one argument.

        """
        text = self.signature
        if self.field.description:
            description = ' '.join(self.field.description.split())
            text += f' — {description}'
        checks = []
        for key, operator in [('exclusiveMinimum', '>'), ('minimum', '>='), ('exclusiveMaximum', '<'), ('maximum', '<=')]:
            if key in schema:
                checks.append(f'{self.name} {operator} {schema[key]}')
        for key in ('minLength', 'minItems', 'maxLength', 'maxItems'):
            if key in schema:
                operator = '>=' if key.startswith('min') else '<='
                checks.append(f'len({self.name}) {operator} {schema[key]}')
        if 'pattern' in schema:
            checks.append(f'{self.name} matches {schema["pattern"]!r}')
        if checks:
            bounds = '; '.join(checks)
            text += f' [{bounds}]'
        return text


class ToolInfo:
    """

    Discovery view of one tool: signature, arguments and result surface.

    """

    def __init__(self, namespace: str, tool: type[Tool]) -> None:
        """

        Describe one tool for the cell-facing catalog.

        """
        self.tool = tool
        self.name = tool.suffix
        self.cell = f'{namespace}.{self.name}'
        self.description = ' '.join((tool.description or '').split())
        self.input_schema = tool.model_json_schema(by_alias=True, mode='validation')
        self.schema = self.input_schema['properties']
        fields = {field.alias or name: field for name, field in tool.model_fields.items()}
        self.parameters = [Parameter(key, fields[key]) for key in self.schema]
        self.parameters.sort(key=lambda parameter: not parameter.required)
        hints = get_type_hints(tool.run, format=Format.FORWARDREF)
        self.result = ResultInfo(hints['return'], getattr(tool, 'Output', None))

    @cached_property
    def signature(self) -> str:
        """

        Cell-facing parameter list and return type.

        """
        args = ', '.join(parameter.signature for parameter in self.parameters)
        return f'({args}) -> {self.result}'

    @property
    def summary(self) -> str:
        """

        One-line def form with the tool description.

        """
        lines = [f'def {self.name}{self.signature}']
        if self.description:
            lines.append(f'    {self.description}')
        return '\n'.join(lines)

    @property
    def details(self) -> str:
        """

        Full help text: signature, arguments, schemas and result surface.

        """
        lines = [f'tool.{self.cell}{self.signature}', '', self.description, '', 'Arguments:']
        for parameter in self.parameters:
            detail = parameter.details(self.schema[parameter.name])
            lines.append(f'  {detail}')
        if '$defs' in self.input_schema:
            lines.extend(['', 'Argument schemas (validation):', jsn.to_json(self.input_schema)])
        lines.extend(['', self.result.details])
        return '\n'.join(lines)
