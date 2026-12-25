# Built-in toolsets

`xah` ships with a collection of toolsets that cover common agent capabilities. A
custom harness can enable the toolsets it needs through its `Toolsets` definition.

## Toolsets

- **Acp** — [Run other agents](agents.md) through `Acp-Launch`. Pair it with **Subagent** to drive Codex, Claude Code, or another agent that speaks ACP over standard input and output.
- **Context** — Manage the conversation context. When usage reaches the
  configured threshold, the agent is prompted to write a continuation summary.
  Before replacing older history, `xah` writes the full model-message history to
  `<working-directory>/<agent-home-name>/compaction/<session-id>-<timestamp>.json`
  and includes the archive path in the continuation context. Successful
  compaction preserves system instructions and continues later tool rounds from
  the compacted conversation.
- **Files** — Read file and directory metadata; read, write, edit, move, search,
  create, and remove files and directories.
- **Knowledgebase** — Search and retrieve web pages and fixed collections.
- **Management** — List available toolsets and activate them at runtime.
- **Python** — Run Python code, manage packages, and run tests.
- **Shell** — Execute shell commands.
- **Skills** — Discover and load agent skills.
- **Subagent** — Start local agents or manage agents launched by **Acp**. Send follow-ups, discover commands, answer permission requests, and collect results.
- **Terminals** — Start and manage background shell commands.
- **Todo** — Manage a todo list and its task statuses.
- **Utils** — Check the local date, time and time zone with `Utils-Time`, or pause with `Utils-Sleep` until session feedback arrives or the timer expires.
- **Web** — Research the web, make HTTP requests, and connect to WebSocket services.

## Keeping instructions stable

The harness announces the working directory and each read and write root as feedback when a session starts, whenever a selection changes, and again after compaction. The latest announcement supersedes earlier ones. This changes how the model learns about permissions, not how tools enforce them.

Keep changing state in tool results so providers can reuse a matching prompt prefix. Use `Todo-Read` for the current task list and `Terminals-Status` without an ID for terminal statuses. `Skills-Load` returns the selected texts without changing the catalogue of summaries. Activating a toolset still changes the tools sent to the model and can interrupt cache reuse.

After compaction, the handoff points to `Todo-Read` if tasks exist and lists previously loaded skill IDs. Reload any guidance you still need with `Skills-Load`. Active tools remain available.

## WebSocket sessions

The Web toolset uses [websocat](https://github.com/vi/websocat) from the
harness host's `PATH` for outbound WebSocket sessions.

1. Call `Web-WebSocket` with a `ws://` or `wss://` URL and optional HTTP
   handshake `headers`. Leave `timeout` unset unless the client should stop
   after a fixed number of seconds.
2. Pass the returned `terminal_id` to `Web-WebSocketSend`. Use a single-line
   string for plain text or an object or array for compact JSON. Websocat
   handles empty, multiline, or oversized inputs; arbitrary text is not
   guaranteed to map to one message. If mixing in `Terminals-Send`, leave the
   input at a line boundary before switching back.
3. Check `Terminals-Status` for a short transcript tail, or read the terminal
   log with the Files tools. Use `Terminals-Kill` to stop the client. A running
   process does not confirm the handshake, and a successful write does not
   confirm that the peer received it.

URLs and header values can appear in process arguments and tool output. The
opener does not provide secret handling.

## Home Assistant and Trello

Custom harnesses can register `HomeAssistant` from `xah.toolsets.ha.toolset`
or `Trello` from `xah.toolsets.trello.toolset`. Neither is registered by the
stock harness. Configure the service URL and credentials in [Settings](settings.md).
Both REST tools accept API paths relative to the configured URL.

For the Home Assistant WebSocket API, open a session with
`HomeAssistant-WebSocket`. Wait for `auth_required` in the terminal transcript,
then call `HomeAssistant-Authenticate` with that terminal ID. It sends the
configured token without including it in the tool preview or outgoing log entry.
After the server replies `auth_ok`, use the generic WebSocket sender from the
Web toolset. Include a `type` and an increasing integer `id` in each command.

## Interactive Python

`Python-REPL` starts a persistent interpreter in the project's `.venv`. Pass its terminal ID to `Terminals-Send` to reuse imports, variables and functions across calls. End an indented block with a blank line. If the result isn't visible yet, check `Terminals-Status` rather than sending the code again. Send `exit()` when finished. Start a new interpreter to test changes to modules you've already imported.

## Python code navigation

Select a `project` relative to the working directory, or omit it to use that
directory. The tools use the project's existing `.venv`; Jedi is installed
with `xah`, not in the target environment. Use these tools with trusted
virtualenvs: Jedi starts the selected interpreter and Python runs its normal
startup hooks.

| Tool | Query | Result |
| --- | --- | --- |
| `Python-Inspect` | Qualified `symbol` | Definition locations, signatures, documentation, and public declarations |
| `Python-Definition` | Project-relative `file`, one-based `line`, zero-based `column` | Declaration at a source location, following imports |
| `Python-Symbols` | Exact `symbol` or dotted import path | Matching declarations |
| `Python-References` | Dotted `symbol`, such as `garden.tools.Planter.fill` | Statically resolvable uses, with locations and excerpts |

Workspace searches cover the project and readable editable checkouts registered
in the virtualenv. Set `include_dependencies` to allow qualified lookups and
resolution into installed dependencies; it does not scan all of site-packages
for uses. References are best-effort: Jedi may miss dynamic dispatch and limits
how many files it searches.

## File search and metadata

`Files-Search` returns paths relative to the working directory, even when you search a subdirectory. Use `exclude` to skip generated files or directories. For example, `exclude=["*.tmp", "build/**"]` skips temporary files at any depth and the build directory at the search root.

For symbolic links, both the directory entry and its resolved target must be within the permitted root. `Files-Metadata` describes the link itself. `Files-Remove` removes the link, leaving its target intact.

The Files toolset's read-only `Metadata` tool accepts a path relative to the
working directory. It reports the file or directory type, size, owner and group
names and IDs, permission bits, and modification time without reading the
contents.

The default `xah` harness registers Context, Files, Terminals, Shell, Python,
Skills, Todo, Utils, and Management. Management starts active and lets the
model activate other toolsets as needed. Knowledgebase, Subagent, and Web are
also in the built-in catalogue and can be registered by a custom harness. See
[Toolset policy and activation](tutorials/tools/policy.md) for how activation
and user approval affect which tools the model can call.

## Shell and background terminals

The Shell tool accepts a `script` argument and runs it in the working directory.
If a command needs adversarial review, the review includes the command as well as
the reasons for the decision. Shell commands have no execution timeout by
default; set `timeout` when a limit is needed.

Long-running commands continue in the background as managed terminals. Their
status messages include a short output tail and how recently output was
produced. The terminal status tool can return summaries for all managed
terminals when called without a terminal ID; use the Files tools to inspect or
search the complete output log.
