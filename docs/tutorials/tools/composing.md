---
weight: 85
---

# Compose tools in one cell

A tool result can decide what the agent calls next. In [Code Mode](../../code-mode.md), the agent can make that decision in Python without sending the intermediate results back to the model.

## Exercise

In [Add and remove tools](adding.md), `PetTool` replaced `AgeTool`. This time the agent needs both: **who is older, Maya or Leo, and what pet does that person have?**

```python
--8<-- "xah/examples/m02/e10_composing.py"
```

1. `Facts` exposes both lookups from the earlier lessons together, without changing the original `UserFactsToolset`.
2. `ComparisonHarness` replaces the toolset from [the original harness](harness.md) with `Facts`. The instructions describe the task. The agent decides how to combine the calls.

Run `python -m xah.examples.m02.e10_composing`, connect an [ACP client](../../acp.md) and ask:

> Who is older, Maya or Leo, and what pet do they have? If they're the same age, just report a tie.

## Follow the result through the cell

Look for one `execute` call in the [session log](../../logging.md). The agent's code might look like this:

```python
facts = tool.facts
maya = facts.age_tool(user='Maya')
leo = facts.age_tool(user='Leo')
if maya.age == leo.age:
    print('Tie')
else:
    older = maya if maya.age > leo.age else leo
    print(facts.pet_tool(user=older.user))
```

Both lookups generate random facts. If Maya draws 50 and Leo draws 20, `older.user` passes Maya's name directly to `PetTool`. The model only needs the resulting `PetOutput` to answer. On a tie the cell skips the pet lookup entirely.

Notice what's missing from the harness: there's no third tool for finding the older person's pet. The agent composed the two existing tools for this question.
