---
weight: 75
---

# Adding user-configurable toolset options

Sometimes you want the user to choose how a tool behaves without asking them to repeat that choice in every prompt. For example, a search tool could show just the best match or list every match. Make that choice a **session option**: the user changes it in the ACP client, and the tool reads the current selection when it runs. The change takes effect on the next call without restarting the server.

A tool argument is for one call, like the name to look up. An option is a choice that carries over to later calls in the same session. Neither is the same as the data the tool keeps in `Tool.State`. To offer a list of choices, the toolset declares a `Select` option with a description, the allowed choices, and a starting value.

## Exercise: Change what the notebook returns

Add a choice to the notebook toolset: show the fact for one person, or show the whole notebook. Switching between the two doesn’t add or remove any facts.

```python
--8<-- "xah/examples/m05/e01_options.py"
```

1. `ScopedRecallOutput` is the structured result; only its `Exposed` fields are visible to the model.
2. Find the `Scope` option on this session’s toolset. Its `value` is the user’s current selection.
3. For `one`, reuse the original lookup: the result includes only the requested person’s fact, or nothing if there is none.
4. For `everyone`, copy every saved fact into the result. This reads the notebook without changing it.
5. Create a selector with two choices and start it at `one`. The toolset name gives the option its ACP identifier, `ScopedNotes/Scope`.
6. Keep the inherited options, including the access policy, and add the new selector.

`ScopedPeople` and `ScopedAdd` keep the `/people add` syntax but point it at `ScopedNotes` and `ScopedRecall`, so the command writes to the same notebook that the scoped lookup reads.

Run `python -m xah.examples.m05.e01_options` and [connect an ACP client](../../acp.md). Save a fact with `/people add --name="Second" --fact="violet token"`. Ask the model to look up Quartz, a name that isn't in the notebook. Change `ScopedNotes/Scope` to `everyone` in the client and ask again in the same session. The notebook stays the same; only the lookup result changes. The same lookup returned these results in an ACP session:

| Scope | What the cell prints |
|---|---|
| `one` | `ScopedRecallOutput(scope='one', facts={})` |
| `everyone` | `ScopedRecallOutput(scope='everyone', facts={'Second': 'violet token'})` |
