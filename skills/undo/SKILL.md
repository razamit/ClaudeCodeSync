---
name: undo
description: Undo the most recent config-history restore.
disable-model-invocation: true
---

What the user asked for, which may be empty: $ARGUMENTS

Run `config-history undo`. It changes files in the user's Claude Code config, so it is not pre-approved: Claude Code asks the user for permission before it runs. If the user declines, stop.

It reverts only the most recent restore. If that restore was already undone, it changes nothing, says so and may name an earlier restore that could still be undone. Show that output as it is and stop. Never go further back on your own.

Run `config-history undo --earlier` only when the user asks in so many words to undo that earlier restore, and only after these steps:

1. Show which restore it is: the version and when it was restored, as the last `config-history undo` output named it.
2. Ask: "Undo this earlier restore now?" Then stop and wait for the answer.
3. Go on only after a clear yes. A vague answer, another question, or no answer means nothing is undone: say that nothing was changed and stop.

Claude Code's permission prompt for that command is a second check, never a replacement for this confirmation.

Undo also works before config-history is set up, so a restore from a folder on a new computer can be undone.

If a command prints "config-history has not finished installing", the plugin has not finished installing on this computer. Tell the user that, and that they can start a new Claude Code session and try again. Run nothing else.

Show the output to the user as it is, without adding commentary. If an undo succeeded, tell the user to restart Claude Code so the settings load. If a command fails, show its output and stop. Run no other commands.
