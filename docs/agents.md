---
weight: -10
---

# Run other agents

**Ask `xah` to drive Codex, Claude Code, or another agent from the conversation you're already in.** You can automate a whole exchange: give an agent a task, ask for evidence, check its work, and decide what to do next. Your editor stays connected to one `xah` harness throughout.

For example, try asking:

> Have Codex review the patch in `review-input` for a regression. Give it a copy of that directory. If it finds a bug, ask for the smallest failing example and run it yourself. Show me the result before changing the original.

Here `xah` runs Codex itself. Selecting a different model would still leave `xah` doing the review with its own tools. Launching Codex gives you a second agent with its **own conversation, tools, settings, and commands**. You can ask `xah` to run the same review with Claude Code on a separate copy and compare the answers.

## Enable the tools once

Keep your usual [editor connection](acp.md). In your [harness's toolset list](tutorials/harness/toolsets.md), include `cls.TOOLSETS.Acp` and `cls.TOOLSETS.Subagent`. The base harness ships both but enables neither by default. To keep the default tools, return `[*super().Toolsets, cls.TOOLSETS.Acp, cls.TOOLSETS.Subagent]` from the `@classes` definition of `Toolsets`.

The other agent must speak the Agent Client Protocol (ACP) over standard input and output. For a CLI that doesn't speak ACP directly, launch its **adapter**, not the interactive CLI. Set up the agent's own authentication on the machine running `xah`.

## Choose a launch command

Give `xah` **one** command from the tabs below. It passes the first word as `executable` and the remaining arguments as separate tokens. The process stays open for the conversation; you don't need to start it in another terminal.

=== "npm"

    Use Node.js and `npx` to run the [Codex adapter](https://github.com/agentclientprotocol/codex-acp) or the [Claude Code adapter](https://github.com/agentclientprotocol/claude-agent-acp).

    ```bash
    # Codex
    npx -y @agentclientprotocol/codex-acp

    # Claude Code
    npx -y @agentclientprotocol/claude-agent-acp
    ```

=== "uv"

    [Kimi CLI](https://moonshotai.github.io/kimi-cli/en/reference/kimi-acp.html) speaks ACP directly. Sign in first with `uvx --from kimi-cli kimi login`. For a second `xah` session, use `--stdio` instead of the default WebSocket transport.

    ```bash
    # Kimi
    uvx --from kimi-cli kimi acp

    # Another xah session
    uvx xah --stdio
    ```

=== "Podman"

    This example runs the npm Codex adapter inside the official Node.js image. Set `OPENAI_API_KEY` in the harness environment first. Use `workspace="/home/user/review"` and replace that path throughout with your own existing review directory. Mount it at the same absolute path because ACP sends the host workspace path to the agent.

    ```bash
    podman run --rm -i --env OPENAI_API_KEY -v /home/user/review:/home/user/review -w /home/user/review docker.io/library/node:22-bookworm npx -y @agentclientprotocol/codex-acp
    ```

    Keep stdin open with `-i` and omit `-t` so the terminal doesn't interfere with ACP messages. The container can write to the mounted directory and receives the API key.

=== "Nix"

    With flakes enabled, run Codex from Nixpkgs or Claude Code from [llm-agents.nix](https://github.com/numtide/llm-agents.nix).

    ```bash
    # Codex
    nix run nixpkgs#codex-acp

    # Claude Code
    nix run github:numtide/llm-agents.nix#claude-agent-acp
    ```

!!! warning "Approve only trusted programs"

    `tool.acp.launch` starts a process with your OS privileges. The ACP toolset defaults to Approval. Selecting Auto permits launches without a prompt. A fresh workspace keeps the task files separate, **not** the process. It can still access files, credentials, and the network. Check which data you give each agent and provider.

## Try it with Codex

Once you're signed in to Codex, ask `xah`:

> Launch Codex with `npx -y @agentclientprotocol/codex-acp` in a fresh workspace. Set it to read-only. Ask it to remember `lake-742` and reply only `READY`. In a second turn, ask it for the label without repeating it. Then close the session.

You don't type tool calls into your editor. Here's what `xah` does for you, using the ID returned at launch. The replies below are from a live run with the Codex adapter.

| Step | Tool and inputs | What happened |
| --- | --- | --- |
| Launch | `tool.acp.launch` with `executable="npx"`, `args=["-y", "@agentclientprotocol/codex-acp"]` | Opened a session without sending a prompt. Each argument is a separate token, not a shell expression. |
| Check settings | `tool.subagent.inspect` with `view="config"` | Codex offered `read-only` as a choice for `mode`. |
| Set the mode | `tool.subagent.configure` with `options={"mode": "read-only"}` | Codex confirmed the new mode. |
| Send the first prompt | `tool.subagent.send` with the label and reply instructions | `READY` |
| Follow up | `tool.subagent.send` with the **same ID** and `message="Without tools, return just the label from my previous message."` | `lake-742` |

The second answer demonstrates why the ID matters. Reuse it to continue the conversation. Launch again for an independent opinion. With `tool.subagent.start` instead of `tool.acp.launch`, the same controls manage an in-process agent that inherits the parent harness and permissions.

## Give each agent the right files

Choose one workspace option at launch:

- **Neither option:** start with a fresh directory. A good choice for the conversation test above.
- **`workspace_template="review-input"`:** copy a directory without symlinks. Launch twice with the same template to give two reviewers independent copies. Include the patch and any source files needed to understand it.
- **`workspace="my-project"`:** work in an existing directory **in place**. Changes affect the original files.

For a fresh workspace, a child `xah` harness copies its project instructions unless the template already provides them. Other agents follow their own rules for finding instructions.

## Manage the work from the same conversation

**Use the agent's own commands.** Ask `xah` what the agent supports. `tool.subagent.inspect` with `view="commands"` returns the latest advertised commands, descriptions, and argument hints. `tool.subagent.send` sends a command as an ordinary message. For example, sending `/status` to Codex returned its model, directory, and approval settings. Commands and settings vary by agent.

**Handle permission requests.** When an agent asks to run a tool, `xah` gets a notification. `tool.subagent.inspect` with `view="pending"` shows the proposed action and choices. `tool.subagent.approve` takes the request ID and the agent's exact `option_id` for approval **or rejection**. Omitting the choice dismisses the request. In our Codex run, rejecting one write cancelled that turn without creating a file. Approving a different write once let Codex create the requested file in the same session.

**Work in parallel.** `tool.subagent.send` with `wait=0` returns immediately. While one agent works, `xah` can start another or run its own checks. Completion feedback tells it when to collect each answer with `tool.subagent.result`. Finish or cancel the current turn with `tool.subagent.cancel` before sending another message to that agent.

**Check the evidence.** `tool.subagent.status` lists sessions and their turn states. Use `tool.subagent.inspect` to choose what to look at:

| View | What it shows |
| --- | --- |
| `activity` | One row per call with a short preview. Use `tool_name="python.test"` for that exact tool or `activity_filter="failures"` for failures. Combine them to find failed calls to a specific tool. Latest action and failure refer to the selected tool when specified. |
| `history` | Turn numbers, prompt previews, and turn states, without replaying replies. Use `tool.subagent.result` for the reply from a completed turn. A completed turn may still return malformed output or leave the assignment unfinished. |
| `events` | The original ACP payloads for debugging, including individual stream chunks and permission decisions. An increasing event count is not evidence of progress. |

`status` describes the ACP call. A completed call can still report a failed process. `xah` sends the tool name, terminal ID, terminal status, and exit code as ACP metadata. External agents without this metadata still report standard ACP status; activity does not infer names or outcomes from text.

Use `tail=True` without a cursor to read the last page in a single call. Pass the returned `cursor` to a subsequent call (without `tail`) to continue from that offset. Activity rows stay in discovery order but can receive updates in place; use the latest-action fields or refresh the tail for monitoring. Event offsets are zero-based: use `preview_event` to find the preview source or `failure_event` to find the last failure on a call. Use `view="events", cursor=<offset>, limit=1` to read a single raw payload.

Verify test output and the actual files before accepting the work. `tool.subagent.close` ends the conversation and stops the process. For `tool.acp.launch`, the workspace, stderr log, and event transcript remain at the reported paths.
