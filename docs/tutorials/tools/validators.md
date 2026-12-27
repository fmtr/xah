---
weight: 60
---

# Validating tool inputs

The arguments an agent supplies can match a tool’s schema and still be wrong for the job: a string can be blank, two valid dates can be in the wrong order, or an otherwise valid input can require the user’s permission. A validator checks the proposed call before the tool runs. It can reject the call, warn without blocking it, or ask the user whether to allow it.

A validator subclasses the tool it checks, so it inherits the tool’s argument fields and their schema. In `validate()`, it reads the supplied values as attributes such as `self.user`, without redeclaring the fields or parsing the raw arguments. Register the subclass in the tool’s `Validators` collection; subclassing alone does not register it.

## Record warnings, errors, and approval messages

`xah` creates a `Validation` object for each proposed tool call. The tool and its validators share it as `self.validation`. Inside `validate()`, update that object in place rather than returning a result. `xah` uses it to decide whether to run the tool and what to tell the model or the user.

| What you want to do | What to change |
|---|---|
| Let the call proceed, but help the model do better next time | Append a message to `self.validation.messages.warnings`. If the tool completes, `xah` sends the warning to the model as feedback. |
| Reject the call and tell the model how to correct it | Append a message to `self.validation.messages.errors`. The remaining validators can still run, but the tool won’t. |
| Ask the user whether to let this call run | Set `self.validation.approval = True` and append the reason to `self.validation.messages.approval`. The ACP client shows the reason to the user. Adding a reason alone doesn’t request approval. |
| Guide the model if the user declines | Append a message to `self.validation.messages.decline`. This is for the model, not the user deciding whether to approve. |

If there’s no point running the remaining validators, raise `ValidationAbort` with a message instead of appending an error. `xah` records the message as an error and stops validation immediately.

## Exercise: Check a lookup before it runs

Keep the age lookup from the first exercise and add rules for when it may run. Start with a simple one: a blank string is valid as a string, but it isn’t a person’s name.

```python
--8<-- "xah/examples/m02/e06_validators.py"
```

1. The validator sees the same `user` argument as the tool. Raising `ValidationAbort` stops the lookup before it invents an age.
2. Register validators on the **tool**, in the order you want them to run. A blank name aborts immediately, so the second validator never sees it.
3. All validators for one call share a `Validation` object. Append to `validation.messages.errors` to reject the call after the checks finish. Append to `warnings` to let the lookup finish and give the model feedback for its next request. Unlike `ValidationAbort`, appending an error does not skip later validators.
4. When the model passes `*` instead of a person's name, the validator sets `validation.approval = True`. `xah` pauses **before running the lookup** and asks **you, in your ACP client**, whether to let the model run this particular call. The `approval` message tells you why you’re being asked. Allow it and the lookup runs; decline it and no age is generated. The `decline` message tells the **model**, not you, to ask for a name instead.

| Try this `user` argument | What to look for |
|---|---|
| `Maya` | A normal toy age result. |
| `123` | No age; the model gets `Use a name, not a numeric ID.` and can retry. |
| ` Maya ` (with spaces) | An age result **and** feedback: `Leave off surrounding spaces next time.` |
| `*` | An approval request asking `Allow a wildcard lookup?`; declining supplies `Ask for one person by name instead.` |

The exercise selects the message lists explicitly. For a policy-dependent check, `self.messages` is a shortcut: it targets errors under automatic policy and warnings otherwise.

Run `python -m xah.examples.m02.e06_validators` and connect an [ACP client](../../acp.md). Compare a lookup for Maya with a call using a single space as the name. The first can print `AgeOutput(user='Maya', age=34)`; the second reports `Supply a name for the lookup.` Inspect the tool event: the model may try again after receiving the error.
