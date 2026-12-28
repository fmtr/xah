from __future__ import annotations

import ast
from collections.abc import Sequence
from keyword import iskeyword

from corio import Path, jsn, strings
from pydantic_ai.toolsets import ToolsetTool

from xah import Tool
from xah.toolsets.base.mcp import ToolsetMCP
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.repl.discovery import ToolInfo



_BOOTSTRAP = Path(__file__).with_name('bootstrap.py').read_text()


class Catalog:
    """

    Build the cell namespace and dispatch table from the same tool definitions.

    """

    def __init__(self, toolsets: Sequence[type[ToolsetBase]]) -> None:
        """

        Register the given toolsets as dispatch and namespace groups.

        """
        self.remote: dict[str, ToolsetTool] = {}
        self.names: dict[str, str] = {}
        self.parameters: dict[str, set[str]] = {}
        self.source: list[str] = []
        self.toolsets: list[type[ToolsetBase]] = []
        self.namespaces: list[str] = []
        for toolset in toolsets:
            tools = toolset.Tools
            if tools:
                self.add_group(toolset, tools)

    def add_group(self, toolset: type[ToolsetBase], tools: list[type[Tool]]) -> None:
        """

        Add one toolset as a REPL namespace with generated call classes.

        """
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
        if toolset.usage:
            docs.extend([toolset.usage, ''])
        for tool in tools:
            info = ToolInfo(namespace, tool)
            ref = self.call(toolset.get_name(tool), info)
            guidance = tool.usage(toolset)
            details = strings.join([info.details, guidance], sep='\n\n')
            group.append(f'    {info.name} = {ref}({info.cell!r}, {details!r})')
            docs.append(info.summary)
            if guidance:
                docs.append(guidance)
        self.source.extend(group)
        description = '\n'.join(docs)
        self.source.append(f'tool.{namespace} = _Group{index}({description!r})')

    def call(self, registered: str, info: ToolInfo) -> str:
        """

        Emit a callable wrapper class for one tool and return its class name.

        """
        alias = self.register(registered)
        self.parameters[registered] = {param.name for param in info.parameters}
        signature = ', '.join(param.declaration for param in info.parameters)
        args = ', '.join(f'{param.name}={param.name}' for param in info.parameters)
        ref = f'_Call{len(self.names)}'
        self.source.append(f'class {ref}(_ToolRef):')
        self.source.append(f'    def __call__(self, {signature}): return {alias}({args})')
        return ref

    def register(self, name: str) -> str:
        """

        Map a tool name to a stable hex alias for the cell namespace.

        """
        # A saved reference must never bind to a different tool after a policy change.
        alias = '_invoke_' + name.encode().hex()
        if alias in self.names:
            raise ValueError(f'Duplicate tool: {name}')
        self.names[alias] = name
        return alias

    @staticmethod
    def requested_namespaces(code: str) -> set[str]:
        """

        Find tool namespaces the cell code touches through ``tool``.

        """
        try:
            tree = ast.parse(code)
        except (SyntaxError, RecursionError):
            return set()  # The kernel reports invalid cell code.
        return {
            node.attr for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "tool"
        }

    def add_remote(self, owner: ToolsetMCP, tools: dict[str, ToolsetTool] | None) -> None:
        """

        Add a namespace for one MCP toolset's discovered tools.

        """
        namespace = owner.prefix.removesuffix(".")
        index = len(self.namespaces)
        self.namespaces.append(namespace)
        if not tools:
            description = f"{owner.name}: no tools discovered. Check server availability and sign-in."
            if tools is None:
                description = f"{owner.name}: use tool.{namespace}.info() to discover its tools."
            self.source.append(f"tool.{namespace} = _Group({description!r})")
            return
        group = [f'class _Group{index}(_Group):']
        docs = [owner.name]
        for name, tool in tools.items():
            suffix = strings.camel_to_snake(name.replace('-', '_').replace('.', '_'))
            if not suffix.isidentifier() or iskeyword(suffix) or suffix.startswith('_') or suffix == 'info':
                suffix = 'remote_' + name.encode().hex()
            registered = f'{namespace}.{suffix}'
            alias = self.register(registered)
            self.remote[registered] = tool
            ref = f'_Call{len(self.names)}'
            self.source.append(f'class {ref}(_ToolRef):')
            self.source.append(f'    def __call__(self, **kwargs): return {alias}(**kwargs)')
            summary = f'{registered}: {tool.tool_def.description or name}'
            docs.append(summary)
            details = strings.trim(summary, jsn.to_json(tool.tool_def.parameters_json_schema))
            group.append(f'    {suffix} = {ref}({registered!r}, {details!r})')
        self.source.extend(group)
        description = '\n'.join(docs)
        self.source.append(f'tool.{namespace} = _Group{index}({description!r})')

    @property
    def bootstrap(self) -> str:
        """

        Full cell preamble: bootstrap classes, catalog wiring and wrappers.

        """
        catalog = f'tool = _Catalog({self.namespaces!r})'
        return strings.join([_BOOTSTRAP, catalog, *self.source], sep='\n')
