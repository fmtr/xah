# Operate another ACP agent

Register `cls.TOOLSETS.Audition` in the parent harness. Launch a trusted editable project with `Audition-Launch(project="../example")`. The parent resolves paths against the session cwd. `path.venv` selects the target environment relative to the project (default `.venv`); install the project-named console script there. The target's `xah` harness serves loopback ACP, and reads its own settings, including `path.agents_dir`. A template containing that directory replaces the project instruction snapshot.

The workspace and transcript live under the parent's session cwd, in the directory named after `path.home`, under `auditions/<id>`. These are separate processes, not sandboxes. Use synthetic inputs and trusted programs only. Credentials, provider access and network are not isolated.

1. Use `Audition-Configure` with the returned id for current values and choices. Apply options in order between turns.
2. Send `Audition-Prompt` with a message. Use `wait=0` to enqueue without waiting. Messages run FIFO.
3. Use `Audition-Inspect` without an id to list runs. With an id select summary, history, tools, events or config. Reuse the returned cursor in the same view. Specify a turn and wait to await completion.
4. Review pending permissions and select the exact advertised option with `Audition-Respond`, or omit the choice to dismiss. `Audition-Cancel` interrupts one turn; queued work continues.
5. `Audition-Close` stops the process and discards queued messages. Inspect preserved evidence with Files.
