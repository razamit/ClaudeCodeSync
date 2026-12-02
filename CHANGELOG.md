# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-02

### Added
- The `config-history` Claude Code plugin (version 0.3.0). Install it with
  `claude plugin marketplace add razamit/config-history` and
  `claude plugin install config-history@config-history`, then type
  `/config-history:setup` once and choose where to save. On the first session
  it builds a private Python environment in the plugin's data folder, in the
  background, using the Python already on the machine (3.9 or later), and
  shows one line. Nothing is added to the global Python packages. The build
  downloads the tool's dependencies from PyPI.
- Auto-save. Once the tool is set up, at session start and end, the plugin's
  hooks save a new version when tracked config files changed since the last one, and keep the newest 50
  automatic versions (`config autosave --keep` changes that). Versions saved by
  hand are never deleted. It saves nothing, and prunes nothing, when the chosen
  history folder is missing or when the settings were copied from another
  computer; session start says so once a day. Session start shows one line, for example
  "config-history: saved version 2 (2 files changed: settings.json,
  skills/demo/SKILL.md). To go back, type /config-history:restore". The
  line uses `systemMessage`, so it does not enter Claude's context. A save
  with no record of the last saved version, into a history that already holds
  versions, is called "a full copy of your settings", not the first version.
- Nothing is saved until you set the tool up. `/config-history:setup` asks
  where to save: the plugin's own folder on this computer
  (`~/.claude-cfg/history`, owner-only, not encrypted, with the default tracked
  list, no MCP sync and auto-save on), or a folder you choose. In a terminal,
  `claude-cfg folder use-default` and `claude-cfg folder use FOLDER` do the
  same, and `claude-cfg init` picks a backend and leaves auto-save off.
  Setup saves the first version right away; if that save fails, setup still
  stands and the next session start saves it. A setup after the config was
  deleted is a fresh start that never opens what an earlier setup left, so no
  old key, passphrase or damaged file can block it. Whichever folder you
  choose, setup moves the earlier versions in `~/.claude-cfg/history` to
  `~/.claude-cfg/history-earlier-<date>-<time>` first, and puts them back if
  the setup fails. A history there that cannot be read is moved the same
  way, and `folder show` says it is there. Versions already in this
  computer's subfolder of the chosen folder are kept as they are, and setup
  then saves a full copy of your settings after them; setup does not depend
  on being able to read them. The setup report is printed before that save,
  so an interrupted save still shows where the earlier versions went and
  where a new key file is. The
  plugin's own folder is never encrypted by the setup skill. Before
  setup the session hooks save nothing and prune nothing, and session start says
  once a day, in one line, that the tool is installed but not set up and names
  `/config-history:setup`. Commands that need a history say the same and change
  nothing. `folder show`, `folder scan`, `history --from`, `diff --from`,
  `restore --from` (with or without `--dry-run`) and `undo` work before setup
  and write no config, so a new computer can be restored from a folder first.
  `folder show --json` reports `setup` as "none" then. `/config-history:setup`
  and `claude-cfg folder use` move the history to a folder of your choice later
  without replacing the rest of the config. (2026-12-02)
- Four plugin skills, and a `config-history` command on the `PATH` of
  Claude's shell while the plugin is enabled. `/config-history:restore`, typed
  with no arguments, is the one command to remember: it lists recent versions
  in plain words, takes a number or a description such as "yesterday", shows
  what would change, offers to restore only some files, offers "Cancel, restore nothing" on every question, and says to restart
  Claude Code and that `/config-history:undo` reverts it. Before a real restore
  it always shows the chosen version and the files that will change, and
  waits for a clear yes in the conversation; Claude Code's permission prompt
  is a second check, not the confirmation. `/config-history:undo`
  reverts only the most recent restore and never goes further back unless you
  ask in so many words and confirm. Restore, undo and `/config-history:setup`
  run only when typed. `/config-history:history`
  answers plain questions such as "what changed in my settings?" and can save a
  labelled version; it is the one skill Claude may start by itself, and it
  never restores.
