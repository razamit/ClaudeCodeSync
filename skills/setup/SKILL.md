---
name: setup
description: Choose where your Claude Code config history is saved, such as a Google Drive folder that gets backed up, or set up a new computer from a history saved in such a folder.
argument-hint: "[a folder path, or new computer, optional]"
disable-model-invocation: true
allowed-tools:
  - Bash(config-history folder show)
  - Bash(config-history folder show --json)
---

Help the user choose where config-history saves the history of their Claude Code config, or set up this computer from a history in a folder. Each computer keeps its own history in its own subfolder of the chosen folder. Speak in plain words and keep each message short.

What the user asked for, which may be empty: $ARGUMENTS

Use it to skip a question it already answers, such as the folder's path, or "new computer" for restoring. Never use it to skip a confirmation.

Every question you ask in these steps offers "Cancel, change nothing" as its last choice: what to do, which folder, which history and version, which files, encryption, and each confirmation. If the user picks it, say that nothing was changed and stop. After a restore has run, say instead that nothing more was changed.

Rules for every step:

- Never ask for, accept or repeat a passphrase or a key in the conversation. This skill only takes the path of a key file. If the user pastes a key or a passphrase, do not use it and do not repeat it: tell them to treat it as exposed, and that the skill only needs the path of the key file.
- Never read, print or copy the contents of a key file: no `cat`, no Read tool, nothing that opens it. Only pass its path to the commands below.
- Put every path in a command in double quotes. Check each path first: if it contains a double quote, a backtick, `$(`, any other `$`, or a line break, run nothing and ask for the path again. This covers the paths the user types, the history paths the scan prints and the file paths a preview lists. A path pasted by dragging a folder from Finder can have a backslash before each space (`My\ Drive`) or be wrapped in single quotes; remove those backslashes or quotes first.
- The user types slash commands, never shell commands. When they need to do something, name a slash command such as `/config-history:undo`, or ask them in plain words. Never tell them to run `config-history` themselves: it exists only in Claude's shell.
- Run only the commands named in these steps. Only `config-history folder show` and `config-history folder show --json`, exactly as written, run without asking. Every other command makes Claude Code ask the user for permission first. That is expected; do not try to avoid it. If the user declines a permission prompt, say that nothing was changed and stop.
- If a command fails, show its output and stop, unless the step says what to do.

1. Run `config-history folder show --json`. Tell the user in one or two lines where the history is saved now (the folder in `history_folder` when `setup` is "folder", the default local folder when it is "default", a backend set up with `claude-cfg init` when it is "backend"), whether it is encrypted, and how many versions there are (`versions`). If `available` is false, also show `problem`.
2. Ask what they want to do, with these choices:
   - Save the history to a folder they choose, such as a Google Drive folder that gets backed up.
   - Restore settings from a history in a folder, for a new computer.
   - Go back to the default folder. Offer this only when `setup` is "folder".
   - "Cancel, change nothing"
   Stop and wait for the answer. To go back to the default folder, go to step 9.
3. Ask for the folder's full path, with "Cancel, change nothing" as the last choice, unless $ARGUMENTS gave it. Tell them how to find it: on a Mac a synced Google Drive folder is under `~/Library/CloudStorage/`, such as `~/Library/CloudStorage/GoogleDrive-you@example.com/My Drive/Backups`, and dragging a folder from Finder into the terminal pastes its path. The folder must exist already; config-history never creates it. Check the path, then run `config-history folder scan "<path>" --json`. If it fails, show its output and ask for the path again, with "Cancel, change nothing" as the last choice.
4. Show what the scan found, one line per history: the computer's name (`computer_name`; for a `root` history say it was made by `claude-cfg init`), the number of versions, the date of the newest (`newest_timestamp`), and whether it is encrypted. Mark this computer's own (`this_computer`). If `empty_version_files` is more than 0, say that that many version files are not downloaded on this computer yet. If it found nothing, say so.
   - If it found histories of other computers, or a `root` history, and the user came to restore or `versions` in step 1 was 0, ask whether to restore settings from one of them. List each by name, then "Not now, just save here", then "Cancel, change nothing" as the last choice. Stop and wait for the answer. For a history, go to step 5; for "Not now", go to step 6.
   - If the user came to restore and there is nothing to restore from, say so and ask whether to save this computer's history in the folder instead, with "Cancel, change nothing" as the last choice. For yes, go to step 6.
   - Otherwise go to step 6.
