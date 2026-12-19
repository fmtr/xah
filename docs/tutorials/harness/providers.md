---
weight: 20
---

# Choose a model provider

```python
--8<-- "xah/examples/m03/e03_providers.py"
```

1. Register the OpenAI provider on the guided workshop. A provider supplies models; it isn't a tool the model calls.
2. Inspect its seed names: these are the models the provider declares initially. Listing them locally does not check credentials or make a model request.

Run `python -m xah.examples.m03.e03_providers`. The output lists the provider name and its initial model names. The names can change as the provider catalogue evolves.

`Harness.Providers` includes `OpenAI` and `ChatGPT` by default. Overriding `Providers` replaces that list; extend `super().Providers` to keep the defaults while adding another provider. At startup, `xah` uses each provider’s `is_available` property to decide which providers supply models and slash commands. `OpenAI` requires `providers.openai.api_key` or `providers.openai.base_url` in [Settings](../../settings.md).

The default `Commands` collection picks up `/chatgpt` even while signed out. In ACP chat, run `/chatgpt auth login` and open the sign-in link. Once connected, select a ChatGPT model from the picker.

Next: [give the model a toolset](toolsets.md).