- `claude-cfg pull --only PATH` (and `restore --only`), repeatable, restores
  only a file or a folder of a snapshot. The plan, dry run, backup and `undo`
  cover only those files. It refuses `--exact`, unsafe paths, a value that
  starts with `-` (so `--only --dry-run` cannot turn a dry run into a real
  restore; write `./-name` for such a file) and a path that matches nothing
  (naming the closest matches), never restores MCP servers,
  and leaves the sync state alone, so the next save records the mixed state
  as a new version.
- `claude-cfg history` as an alias of `list`, and `list --limit N`. In local
  wording the list has three columns, Version, When and What changed, shows 10
  versions by default and says how many older ones exist.
- `claude-cfg autosave`, `claude-cfg config autosave [--enable|--disable]
  [--keep N]` and `claude-cfg session-hook start|end`.
- `save` and `restore` as aliases of `push` and `pull`.
- Python 3.9 support. CI now covers Python 3.9 to 3.13.
- `CLAUDE_CFG_HOME` sets the folder for the tool's own files instead of
  `~/.claude-cfg` (absolute paths only). `CLAUDE_CFG_PROGRAM_NAME` sets the
  command name that hints and notices print, so the plugin shows
  `config-history`.
- Snapshot encryption. Snapshots can be encrypted on the client with a
  passphrase (scrypt key derivation, AES-256-GCM, a fresh salt and nonce per
  snapshot). Encrypted objects end in `.zip.enc`. `init` offers it and
  defaults to yes. Existing setups turn it on with `claude-cfg config encrypt`.
  The passphrase comes from the key file named by `encryption.key_file` when
  there is one (then `CLAUDE_CFG_PASSPHRASE` is ignored), else from
  `CLAUDE_CFG_PASSPHRASE`, then the saved `encryption.passphrase` config value,
  then a hidden prompt (terminal only).
  Any machine can read both plain and encrypted snapshots, because encryption
  is detected from the file itself. An unencrypted push prints a one-line note.
- `claude-cfg pull --dry-run`, `claude-cfg diff` and `claude-cfg pull --exact`.
  `--exact` deletes tracked local files that the snapshot does not have, asks
  first and takes `--yes` to skip the question. Without a terminal it refuses
  unless `--yes` is given.
- `claude-cfg undo [--force] [--files-only] [--earlier]` reverts the most
  recent pull. If that one was already undone it changes nothing and names the
  newest earlier pull that still has something to undo; `--earlier` reverts
  that one, so an older restore you kept is never reverted by accident. It
  stops if files changed after the pull, unless `--force` is given. When the pull changed MCP servers and they cannot be
  put back here, it refuses unless `--files-only` is given, which leaves the
  MCP part pending for a later `undo`.
- `claude-cfg status [--offline] [--all]` shows local changes since the last
  push or pull, whether the backend has a newer snapshot, and a suggested next
  step. The last sync is recorded in `~/.claude-cfg/state.json`.
- `claude-cfg list --keys` and `claude-cfg pull --key` / `diff --key` select a
  snapshot by its exact object key. `--all` lists every file instead of the
  first 20 per group.
- `claude-cfg config track-defaults` adds default tracked entries that an
  older saved list is missing. `push` hints when such entries exist on disk.
- Opt-in sync of user-scope MCP servers: `claude-cfg config mcp --enable`.
  Servers are read from `.claude.json` and restored with
  `claude mcp add-json`, never by editing that file. The `claude` CLI must be
  on `PATH` at restore, version 2.1.327 or later. `init` asks about it.
- Claude Code integration: `claude-cfg integrate install|remove|status` adds
  the session hooks (see Changed) and a `/cfg-push` skill. The notice uses the
  hook's `systemMessage` field, so it does not enter Claude's context.
- `backups.keep` config value (default 10) sets how many pull backups are kept.
- `CLAUDE_CONFIG_DIR` is honored when it is an absolute path.
- Default tracked entries now include `keybindings.json`, `themes/`, `rules/`,
  `output-styles/` and `workflows/`.
