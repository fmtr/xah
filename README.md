# `xah`

`xah` is an extensible agent harness. You can change how it works in Python, not just what its prompt says.

## What you can change

Prompts, configuration, and plugins have their place. `xah` also lets you change the code that handles a tool call, decide what happens before it runs, and control how its result is presented. Extend just the part you need without rebuilding the rest of the harness.

- **Control what can run.** Give tools typed inputs and validate proposed calls in Python. A validator can warn the model, reject a call, or ask the user for permission in the client. Toolset policies and separate read and write directories let you set limits without relying on the prompt to enforce them.
- **Compose tools and workflows.** Register tools and MCP servers in `Harness.Toolsets`. The model uses a single `execute` tool to call them from Python, filter structured results and reuse values across cells. See [Code Mode and built-in tools](https://fmtr.github.io/xah/toolsets/). Tools can keep session state, and a tool can delegate a focused job to a child harness with its own instructions and tools.
- **Give users direct controls.** Expose session options and typed slash commands with flags, subcommands, and help. A command can update state that a tool reads later, without asking the model to interpret the command.
- **Give the model and the user different views.** A tool can return a concise result to the model while showing the user a formatted preview or diff in the ACP client. The server log shows prompts, tool calls, and replies as they happen, without repeating the full conversation on every turn.

`xah` is built on [Pydantic AI](https://ai.pydantic.dev/) and [Pydantic Deep Agents](https://vstorm-co.github.io/pydantic-deepagents/).

## Recursive agent development

**Use one `xah` harness to build, run and test another.** The developing agent can edit the candidate's Python code, launch it in a fresh process and talk to it over a real Agent Client Protocol (ACP) connection. It takes the seat your editor normally occupies. That means it can test the whole conversation, from the first prompt to the files left on disk.

> Audition the new migration skill against the old one. Give both agents the same broken project. Don't tell them which skill to load. Check which tools they use, review their changes and run the tests yourself. If the new skill misses a step, revise it and try again on a clean copy.

You decide what counts as success. The developing agent can run the trials, investigate failures and bring back a comparison with evidence. You don't have to operate a second client or read every transcript to find out whether a change helped.

[Set up recursive agent development](https://fmtr.github.io/xah/agents/) with the built-in `Acp` and `Subagent` toolsets.

### Drive other agents

The same ACP client can give Codex and Claude Code separate copies of a patch, ask each for an independent review and reproduce their findings. Each agent keeps its own tools, settings and conversation. [See launch options and examples](https://fmtr.github.io/xah/agents/#drive-other-agents).

## Who is `xah` for?

`xah` is for developers building agents around the way they work. A Python team can give its agent a test runner that always picks the right project environment. An editorial team can give its agent a style guide, a way to propose revisions as diffs and a rule that every write needs approval.

## Why `xah`?

**Bring ACP to work beyond coding.** An ACP client already gives people a place to ask questions, follow tool activity and approve actions. With `xah`, you can adapt those interactions to your field without building a new interface. A researcher can follow citations back to source documents. An editor can review changes to a manuscript in the same diff viewer a developer uses to review code.

**You can change how an agent works and test whether the change helped.** Write the tools and enforce permissions in Python. Let the agent combine those tools in Code Mode. Then give another harness the job of testing the result in a real conversation.

For the editorial agent, that means you can ask: did it consult the style guide, show the proposed edits and leave the draft untouched when the reviewer said no? The supervising harness can check the tool history and the draft itself, then repeat the same trial after a change.

## About the name

**eXtensible Agent Harness**—or perhaps “Not Another Harness!” The *a* is silent.

## Get started

```bash
pip install xah
xah
```

To try it without installing it separately, run `uvx xah`. Follow the [quick start](https://fmtr.github.io/xah/quick/) to configure a model provider and connect an ACP client. Then explore the [built-in toolsets](https://fmtr.github.io/xah/toolsets/) or follow the [tutorials](https://fmtr.github.io/xah/tutorials/) to write your own harness, tools, and commands.

## Documentation

Visit the [`xah` documentation](https://fmtr.link/xah/doc) for server settings, client setup, live logging, and runnable examples.