5. Restore from the chosen history. Below, <history> is the `path` the scan printed for it and N is a version number, digits only.
   - If the history is encrypted, ask for the full path of their copy of the key file from the computer that saved it, such as a file saved from their password manager, with "Cancel, change nothing" as the last choice. Never ask for the key itself. Below, <key file> is that path, and every command gets `--key-file "<key file>"` at the end. An encrypted `root` history uses a passphrase, which this skill never takes: say that it can be restored with `claude-cfg restore` in a terminal, on a computer set up for that folder with `claude-cfg init`, and stop.
   - Run `config-history history --from "<history>"` to list its versions (`--limit 30` shows more). Choose the version as `/config-history:restore` does: use a number the user gave; match a description such as "yesterday" to one version, and ask when more than one could match; with neither, show the three to five newest (number, when, what changed) and ask which one they want, with "Cancel, change nothing" as the last choice. Stop and wait for the answer.
   - Preview with `config-history restore --dry-run --from "<history>" --point N`. If it says the versions are encrypted, ask for the key file's path as above and preview again. If it says "Wrong passphrase or corrupted snapshot", that key file does not belong to this history: say so and stop. If nothing would change, say so and go to step 6.
   - If more than one file would change, ask whether to restore everything or only some of the files, with "Cancel, change nothing" as the last choice, and wait for the answer. For only some, add one `--only "<path>"` per file or folder they chose and preview again.
   - Confirm in the conversation. This is required every time, even when the user named the version. Show the computer's name, the version's number, when it was saved, its label or what changed, and the files that will change, from the last dry run. Ask: "Restore this version now?" Then stop and wait for the answer, with "Cancel, change nothing" as the last choice. Go on only after a clear yes. A vague answer, another question, or no answer means no restore: say that nothing was changed and stop. Claude Code's permission prompt for the restore is a second check, never a replacement for this confirmation.
   - Restore with the same options as the last dry run, without `--dry-run`: `config-history restore --from "<history>" --point N`, plus the same `--only` and `--key-file` options. Never add `--exact` here.
   - Tell the user what was restored, and that they need to restart Claude Code so the restored settings load. `/config-history:undo` reverts this restore. Plugins listed in the restored settings may need installing again from `/plugin`, and they need to sign in again, since credentials are never saved. Then ask whether this computer should start saving its own history in this folder too, with "Cancel, change nothing" as the last choice. For yes, go to step 6.
6. Ask whether to encrypt the history in the folder, and recommend yes, in at most three short lines: config-history makes a random key and keeps it in a file on this computer only; keep a copy of that file in a password manager; without that file the history in the folder cannot be read. The choices:
   - If the scan showed an encrypted history of another computer and the user has its key file (such as the <key file> from step 5): "Use the same key as <computer name> (recommended)", so there is one file to keep. This uses `--key-file "<key file>"`; ask for the path if you do not have it yet.
   - "Encrypt with a new key", recommended when the choice above is not offered. This uses `--encrypt`. A key file this computer already has is used again.
   - "Do not encrypt". This uses `--no-encrypt`. If the user picks it, say once and plainly that anyone who can open the folder, including the sync provider and anyone who gets into the account, can read whatever is in their settings, keys included.
   - "Cancel, change nothing"
   Stop and wait for the answer.
7. Before changing anything, show a short summary:
   - the folder, and that this computer gets its own subfolder there
   - whether the history will be encrypted, and with which key file choice
   - that the computer's name and each version's date and label stay readable in the folder, even when encrypted
   - that the versions saved so far are copied there, and the current history stays where it is
   - when `setup` was "backend": that this replaces the backend set up with `claude-cfg init`, whose versions are not copied and stay where they are
   Ask: "Set this up now?" Then stop and wait for the answer, with "Cancel, change nothing" as the last choice. Go on only after a clear yes. A vague answer, another question, or no answer means nothing is set up: say that nothing was changed and stop. Claude Code's permission prompt is a second check, never a replacement for this confirmation.
8. Run `config-history folder use "<path>"` followed by exactly one of `--encrypt`, `--no-encrypt` or `--key-file "<key file>"`, as chosen in step 6. Add `--replace-backend` only when `setup` was "backend" and the user said yes in step 7. If the output says "Nothing was changed", tell the user it was already set up this way and stop. Otherwise report from the output:
   - where the history is saved now (the "History folder set" line)
   - how many versions were copied
   - where the key file is, when encrypted, and that they should keep a copy of it somewhere safe, such as a password manager
   - that automatic saving is on
   - that a synced folder uploads in the background, so they should let the sync app finish before shutting the computer down
9. To go back to the default folder: say that the history will be saved in the default local folder again, not encrypted, and that the versions in the chosen folder are copied back and also stay in that folder. Ask: "Go back to the default folder now?" Then stop and wait for the answer, with "Cancel, change nothing" as the last choice. Go on only after a clear yes; anything else means nothing is changed: say that nothing was changed and stop. Then run `config-history folder use-default` and report from its output.
   If it fails because the folder is not available (its output says to add `--no-copy`), explain: the versions in that folder cannot be copied back while it is missing; going back without copying them switches anyway, the versions stay in the folder, and this computer's history continues in the default folder from the versions saved there before. Ask: "Go back without copying the versions?" Then stop and wait for the answer, with "Cancel, change nothing" as the last choice. Only after a clear yes, run `config-history folder use-default --no-copy` and report from its output.

If a command fails, show its output and stop. Run no other commands.
