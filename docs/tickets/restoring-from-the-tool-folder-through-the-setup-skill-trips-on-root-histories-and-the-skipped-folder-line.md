# Restoring from the tool's own folder through the setup skill trips on root histories and the skipped-folder line

Status: OPEN · Priority: LOW · Type: wrong wording · Cost: small

> Found while implementing decision row 37, which moves the versions an
> earlier setup left to `~/.claude-cfg/history-earlier-<date>-<time>` (for
> `folder use-default`) or leaves them in `~/.claude-cfg/history` (for
> `folder use <path>`). The skill's step 10 tells the user to restore from
> the moved folder through the restore choice; that route works, with the
> rough edges below.
>
> Updated 2026-12-02 for decision row 38 point 1: every setup from nothing,
> `folder use <path>` included, now moves the earlier versions to a
> `history-earlier-*` folder, so a setup no longer leaves earlier versions in
> `~/.claude-cfg/history`. What still stands is listed under "State after
> row 38" below.

## Symptom

1. `folder scan` of a moved folder, or of `~/.claude-cfg/history`, lists it
   as a `root` history ("made by `claude-cfg init`"). Step 5 of the setup
   skill says an encrypted `root` history uses a passphrase and stops. These
   folders, when encrypted, use the tool's key file, so the skill stops with
   untrue advice. The moved folder also gets a `parent_hint`, and its parent
   (recommended by step 4) lists it as a computer history, which works; for
   `~/.claude-cfg/history` there is no `parent_hint`, so an encrypted one
   cannot be restored through the skill at all.
2. `folder scan ~/.claude-cfg` reports the live `history` folder as "Left
   out 1 folder(s) that hold a history but are not named like a computer,
   such as a copy made by a sync conflict". Step 4 passes that on, which is
   untrue there.
3. The parent scan lists the moved folder as a computer history only because
   `history-earlier-YYYYMMDD-HHMMSS` has the shape of a computer id (the
   time is six digits, which are hex). `EarlierHistoryMove.free_name` keeps
   that shape on purpose and a test checks the listing, but nothing names the
   rule in the scan itself.

## Evidence

Run in a temp HOME on 2026-12-02 with the row 37 build:
`folder scan <moved> --json` gave `"kind": "root"`, `"encrypted": true` and
`"parent_hint": "~/.claude-cfg"`; `folder scan ~/.claude-cfg --json` gave the
moved folder with `"kind": "computer"` and `"skipped_folders": 1`; `folder scan
~/.claude-cfg/history --json` gave `"kind": "root"` with no `parent_hint`.
`history --from` and `restore --from` (with `--key-file` when encrypted)
read all of them in the terminal.

## State after row 38

- Point 1 stands for the moved folders: a scan of one still gives `"kind":
  "root"` and `parent_hint` `~/.claude-cfg`, so an encrypted one still meets
  the untrue passphrase advice in step 5. The case of earlier versions left
  in `~/.claude-cfg/history` with no `parent_hint` is gone: no setup leaves
  them there any more. That folder is only ever the live history of a
  computer set up in the plugin's own folder.
- Point 2 stands whenever the computer is set up in the plugin's own folder:
  re-checked on 2026-12-02 after row 38, `folder scan ~/.claude-cfg --json`
  over a live `history` and one `history-earlier-*` folder gave the moved
  folder as `"kind": "computer"` with `"skipped_folders": 1`.
- Point 3 stands unchanged.
- Step 5's closing offer to save "in this folder too" after such a restore
  leads to `folder use` on `~/.claude-cfg`, which is refused with "is inside
  the tool's own folder". Row 38's fix round gave the skill a failure entry
  for that output (it sends the user to step 2), so it is no longer a dead
  end, though the offer itself is still made.

## Why it matters

The earlier versions are never lost, and `restore --from` reads them, but a
plugin user who relies on the setup skill can be told something untrue, or
be stopped, for encrypted earlier versions. Encrypted ones are rare: the
skill never encrypts the plugin's own folder, so only an earlier build or a
terminal `folder use-default --encrypt` makes them.

## Scope to decide

- Teach `folder scan` that the tool's own `history` and `history-earlier-*`
  folders are this computer's histories (a kind of their own, never "made by
  `claude-cfg init`", never counted as skipped), and the skill to ask for a
  key file for them.
- OR leave the scan as it is and make step 5 say that an encrypted `root`
  history inside `~/.claude-cfg` uses this computer's key file.

## Added 2026-12-02: a moved folder that cannot be read

Found by the last check of row 38. After `chmod 000` on the history folder
and `folder use-default`, which moves it aside as row 38 point 2 says:

- `folder scan "<history-earlier-...>" --json` prints a bare
  `PermissionError: [Errno 13] Permission denied: ...` and exits 1.
- `folder scan ~/.claude-cfg` leaves it out without a word ("No history
  found", plus the "Left out 1 folder(s)" line, which is the live `history`).
- `history --from` and `restore --from` on it say "it has no snapshots
  folder", which is untrue.

The setup report does say its versions can be restored "once it can be
read", so the harm is small. Scope: these three should say the folder cannot
be read.
