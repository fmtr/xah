from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Self

from corio import Path, strings
from xah import Tool
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.repl.discovery import ToolInfo

if TYPE_CHECKING:
    from xah.toolsets.repl.harness import CodeHarness


_BOOTSTRAP = Path(__file__).with_name('bootstrap.py').read_text()


class Catalog:
    """

    Build the cell namespace and dispatch table from the same tool definitions.

    """

    def __init__(self, toolsets: Sequence[type[ToolsetBase]], nested: Sequence[type[Tool]]):
        self.names: dict[str, str] = {}
        self.parameters: dict[str, set[str]] = {}
        self.source: list[str] = []
        self.toolsets: list[type[ToolsetBase]] = []
        self.namespaces: list[str] = []
        for toolset in toolsets:
            tools = [tool for tool in toolset.Tools if tool in nested]
            if tools:
                self.add_group(toolset, tools)

    def add_group(self, toolset: type[ToolsetBase], tools: list[type[Tool]]) -> None:
        index = len(self.toolsets)
        namespace = strings.camel_to_snake(toolset.name)
        self.toolsets.append(toolset)
        self.namespaces.append(namespace)
        group = [f'class _Group{index}(_Group):']
        docs = [
            f'Toolset: {toolset.name} — {toolset.description}',
            f'Call tools as tool.{namespace}.<name>(...); tool.{namespace}.<name>.info() gives details.',
            '',
        ]
        for tool in tools:
            info = ToolInfo(namespace, tool)
            ref = self.call(toolset.get_name(tool), info)
            group.append(f'    {info.name} = {ref}({info.cell!r}, {info.details!r})')
            docs.append(info.summary)
        self.source.extend(group)
        description = '\n'.join(docs)
        self.source.append(f'tool.{namespace} = _Group{index}({description!r})')

    def call(self, registered: str, info: ToolInfo) -> str:
        alias = f'_invoke_{len(self.names)}'
        self.names[alias] = registered
        self.parameters[registered] = {param.name for param in info.parameters}
        signature = ', '.join(param.declaration for param in info.parameters)
        args = ', '.join(f'{param.name}={param.name}' for param in info.parameters)
        ref = f'_Call{len(self.names)}'
        self.source.append(f'class {ref}(_ToolRef):')
        self.source.append(f'    def __call__(self, {signature}): return {alias}({args})')
        return ref

    @classmethod
    def from_harness(cls, harness: type[CodeHarness]) -> Self:
        return cls(harness.Toolsets, harness.Nested)

    @property
    def bootstrap(self) -> str:
        catalog = f'tool = _Catalog({self.namespaces!r})'
        return strings.join([_BOOTSTRAP, catalog, *self.source], sep='\n')
