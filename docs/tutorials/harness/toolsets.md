---
weight: 30
---

# Give the model a lookup toolset

```python
--8<-- "xah/examples/m03/e04_toolsets.py"
```

1. Register the [user-facts toolset](../tools/toolset.md) from module 02. Don't copy the lookup into the harness.
2. Ask the toolset for the name it exposes for each tool. This is the identifier to look for in a model's tool call.

Run `python -m xah.examples.m03.e04_toolsets`. It prints `UserFactsToolset-AgeTool`. To see that tool called, follow the [lookup exercise](../tools/harness.md).

To register a tool served over MCP instead, see [Connecting to MCP toolsets](../tools/mcp.md).

Next: [register a slash command](commands.md).
