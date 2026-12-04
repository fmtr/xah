---
weight: 30
---

# Define a custom harness

Start with four empty collections. Each exercise imports the previous harness and fills in one collection, so you can see exactly what changed. No server or API key is needed to inspect these declarations.

```python
--8<-- "xah/examples/m03/e01_skeleton.py"
```

1. [Instructions](instructions.md): what guidance should the model receive?
2. [Providers](providers.md): where can this harness get models?
3. [Toolsets](toolsets.md): which groups of tools can the model use?
4. [Commands](commands.md): what can the user invoke directly with a slash command?

`@classes` makes each declaration available as a collection of classes. Returning an empty list deliberately **replaces** the inherited collection; omit the override in a real harness when you want the defaults.

Start filling in the skeleton with [instructions](instructions.md).
