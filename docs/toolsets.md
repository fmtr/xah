---
weight: -4
---

# Built-in toolsets

The model sees one tool, `execute`. It runs a Python cell in a persistent Monty interpreter. The harness's `Toolsets` collection determines which tools the cell can call. The stock harness registers Context, Files, Terminals, Shell, Python, Skills, Todo and Utils. A custom harness can add others, such as Web, Knowledgebase, [Acp and Subagent](agents.md).

## Discover and call tools

Use `tool.list()` to see the available namespaces. Inspect a group with `tool.files.info()` or a single tool with `tool.files.read.info()`. The latter describes the inputs and the result members available in the cell.

For example, ask the model to read `notes.txt` and report just the lines that mention a deadline. Its cell can keep the structured result and display only the matching lines:

```python
notes = tool.files.read(path='notes.txt')
[(line.number, line.text) for line in notes.lines if 'deadline' in line.text.lower()]
```

A later cell in the same session can use `notes.text` without reading the file again. That value is a snapshot, not a live view of the file. Print values or end the cell with an expression to display them. Display limits apply to the cell output; they don't shorten the values saved in the interpreter.

Calls run synchronously. A cell can make several calls, each subject to its own [policy and approval](tutorials/tools/policy.md). For example, a read can succeed even if the user declines a subsequent patch. A disabled tool isn't offered for discovery, and a previously saved reference doesn't grant permission to use it.

## Recover from an interrupted cell

A cell isn't a transaction. Suppose you approve a patch to `audit.txt` and decline a separate patch to `duplicate.txt` in the same cell. The first change remains, the second patch doesn't run, and the interpreter loses its variables and definitions. Ask the agent to check the files before retrying so it doesn't repeat completed work.

Cancelling a running cell or reaching the interpreter's time or memory limit also clears interpreter state. A shortened display is different: the model can still inspect a smaller slice of a saved result in another cell. For example, after saving `notes` above, it can display `notes.lines[:3]`.

## Context and session state

The harness announces the working directory and read and write roots at session start, when selections change and after compaction. To check changing state, call `tool.todo.read()` or `tool.terminals.status()`. Use `tool.skills.load` to retrieve skill texts without changing the catalogue of summaries. `tool.utils.time()` reports local time; `tool.utils.sleep` waits for feedback or a timeout.

When context usage reaches the configured threshold, the agent is prompted to write a continuation summary. `tool.context.compact` schedules replacement of older history at the request boundary. The harness archives the model messages at `<working-directory>/<agent-home-name>/compaction/<session-id>-<timestamp>.json` and includes that path in the handoff. Compaction preserves system instructions and the interpreter. The handoff identifies previously loaded skills and points to the task list if one exists.

## Patch files

Use `tool.files.remove(path=...)` to delete a file or directory by path without reading its contents. Use `tool.files.move` to rename, move or copy.

To create or edit text files, pass one string to `tool.files.patch(patch=...)`. Use Aider SEARCH/REPLACE blocks for targeted changes or a unified diff if you already have one. For example, if `notes.txt` starts with `Deadline: Friday`, either cell moves the deadline to Monday:

=== "Aider SEARCH/REPLACE"

    ```python
    result = tool.files.patch(patch="""notes.txt
    <<<<<<< SEARCH
    Deadline: Friday
    =======
    Deadline: Monday
    >>>>>>> REPLACE
    """)
    result.paths
    ```

    Put the file path above each block and copy the search lines exactly, including indentation. To create a file, leave the SEARCH section empty and put the new contents in REPLACE.

=== "Unified diff"

    ```python
    result = tool.files.patch(patch="""--- a/notes.txt
    +++ b/notes.txt
    @@ -1 +1 @@
    -Deadline: Friday
    +Deadline: Monday
    """)
    result.paths
    ```

The Python tool `xah.toolsets.fs.patch.Patch` exposes the target paths as `paths: list[corio.Path]`. Its `run()` method returns `FilePatchOutput(paths=...)`. Unlike search results, these paths are absolute.

## File search and metadata

`tool.files.search` returns paths relative to the working directory, even when searching a subdirectory. It searches recursively by default. Use `include=['./*']` for immediate children only. Dotfiles and hidden directories are skipped at every depth. Pass `exclude=[]` to include them, or supply your own list to replace the default `['.*']`.

- Without `regex`, `paths` includes files and directories, even empty ones. Use `directories` for folders or `files` for file records with `path` and `size` (bytes). Pass a file record's `path` to Read. `largest(n)` returns the largest matching files.
- With `regex`, `paths` contains only files with matching content. Each entry in `groups` has a `path` and `matches` with `line_number` and `line_text`.

The REPL receives all results. The ACP card previews at most 100 results as YAML and shortens long lines without modifying the object in the cell.

`tool.files.metadata` reports the type, size, ownership, permission bits and modification time without reading the contents. For symbolic links, both the directory entry and its resolved target must be within the permitted root. Metadata describes the link itself. `tool.files.remove` removes the link, leaving its target intact.

`tool.files.move` treats the destination as an exact path, not a directory to move into. Moving and copying both refuse an existing destination by default. `overwrite=True` requests approval to replace a regular file with another regular file, even under `full` policy. It cannot replace a directory or symbolic link.

## Shell and background terminals

