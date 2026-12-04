---
weight: 40
---

# Register a slash command

```python
--8<-- "xah/examples/m03/e05_commands.py"
```

1. Register the built-in `Test` command. A user can invoke `/test` directly without asking the model to select a tool.
2. Supply an empty argument and print the handler's reply. Run `python -m xah.examples.m03.e05_commands`: the reply includes `count=1`, the default.

Next: [write your own slash command](../commands/index.md) and try it through ACP rather than calling a handler directly.