- `list` shows whether each snapshot is encrypted.
- Every storage backend implements `delete`, used to clean up after a lost
  push race.
- `pull --allow-plain` and `diff --allow-plain` accept a plain snapshot on a
  machine with encryption on. Without it such a snapshot is refused. With
  `--from`, they also accept a plain version in another history that holds
  encrypted versions, whatever this computer's setting.
- A passphrase verifier in the config, written by `init` and
  `config encrypt`. Push checks the passphrase against it whatever its source.
  Before a verifier is stored, by setup or by a push on a machine without one,
  the passphrase must open the newest encrypted snapshot on the backend. A
  pull that decrypts a snapshot stores a missing verifier.
- `CLAUDE_CFG_DEBUG=1` shows a traceback (without local values) on errors.
- A pull reports files left untouched because they are symlinks out of the
  Claude folder or onto a place that is never captured or restored, or because
  no tracked list of this computer or of the version lets them through, each
  with its reason, and says when the snapshot removed the session hook.
- `/config-history:setup` chooses where the history is saved. Type it and give
  the full path of a folder that already exists, such as a Google Drive folder
  that gets backed up. Each computer then keeps its own history in its own
  subfolder there, named after the computer plus six random characters. The
  versions saved so far are copied over and the old history stays where it
  was. The folder is never created, and a folder inside `~/.claude` or
  `~/.claude-cfg`, or one that holds `~/.claude-cfg`, is refused. Automatic
  saving keeps the setting it had. Claude shows a summary and waits for a clear
  yes before anything changes, every question offers "Cancel, change nothing",
  and the skill runs only when typed. Only `folder show` runs without a
  permission prompt. The commands behind it work on their own:
  `claude-cfg folder show` and `folder scan FOLDER` (both read only, both with
  `--json`; when the scanned folder looks like one computer's history, the scan
  says to scan its parent folder instead), `folder use FOLDER` and `folder use-default`. The details are in
  the new `HISTORY-FOLDER.md`. (2026-11-30)
- Encryption for a chosen folder. Setup offers it and recommends it. The tool
  makes a random key and keeps it in `~/.claude-cfg/history-folder.key`, which
  is owner-only on macOS and Linux (Windows relies on the profile's
  permissions; the tool does not check it there). The key is never written to
  the chosen folder, never printed and never typed into the conversation: the
  skill takes only the path of a key file. `folder use` needs exactly one of
  `--encrypt`, `--no-encrypt` or `--key-file FILE`. A lost key file means that
  history cannot be read, so setup says to keep a copy in a password manager.
  Each version's number, date and label, and the computer's subfolder name,
  stay readable. Without encryption the sync provider can read the history,
  including any key in `settings.json`, and setup says so. (2026-11-30)
- Setting up a new computer from another computer's history.
  `/config-history:setup new computer` lists the histories in the folder (one
  per computer, with the number of versions, the date of the newest and whether
  it is encrypted), asks for the path of a copy of the key file when one is
  needed, shows the version and the files it would change, and restores only
  after a clear yes. Replaced files are backed up first and
  `/config-history:undo` reverts it. Claude then offers to have this computer
  save its own history in the same folder, with the same key file. Sign-in and
  plugin caches do not come along. (2026-11-30)
- `history`, `diff` and `restore` take `--from FOLDER` to read another history
  instead of this computer's own (a path that `folder scan` lists, such as
  another computer's subfolder), and `--key-file FILE` for a copy of that
  history's key file. That history is never written to and the sync state is
  left alone, so the next save records the result as this computer's next
  version. A version that is not encrypted is refused when the same history
  holds encrypted versions, unless `--allow-plain` is given, because anyone who
  can write to a shared folder could add one. (2026-11-30)
