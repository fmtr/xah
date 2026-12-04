---
weight: 67
---

# Toolset policy and activation

Being registered on a harness does not necessarily make a tool callable. **Activation** determines whether the toolset has been brought into the session. **Policy** determines whether the user permits access and when `xah` asks for permission. Both apply to the whole toolset, not just one tool.

## Set the default policy

A native `Toolset` inherits `POLICY = Policy.Policies.AUTO`. As a toolset author, override `POLICY` on the toolset class to choose a different starting value. The user can inspect or change the session value with `/policy` (if the harness retains the default commands). For example, `/policy --name Files` shows the current policy for Files. `/policy reset` restores the toolsets’ declared defaults.

| Policy | What it means |
|---|---|
| `disabled` | The model cannot activate or call the toolset. |
| `requestable` | With Management, the model must ask the user before activating a toolset that supports this mode. If the user allows activation, `xah` changes its policy to `approval`. |
| `approval` | Once the toolset is active, `xah` asks the user before each call unless the client has a standing decision. |
| `auto` | No blanket approval prompt. A validator can still ask the user to approve a particular call. |
| `full` | The policy itself adds no approval prompt. Tool validation still applies. |

For example, Shell declares `requestable`, while Files declares `auto`. MCP toolsets default to `full` and do not support the requestable activation check. See [Validating tool inputs](validators.md) for how to reject a call, give feedback, or explicitly request approval. A warning in `validation.messages.warnings` is feedback, not an approval request by itself.

## Make tools available with Management

The stock harness includes **Management** by default. Management starts active; other registered toolsets start inactive. The model is told which permitted toolsets are available and what they contain, but cannot call their tools until it uses `Management-Activate` with the toolset ID and a short reason. Activation lasts for the session; it does not override the policy on later calls.

For an inactive `requestable` toolset, the permission prompt is about **activating the toolset**, not performing the original task. Once the user allows activation, the `approval` policy can still prompt them when the model proposes a concrete tool call.

When adding your own tool, give its toolset a clear description so the model can tell when to activate it. If you replace the harness’s `Toolsets` collection, include Management explicitly to retain this behavior. Without Management, registered toolsets start active, but their policies still apply. The [slash-command activation exercise](../commands/activation.md) shows a user-driven way to activate a toy toolset.
