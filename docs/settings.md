---
weight: -6
---

# Settings

Server settings control how `xah` starts and where it stores its data. They are separate from ACP session options such as the selected model and the directories a tool can read or write.

To start on a different port, run `xah --port 8120` (or `XAH__PORT=8120 xah`) and point your [ACP client](acp.md) at the new address. Nested settings use double underscores, as in `XAH__PATH__HOME`.

| Setting | What it controls |
| --- | --- |
| `host`, `port` | The address the server listens on. |
| `is_stacktrace_private_default` | Whether unexpected tool errors hide their stack traces from the agent (`true` by default). |
| `path.home` | The `xah` data directory, `~/.xah` by default. See [Paths, instructions, and skills](paths.md) for the directory layout. |
| `chatgpt.credentials_path` | Where a ChatGPT-enabled harness stores its sign-in credentials. The default is `chatgpt/credentials.json` relative to the `xah` data directory. |
| `chatgpt.callback_port`, `chatgpt.callback_timeout` | The browser sign-in callback port and how long to wait for it. By default sign-in picks a free port and waits up to 300 seconds. |

In a custom harness, `Settings` describes server configuration while `Providers` chooses the model services the harness exposes. See [Choose a model provider](tutorials/harness/providers.md).