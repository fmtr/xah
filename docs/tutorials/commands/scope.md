---
weight: 40
---

# Change a toolset option from a slash command

A slash command can change a session option, so the user controls tool behavior without leaving the chat. This exercise reuses the notebook scope option from [Adding user-configurable toolset options](../tools/options.md): `/everyone` switches the lookup to show every recorded fact.

```python
--8<-- "xah/examples/m05/e02_scope.py"
```

1. `set_config_value` writes the option using its ACP identifier, `ScopedNotes/Scope`.
2. `update_config` applies the change so the next tool call sees the new value.
3. The sample tool writes to the lookup tool's state in another toolset. The lookup reads it on a later turn.

Run `python -m xah.examples.m05.e02_scope`, [connect an ACP client](../../acp.md), and send `/everyone`. The chat exchange is:

```text
You: /everyone
`xah`: Notebook scope is now everyone.
```

Ask the model to use the sample tool, then to look up any name. The sample cell prints `SampleOutput(person='Ari')`, and the lookup cell prints a result whose `facts` include `'Ari': 'collects postcards'` whichever person it asks about.
