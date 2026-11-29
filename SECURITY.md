# Security Policy

## Supported versions

Only the latest released version of `claude-cfg` receives fixes. The `config-history` plugin is versioned together with it.

| Version         | Supported |
| --------------- | --------- |
| Latest release  | Yes       |
| Earlier         | No        |

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Email the maintainer at **razamit23@gmail.com** with:

- A description of the issue and its impact
- Steps to reproduce (or a proof of concept)
- The version of `claude-cfg` or the `config-history` plugin, and your environment

You can expect an initial response within 7 days. Once a fix is ready, a patch release will be published to PyPI and the advisory disclosed in the GitHub Security Advisories tab.

## Scope

In scope:
- Code execution, credential leakage, or path-traversal issues in `claude-cfg` itself
- Insecure handling of snapshots, configs, or backend credentials
- The `config-history` plugin's hooks, launcher scripts and environment build
- Weaknesses in the snapshot encryption (key derivation, cipher use, tampering)

Out of scope:
- Misuse of a backend you control (e.g. a public S3 bucket)
- Issues in upstream dependencies, including `cryptography`. Please report those upstream

## What snapshots contain

Snapshots hold the tracked files under `~/.claude/` (or `CLAUDE_CONFIG_DIR`), with machine paths replaced by portable tokens. `claude-cfg` does not scan or redact file contents.

Never captured, even inside a tracked folder: `.credentials.json`, `.DS_Store`, `Thumbs.db`, `*.log` files, the top-level folders `projects/`, `todos/`, `statsig/`, `shell-snapshots/`, `ide/` and `logs/`, any `.git`, `node_modules` or `__pycache__` folder, `skills/synced/` and `skills/.trash/`, and everything under `plugins/` except `plugins/installed_plugins.json` and `plugins/known_marketplaces.json`. That keeps each plugin's data folder (`plugins/data/<id>/`, where this plugin's private environment lives) out of snapshots, and a restore never writes or deletes there.

That list keeps the Claude login file and machine state out. It does not make a snapshot safe to share. Files such as `settings.json` can hold API keys and tokens, and they are captured as they are.

## The config-history plugin

