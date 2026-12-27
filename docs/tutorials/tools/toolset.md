---
weight: 20
---

# Group tools in a toolset

This lesson groups tools written in `xah`. If the tools are already provided by another service, see [Connecting to MCP toolsets](mcp.md) instead.

This exercise groups the tool from [Define a tool](tool.md) into a toolset, creating a reusable collection of related capabilities for an agent.

```python
--8<-- "xah/examples/m02/e02_toolset.py"
```

1. The toolset exposes each tool class listed here; the agent calls it as `tool.user_facts_toolset.age_tool(...)` in its cell.

This toolset is connected to an agent in [Make a toolset available to a harness](harness.md). The sample output below shows what a run of that harness looks like when it uses the grouped tool.

## Example output

```yaml
agent: DemoHarness
event: setup
# (1)! Setup shows the single tool the harness registers.
# (2)! This instruction tells the model when to use the tools.
instructions: Use the tools to tell the user facts about themself.
tools:
# (3)! The toolset's tools are callable from the model's cells.
- execute
agent: DemoHarness
event: model-request
messages:
# (4)! The model receives the user's question.
- kind: user-prompt
  content: How old am I? My name is Maya.
agent: DemoHarness
event: model-response
messages:
# (5)! The model runs a cell that calls the tool function.
- kind: tool-call
  tool_name: execute
  args:
    code: tool.user_facts_toolset.age_tool(user='Maya')
agent: DemoHarness
event: tool-result
# (6)! The cell prints the structured result for the model to use.
kind: tool-return
tool_name: execute
outcome: success
content: AgeOutput(user='Maya', age=34)
agent: DemoHarness
event: model-response
messages:
# (7)! The model turns the tool result into a user-facing answer.
- kind: text
  content: Maya, you're 34 years old.
```

1. Setup shows the instruction and the single tool the harness registers.
2. The instruction tells the model when to use the tools.
3. The model calls tools by running Python cells.
4. The request contains the user's question.
5. The model runs a cell that calls the tool function.
6. The cell prints the structured result for the model to use.
7. The model uses that result in its answer.
