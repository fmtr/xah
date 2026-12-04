---
weight: 40
---

# Open a toolset from a slash command

```python
--8<-- "xah/examples/m05/e02_activation.py"
```

1. With Management present, the notebook and sample toolsets start inactive. `/opennotebook` activates their existing session instances. It does not change their access policies.
2. The sample tool writes a fact to the lookup tool's state. The lookup can read it on a later turn.

Run `python -m xah.examples.m05.e02_activation`, [connect an ACP client](../../acp.md), and send `/opennotebook`. The chat exchange is:

```text
You: /opennotebook
`xah`: Notebook enabled.
```

 Ask the model to use the sample tool, then to look up Ari. The sample tool returns `Sample saved.` and the lookup returns `collects postcards`.
