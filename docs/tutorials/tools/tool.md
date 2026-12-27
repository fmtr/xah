---
weight: 10
---

# Define a tool

This exercise introduces the basic shape of a custom tool through a small example that answers a question about a user. It demonstrates how to connect an agent-facing purpose to behavior that returns a result for the agent to use.

```python
--8<-- "xah/examples/m02/e01_tool.py"
```

1. `Exposed` marks the fields the agent can read from the result in its cell. Fields without it stay on the host side.
2. The result is a structured model, so the agent can branch on the number instead of parsing prose.
3. The tool docstring is exposed to the agent, so use it to explain when and why it should call the tool.
4. Tools are Pydantic AI models and support Python type annotations and Pydantic `Field`s.
5. Field descriptions are also exposed to the agent and provide guidance for each argument.
6. The harness calls `run()` when the agent's cell calls the tool. By default it is awaited by `on_run()`, so `run()` remains the usual place to define tool behavior. Override `on_run()` to wrap or augment that behavior.

The agent never sees this class directly. The harness registers one `execute` tool, and the agent calls the tool as a function, `tool.user_facts_toolset.age_tool(user=...)`, inside its cell. The returned model is shown to the cell with only its `Exposed` fields.

This file defines the tool used by the following toolset and harness exercises; it is not a standalone agent to launch.
