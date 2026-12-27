---
weight: 50
---

# Add and remove tools

This final exercise revisits the harness and toolset from the earlier examples, changing the capability the agent offers. It demonstrates how to evolve the available tools as an agent's purpose changes.

```python
--8<-- "xah/examples/m02/e05_adding.py"
```

1. Add `PetTool` to the toolset so `DemoHarness` can use it.
2. Remove `AgeTool` to leave only the pet lookup tool available.

Install `xah` with `pip install xah` in the Python environment you will use, then run `python -m xah.examples.m02.e05_adding` and ask what pet a user has. The agent can now call the tool from a cell as `tool.user_facts_toolset.pet_tool`; this sample is illustrative, and a real run may choose a different pet.

## Example output

```yaml
agent: DemoHarness
event: setup
# (1)! Setup shows the harness instruction and the single registered tool.
# (2)! The harness keeps the same instruction after the tool swap.
instructions: Use the tools to tell the user facts about themself.
tools:
# (3)! The model still calls tools by running Python cells.
- execute
agent: DemoHarness
event: model-request
messages:
# (4)! The user's question is sent to the model.
- kind: user-prompt
  content: What pet does Maya have?
agent: DemoHarness
event: model-response
messages:
# (5)! The model runs a cell that calls the replacement tool.
- kind: tool-call
  tool_name: execute
  args:
    code: tool.user_facts_toolset.pet_tool(user='Maya')
agent: DemoHarness
event: tool-result
# (6)! The cell prints the structured result from the newly added tool.
kind: tool-return
tool_name: execute
outcome: success
content: PetOutput(user='Maya', pet='axolotl')
agent: DemoHarness
event: model-response
messages:
- kind: text
  content: Maya has an axolotl as a pet.
```

1. Setup shows the instruction and the single registered tool.
2. The harness keeps its instruction while the available tool changes.
3. The model calls tools by running Python cells.
4. The request contains the user's question.
5. The model runs a cell that calls `pet_tool`.
6. The cell prints the structured pet result for the model to use.
