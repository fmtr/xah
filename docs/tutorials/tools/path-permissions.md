---
weight: 70
---

# Give a tool separate read and write directories

Suppose the model can read draft notes but should only create files in an outbox. **You choose the directories** using the session’s `PathRead` and `PathWrite` options. **The tool author marks the arguments** so `xah` knows which option to check for each path.

```python
--8<-- "xah/examples/m02/e09_paths.py"
```

1. `CopyOutput.target` is an `Exposed` field, so the model sees the copied path in the structured result.
2. `Permissions.Read` selects `PathRead`. `xah` resolves the source relative to the session working directory and checks that it exists inside the selected read directory.
3. `Permissions.Write` selects `PathWrite`. The resolved target must be inside the write directory, but the file need not exist yet. These checks happen before `run()`. They check the annotated arguments, not arbitrary filesystem access elsewhere in Python.
4. The tool opens the target for exclusive creation. Refusing to overwrite an existing file is this tool’s choice, not a guarantee made by `PathWrite`.

## Try it

In a scratch workspace, create `drafts/` and `outbox/`, and put a short text file at `drafts/note.txt`. Run `python -m xah.examples.m02.e09_paths`, [connect your ACP client](../../acp.md) with that workspace, and select `drafts` for `PathRead` and `outbox` for `PathWrite`. Both default to the working directory (`.`), so narrow both for this exercise.

Ask the model to copy `drafts/note.txt` to `outbox/copy.txt`. The cell prints `CopyOutput(target='outbox/copy.txt')` and the new file contains the original text. Now ask it to copy the same source to `drafts/copy.txt`: the input is rejected because the target is outside `PathWrite`. Being allowed to read a directory does not let this tool write there. Inspect the tool event; the model may offer a different destination after the rejection.
