---
weight: 10
---

# Write an instruction that reads a setting

```python
--8<-- "xah/examples/m05/e05_instructions.py"
```

1. Subclass `Instruction` and return the guidance from `run()`. `self.ctx.deps` gives you the toolsets for this turn. `Audience` tells the model whether it should ask for one name or introduce multiple facts as a list.
2. Add `Audience` to `Instructions` without dropping the inherited sources. The lookup still reads the option itself; the instruction only guides the model's reply.

Run `python -m xah.examples.m05.e05_instructions`, [connect an ACP client](../../acp.md), and add a notebook entry as in the [settings lesson](../tools/options.md). Ask **What facts have we recorded?** first with scope `one` and then with `everyone`. The `Audience` source supplied different guidance on the two turns:

| Scope | Instruction supplied to the model |
|---|---|
| `one` | The notebook is set to one person. Ask for a name if none was given. |
| `everyone` | The notebook is set to everyone. Introduce multiple results as a list. |

These are instructions the model receives, not replies you should expect it to repeat.
