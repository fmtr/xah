---
weight: 40
---

# Customize a tool by subclassing

This exercise builds on the age lookup by introducing a second kind of response while reusing the existing tool's foundation.

```python
--8<-- "xah/examples/m02/e04_subclassing.py"
```

1. `PetOutput` is a structured result; only its `Exposed` fields are visible to the model.
2. `PetTool` subclasses `AgeTool`, so it reuses the same `user` argument definition.
3. Override `run()` to change the behavior while retaining the inherited argument.

Next, [add the subclass to a harness](adding.md).