- `folder use-default` sets the tool up in the default folder,
  `~/.claude-cfg/history/`, on a computer that is not set up yet. After that it
  goes back to the default folder and copies the versions back. They also stay in the chosen folder. It is not
  encrypted unless you ask for encryption, and it changes nothing when this
  computer already saves there. When the chosen folder is missing it refuses
  and names `--no-copy`, which switches without copying. That is for a folder
  that is gone for good: once this computer saves a new version in the default
  folder, it cannot save to that old folder again, because the two histories
  would hold different versions with the same number. It says "Nothing was
  copied and nothing was switched" and the way on is a different folder. The
  old versions stay readable with `--from`. (2026-11-30)
- A folder switch that fails removes nothing that was already there and does
  not switch the config. What the attempt wrote is removed where it can be: the
  version files it copied, a key file or computer id it made, and this
  computer's new subfolder when it made it and it is empty again. The error
  names anything left behind. It never deletes a folder recursively, so files
  a sync app added meanwhile stay. A switch that drops a saved passphrase,
  another key file or the settings of a replaced `init` backend first keeps an
  owner-only copy of the old config beside the config (named
  `config.before-history-folder`, with a time added to a later copy). The way
  back reads the keys that open the versions left behind from all of these
  copies, newest first, from `CLAUDE_CFG_PASSPHRASE` and from the key file,
  never writing the variable's value to a config. A switch that would leave an encrypted version already in
  the target unreadable is refused. (2026-11-30)
- Copied settings are caught. When `~/.claude-cfg` is copied to another
  computer (Migration Assistant, a backup restore, a disk clone) and the
  history is in a chosen folder, both computers would save into one subfolder.
  The tool now keeps a hash of the machine's identifier (`IOPlatformUUID` on
  macOS, `/etc/machine-id` on Linux, `MachineGuid` on Windows; the identifier
  itself is never stored). On a copy, saving stops, manual and automatic, and
  no old version is pruned, until `/config-history:setup` runs again on that
  computer. Session start says so once a day, also with automatic saving off,
  and `folder show` says it too (`copied_from_another_computer` in `--json`).
  Setup then gives the computer a new subfolder, copies the versions saved so
  far into it and leaves the other computer's subfolder alone. The default
  folder and a backend set up with `init` are not checked, and where no
  identifier can be read there is no check. (2026-11-30)
- A chosen folder that is not there at session start (a sync app that is not
  running, a disk that is unplugged) is never created again. With automatic
  saving on, nothing is saved and one notice says so, at most once a day.
  (2026-11-30)
- `undo` and a restore finish when a file will not cooperate, and say which.
  A created file that cannot be removed, or a put-back file whose permissions
  cannot be set, is named. A saved file that cannot be written back is named,
  the backup stays open and the sync state waits, so running `undo` again
  finishes the job without counting what the first run put back as your edits.
  A failing permission change no longer stops a restore, and a file or folder
  the system will not remove is reported instead of raising an error.
  (2026-11-30)
- The plugin repairs its own environment. When the environment in use stops
  starting, for example after the Python it was built from was replaced, the
  next session start rebuilds it in the background and says so, at most once a
  day, with the same back-off as a failed update. A start that was killed,
  terminated, interrupted by Ctrl+C or a closed terminal (Ctrl+C on Windows),
  or that ran out of time, is not taken as a broken environment, so it
  rebuilds nothing. A rebuild whose first run of the start hook fails is
  recorded as a failed install, so retries back off instead of running at every session. A healthy
  start clears an old install failure, so the next update shows the update
  notice. (2026-11-30)
- A backend set up with `claude-cfg init` that needs a library the plugin does
  not include (`s3`, `r2`, `gist`, `sftp`) now says so. The plugin keeps a
  local history only, so session start no longer suggests a save that would
  fail, and the message names the `claude-cfg` command line tool and the pip
  extra to install. (2026-11-30)

