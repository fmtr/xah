---
weight: 67
---

# Toolset policy

Register a toolset in `Harness.Toolsets` to make its tools available in Code Mode. The session policy controls discovery and permission to run them. It applies to the whole toolset, not just one tool.

## Set the default policy

A native `Toolset` inherits `POLICY = Policy.Policies.AUTO`. Override `POLICY` on the toolset class to choose a different starting value. Shell starts at `approval`; MCP toolsets default to `full`.

| Policy | What it means |
|---|---|
| `disabled` | The tools disappear from discovery. Even a function saved in an earlier cell cannot run. |
| `approval` | Each call needs approval unless the client has a standing decision. Without an approval session the call cannot run. |
| `auto` | No blanket prompt. A validator can require approval for a particular call. |
| `full` | The policy adds no approval prompt. Tool validation still applies. |

See [Validating tool inputs](validators.md) for how to reject a call, give feedback, or explicitly request approval. A warning in `validation.messages.warnings` is feedback, not an approval request by itself.

## Change access during a session

With the default commands, `/policy --name Files` shows the current policy for Files. Use `/policy reset` to restore the declared defaults. Changing the policy updates the tools available to the next cell without clearing variables or restarting the session.
