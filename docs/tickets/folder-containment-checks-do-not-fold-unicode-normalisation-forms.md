# The check that refuses a chosen folder inside the Claude folder or the tool folder folds case but not Unicode normalisation, so two spellings of one non-ASCII name compare as different

Status: OPEN · Priority: LOW · Type: gap in a safety check, reasoned from the code · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. Reasoned from the code, not reproduced.

## Symptom

`folder use` refuses a folder that is the Claude folder, the tool's own folder, or
inside either, and refuses one that contains the tool's folder. The comparison
resolves symlinks and folds case. It does not fold Unicode normalisation forms, so
`é` typed as one character (composed) and `é` typed as `e` plus an accent
(decomposed) look like two different folders to it, even where the disk treats them
as one.

## Evidence

Reasoned from the code, not reproduced.

The comparison function, `claude_cfg/history_folder.py:88-94` (`is_same_or_inside`):

```
def is_same_or_inside(path: Path, base: Path) -> bool:
    """Whether ``path`` is ``base`` or inside it, ignoring case as well, since
    refusing too much is the safe direction on a disk that ignores case."""
    if path == base or path.is_relative_to(base):
        return True
    folded, folded_base = str(path).casefold(), str(base).casefold().rstrip(os.sep)
    return folded == folded_base or folded.startswith(folded_base + os.sep)
```

There is a `casefold()` and no `unicodedata.normalize`. The callers are
`claude_cfg/history_folder.py:97-113` (`resolve_chosen_folder`: lines 103 and 108,
the Claude folder, the tool folder, and the tool folder being inside the chosen one) and
`claude_cfg/history_key_setup.py:112` (a key file inside the chosen folder).

The tool already has a comparison that does fold normalisation,
`claude_cfg/path_identity.py:17-24` (`path_identity`: NFC, then casefold, then
trailing dots and spaces per component). Its module docstring (lines 3-5) names the
reason: "macOS stores names in a decomposed Unicode form". The exclusion filter and the
tracked-root checks use it; this check does not.

`resolve_existing_folder` returns `candidate.resolve()`
(`claude_cfg/history_folder.py:75-85`), which follows symlinks but does not rewrite the
spelling of a name, and the protected folders are `.resolve()`d the same way, so
nothing earlier makes the two spellings equal.

## Why it matters

Low. It matters only when the home folder, or a folder above the Claude or tool
folder, has non-ASCII letters, and the user types the path in the other
normalisation form than the one the disk stores. Then a folder inside `~/.claude` or
`~/.claude-cfg` would be accepted, and the history would be written into the very
place the check exists to keep it out of (the key file and config would be synced
with the history, or the history captured into itself). It fails open, whereas the
rest of the function leans toward refusing too much.

## Scope to decide

- Compare through `path_identity`-style folding (NFC plus casefold) in
  `is_same_or_inside`, keeping the symlink resolution as is.
- OR leave as is, since the form a user types is normally the form the disk reports
  and the case needs a mismatch between the two.

No code change made by this ticket. It is an observation on the record.