### Changed
- Under `plugins/`, only `installed_plugins.json` and `known_marketplaces.json`
  are captured, restored or deleted. Everything else there (caches, the
  catalog, the blocklist, `store/` and each plugin's `plugins/data/<id>/`
  folder, which holds this plugin's own environment) is excluded.
  `known_marketplaces.json` changes on its own, so a change to it alone no
  longer triggers an automatic save or a notice, and it is left out of the
  file list in those messages. `status` still lists it. A restore, its preview
  and `diff` also treat it as matching when only its `lastUpdated` values
  differ, so it is not listed and not overwritten; a real change, such as a
  marketplace added or removed, is restored as usual.
- Plugin updates build the new environment beside the one in use and switch
  only after a successful install and a check that the new environment can
  start the tool, so the old environment keeps saving
  meanwhile. A failed install is retried after 1 hour, doubling up to
  24 hours, and reported at most once a day.
- The plugin installs its dependencies with the exact versions in
  `scripts/plugin-constraints.txt`, maintained with each release, and
  `plugin.json` declares the package index hosts under `network.hosts`.
  `typer[all]` became `typer`, since the `all` extra no longer exists.
- `/config-history:restore` pre-approves only `history`, `diff` and the dry
  run with `--dry-run` first (`restore --dry-run --point *`), and
  `/config-history:undo` pre-approves nothing, so a real restore or undo goes
  through Claude Code's permission prompt. `/config-history:history`
  pre-approves only its five commands exactly as written, with no wildcard,
  so `--limit`, `--point` or a save label asks for permission first. Its
  description is scoped to Claude Code's own config in `~/.claude`. It
  passes a save label after `--`, so a label starting with `-` works.
- Under the `config-history` name, a hint names a slash command the user can
  type (`/config-history:restore`, `/config-history:undo`,
  `/config-history:history`) when one does the job, instead of a shell command
  that only Claude's shell has. A command no slash command covers is worded as
  something to ask Claude, such as "Ask Claude to turn it on (it runs
  `config-history config autosave --enable`)". A command that asks a question
  at a terminal (`config encrypt`, a save that prompts for the passphrase,
  `config mcp --enable`) names `claude-cfg ...` "in a terminal", since Claude's
  shell cannot answer the prompt. `status` suggests asking Claude to save a
  version. Under `claude-cfg` the hints are unchanged.
- The "not encrypted" notice after a save no longer shows for the automatic
  local history, including a folder chosen with `/config-history:setup`, which
  tells you at setup time instead. It still shows for a backend set
  up with `init`.
- A partial restore that changed nothing no longer says that the next save
  records the mix as a new version.
- Times are shown in the machine's time zone with a relative phrase, such as
  "2 hours ago (today 18:11)", "yesterday 09:30" or "3 days ago (Sun 22 Nov
  14:05)", in `list`, `status`, `diff`, restore and undo output. They are
  still stored in UTC. A time whose local value falls outside the calendar
  (year 1 or 9999) is shown in UTC instead of failing the command.
- The GitHub repository was renamed from `claude-cfg` to `razamit/config-history`.
  The PyPI package and the command keep the name `claude-cfg`.
- With the local history or under the `config-history` name, messages say
  `save` and `restore` and "version N" instead of `push`, `pull` and
  "snapshot #N", and `status` says "Last saved: version N" without a remote
  line. The sign-in reminder after a restore shows only for a snapshot taken
  on another machine.
- Session start budgets now nest inside the 15 second hook timeout: the
  remote check gets 3 seconds and the auto-save 6.
- `claude-cfg integrate install` now adds a SessionStart hook
  (`claude-cfg session-hook start`) and a SessionEnd hook
  (`claude-cfg session-hook end`), and replaces the older
  `claude-cfg status --hook` entry. The hooks auto-save when auto-save is on
  and still print a notice when the backend has a newer snapshot. Do not use
  `integrate` and the plugin together, since each installs session hooks.
- Auto-save is on once setup has chosen a folder, the plugin's own or one you
  choose, and off for a backend chosen with `init`. With a backend, auto-save waits while the backend has a snapshot
  newer than this machine's last sync. In a folder chosen with
  `/config-history:setup`, automatic saving keeps the setting it had (on by
  default); replacing an `init` backend with `folder use --replace-backend`
  turns it on.
- Snapshot `schema_version` bumped to **4** (adds the tracked list and file
  hashes). Version 0.2 clients refuse v4 snapshots and cannot read encrypted
  ones, so upgrade every machine before the first push from the new version.
