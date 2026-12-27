---
weight: -7
---

# Read the server log

While you chat in an ACP client, the terminal running `xah` shows a human-readable transcript of live agent activity. You can follow what the model received, which tools it called, what they returned, and what the model said next. If several sessions are active, their output can appear in the same terminal.

## What it looks like

Here’s a fictional session that starts with project instructions, discovers a skill, and reads a project note. The instruction text and tool lists are shortened for this example.

### First request: instructions and available tools

The `setup` block shows what the model can work with before it answers. `Static` is guidance from the harness; `Agent` contains text read from `AGENTS.md` (in this example, the project’s `.agents/AGENTS.md`). The tool list stays short even when many toolsets are available: the model discovers them inside `execute`.

```yaml
agent: Harness
event: setup
instructions:
- id: agent:Static
  name: Static
  content: Help the user work in this project.
- id: agent:Agent
  name: Agent
  content: |-
    # AGENTS.md
    For launch dates, check the project notes before answering.
tools:
- execute
```

### After loading a skill: unchanged setup

The user asks, “What does notes.txt say about the launch date?” The model runs `tool.skills.load(skill_ids=['release/notes'])` in a cell. The guidance arrives in the cell result, so loading the skill generates no new setup entry.

### The lookup and reply

The model then reads the note and answers. The excerpt skips the separate events for the skill-loading call and its result.

```yaml
agent: Harness
event: model-response
model: openai:gpt-example
messages:
- kind: tool-call
  tool_name: execute
  args:
    code: |-
      notes = tool.files.read(path='notes.txt')
      print(notes.text)

agent: Harness
event: tool-result
kind: tool-return
tool_name: execute
outcome: success
content: 'Launch is planned for 12 May.'

agent: Harness
event: model-response
model: openai:gpt-example
messages:
- kind: text
  content: The launch is planned for 12 May.
```

## Why the log stays readable

- **New activity, not the whole conversation.** The model may receive earlier turns again, but the log focuses on the current request. A tool result already shown on its own isn’t repeated in the next request.
- **Setup only when it changes.** The first setup entry shows the instructions and tools available to the model. Later entries show changed instructions or an updated tool list. Changing which tools a cell can call doesn't add model-facing tools. Unchanged setup stays out of the way.
- **One labeled block per event.** Agent names and event labels make it easier to scan for a prompt, tool result, or reply. Arguments are grouped together, and multiline text stays readable rather than appearing as a string full of escaped line breaks.

The log can contain prompts and file contents returned by tools. Review it before sharing it.
