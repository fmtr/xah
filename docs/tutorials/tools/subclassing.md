---
weight: 40
---

# Customize a tool by subclassing

This exercise builds on the age lookup by introducing a second kind of response while reusing the existing tool's foundation.

```python
--8<-- "xah/examples/m02/e04_subclassing.py"
```

1. Because `PetTool` uses the same user argument as `AgeTool`, subclassing reuses its definition.
2. Override `run()` to change the behavior while retaining the inherited argument.

Next, [add the subclass to a harness](adding.md).