- Snapshot object keys end in a random 6-character hex suffix, such as
  `001_20260507T101530_initial-setup_a3f9c1.zip`. Keys without a suffix still
  read fine.
- The objects under `snapshots/` are now the source of truth for which
  snapshots exist. `index.json` is only a cache of each snapshot's message and
  machine, and is rebuilt when it is missing or stale.
- A pull backs up only the files it overwrites or deletes, under
  `~/.claude-cfg/backups/<UTC time>/files/` with a `backup-manifest.json`. It
  writes no backup when nothing changes, and keeps the newest `backups.keep`
  backups. Backups made by 0.2 count toward that limit but cannot be undone.
- `cryptography` is now a runtime dependency.
- The restore path is split into small modules (plan, writer, backup manager,
  undo manager, snapshot store). The `claude_cfg.cli` module is now a package.
- `config show` and `config set` also mask `passphrase` values.
- A file that a tracked file refers to joins a version only when it is a
  script, a Markdown file, or a file in a top-level `hooks/`, `scripts/` or
  `bin/` folder. A script is a file with a script extension (`.sh`, `.py`,
  `.js` and others) or a first line that starts with `#!`, also after a byte
  order mark. The execute bit decides nothing, on save and on restore. Paths
  inside the `permissions` section of a settings file are never followed. In a
  settings file, a path a command writes to (after `>`, `>>`, `>|`, `>&`, `&>`,
  `&>>` or `tee`) is not followed either, so a hook's own log is not saved just
  because the hook command names it. In Markdown a `>` decides nothing, so a
  template that `CLAUDE.md` names after a quote mark or an arrow is still
  saved. To save any other file, add it to the `tracked` list. 0.2.0 added any
  file a tracked file named. (2026-11-30)
- A restore writes a file only when this computer's tracked list covers it, it
  is under a default tracked entry, it is inside a folder the version's own
  tracked list names (so a new computer gets the other computer's folders
  back), or it passes the reference rule above. The deny list wins over the
  last three and the exclusion list over all four. Anything else is left
  untouched and listed with its reason, in the preview, `diff` and the restore,
  also with `--from`. A version saved by 0.2.0 carries no tracked list, so its
  custom folders are restored only when this computer tracks them.
  (2026-11-30)
- File names are read the way the system reads them. A backslash separates
  folders only on Windows. On macOS and Linux a name with a backslash or a
  trailing space can be restored, selected with `--only` and removed again by
  `restore --exact` or `undo`, and every unsafe name is still refused, as is
  a name that is not in normal form (an empty or `.` part). On Windows a name
  with a `:` anywhere, a reserved character (`<`, `>`, `"`, `|`, `?`, `*` or a
  control character), or a part Windows reserves for a device (`CON`, `PRN`,
  `AUX`, `NUL`, `COM1` to `COM9`, `LPT1` to `LPT9`, with or without an
  extension), is refused, and a version that holds one, saved on macOS or
  Linux, cannot be restored there. Saving on Windows skips a tracked file whose
  name Windows cannot hold and prints "Not saved: NAME, Windows cannot hold
  this name in a version." for each, so the version stays usable on Windows. (2026-11-30)
- Output that is piped to another program is no longer hard-wrapped at the
  terminal width, so a path is never split across two lines. Tables still lay
  themselves out to the width. (2026-11-30)

### Fixed
- On Windows, a script that `settings.json` names by its full path, such as
  `"python C:\\Users\\me\\.claude\\statusline.py"`, was never added to a
  snapshot, because JSON doubles the backslashes and the scan did not match
  them. A restore on another machine then pointed at a missing file. The scan
  now accepts any run of `/` or `\` between the parts of the path.
- The plugin's install lock went stale after 15 minutes while the install
  steps may take 22, so a second install could start mid-build. It now goes
  stale after 30 minutes.
- On Windows, the `plugin-python` pointer file was written with CRLF and the
  wrapper kept the CR, so `config-history` never found its environment.
- A relative `CLAUDE_CFG_HOME` was honored by the plugin scripts but ignored
  by the tool. The scripts now ignore it too.
- The "needs Python" notice repeated every session. It now shows at most
  once a day.
- The macOS `/usr/bin/python3` stub check missed a path spelled
  `/usr/bin//python3`, which some shells report for a `PATH` entry ending in
  `/`.
