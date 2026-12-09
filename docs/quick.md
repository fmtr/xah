---
weight: -8
---

# Quick start

Install `xah`, start its agent server, and connect an ACP client.

## Start the server

=== "Install with pip"

    ```bash
    pip install xah
    xah
    ```

=== "Run with uv"

    ```bash
    uvx xah
    ```

The server listens on `localhost:8010` by default. Leave it running while you use the client.

## Choose a provider

- **OpenAI API:** Set `XAH__PROVIDERS__OPENAI__API_KEY` in the environment that starts the server. In ACP chat, use `/openai models` to refresh the available models, then choose one in the model picker.
- **ChatGPT:** In a harness that registers the ChatGPT provider, send `/chatgpt auth login` in ACP chat and follow the browser sign-in link. Use `/chatgpt auth status` to check the connection. After sign-in, choose a ChatGPT model in the picker. The stock `xah` launcher currently registers OpenAI only; see [adding providers to a harness](tutorials/harness/providers.md).

If you’re already signed into ChatGPT, a new ACP session waits for its model catalogue so the client can restore your saved model choice. If discovery fails, session creation fails rather than opening with a different model.

To change how the server starts or where it stores data, see [Settings](settings.md).

!!! note "Connect an ACP client"

    `xah` starts an agent server, not a chat window. An ACP client is the user-facing app where you choose an agent, send messages, and view replies. Clients are most often IDEs or editors, but desktop, terminal, and web interfaces are available too. See [client setup](acp.md).

Once you send a message, you can [follow the live session in the server log](logging.md).

For custom agents and tools, work through the [tutorials](tutorials/).
