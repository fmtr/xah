---
weight: 80
---

# Tool input and output projections

The model needs to know how to call a tool and what happened when it ran. The user may need something different: a useful title, a formatted preview, or a diff they can inspect. A projection describes what the ACP client can display without changing the tool’s arguments or its model-facing result.

## Input: define the signature and show the proposed call

The fields on an `Input` subclass carry the tool signature: argument names, types, defaults, and descriptions. In the exercise, `PreviewEdit(Tool, PreviewInput)` inherits `before` and `after`. `xah` builds the model-facing argument schema from the tool class, and `run()` reads those same fields as attributes. Presentation properties are not tool arguments.

When a call starts, `xah` parses its arguments into the input model for presentation and attaches `self.request`. The default `projection` combines `title`, `content`, and `locations`. Override just the properties you need:

- **`title`**: a short description of what the tool is about to do, rather than a generic rendering of its name and arguments.
- **`content`**: the details worth showing up front. `self.code_block(text, language='text')` formats Markdown; `self.content_block(...)` wraps it in an ACP content block. To show a proposed edit instead, return a `FileEditToolCallContent` block with the path and before/after text.
- **`locations`**: files the client can associate with the call. `self.tool_location(path, line=...)` builds a location and uses the request’s working directory for relative paths when available. Some clients open every location automatically. Only point to files worth opening, not generated logs or archives. `xah` filters out existing files larger than 200,000 bytes and non-regular files, but allows paths for files about to be created.

Override `projection` itself only if you need to assemble the projection differently. A preview is not permission to run the tool and does not perform the operation.

## Output: give the model a result and the user a useful view

Return an `Output` subclass from `run()` to keep a structured result while choosing how to present it. By default, `Output.agent` returns the structured object.

### When flattening helps the model

The release-note preview’s structured result is `{"changed": true}`. That field says the two drafts differ, but on its own it can sound like the tool **changed a file**. Overriding `agent` lets the tool send the meaning directly: **“The preview differs from the original. No file was changed.”** The model can now tell the user what happened without guessing what `changed` refers to. The ACP client still gets the diff so the user can inspect the actual edits.

Flattening doesn’t have to mean turning everything into prose. If a search returns nested match records but the next step only needs file paths, `agent` can return a simple list of paths. Keep the structured result if the model needs the associated line numbers or snippets to act correctly. The goal is to remove irrelevant detail, not to throw away information the model needs.

The ACP client gets a separate projection from the structured output, even if `agent` returns a plain sentence. Override `title`, `content`, or `locations` as on input. The default output projection also includes the call status. In this exercise the model gets a sentence saying whether the drafts differ and that no file changed. The user gets a completion title, a text block, and a diff.

### Use the original call to make the result easier to read

Imagine a search tool returns no matches. **No matches** is accurate, but **No matches for “release date”** is more useful when the user has several searches open. The result doesn’t need to save a second copy of the query: when building the ACP card, its `title` can read the query from `self.request.input`. The preview below does the same thing with both drafts to build a diff.

If several tools share one output class, its card can use `self.request.tool_name` to show which tool produced the result. For instance, a shared result card could distinguish a search of local notes from a search of an external wiki. If the formatting depends on the tool or toolset type, the projection can also inspect `tool_cls` or `toolset_cls`; those are classes, not live instances or a way to read session state.

`xah` supplies `self.request` when it builds the ACP projection. If the model-facing `agent` result also needs the query, return it as part of the result from `run()` rather than reading it from `self.request`.

### Exercise: Preview a release note edit

```python
--8<-- "xah/examples/m02/e08_projections.py"
```

1. Declare the two strings the model must supply.
2. Give the proposed call a title the user can recognize.
3. Show the replacement text as a fenced block on the starting card.
4. Give the model the outcome, not the client’s diff markup.
5. Identify the tool by its registered name on the completed card.
6. Recover both drafts from the input and send a structured diff alongside a plain text note.

Run `python -m xah.examples.m02.e08_projections`, [connect an ACP client](../../acp.md), and ask **Preview changing `Draft: June` to `Draft: July`.** No file is written. Here are the fields from the ACP exchange, with the diff shown as a reader-friendly approximation of how a client may render it:

```text
Starting card: Preview release note edit
  Proposed text: Draft: July

Completed card: ReleaseNotes-PreviewEdit: preview ready
  Preview only. No file was changed.
  release-notes.txt
  - Draft: June
  + Draft: July

Model-facing tool result:
  The preview differs from the original. No file was changed.
```
