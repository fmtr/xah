---
weight: 10
---

# Give the model an instruction

```python
--8<-- "xah/examples/m03/e02_instructions.py"
```

1. Write the guidance as plain text on the harness.
2. Register `Static` in `Instructions`. This source reads the text from the harness it is given.
3. Run the source to see the words it supplies, without asking a model to follow them.

Run `python -m xah.examples.m03.e02_instructions`. It prints `Answer in one sentence.` Change the instruction and rerun: the output follows the text, not the class name.

For a source that changes with the session, see [Instructions](../instructions/index.md).

Next: [choose a provider](providers.md).