- `pull` was overlay-only, with no way to remove files that had been deleted
  on another machine. `pull --exact` now does that.
- The pre-pull backup copied whole tracked folders, including caches and
  `.git` folders. It now copies only the files the pull changes.
- Two machines pushing at the same time could drop a snapshot. Pushes now
  check for a colliding id after uploading; a pusher that sees any other
  object with its id deletes its own and retries under a freshly listed id
  after a short random wait, up to 5 times.
- The Gist backend raises a clear error when GitHub truncates the gist's file
  list at 300 files, instead of working from a partial list. A push to a full
  gist, or of a snapshot over the 10 MB the Gist API can serve back, is
  refused before upload, and deleting works on a full gist.
- A push that loses an id race and then cannot delete its own object retries,
  and then names the leftover object instead of raising a raw backend error.
- A file on this machine where the snapshot has a folder (or the reverse) now
  stops the pull before anything is written.
- `init` never saved the id of a newly created Gist, because it read the id
  before the first upload. It now saves the id after the first push.
- A script that a restore re-creates gets back the execute permission it had
  when it was saved (macOS and Linux), so a hook that was deleted and restored
  still runs. A file the restore overwrites keeps the permissions it has.
  Versions saved by 0.2.0 stored no execute bit and restore as before.
  (2026-11-30)
- The label in a version's file name is cut to 60 characters (and 160 bytes),
  so a save message of long words cannot make a file name too long for the
  file system. The full message is kept in the index and shown by `history`.
  (2026-11-30)
- `restore --exact` no longer lists, or records in its backup, a delete it will
  refuse (a file outside the tracked folders, behind a symlink, or leading
  outside the Claude folder). The preview and the confirmation name such a file
  with the reason, and the backup holds only files the restore really deleted,
  so `undo` never writes back a file the restore left in place. `undo` also
  counts a saved file as already back when it differs from the backup only in
  values Claude Code rewrites by itself. (2026-11-30)
- A plain `undo` now puts back a restore that stopped part way (a write that
  failed, Ctrl-C, a kill or a power cut). Before, it listed the files the
  restore never reached as changed and asked for `--force`, which then also
  overwrote a real edit made after the stop. A file that is already as it was
  before the restore is never a conflict and is never written again; a file
  you did change afterwards still is. (2026-12-01)

### Security
- Removed a source comment that called the exclusion list "safe for public
  backends". Only `.credentials.json` is excluded, and files such as
  `settings.json` can still hold API keys. The docs now say so and recommend
  encryption.
- Added client-side encryption of snapshots (see Added), so a backend only
  holds ciphertext for the snapshot contents. Snapshot ids, timestamps, the
  message slug in object names and the `index.json` cache stay readable.
- Pull backups that record MCP server definitions are written owner-only,
  because definitions often hold tokens. Enabling MCP sync without encryption
  needs an explicit confirmation.
- Restore checks every destination before writing, so a snapshot cannot write
  outside the Claude folder. `pull --exact` never deletes excluded files,
  files outside the tracked paths, or files that resolve outside the folder.
- The exclusion list compares paths after Unicode NFC, case folding and
  stripping trailing dots and spaces, so a case variant such as
  `.Credentials.json` cannot slip past it. Snapshot files are matched to
  files on disk by exact name first, and by case only when the Claude folder
  is on a case-insensitive filesystem, so a case variant is not a "local
  extra" on macOS and Windows and is its own file on Linux. Exact deletes only happen in roots both the snapshot and the local
  config track.
- The encryption envelope (magic `CCFGENC2`) stores the scrypt parameters in
  its authenticated header, accepts only N 2^14 to 2^18 with r=8 and p=1, and the manifest id must match the
  object key. A machine with encryption on refuses plain snapshots.
