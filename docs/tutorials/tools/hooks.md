---
weight: 65
---

# Managing per-tool state

Use `Tool.State` for information a tool needs to carry from one call to the next in the same session. Lifecycle hooks let you update that state when something happens outside `run()`: a user allows or declines a call, or `xah` replaces older conversation turns with a summary. Decide what should survive each event—for example, keep a history of decisions but clear a temporary marker that refers to the earlier conversation.

## Exercise: Remember what the user allowed

The lookup keeps a small history of decisions and a separate `latest` value for quick reference. A permission prompt answers whether one call may run; the hooks record the answer whether or not the lookup runs.

```python
--8<-- "xah/examples/m05/e06_hooks.py"
```

1. `after_approval()` records that the user allowed the call, before the lookup runs. This records permission, not successful completion.
2. `after_decline()` records the refusal. The lookup itself does not run.
3. `after_compress()` clears the temporary `latest` value when `xah` replaces older conversation turns with a summary. This tool deliberately keeps its decision history in session state. The history isn't a permanent audit log.
4. `ObservedFacts.Command = Decisions` attaches `/decisions` to the **toolset**. `xah`’s default `Harness.Commands` collects commands from the registered toolsets, so `HookWorkshop` only needs to register `ObservedFacts`.

Run `python -m xah.examples.m05.e06_hooks` and [connect an ACP client](../../acp.md). Ask for the wildcard lookup and allow it once; ask again and decline. Send `/decisions` to see what the tool recorded. Ask the model to compact the conversation, then send `/decisions` again. The history remains, but the latest marker is cleared.

The two `/decisions` replies look like this:

```text
History: allowed, declined. Latest: declined.
History: allowed, declined. Latest: none.
```

`xah` archives the full pre-compaction conversation separately. The hook only resets the notebook’s temporary marker; it doesn’t edit or replace that archive.

## Real-world example: Remembering Shell review decisions

When Shell’s reviewer flags a proposed command, the validator holds the review reasons in temporary state keyed by the tool call ID. Once the user answers, `after_approval()` or `after_decline()` removes that pending entry and remembers the reasons in the corresponding session history. The next review gets both sets of reasons as context. That history helps the reviewer understand past choices; it is not blanket permission to run future commands.

<details markdown="1">
<summary>Show the Shell implementation</summary>

```python
--8<-- "xah/toolsets/shell/run.py"
```

</details>

### When you need the conversation itself

The context manager's `on_before_compress` callback receives the history and cutoff before older turns are replaced. Its `on_after_compress` callback receives the shortened history and summary. Use those callbacks when you need the messages themselves; use `Tool.State.after_compress()` to clean up tool state, as above. Tool state has no matching `before_compress()` hook.
