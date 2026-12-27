# `xah`

`xah` is an extensible agent harness. You can change how it works in Python, not just what its prompt says.

## What you can change

Prompts, configuration, and plugins have their place. `xah` also lets you change the code that handles a tool call, decide what happens before it runs, and control how its result is presented. Extend just the part you need without rebuilding the rest of the harness.

- **Control what can run.** Give tools typed inputs and validate proposed calls in Python. A validator can warn the model, reject a call, or ask the user for permission in the client. Toolset policies and separate read and write directories let you set limits without relying on the prompt to enforce them.
- **Compose tools and workflows.** Register tools and MCP servers in `Harness.Toolsets`. The model uses a single `execute` tool to call them from Python, filter structured results and reuse values across cells. See [Code Mode and built-in tools](docs/toolsets.md). Tools can keep session state, and a tool can delegate a focused job to a child harness with its own instructions and tools.
- **Give users direct controls.** Expose session options and typed slash commands with flags, subcommands, and help. A command can update state that a tool reads later, without asking the model to interpret the command.
- **Give the model and the user different views.** A tool can return a concise result to the model while showing the user a formatted preview or diff in the ACP client. The server log shows prompts, tool calls, and replies as they happen, without repeating the full conversation on every turn.

`xah` is built on [Pydantic AI](https://ai.pydantic.dev/) and [Pydantic Deep Agents](https://vstorm-co.github.io/pydantic-deepagents/).

## Drive Codex, Claude Code, and other agents from one conversation

**`xah` can run other agents for you.** Automate their work from one Python harness, using the same editor or terminal interface you already use with `xah`. Give it a task like this:

> Ask Codex and Claude Code to review the same patch independently. Give each a fresh copy. Check their findings against the code and show me which bugs you can reproduce.

`xah` can launch both agents, send the patch for review, follow up with each in its own conversation, and bring the results back to yours. You don't have to switch sessions or copy answers between windows. Each agent keeps its own tools, model settings, and slash commands.

The [Agent Client Protocol (ACP)](https://agentclientprotocol.com/) connects your editor to `xah` **and** lets `xah` drive other agents. Enable the built-in `Acp` and `Subagent` toolsets and use an ACP adapter for each agent that needs one. [See how to run other agents from `xah`](https://fmtr.github.io/xah/agents/).

## Who might find it useful?

`xah` is for people comfortable working in Python, directly or with an agent, who want more control over how their agents behave. It may be a good fit if you want to:

- Work with locally hosted models and catch invalid or inappropriate tool calls in code rather than relying on the model to follow instructions every time.
- Add a project-specific capability, such as running checks with the right Python interpreter, or extend an existing tool without starting from scratch.
- Build an agent for work beyond coding while keeping the familiar interface of an editor or terminal client.

If an off-the-shelf agent already behaves the way you want, or you don’t want to maintain Python customizations, a ready-made harness may be a better fit.

## Why does `xah` exist?

The first motivation is **extensibility**. Instructions such as `AGENTS.md` and skills give the agent context. Configuration selects from behavior the harness already supports. Plugins can go further, but may require a separate extension workflow. `xah` gives you a direct route: write and debug the behavior as ordinary Python, including rules the harness enforces even when the model doesn’t follow a prompt.

The second is **making it easier to build ACP agents for work beyond coding**. An ACP client already gives users a place to ask questions, see tool activity, and approve proposed actions. With `xah`, you can reuse that interface and write the parts specific to your work in Python: which tools the agent can use, what it checks before acting, and what it shows the user.

For example, a research assistant could search a reference collection and show source links alongside its findings. An editorial assistant could check a draft against a style guide, show suggested changes as a diff, and ask for approval before writing them. In both cases, you can start with one tool and try it in an existing ACP client, then add controls and checks as the workflow develops—without having to build a chat interface first.

Another reason for `xah` is unification: I don't want to switch between multiple agent interfaces, each of which behaves slightly differently. With `xah`, I can automate the use of all those agents without leaving a single session.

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