- MCP restore checks for `claude` 2.1.327 or later and a normal terminal
  (outside Claude Code) before changing anything, validates server names,
  and puts a replaced server back when its new definition fails to add.
- `undo` refuses a pull made into another `CLAUDE_CONFIG_DIR` and no longer
  rewinds the sync state past a later push or pull. Backups keep file modes
  and their folders are 0700; config and state files are created 0600.
- Errors no longer print tracebacks with local variables.
- Snapshot messages and machine names from the backend are shown without
  control, format (such as bidi overrides) or separator characters, and with
  rich markup escaped, in the hook notice, `list`, `status`, `diff`, `pull`,
  `init`, `folder show`, `folder scan` and `--from`, and so are file names
  inside a version. `folder scan` also lists a subfolder only when its name is
  shaped like a computer id and counts the others. The hook notice caps the machine name at 40 characters. `.claude.json` and its backups are never captured.
- A reference never adds `.env`, `.env.*`, `.pem` or `.key` files, `*.jsonl`
  or `*.log` files, `settings.local.json`, `.claude.json` and its backups, or
  anything under `debug/`, `sessions/`, `paste-cache/`, `file-history/`,
  `telemetry/`, `usage-data/` or `cache/`. A hook that sources `hooks/.env`
  therefore no longer puts that file into every version, which may now go to a
  synced folder. (2026-11-30)
- A restore never writes, and `restore --exact` and `undo` never delete,
  outside the Claude folder or through a symlinked folder inside it onto a path
  that is never captured (a plugin's marketplace clone, `projects/`) or onto history,
  logs, caches and other machine state (`history.jsonl`, `*.jsonl`, `*.log`,
  `debug/`, `sessions/`, `cache/` and the rest of the deny list). The file is
  left alone and the summary says where it leads. (2026-11-30)

## [0.2.0] - 2026-06-09

### Added
- Interpreter normalization: a leading `python`/`python3` launcher in a tracked
  config command is stored as a neutral `${PYTHON}` token and resolved on restore
  to whichever launcher (`python3` preferred, then `python`) exists on the target
  machine. Fixes status-line / hook commands breaking when a snapshot spelled
  `python` is restored on a host that only has `python3` (e.g. macOS).
- `init` now detects existing snapshots on a configured backend and prompts to
  either push this machine or restore an existing snapshot, instead of always
  pushing.
- `pull` reports the backup directory and, on a cross-platform restore, the
  resolved python launcher.

### Changed
- Snapshot `schema_version` bumped to **3** (new snapshots embed the `${PYTHON}`
  token, which older readers would not expand). Restoring a v3 snapshot with an
  older `claude-cfg` is refused with a clear upgrade message.

## [0.1.0] - 2026-05-07

### Added
- Initial release of `claude-cfg`.
- `init`, `push`, `pull`, `list`, `config show`, `config set` commands.
- `--version` / `-V` flag.
- Storage backends: local folder, AWS S3, Cloudflare R2, GitHub Gist, SFTP.
- Versioned snapshots with monotonic IDs, ISO-8601 timestamps, and messages.
- Manifest-per-snapshot recording machine, platform, and file list.
- Auto-discovery of `~/.claude/<path>` references inside tracked files (e.g. status-line scripts).
- Safe-pull behaviour: current config is backed up to `~/.claude-cfg/backups/<ts>/` before restore.
- Credential masking in `config show` and `config set`.
- Config file `chmod 0600` on POSIX after writing.
- Cross-platform CI on Linux / macOS / Windows × Python 3.10 / 3.11 / 3.12 / 3.13.

### Security
- `extract_zip` rejects archive entries that escape the destination directory (zip slip).
- `_expand_referenced_files` rejects `~/.claude/<path>` references that resolve outside `~/.claude/`.

[Unreleased]: https://github.com/razamit/config-history/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/razamit/config-history/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/razamit/config-history/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/razamit/config-history/releases/tag/v0.1.0
