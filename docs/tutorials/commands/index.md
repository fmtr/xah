---
weight: 40
---

# Write a slash command

A `xah` slash command can be a **full CLI inside ACP chat**, not just a `/command` shortcut or a name followed by free text. Define positional arguments, typed options, flags, and nested subcommands as you would for a terminal CLI. Start with one option here; the next lesson adds a subcommand with its own arguments and help. Pydantic Settings handles parsing, and `xah` sends usage and validation errors back into the chat. The model does not interpret or dispatch the command.

Start `python -m xah.examples.m04.e01_facts` and [connect your ACP client](../../acp.md) to the printed address.

```python
--8<-- "xah/examples/m04/e01_facts.py"
```

1. Pydantic Settings turns the typed field into a CLI option. Send `/facts --help`: the chat reply shows usage, `--limit`, and its description, **Maximum number of names to show.**
2. Only valid inputs reach `run()`. Try `/facts --limit banana`: instead of a tool name, the chat shows `Invalid arguments for /facts` and a validation error identifying `limit`. Help and errors are returned to the client, not buried in a server log.

## In ACP chat

Here’s an exchange from the example, with the validation error shortened:

```text
You: /facts --help
`xah`:
usage: /facts [-h] [--limit int]

List the tools for looking up people.

options:
  -h, --help   show this help message and exit
  --limit int  Maximum number of names to show. (default: 5)

You: /facts --limit banana
`xah`:
Invalid arguments for /facts: 1 validation error for Facts
limit
  Input should be a valid integer, unable to parse string as an integer

You: /facts --limit 1
`xah`: user_facts_toolset.age_tool
```

Continue to [named options and subcommands](people.md), [read command data from a tool](recall.md), and [return rich ACP content](gallery.md). Then [change a toolset option from a slash command](scope.md). For each lesson stop the previous server before starting the next module.
