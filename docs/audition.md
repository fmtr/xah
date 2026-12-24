# Managing external ACP agents

Register `cls.TOOLSETS.Acp` alongside `cls.TOOLSETS.Subagent` in the parent harness. `Acp-Launch` starts an independent process and opens an ACP session without sending a prompt. Pass `executable="example"` and `args=["--stdio"]`. Each argument is one literal token, including any spaces. No shell quoting is needed. The child must speak ACP on stdin and stdout. Ordinary `xah` launches still serve WebSocket clients unless started with `--stdio`.

!!! warning "Trusted applications only"

    Approving a launch permits code execution with the parent's OS privileges. A workspace is not a sandbox. The application can access credentials, files and the network.

By default the child gets a fresh workspace. Use `workspace_template` to copy an existing directory without symlinks. In fresh workspaces, `xah` copies the project's instructions unless the template already supplies them. Alternatively, `workspace` points the session at an existing directory **in place**. The launch result includes the agent ID, workspace, stderr log and event transcript.

1. Use `Subagent-Inspect` with `view="config"` to see current values and choices. Change settings between turns with `Subagent-Configure`.
2. Use `Subagent-Inspect` with `view="commands"` to discover advertised slash commands and argument hints. Send a command such as `/status` or a normal message with `Subagent-Send`. Set `wait=0` to return immediately. Wait for feedback before collecting the answer with `Subagent-Result`.
3. When asked for permission, inspect `view="pending"`. With `Subagent-Approve`, select the advertised `option_id` for approval or rejection, or omit it to dismiss the request.
4. Review `history` and `events` with `Subagent-Inspect`. Cancel a running turn with `Subagent-Cancel` before sending another message.
5. `Subagent-Close` releases the process and conversation. The workspace, log and transcript remain available on disk.