`tool.shell.run` accepts a `script` and runs it in the working directory. Commands have no execution timeout by default; set `timeout` when a limit is needed. Long-running commands continue as managed terminals. Call `tool.terminals.status()` to list metadata, or supply a `terminal_id` to check a particular terminal.

Terminal output is saved to disk. Neither run nor status automatically displays it in model context. Display selected metadata or a small slice of `result.terminal.transcript` in a cell. For large logs, use the Files tools to inspect bounded ranges at `result.terminal.output_path`. The ACP client may show a small log separately; that preview is not the model's cell output.

To smoke-test this distinction, save a run result for a command that emits a large finite log with short first and last lines. Check that the run and a status refresh return metadata without the log body, then read the first and last lines from disk. For interactive input, check the send receipt and verify the process's response separately in the log.

## Interactive Python

`tool.python.repl` starts a separate interpreter in the project's `.venv`. Unlike the Monty cell itself, this interpreter runs project code on the host. Pass its terminal ID to `tool.terminals.send` to reuse imports, variables and functions. End an indented block with a blank line. If a result isn't visible yet, check `tool.terminals.status` rather than sending the code again. Send `exit()` when finished. Start a new interpreter to test changes to modules you've already imported.

## Python code navigation

Select a `project` relative to the working directory, or omit it to use that directory. The tools use the project's existing `.venv`; Jedi is installed with `xah`, not in the target environment. Use these tools with trusted virtualenvs: Jedi starts the selected interpreter and Python runs its normal startup hooks.

| Tool | Query | Result |
| --- | --- | --- |
| `tool.python.inspect` | Qualified `symbol` | Definition locations, signatures, documentation and public declarations |
| `tool.python.definition` | Project-relative `file`, one-based `line`, zero-based `column` | Declaration at a source location, following imports |
| `tool.python.symbols` | Exact `symbol` or dotted import path | Matching declarations |
| `tool.python.references` | Dotted `symbol`, such as `garden.tools.Planter.fill` | Statically resolvable uses, with locations and excerpts |

Workspace searches cover the project and readable editable checkouts registered in the virtualenv. Set `include_dependencies` to allow qualified lookups and resolution into installed dependencies; it does not scan all of site-packages for uses. References are best-effort: Jedi may miss dynamic dispatch and limits how many files it searches.

## Optional toolsets

The `Web` and `Knowledgebase` toolsets ship with `xah`, but the stock harness registers neither. Each has extra dependencies, so install the matching extra before adding the toolset to a custom harness.

| Toolset | Purpose | Extra |
| --- | --- | --- |
| `Web` | Fetch readable page text, search the web, run research, make HTTP requests and hold WebSocket sessions | `tool.web` |
| `Knowledgebase` | Search and retrieve web pages and fixed collections with `Query`, `Get` and `List` | `tool.kb` |

=== "pip"

    ```bash
    pip install "xah[tool.web]"
    pip install "xah[tool.kb]"
    ```

=== "uv"

    ```bash
    uv add "xah[tool.web]"
    uv add "xah[tool.kb]"
    ```

`tool.web` adds the crawler, the browser support it needs, and the Tavily search client. Web search reads `TAVILY_API_KEY` from the environment. WebSocket sessions also need [websocat](https://github.com/vi/websocat) on the harness host, described below.

`tool.kb` installs the search database behind the Knowledgebase tools. A deeper `Research` run stores its source pages there, so install both extras when you want to query what a researcher indexed. `Research` starts a subagent, so it also needs the Subagent toolset described in [Acp and Subagent](agents.md).

## WebSocket sessions

The Web toolset uses [websocat](https://github.com/vi/websocat) from the harness host's `PATH` for outbound WebSocket sessions.

1. Call `tool.web.web_socket` with a `ws://` or `wss://` URL and optional HTTP handshake `headers`. Leave `timeout` unset unless the client should stop after a fixed number of seconds.
2. If you saved the result as `connection`, pass `terminal_id=connection.terminal.id` to `tool.web.web_socket_send`. Use a single-line string for plain text or an object or array for compact JSON. Websocat handles empty, multiline or oversized inputs; arbitrary text isn't guaranteed to map to one message. If mixing in `tool.terminals.send`, leave the input at a line boundary before switching back.
3. Refresh metadata with `tool.terminals.status`, then display a small slice of the transcript or read the terminal log with the Files tools. Use `tool.terminals.kill` to stop the client. A running process doesn't confirm the handshake, and a successful write doesn't confirm receipt.

URLs and header values can appear in process arguments and tool output. The opener doesn't provide secret handling.

## Home Assistant and Trello

Custom harnesses can register `HomeAssistant` from `xah.toolsets.ha.toolset` or `Trello` from `xah.toolsets.trello.toolset`. Configure the service URL and credentials in [Settings](settings.md). Both REST tools accept API paths relative to the configured URL.

For the Home Assistant WebSocket API, open a session with `tool.home_assistant.web_socket`. Wait for `auth_required` in the terminal transcript, then call `tool.home_assistant.authenticate` with that terminal ID. It sends the configured token without including it in the tool preview or outgoing log entry. After the server replies `auth_ok`, use the generic WebSocket sender from the Web toolset. Include a `type` and an increasing integer `id` in each command.
