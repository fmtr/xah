---
weight: 30
---

# Show rich command results

Run `python -m xah.examples.m04.e04_gallery` and send `/demo` in ACP chat. This command belongs to the exercise, not the default harness.

- `/demo messages` sends Markdown, an image, audio, a resource link and an embedded document.
- `/demo card` shows a tool card progressing from in progress to completed, including a preview diff from blue to teal. No file is edited.
- `/demo all` sends both groups followed by a plain text reply.

For `/demo all`, a client might display the updates and final reply like this:

```text
You: /demo all
`xah`:
Message samples: teal circle, quarter-second tone, resource link, embedded text.
[Image] [Audio] [Resource link] [Embedded document]
[Completed tool card: Demo: preview a colour change]
End of gallery — this line is a plain slash result.
```

To send a preview like `/demo card`, put the card updates in `pydantic_acp.SlashCommandResult.updates`. They’re ordinary Pydantic models from the ACP schema.

```python
--8<-- "xah/examples/m04/e04_gallery.py"
```

Compare `Messages.updates` (one message chunk per content block) with `Card.updates` (two updates sharing a tool-call ID). `All` reuses both and adds final text.
