# A plugin installed from a folder keeps running old code until its version changes

Status: OPEN · Priority: LOW · Type: development trap · Cost: small

> Found on 2026-12-02 while preparing the live test of decision row 34.

## Symptom

The plugin's private Python environment holds a copy of `claude_cfg`, made
when the environment was built. It is rebuilt only when the plugin's version
or its root folder changes (`install_target` in
`scripts/config_history_state.py`). A plugin installed from a local folder
(`claude plugin marketplace add <folder>`) reads its skills and hook scripts
live from that folder, but its tool code stays the copy. After a code change
with no version bump, the skills are new and the tool is old, and nothing
says so.

## Evidence

On the owner's computer the plugin is installed from the repository folder,
version 0.3.0. After the row 34 change (`781856a` and later), the start hook
run against an empty tool folder still wrote a default config and printed:

```
{"systemMessage": "config-history: saved version 1, the first version of your settings."}
```

`venv-<n>/lib/*/site-packages` holds `claude_cfg` and
`claude_cfg-0.3.0.dist-info`, not an editable install. Deleting
`install-marker.json` in the plugin's data folder made the next session
start rebuild the environment (8 seconds here), and the same hook run then
printed the not-set-up line and wrote no config.

## Why it matters

Only people who install from a folder or from an unreleased branch are
affected: every release changes the version, which triggers the rebuild. But
a developer or tester can spend a session testing code that is not running,
and the new skills can ask the old tool for output it does not produce
(`setup` "none" from `folder show --json`, for one).

## Scope to decide

- Say in CONTRIBUTING.md how to refresh the environment after a code change
  (delete `install-marker.json` in the plugin's data folder, then start a
  new session).
- OR make the install target also depend on the code (a hash of the package,
  or the commit when the root is a git checkout), so a changed folder
  rebuilds by itself.
