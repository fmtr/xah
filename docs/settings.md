---
weight: -6
---

# Settings

Server settings control how `xah` starts and where it stores its data. Use profiles to supply presets for ACP session options, including the selected model and tool permissions.

## Profiles

Set `profiles.default` to pin startup choices, for example `XAH__PROFILES__DEFAULT__SHELL_POLICY=requestable`. See [Profiles](profiles.md) for model selection, composition and the `/profile` command.

## Server settings

To start on a different port, run `xah --port 8120` (or `XAH__PORT=8120 xah`) and point your [ACP client](acp.md) at the new address. Nested settings use double underscores, as in `XAH__PATH__HOME`.

| Setting | What it controls |
| --- | --- |
| `ha.url`, `ha.token` | Home Assistant base URL and bearer token. Set `XAH__HA__URL` and `XAH__HA__TOKEN`. |
| `trello.url`, `trello.key`, `trello.token` | Trello base URL and credentials. Set `XAH__TRELLO__KEY` and `XAH__TRELLO__TOKEN`. Set `XAH__TRELLO__URL` to override `https://api.trello.com`. |
| `host`, `port` | The address the server listens on. |
| `is_stacktrace_private_default` | Whether unexpected tool errors hide their stack traces from the agent (`true` by default). |
| `path.home` | The `xah` data directory, `~/.xah` by default. See [Paths, instructions, and skills](paths.md) for the directory layout. |
| `providers.connection.retries` | Extra attempts after a connection error or connect timeout in the OpenAI-compatible model backend. Defaults to `5` retries per SDK request attempt, allowing 7.5 seconds of backoff during an outage. Set `XAH__PROVIDERS__CONNECTION__RETRIES=0` to disable transport retries. This does not change SDK retries or ChatGPT’s separate model discovery client. |
| `providers.openai.api_key`, `providers.openai.base_url` | Configure the OpenAI provider. Set `XAH__PROVIDERS__OPENAI__API_KEY` for the public API or `XAH__PROVIDERS__OPENAI__BASE_URL` for an OpenAI-compatible endpoint. The provider is unavailable if neither is set. |
| `providers.chatgpt.credentials_path` | Where a ChatGPT-enabled harness stores its sign-in credentials. The default is `chatgpt/credentials.json` relative to the `xah` data directory. |
| `providers.chatgpt.callback_port`, `providers.chatgpt.callback_timeout` | The browser sign-in callback port and how long to wait for it. By default sign-in picks a free port and waits up to 300 seconds. |

In a custom harness, `Settings` describes server configuration while `Providers` chooses the model services the harness exposes. See [Choose a model provider](tutorials/harness/providers.md).