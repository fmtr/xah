---
weight: 90
---

# Connecting to MCP toolsets

Use `ToolsetMCP` when another service already provides the tools you want. With a native `Toolset`, you write the tools in Python and list them in `Tools`. With an MCP toolset, the server publishes the tool names, descriptions, and argument schemas. `xah` discovers them over the Model Context Protocol and sends calls back to that server. You don’t need to write a `xah` `Tool` wrapper for every operation.

## Exercise: Read a station temperature

The toy station exposes one thermometer that always reads 18°C. The station and `xah` run in the same process, so there’s only one program to launch.

```python
--8<-- "xah/examples/m05/e03_mcp.py"
```

1. Create the FastMCP server that owns the thermometer. Creating the object does not start a second HTTP server.
2. Publish the Python function as an MCP tool. Its name and docstring tell the model what it can call and what reading to expect. This function takes no arguments and returns a number.
3. Point `xah`’s toolset at the server. Despite its name, `URL` also accepts an in-process FastMCP server object. To connect to an existing HTTP MCP server instead, give it the server’s MCP endpoint URL.
4. Register the whole toolset on the harness. `xah` discovers `station_temperature` from the server; there’s no `Tools` list to keep in sync. This exercise replaces the stock toolset list, so Management isn’t needed to activate the station.

Run `python -m xah.examples.m05.e03_mcp`, then [connect an ACP client](../../acp.md) to the printed address. Ask **What is the station temperature?** Here’s a shortened exchange:

```text
You: What is the station temperature?
Tool call: station_temperature()
Tool result: 18
Assistant: The station temperature is 18°C.
```

The tool return is fixed; the model may phrase its reply differently. An MCP toolset defaults to `full`, unlike a native toolset’s `auto`. See [Toolset policy and activation](policy.md) for what that means when registering one in a larger harness.

## Real-world example: Connect to DeepWiki

DeepWiki exposes documentation tools for public GitHub repositories. You don’t need a DeepWiki account or API key for this exercise, but you do need internet access and a model configured in `xah`.

```python
--8<-- "xah/examples/m05/e07_deepwiki.py"
```

1. Set `URL` to the public MCP endpoint, not the website’s home page. `xah` connects to that endpoint and discovers the tools and their argument schemas.
2. Register the MCP toolset. As with the station exercise, the harness leaves out Management, so the discovered tools are available without a separate activation step.

Run `python -m xah.examples.m05.e07_deepwiki`, [connect an ACP client](../../acp.md), and ask **Use DeepWiki to list the documentation topics for `pallets/click`.** Here’s an excerpt from the public server’s response:

```text
Tool call: read_wiki_structure(repoName="pallets/click")
Tool result:
Available pages for pallets/click:

- 1 Overview
- 2 Core Architecture
  - 2.2 Commands and Groups
- 3 Parameters
- 6 Help Formatting
```

The remote catalogue and documentation can change.

Next: [reuse the station harness as a subharness](../harness/subharness.md).
