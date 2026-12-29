---
weight: -3
---

# Built-in toolsets

The model sees one tool, `execute`, through [Code Mode](code-mode.md). It runs a Python cell in a persistent Monty interpreter. The harness's `Toolsets` collection determines which tools the cell can call. The stock harness registers Context, Files, Terminals, Shell, Python, Skills, Todo and Utils. A custom harness can add others, such as Web, Knowledgebase, [Acp and Subagent](agents.md).

## Context and session state

The harness announces the working directory and read and write roots at session start, when selections change and after compaction. The agent checks changing state with `tool.todo.read()` or `tool.terminals.status()`. It calls `tool.skills.load` to retrieve skill texts without changing the catalogue of summaries. `tool.utils.time()` reports local time; `tool.utils.sleep` waits for feedback or a timeout.

When context usage reaches the configured threshold, the agent is prompted to write a continuation summary. `tool.context.compact` schedules replacement of older history at the request boundary. The harness archives the model messages at `<working-directory>/<agent-home-name>/compaction/<session-id>-<timestamp>.json` and includes that path in the handoff. Compaction preserves system instructions and the interpreter. The handoff identifies previously loaded skills and points to the task list if one exists.

## Creating and editing files

The Files toolset replaces separate write and edit operations with `tool.files.patch`. The agent can create files and edit several regions across multiple files in one atomic batch. The Rust-based `mpatch` engine applies unified diffs, so a small edit to a large file only needs the changed lines and nearby context.

Patch paths are relative to the write root. For example, an agent moving a deadline might propose this diff:

```diff
--- a/notes.txt
+++ b/notes.txt
@@ -1 +1 @@
-Deadline: Friday
+Deadline: Monday
```

A new file has `/dev/null` as its old path. The agent supplies raw diff text with counted hunks. Context and removed lines must match literally, including whitespace. If a hunk fails, the batch leaves all files unchanged. This guarantee covers one patch, not other calls in the same cell.

The agent receives the absolute paths of changed files in `FilePatchOutput.paths`. ACP clients can show native diffs; oversized changes get a summary instead. Deletion, renaming and copying remain separate operations through `tool.files.remove` and `tool.files.move`.

## File search and metadata

`tool.files.search` returns paths relative to the working directory, even when searching a subdirectory. It searches recursively by default. `include=['./*']` limits results to immediate children. Dotfiles and hidden directories are skipped at every depth. The agent can override the default `['.*']` exclusion with `exclude=[]` to include them.

- Without `regex`, `paths` includes files and directories, even empty ones. `directories` lists folders and `files` holds records with `path` and `size` (bytes). The agent can pass a record’s `path` directly to `tool.files.read`. `largest(n)` returns the largest matching files.
- With `regex`, `paths` contains only files with matching content. Each entry in `groups` has a `path` and `matches` with `line_number` and `line_text`.

The REPL receives all results. The ACP card previews at most 100 results as YAML and shortens long lines without modifying the object in the cell.

`tool.files.metadata` reports the type, size, ownership, permission bits and modification time without reading the contents. For symbolic links, both the directory entry and its resolved target must be within the permitted root. Metadata describes the link itself. `tool.files.remove` removes the link, leaving its target intact.

`tool.files.move` treats the destination as an exact path, not a directory to move into. Moving and copying both refuse an existing destination by default. `overwrite=True` requests approval to replace a regular file with another regular file, even under `full` policy. It cannot replace a directory or symbolic link.

## Shell and background terminals

`tool.shell.run` accepts a `script` and runs it in the working directory. Commands have no execution timeout by default. An explicit `timeout` limits runtime. Long-running commands continue as managed terminals. The agent can check one or all of them with `tool.terminals.status`.

Run and status return metadata without flooding model context with logs. The agent can display part of `result.terminal.transcript` or read a range from `result.terminal.output_path` with Files. An ACP preview is separate from the model's output. A send receipt confirms input was sent, not that the process responded.

## Interactive Python

`tool.python.repl` starts an interpreter in the project's `.venv` on the host, outside Monty. The agent can send more code to the same terminal with `tool.terminals.send`, preserving imports and variables. A fresh interpreter picks up changes to previously imported modules.

## Python code navigation

The optional `project` is relative to the working directory and defaults to it. The tools use the project's existing `.venv`; Jedi is installed with `xah`, not in the target environment. Use these tools with trusted virtualenvs: Jedi starts the selected interpreter and Python runs its normal startup hooks.

| Tool | Query | Result |
| --- | --- | --- |
| `tool.python.inspect` | Qualified `symbol` | Definition locations, signatures, documentation and public declarations |
| `tool.python.definition` | Project-relative `file`, one-based `line`, zero-based `column` | Declaration at a source location, following imports |
| `tool.python.symbols` | Exact `symbol` or dotted import path | Matching declarations |
| `tool.python.references` | Dotted `symbol`, such as `garden.tools.Planter.fill` | Statically resolvable uses, with locations and excerpts |

Workspace searches cover the project and readable editable checkouts registered in the virtualenv. `include_dependencies` allows qualified lookups and resolution into installed dependencies; it does not scan all of site-packages for uses. References are best-effort: Jedi may miss dynamic dispatch and limits how many files it searches.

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

The agent opens a connection with `tool.web.web_socket` and passes the returned terminal ID to `tool.web.web_socket_send`. The sender accepts single-line text or JSON objects and arrays. Websocat can treat empty, multiline or oversized inputs differently from a single message.

The agent can inspect the transcript with `tool.terminals.status` and stop the client with `tool.terminals.kill`. A running process doesn't confirm the handshake, and a successful write doesn't confirm receipt.

URLs and header values can appear in process arguments and tool output. The opener doesn't provide secret handling.

## Home Assistant and Trello

Custom harnesses can register `HomeAssistant` from `xah.toolsets.ha.toolset` or `Trello` from `xah.toolsets.trello.toolset`. Configure the service URL and credentials in [Settings](settings.md). Both REST tools accept API paths relative to the configured URL.

For the Home Assistant WebSocket API, the agent opens `tool.home_assistant.web_socket`, waits for `auth_required` and calls `tool.home_assistant.authenticate` with the terminal ID. This sends the configured token without including it in the tool preview or outgoing log entry. After `auth_ok`, the agent sends commands with a `type` and increasing integer `id` through the Web toolset's generic WebSocket sender.
