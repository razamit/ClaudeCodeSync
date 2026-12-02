# The history folder

The `config-history` plugin saves nothing until you set it up with `/config-history:setup`, which asks where to save. The plugin's own folder keeps the history of your Claude Code config on your machine, in `~/.claude-cfg/history/`, where it is lost with the machine. This page is about keeping it in a folder you choose instead, such as a Google Drive folder that gets backed up, and about using that folder to set up a new computer. Both go through the same skill.

- [Choose a folder](#choose-a-folder)
- [Encryption and the key file](#encryption-and-the-key-file)
- [Set up a new computer](#set-up-a-new-computer)
- [Partly encrypted histories](#partly-encrypted-histories)
- [Go back to the default folder](#go-back-to-the-default-folder)
- [After Migration Assistant, a backup restore or a disk clone](#after-migration-assistant-a-backup-restore-or-a-disk-clone)
- [What a synced folder can and cannot do](#what-a-synced-folder-can-and-cannot-do)

---

## Choose a folder

Type `/config-history:setup` and choose to save the history to a folder. Claude asks for the folder's full path:

- On a Mac, a Google Drive folder that syncs is under `~/Library/CloudStorage/`, such as `~/Library/CloudStorage/GoogleDrive-you@example.com/My Drive/Backups`. Dragging a folder from Finder into the terminal pastes its path.
- On Windows, Google Drive is a drive letter, such as `G:\My Drive\Backups`.

The folder must exist already. The tool never creates it, so a history never lands in an empty folder in the wrong place. A path that does not exist is refused with "Nothing was created".

Before anything changes, the skill shows what it will do and waits for your yes. Then:

- **Each computer gets its own subfolder**, named after the computer with a random suffix, such as `Backups/macbook-pro-3f9c1a/`. The versions saved so far are copied there, and the old history stays where it was. On a computer that was not set up yet, setup starts a new history and copies nothing. Versions an earlier setup left in `~/.claude-cfg/history/` are moved, whole, to a folder beside it, `~/.claude-cfg/history-earlier-<date>-<time>`, and the output says how many and where. A history there that cannot be read is moved the same way, and the output says it could not be read. Versions an earlier setup left in this computer's subfolder stay as they are, whatever encryption you choose now; that choice applies to new versions. Setup does not depend on being able to read them. Setup then saves right away: the first version of your settings, or a full copy of them after versions that were already there. Automatic saving is on.
- **This is backup and restore, not sync.** Computers do not follow each other. A change on your laptop is saved in the laptop's subfolder and reaches another computer only when you restore it there. No computer writes into another computer's subfolder.
- **Automatic saving keeps its setting.** If it was on, it stays on; if you had turned it off, it stays off and nothing is saved to the folder until you turn it on again. The last line of the output says which. Replacing a backend set up with `claude-cfg init` turns it on.
- **A copy of the old config is kept** beside the new one whenever the new config drops something the old one held: a replaced backend's settings, a saved passphrase, or a key file other than the tool's own. When the tool later needs a passphrase or key file to open versions left behind, such as on the way back to the default folder, it reads them back from all of these copies, newest first.
- **A switch that fails does not switch.** The configuration stays as it was, and nothing that was there is removed. What the failed attempt wrote is removed again where it can be: the version files it copied, a key file or computer id it made, and this computer's new subfolder once it is empty. Files that the sync app adds meanwhile are left alone. Some traces can stay: an `index.json` that was already there can gain a row, and an owner-only copy of the old config can stay beside the config. If a file the attempt wrote cannot be removed, for example because the sync app holds it, the message says where it is, and this computer keeps its id, and the key file those files are encrypted with, so the next try uses the same subfolder.

If you give the path of what looks like one computer's subfolder instead of the folder that holds them, setup saves nothing there and the message names the parent folder you probably meant. A folder looks like that when its name has the shape of a subfolder name and it holds a history, or when it has that shape and another computer's history sits beside it. `folder scan` still lists such a folder, as a history at its top, with a hint naming the parent folder, and the skill asks which of the two you meant.

**How this differs from `claude-cfg init`.** `init` sets up one history on a backend that several computers share, and leaves automatic saving off, because every computer saves into the same place. `setup` gives each computer its own history in a folder. Use `init` to keep machines in sync; use `setup` for a backup to restore from.

---

## Encryption and the key file

The skill offers encryption and recommends it.

- **The key file.** The tool makes a random key and keeps it in a key file on this computer, `~/.claude-cfg/history-folder.key`, readable only by you on macOS and Linux. On Windows it is protected by your user profile's permissions, and the tool does not check them. The key file is never written to the chosen folder and never shown in the conversation. Never type or paste a key into the chat: the skill only asks for the path of a key file.
- **A lost key file means that history cannot be read.** Nobody can recover it. Keep a copy somewhere safe, such as a password manager. The file is in a hidden folder. To reach it on a Mac, open Finder, choose Go, then Go to Folder, and paste the path the skill printed. On Windows, paste the path of the folder that holds it into the File Explorer address bar.
- **If this computer's key file goes missing**, nothing can be saved to the folder or read from it. Type `/config-history:setup`: it notices, does not offer a new key, and asks for the path of your copy.
- **What stays readable when encrypted.** The contents of each version are encrypted. The computer's subfolder name, the number of versions and their sizes, and each version's number, date and label are not. They are in the file names and in `index.json` in the subfolder, which also holds the full computer name. Keep secrets out of save labels.
- **Without encryption**, anyone who can open the folder can read your settings, including any API key in them. For a synced folder, that includes the sync provider and anyone who gets into the account.

---

## Set up a new computer

On the new computer, install the plugin and make sure the folder is synced there. If the history is encrypted, have your copy of the old computer's key file at hand as a file. If your password manager holds the key as text, save that text as a plain text file and give the skill that file's path. Then type `/config-history:setup new computer`.

1. Claude asks for the folder's path and lists the histories in it, one per computer, with the number of versions, the date of the newest and whether it is encrypted or partly encrypted. Folders that look like copies made by a sync conflict are left out, and Claude says how many.
2. Pick the computer to restore from. If its history is encrypted, Claude asks for the path of your copy of its key file. It never asks for the key itself. A key file that does not open that history is refused before you pick a version.
3. Pick a version, see what it would change, and choose all files or only some, as with `/config-history:restore`. Claude shows the version and the files and restores only after a clear yes. Files it replaces are backed up first, and `/config-history:undo` reverts the restore.
4. Claude then offers to have this computer save its own history in the same folder. The new computer does not need to be set up before the restore, and until it is set up it saves nothing. It can use the old computer's key file, so there is one file to keep. If this computer already has a key file of its own, it keeps that one, and you then have two key files to keep copies of.
5. Restart Claude Code so the restored settings load.

A restore does not bring your sign-in (credentials are never saved, so sign in again) or plugin caches (plugins listed in the restored settings may need installing again from `/plugin`). The full list is under [Never captured](README.md#never-captured). MCP servers come along only if the old computer saved them with MCP sync on, and only if MCP sync is on here too: a restore from another computer uses this computer's MCP setting.

A history at the top of the folder, made by `claude-cfg init`, is listed too. If it is encrypted, it uses a passphrase, which the skill never takes; restore it with the `claude-cfg` CLI in a terminal instead.

---

## Partly encrypted histories

A history can hold both encrypted versions and versions that are not encrypted, for example when encryption was turned on or off after some versions were saved. The skill then lists it as partly encrypted.

When the skill restores from another computer's history that holds encrypted versions, a version that is not encrypted is refused. Anyone who can write to a shared folder could add such a version, and nothing would show that it did not come from that computer. If you know that computer saved without encryption at some time, the skill asks you and, after a clear yes, restores it with `--allow-plain`. If you do not remember ever saving without encryption, cancel.

In the CLI, giving `--key-file` with `--from` refuses every version that is not encrypted unless `--allow-plain` is given, also in a history that holds no encrypted version.

---

## Go back to the default folder

Type `/config-history:setup` again and choose to go back to the default folder, which is the plugin's own folder. The history is then saved in `~/.claude-cfg/history/` again, not encrypted. The versions in the chosen folder are copied back and also stay in that folder. Automatic saving keeps its setting here too. In the CLI, `claude-cfg folder use-default` does the same, or sets the tool up in that folder on a computer that is not set up yet. Setting up there starts a new history: versions an earlier setup left in that folder are first moved, whole, to `~/.claude-cfg/history-earlier-<date>-<time>`, where `history --from` and `restore --from` still read them, and the first version is saved right away. If the setup fails after the move, they are put back. The skill never encrypts the plugin's own folder. The CLI does not encrypt it unless asked: it also takes `--encrypt`, `--no-encrypt` or `--key-file FILE`, and `--replace-backend` to replace a backend set up with `claude-cfg init`.

If the chosen folder is not there, its versions cannot be copied back, and the skill offers to go back without copying them. **That is only for a folder that is gone for good.** Once this computer saves a new version in the default folder, which automatic saving does by itself at the next session, it can no longer save to that same folder: the two histories then hold different versions with the same number. A later attempt is refused with "Nothing was copied and nothing was switched", and the way to a synced folder again is a different folder. Nothing is lost: the versions stay in the old folder, and the skill can still restore from them.

If the folder may come back, for example because the sync app is signed out or a disk is unplugged, cancel and fix that first.

---

## After Migration Assistant, a backup restore or a disk clone

Moving to a new computer often copies the tool's own folder, `~/.claude-cfg/`, along with everything else. Both computers would then save into the same subfolder, which is what per-computer subfolders exist to prevent. So the tool folder keeps a hash of the machine it was set up on (see [SECURITY.md](SECURITY.md)), and on a copy:

- Saving to the shared folder stops. The session start notice and a manual save say that the settings were copied from another computer and that setup must run again on this one. Nothing is saved and no old version is pruned in the meantime.
- Type `/config-history:setup`. It explains what happened and offers the same folder. This computer gets a new subfolder of its own, the versions saved so far are copied into it, and the other computer's subfolder is left alone.
- The original computer keeps saving as before.

The same happens once after an operating system reinstall that changes the machine identifier. Where no identifier can be read, the check is skipped (see [PORTABILITY.md](PORTABILITY.md)).

---

## What a synced folder can and cannot do

The tool writes to the folder on your disk, and the sync app uploads it.

- The upload happens in the background. No sync app promises to finish before the computer sleeps or shuts down, so the backup can be one version behind. After a change you care about, let the sync app finish before you shut down.
- A version saved on another computer may not be downloaded to this one yet. The tool says so ("not fully downloaded on this computer") instead of failing in a strange way. Making the folder available offline in the sync app avoids it.
- If the folder is not there when a session starts, for example because the sync app is not running or a disk is unplugged, nothing is saved, and a notice says so once a day. The folder is never created by the tool.
- If this computer cannot write to the folder, setup refuses it and nothing is switched.
