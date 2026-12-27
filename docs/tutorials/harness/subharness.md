---
weight: 60
---

# Delegating with subharnesses

Use a subharness when part of a task benefits from its own model run, with instructions and tools chosen for that job. The parent stays responsible for the conversation; the child gets a focused prompt, does its work, and returns an answer the parent can use.

If the task is just a deterministic lookup or transformation, call a function directly instead of adding another model run.

## Exercise: Delegate a station lookup

The parent exposes a report tool. The child knows how to call the MCP thermometer from the preceding exercise, so the parent doesn’t need to expose the thermometer to its own model.

```python
--8<-- "xah/examples/m05/e04_subharness.py"
```

1. `from_parent` borrows the parent's model, settings, and working directory. The child uses its own toolsets and does not open another ACP session.
2. Give the child a narrow job. The parent tool returns the child's answer, not its conversation history.

Run `python -m xah.examples.m05.e04_subharness`, [connect an ACP client](../../acp.md), and ask **Get me a station report.** The parent model runs a cell that calls `tool.reports.station_report()`; the child runs its own cell to call the MCP thermometer from the preceding exercise. The report should contain 18°C.

## Real-world example: Shell command review

The main agent proposes shell commands to get work done. The Shell subharness has a different job: before a proposed command runs, check whether its effects fit what the user actually asked for. A command can be valid shell syntax and still delete files the user only asked to inspect. The reviewer treats the command as something to examine, not an instruction to follow.

A separate model run lets Shell give the reviewer its own instructions and just the context it needs to make that judgment. The reviewer doesn’t execute the command. If it flags a concern, Shell can pause and show the user the reasons before asking whether to proceed. The reviewer informs that choice; it doesn’t make it for the user.

In the module below, start with `HarnessTerminalAdversary` for the reviewer’s instructions, then find `from_parent` to see where Shell creates the reviewer for the current session.

<details markdown="1">
<summary>Show the Shell implementation</summary>

```python
--8<-- "xah/toolsets/shell/run.py"
```

</details>
