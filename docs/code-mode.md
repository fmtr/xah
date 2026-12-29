---
weight: -4
---

# Code Mode

Code Mode is the only way models call tools in `xah`. Every model sees one tool, `execute`, which runs a Python cell. You choose the toolsets on the harness and ask a question in ordinary language. The agent writes the code.

## One model call, several tools

Suppose you ask which deadlines appear in the largest Markdown file in a directory. With separate model calls, the model would first have to see the search results to choose a file, then request its contents and scan them for deadlines. In Code Mode the agent can write the whole plan in one cell:

```python
report = tool.files.search(include=['*.md'])
if report.files:
    largest = max(report.files, key=lambda item: item.size)
    notes = tool.files.read(path=largest.path)
    print(largest.path, [line.text for line in notes.lines if 'deadline' in line.text.lower()])
else:
    print('No Markdown files found')
```

The search and read still run separately, in order. Python passes the path between them without waiting for another model response. Only the selected output needs to enter the conversation, saving context and a round trip. Here the agent checks just the first page returned by the read tool.

## What the agent can see

The agent discovers namespaces with `tool.list()`, lists a group's tools with `tool.files.info()` and inspects inputs and result members with `tool.files.read.info()`. That structured interface lets it filter, sort and combine results without parsing a human-readable preview.

Cells share variables within a session. The agent can inspect `report.files` again even if the ACP client showed only a short preview. A saved result is a snapshot: after an edit the agent needs a fresh read. Printed output and the final expression go back to the model; shortening that display doesn't truncate the saved object.

## Where the sandbox ends

[Pydantic Monty](https://github.com/pydantic/monty) is a Python interpreter written in Rust. It runs a subset of Python with time and memory limits. The cell has no direct access to the host filesystem, network or installed Python environment. The harness exposes operations through tools instead.

Each call still goes through [tool policy and approval](tutorials/tools/policy.md). A saved reference can't bypass a disabled tool. A shell command or project Python interpreter launched through an authorized tool runs on the host, **outside Monty's sandbox**. Choose those permissions accordingly.

## Recover from an interrupted cell

A cell isn't a transaction. Suppose you approve a patch to `audit.txt` and decline a separate patch to `duplicate.txt` in the same cell. The first change remains, the second patch doesn't run, and the interpreter loses its variables and definitions. Ask the agent to check the files before retrying so it doesn't repeat completed work.

Cancelling a running cell or reaching the interpreter's time or memory limit also clears interpreter state. A shortened display is different: the model can still inspect a smaller slice of a saved result in another cell. For example, after saving `notes` above, it can display `notes.lines[:3]`.

See the [built-in toolsets](toolsets.md) or [try composing two tools](tutorials/tools/composing.md).