The plugin runs code on your machine at every Claude Code session start and end, so this is what it does and does not do. The README has the same account in plain words under [What the plugin runs](README.md#what-the-plugin-runs).

- **Two hooks.** `hooks/hooks.json` defines a SessionStart hook (15 second timeout, fresh starts only) and a SessionEnd hook (30 second timeout). Each runs `scripts/config-history-hook.sh`, a POSIX `sh` script that finds a Python 3.9 or later and runs the plugin's bootstrap script with `-B -E -s`, so `PYTHONPATH` and user site packages are ignored. It always exits 0. The plugin does not edit `settings.json`.
- **A private environment.** On the first session, and again after a plugin update, a background process copies the plugin folder to a temporary folder in the plugin's data folder, creates a new virtual environment there beside the one in use, installs the package from the copy with `pip` (or `uv` when it is on `PATH`) and deletes the copy. Nothing goes into the global Python packages. This step downloads `typer`, `rich` and `cryptography`, and their dependencies, from PyPI (`pypi.org` and `files.pythonhosted.org`, declared under `network.hosts` in `plugin.json`). Their versions are pinned exactly in `scripts/plugin-constraints.txt`, updated with each release, so a new release on PyPI does not reach the environment until the pins change. There is no hash pinning, so a replaced file for a pinned version would still be accepted, and the build tools (`setuptools`, `wheel`) are not pinned. The environment in use keeps running until the new one has installed; a failed build is deleted and retried with a growing delay (1 hour, doubling up to 24 hours). The step's output goes to `install.log` in the data folder.
- **What it reads and writes.** It reads the tracked files under `~/.claude` (see "What snapshots contain" below). It writes versions to `~/.claude-cfg/history/`, plus `config.json`, `state.json`, `autosave.lock`, `machine-fingerprint`, a `plugin-python` pointer file and restore backups under `~/.claude-cfg/`, and its environment and install log to the plugin's data folder. Apart from the plugin's data folder, it writes into `~/.claude` only when you restore a version. If you chose a history folder with `/config-history:setup`, versions go to this computer's subfolder of that folder instead, and the tool also writes `computer-id` and, with encryption, `history-folder.key` under `~/.claude-cfg/`.
- **A local history that is not encrypted by default.** Each version is a zip that holds copies of `settings.json` and the other tracked files, as they are. If `settings.json` holds an API key or a token, copies of it are in the history, and the plugin does not scan or redact them. On POSIX systems the folders are created `0700` and the files `0600`, so only your user can read them; Windows relies on per-user profile ACLs. A folder that existed beforehand keeps its mode. Anyone who can read your home folder as you, or a backup of it, can read the history. Turn auto-save off if that is not acceptable (see below), and delete `~/.claude-cfg/history/` to remove what was saved.
- **A history folder you choose.** `/config-history:setup` can save each computer's history in its own subfolder of a folder you choose, such as one a sync app uploads. The folder must exist; the tool never creates it, and refuses a folder inside `~/.claude` or `~/.claude-cfg`, or one that contains `~/.claude-cfg`, so the key file and settings are never synced. Without encryption, the provider of a synced folder, and anyone who gets into that account, can read the history, including any key in `settings.json`. See "A key file for a chosen folder" under Encryption.
- **A machine fingerprint.** `~/.claude-cfg/machine-fingerprint` holds a SHA-256 hash of a fixed label followed by this machine's identifier: `IOPlatformUUID` on macOS (read with `/usr/sbin/ioreg`), `/etc/machine-id` (or `/var/lib/dbus/machine-id`) on Linux, and `MachineGuid` from the registry on Windows. The identifier itself is never written, printed or logged, and the hash stays in the tool's folder, never in the chosen folder or in a version. It lets the tool notice that its folder was copied to another computer (Migration Assistant, a backup restore, a disk clone), and then it stops saving to a chosen folder until setup runs again there, so two computers never write into one subfolder. Where no identifier can be read, there is no check.
- **No network use, except the build and a backend you set up.** After the environment is built, the hooks make no network calls unless you ran `claude-cfg init` and chose a remote backend. A chosen folder is written on the local disk; any upload is done by your sync app, not by the tool. Then session start checks that backend for a newer snapshot (3 second limit), and auto-save, if you enable it, uploads to it. Protect that backend as described under Encryption.
- **The skills.** There are four. `/config-history:restore`, `/config-history:undo` and `/config-history:setup` set `disable-model-invocation`, so they run only when you type them. `/config-history:setup` pre-approves only `folder show` and `folder show --json`, exactly as written, which read the current setup and change nothing. Everything else it runs, including the scan of a folder you name, goes through the permission prompt, and it shows a summary and waits for a clear yes in the conversation before it changes where the history is saved or restores anything. It never asks for, accepts or repeats a key or a passphrase, takes only the path of a key file, and never reads that file's contents. `/config-history:restore` pre-approves `history`, `diff` and the dry run of a restore (`restore --dry-run --point *`, with `--dry-run` first so no `--only` value can swallow it), so the real restore goes through Claude Code's permission prompt. That prompt is a second check: before the real restore the skill always shows the chosen version and the files that will change and waits for a clear yes in the conversation, so a restore still needs your confirmation when permission prompts are off. `/config-history:undo` pre-approves nothing, so it asks too. `/config-history:history` is the one skill Claude may start by itself, when you ask what changed in your config. It pre-approves `history`, `list`, `diff`, `status` and `save` as exact commands with no wildcard, so anything with arguments (a save label, `--limit`, `--point`) goes through the permission prompt. None of them changes or deletes a file in `~/.claude`, and `save` only adds a version to the history. It never restores. The `config-history` command on Claude's shell is the same tool as `claude-cfg`.
- **Turning it off.** `config-history config autosave --disable` stops saving. Disable or uninstall the plugin to stop the hooks. Uninstalling does not delete `~/.claude-cfg/` or the plugin's data folder; delete them yourself.

If you want an encrypted history, choose a folder with `/config-history:setup` and say yes to encryption (the folder can be any folder, not only a synced one), or use the CLI: `claude-cfg config encrypt` turns encryption on for new versions. With `config encrypt`, auto-save then needs the passphrase without a prompt, from `CLAUDE_CFG_PASSPHRASE` or a saved passphrase, and skips a save when neither is available. Session start then shows a notice that says so.

## Encryption

Snapshots can be encrypted with a passphrase before upload: scrypt (N=2^15, r=8, p=1) derives a 256-bit key and AES-256-GCM encrypts the whole snapshot zip, manifest included. Each snapshot gets a fresh random salt and nonce. The envelope is the magic bytes `CCFGENC2`, then the scrypt parameters (log2 N, r, p, one byte each), the 16-byte salt, the 12-byte nonce and the ciphertext. The whole header is authenticated as associated data, and before deriving a key a reader refuses any scrypt parameters other than N from 2^14 to 2^18 with r=8 and p=1, so a hostile object costs at most about 256 MiB to open. After decrypting, the manifest's snapshot id must match the id in the object key, so a swapped or rolled-back object is refused. A machine with encryption on refuses plain snapshots unless `--allow-plain` is passed, and an object named `.zip.enc` without the envelope is always refused. `init` offers encryption and defaults to yes. Existing setups use `claude-cfg config encrypt`. Encryption is recommended for every backend.

What it does not cover:

- **Metadata on the backend.** Object names carry the snapshot id, the timestamp and a slug of the push message (its first six words). `index.json`, a cache that stays unencrypted, lists each snapshot's id, timestamp, full message, machine name and object key. Object sizes and the number of snapshots are visible too. Keep push messages free of secrets.
- **Old snapshots.** Turning encryption on affects future pushes only. Plain snapshots already on the backend stay plain until you remove them with your backend's own tools.
- **Local files.** The backups in `~/.claude-cfg/backups/` are plain copies of files a pull replaced, and the plugin's default history in `~/.claude-cfg/history/` is not encrypted.
- **Metadata in a chosen folder.** Each computer's subfolder is named after the computer (its cleaned machine name and a random suffix), and its `index.json` lists each version's number, date, label and machine name. Neither is encrypted, and file names and sizes are visible too.
- **A lost passphrase or key file.** There is no recovery.

**A key file for a chosen folder.** When `folder use --encrypt` (or `/config-history:setup` with encryption) sets up a chosen folder, the tool generates a random 32-byte key and writes it to `~/.claude-cfg/history-folder.key` (in `CLAUDE_CFG_HOME` when that is set). On macOS and Linux the file is created owner-only (0600) and the setup stops, with nothing changed, if it cannot be; a key file that other accounts can read is made owner-only before it is used, or refused when that fails. On Windows its access is not checked at all: the key is protected only by the permissions of your user profile, so keep `CLAUDE_CFG_HOME`, if you set it, inside the profile. Its text is used as the passphrase of the same scrypt and AES-256-GCM envelope, so there is one cipher path. The key is never written into the chosen folder, never printed, logged, put in an error message or passed as an argument or environment variable; errors name the file, never its contents. A key file given with `--key-file` (a copy from another computer) is refused when it lies inside the chosen folder, and is copied into the tool's folder. The config stores the key file's path and a verifier, never the key. A second computer needs a copy of the file, so keep one in a password manager; a lost file means that history cannot be read. Anyone who can read the key file and the folder can open that history.

When the config names a key file in `encryption.key_file`, the key is read from that file and the `CLAUDE_CFG_PASSPHRASE` environment variable is ignored (a key file that is named but cannot be read is an error, never a prompt). Otherwise the passphrase is read from the `CLAUDE_CFG_PASSPHRASE` environment variable, then from `encryption.passphrase` in the config file, then from a hidden prompt when running in a terminal. If you choose to save it during setup, it is stored in plain text in `~/.claude-cfg/config.json`. That file is `chmod 600` on POSIX systems and relies on per-user profile ACLs on Windows. Anyone who can read it and your backend can open your snapshots. Do not save the passphrase if that is not acceptable, and use the environment variable or the prompt instead. `config show` masks it. `init` and `config encrypt` also store `encryption.passphrase_verifier`, a salted scrypt hash under its own label, at the same scrypt cost as a snapshot, that cannot decrypt a snapshot. Push checks the passphrase against it whatever its source (prompt, environment or config), so a typo cannot produce a snapshot nobody can open. Before a verifier is stored, by `init`, `config encrypt` or a push on a machine without one, the passphrase must open the newest encrypted snapshot on the backend, if there is one. A pull that decrypts a snapshot on a machine without a verifier stores one.

## MCP servers

MCP server sync is off by default. When enabled, user-scope servers from `.claude.json` are stored in the snapshot as `_external/mcp-servers.json`. `claude-cfg` does not strip `env` values or headers, and definitions often hold API tokens, so with encryption off they sit in plain text on the backend. Enabling the sync without encryption asks for an explicit confirmation. `claude-cfg` only reads `.claude.json`. Changes are made through `claude mcp add-json` and `claude mcp remove`, with the definition passed on standard input so it never appears in a process argument list or an error message. A pull backup that records MCP changes holds the previous definitions, so its manifest is written owner-only.

## Restore safety

A restore checks every destination before writing and refuses zip entries that are absolute or climb out of the Claude folder (zip slip). `pull --exact` never deletes excluded files, files outside the tracked paths, or files that resolve outside the Claude folder, and it deletes only inside roots that both the snapshot and the local config track. Paths are compared after Unicode NFC, case folding and stripping trailing dots and spaces, so a name such as `.Credentials.json` is excluded on every platform. Files behind a symlink that leaves the Claude folder are left untouched. `undo` refuses to run against a different Claude folder than the pull used.

Errors print as one line without a traceback, and no Typer app shows local variables, so a config, token or passphrase cannot leak into terminal output. `CLAUDE_CFG_DEBUG=1` prints a plain traceback without locals. Config, state and backup manifests are created owner-only (0600) from the start, and backup folders are 0700.

## Known limitations users should be aware of

- **The plugin's local history is plain zips in an owner-only folder.** It holds copies of `settings.json` as they are, with any key in it. Auto-save keeps the newest 50 automatic versions, so a secret you later remove from `settings.json` stays in older versions until they are pruned or you delete `~/.claude-cfg/history/`.
- **Without encryption, snapshots are plain zips.** Tracked files (including `settings.json`) are readable by anyone who can read the backend. Turn encryption on, or use a private backend.
- **A synced folder without encryption is readable by its provider.** A history in a chosen folder that a sync app uploads can be read by the sync provider and by anyone who gets into that account. `/config-history:setup` recommends encryption and says this when you decline it.
- **A Gist is secret, not private.** Gists that `claude-cfg` creates are not public, but anyone with the URL can open one.
- **Credentials are stored in plaintext** in `~/.claude-cfg/config.json`, including the encryption passphrase if you chose to save it. On POSIX systems the file is created with mode 600; on Windows it relies on per-user profile ACLs.
- **The sync state file** `~/.claude-cfg/state.json` records which snapshot you last synced and a hash of each tracked file. It is written owner-only on POSIX.
- **The SFTP backend uses trust-on-first-use** for host keys (`AutoAddPolicy`). The first connection to a host could be MITM'd on a hostile network. Use only with hosts you control on trusted networks.
- **Version 0.2 clients cannot read encrypted snapshots or schema v4.** They refuse v4 snapshots with an upgrade message. Upgrade every machine before pushing from the new version.
