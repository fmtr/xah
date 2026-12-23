---
weight: -5
---

# Profiles

A profile assigns values to session options. Use one to pin the models a new session starts with, or combine several to change models and tool permissions independently.

## Define presets

Add a `profiles` mapping to [Settings](settings.md). Each key names a preset; its entries use option IDs and string values.

```yaml
profiles:
  default:
    Shell/Policy: requestable
    PathRead: "."
    PathWrite: "."
  review:
    Shell/Policy: disabled
  workspace:
    PathRead: "."
```

Use `model` for the main model. `Shell/AdversaryModel` and `Web/ResearchModel` accept a model ID from the catalogue or `default` to follow the main model. Choose a `ThinkingEffort` supported by the final main model.

Environment variables use snake case and the application prefix. For example, `XAH__PROFILES__DEFAULT__SHELL_POLICY=requestable` sets the first policy above. `XAH__PROFILES__DEFAULT__SHELL_ADVERSARY_MODEL=default` makes the adversary follow the main model.

## Apply and combine

- `/profile` lists configured names.
- `/profile review workspace` applies both presets. Later names win when they specify the same option.
- `/profile default` reapplies the configured defaults. It does not reset omitted options. List paths and permissions explicitly to restore them.

`xah` applies `default` once after model discovery, before restoring saved session options. Other profiles run only when requested. At startup and when running `/profile`, `xah` logs a warning for unknown options, unavailable models and unsupported choices. It skips those entries and applies the rest, including valid permission changes.

## Python API

`Settings.profiles` is an `ilist[Profile]`. Look up a preset with `settings.profiles.name["review"]`. `Profile.merge(*profiles)` returns a new profile without modifying the inputs.
