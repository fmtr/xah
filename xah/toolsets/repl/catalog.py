from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from typing import TYPE_CHECKING, Self

from corio import strings
from corio.function import ccp
from xah import Tool, classes
from xah.toolsets.fs.read import Read
from xah.toolsets.fs.read_line import ReadLine
from xah.toolsets.fs.search import Search
from xah.toolsets.fs.toolset import Files as BaseFiles
from xah.toolsets.utils.time import Time
from xah.toolsets.utils.toolset import Utils as BaseUtils

if TYPE_CHECKING:
    from xah.harness.base import HarnessBase


class Namespace:
    @ccp
    def prefix(cls) -> str:
        return strings.camel_to_snake(cls.name) + '.'

    @classmethod
    def get_name(cls, tool_class: type[Tool]) -> str:
        return cls.prefix + strings.camel_to_snake(tool_class.suffix)

    @classmethod
    def get_suffix(cls, name: str) -> str:
        return next(tool.suffix for tool in cls.Tools if cls.get_name(tool) == name)

    def externalize_output(self, output, tool):
        return output


class Files(Namespace, BaseFiles):
    @classes
    def Tools(cls):
        return [Read, ReadLine, Search]


class Utils(Namespace, BaseUtils):
    @classes
    def Tools(cls):
        return [Time]


class Catalog:
    def __init__(self, toolsets: Sequence[type[Namespace]]):
        self.names = {}
        self.parameters = {}
        self.source = []
        namespaces = []
        for index, owner in enumerate(toolsets):
            namespace = owner.prefix[:-1]
            namespaces.append(namespace)
            self.source.append(f'class _Group{index}:')
            details = [self.method(owner, tool) for tool in owner.Tools]
            info = '\n\n'.join(details)
            self.source.append(f'    def info(self): return {info!r}')
        self.source.extend(['class Tool:', f'    def list(self): return {namespaces!r}', 'tool = Tool()'])
        for index, namespace in enumerate(namespaces):
            self.source.append(f'tool.{namespace} = _Group{index}()')

    def method(self, owner, tool: type[Tool]) -> str:
        name = owner.get_name(tool)
        alias = f'_invoke_{len(self.names)}'
        self.names[alias] = name
        fields = tool.model_fields
        public = tool.model_json_schema()['properties']
        self.parameters[name] = set(public)
        params = []
        for key in sorted(public, key=lambda key: not fields[key].is_required()):
            field = fields[key]
            if field.is_required():
                params.append(key)
            else:
                default = field.get_default(call_default_factory=True)
                value = default.value if isinstance(default, Enum) else default
                params.append(f'{key}={value!r}')
        signature = ', '.join(params)
        args = ', '.join(f'{key}={key}' for key in public)
        method = name.split('.')[-1]
        self.source.append(f'    def {method}(self, {signature}): return {alias}({args})')
        docs = [f'tool.{name}({signature})', tool.description or '']
        docs.extend(f'  {key}: {field["description"]}' for key, field in public.items() if 'description' in field)
        return '\n'.join(docs)

    @classmethod
    def from_harness(cls, harness: type[HarnessBase]) -> Self:
        """

        Build the cell catalogue from a harness's configured namespace toolsets.

        """
        toolsets = [toolset for toolset in harness.Toolsets if issubclass(toolset, Namespace)]
        return cls(toolsets)

    @property
    def bootstrap(self) -> str:
        return '\n'.join(self.source)
