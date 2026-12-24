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

| Agent | What `xah` launches |
| --- | --- |
| Codex | [Codex ACP adapter](https://github.com/zed-industries/codex-acp), for example via `nix run nixpkgs#codex-acp` |
| Claude Code | [Claude Agent ACP adapter](https://github.com/agentclientprotocol/claude-agent-acp), using its installed `claude-agent-acp` executable |
| Another `xah` harness | Its console script with `--stdio` rather than the default WebSocket transport |

!!! warning "Approve only trusted programs"

    `Acp-Launch` asks for approval to start a process with your OS privileges. A fresh workspace keeps the task files separate, **not** the process. It can still access files, credentials, and the network. Check which data you give each agent and provider.

## Try it with Codex

With Nix and Codex authentication available, ask `xah`:

> Launch Codex with `nix run nixpkgs#codex-acp` in a fresh workspace. Set it to read-only. Ask it to remember `lake-742` and reply only `READY`. In a second turn, ask it for the label without repeating it. Then close the session.

You don't type tool calls into your editor. Here's what `xah` does for you, using the ID returned at launch. The replies below are from a live run with the Codex adapter.

| Step | Tool and inputs | What happened |
| --- | --- | --- |
| Launch | `Acp-Launch` with `executable="nix"`, `args=["run", "nixpkgs#codex-acp"]` | Opened a session without sending a prompt. Each argument is a separate token, not a shell expression. |
| Check settings | `Subagent-Inspect` with `view="config"` | Codex offered `read-only` as a choice for `mode`. |
| Set the mode | `Subagent-Configure` with `options={"mode": "read-only"}` | Codex confirmed the new mode. |
| Send the first prompt | `Subagent-Send` with the label and reply instructions | `READY` |
| Follow up | `Subagent-Send` with the **same ID** and `message="Without tools, return just the label from my previous message."` | `lake-742` |

The second answer demonstrates why the ID matters. Reuse it to continue the conversation. Launch again for an independent opinion. With `Subagent-Start` instead of `Acp-Launch`, the same controls manage an in-process agent that inherits the parent harness and permissions.

## Give each agent the right files

Choose one workspace option at launch:

- **Neither option:** start with a fresh directory. A good choice for the conversation test above.
- **`workspace_template="review-input"`:** copy a directory without symlinks. Launch twice with the same template to give two reviewers independent copies. Include the patch and any source files needed to understand it.
- **`workspace="my-project"`:** work in an existing directory **in place**. Changes affect the original files.

For a fresh workspace, a child `xah` harness copies its project instructions unless the template already provides them. Other agents follow their own rules for finding instructions.

## Manage the work from the same conversation

**Use the agent's own commands.** Ask `xah` what the agent supports. `Subagent-Inspect` with `view="commands"` returns the latest advertised commands, descriptions, and argument hints. `Subagent-Send` sends a command as an ordinary message. For example, sending `/status` to Codex returned its model, directory, and approval settings. Commands and settings vary by agent.

**Handle permission requests.** When an agent asks to run a tool, `xah` gets a notification. `Subagent-Inspect` with `view="pending"` shows the proposed action and choices. `Subagent-Approve` takes the request ID and the agent's exact `option_id` for approval **or rejection**. Omitting the choice dismisses the request. In our Codex run, rejecting one write cancelled that turn without creating a file. Approving a different write once let Codex create the requested file in the same session.

**Work in parallel.** `Subagent-Send` with `wait=0` returns immediately. While one agent works, `xah` can start another or run its own checks. Completion feedback tells it when to collect each answer with `Subagent-Result`. Finish or cancel the current turn with `Subagent-Cancel` before sending another message to that agent.

**Check the evidence.** `Subagent-Status` lists sessions. Inspect `history` for turns or `events` for tool activity, then verify the actual files. `Subagent-Close` ends the conversation and stops the process. The workspace, stderr log, and event transcript remain at the paths returned by `Acp-Launch`.
