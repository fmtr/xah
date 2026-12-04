---
weight: 10
---

# Add a subcommand with named options

Run `python -m xah.examples.m04.e02_people` and connect a fresh ACP session. Type `/people add --help` to see help for the child command, not the parent. Then send `/people add --name="Ari Lee" --fact="collects postcards"`. The reply is **Saved a fact for Ari Lee.** Type `/people` to see the notebook count change from zero to one.

```python
--8<-- "xah/examples/m04/e02_people.py"
```

1. `NOTEBOOK` names the toolset; `LOOKUP` names the tool that owns the facts. The command uses `xah`’s standard dependencies to fetch the toolset directly by class. The lookup tool owns the facts; the command doesn't need a custom dependencies class. This is an in-memory notebook, not a persistent address book.
2. Both `--name` and `--fact` are required named options. Quotes keep spaces within one argument. Adding the same name replaces its previous fact.
3. `CliSubCommand` introduces the `add` branch. `run_subs()` passes the session dependencies to the selected child; without a child the parent reports the count.

## In ACP chat

The parent’s help lists `add` under `subcommands`; help on `add` shows the arguments for that branch. This exchange is shortened to the relevant lines:

```text
You: /people add --help
`xah`:
usage: /people add [-h] [--name str] [--fact str]

options:
  -h, --help  show this help message and exit
  --name str  (required)
  --fact str  (required)

You: /people add --name="Ari Lee"
`xah`:
Invalid arguments for /people: 1 validation error for People
add.fact
  Field required

You: /people add --name="Ari Lee" --fact="collects postcards"
`xah`: Saved a fact for Ari Lee.
```

Next: [let a tool read the same notebook](recall.md).
