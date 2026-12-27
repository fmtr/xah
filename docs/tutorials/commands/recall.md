---
weight: 20
---

# Read a command's data from a tool

Run `python -m xah.examples.m04.e03_recall`. In one ACP session send `/people add --name="Ari Lee" --fact="collects postcards"`, then ask **Use the notebook to tell me what Ari Lee collects.** A shortened exchange looks like this:

```text
You: /people add --name="Ari Lee" --fact="collects postcards"
`xah`: Saved a fact for Ari Lee.

You: Use the notebook to tell me what Ari Lee collects.
Cell: tool.notebook_tools.recall(person='Ari Lee') -> RecallOutput(person='Ari Lee', fact='collects postcards')
Assistant: Ari Lee collects postcards.
```

The model may word its reply differently. Ask about an unrecorded name and the cell prints a result with `fact=None`. A model-backed turn needs a configured model; the slash command itself doesn't use one.

```python
--8<-- "xah/examples/m02/e07_state.py"
```

1. `RecallOutput.fact` is an `Exposed` field; when no fact exists, the model sees `fact=None`.
2. `Recall.State` gives each session's lookup tool its own notebook. No change to `xah`'s dependencies is needed.
3. Each call to `Recall.run()` reads `self.state`, so successive calls see the same notebook.
The command gets `NotebookTools` from the session and writes directly to the lookup tool's state. `state_for(Recall, Recall)` selects the lookup tool's own state (not a validator's state). Open a fresh session and ask about the same name: the notebook starts empty.

Next: [show rich command results](gallery.md).
