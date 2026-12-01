# `folder use` refuses the user's own folder named like `claude-202611` when it already holds a history, because the six digits are read as a computer id suffix

Status: OPEN · Priority: LOW · Type: false refusal, reasoned from the code and not reproduced · Cost: none

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`.
> The refusal does not come from the copied-tool-folder guard (`machine_binding.py`,
> `folder_switch_guard.py`), the key setup or the config: it comes from the folder
> name check in `history_folder.py`, before any switch work starts. The same name
> shape is handled gently by `folder scan` (a hint, not a refusal), see the evidence.
> Related by area: `folder-scan-marks-another-computers-subfolder-as-this-computer-on-a-copied-tool-folder.md`
> (closed) and `going-back-to-a-chosen-folder-after-use-default-no-copy-is-refused-for-good.md`.

## Symptom

A computer id is a readable part, a hyphen and six lowercase hex characters, such as
`amits-macbook-pro-3fa9c1`. Six digits are six hex characters, so a folder the user
named `claude-202611` has the shape of an id. When that folder already holds a history
(a `snapshots/` folder or an `index.json`, for example one made by `claude-cfg init`
with a local backend), `folder use ~/Backups/claude-202611` stops with

```
<folder> looks like the history of one computer, not a folder to keep histories in.
You probably meant its parent folder, <parent>. Nothing was changed.
```

and there is no option to say that the folder really is the one meant. The only way
on is to rename the folder.

A second way to the same refusal: a folder with an id-shaped name that is empty, next
to a folder that holds a history and is also id-shaped. With `claude-202610` holding a
history, `folder use ~/Backups/claude-202611` (empty, or not yet made a history) is
refused, because the sibling looks like another computer's subfolder.

## Evidence

Reasoned from the code, not reproduced.

The shape test, `claude_cfg/computer_id.py:36` and `:69-71`:

```
_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{6}$")
...
def is_computer_id(text: str) -> bool:
    return bool(_ID_PATTERN.match(text)) and is_safe_folder_name(text)
```

`claude-202611` matches: `claude` is the readable part and `-202611` is the suffix.

The check `folder use` runs first, `claude_cfg/history_folder_manager.py:143`
(`chosen = resolve_chosen_folder(raw_folder)`), which ends in
`refuse_computer_history(chosen)` (`claude_cfg/history_folder.py:115`). That raises when
`is_computer_subfolder(chosen)` is true (`:153`):

```
if not is_computer_id(folder.name.casefold()):
    return False
return holds_history(folder) or _has_computer_sibling(folder)
```

(`claude_cfg/history_folder.py:142-144`). `holds_history` is true for a folder with a
`snapshots/` folder or an `index.json` (`claude_cfg/history_scan.py:34-40`);
`_has_computer_sibling` is true when another folder in the parent has an id-shaped name
and holds a history (`claude_cfg/history_folder.py:127-134`). The name is the only
evidence of "this is one computer's subfolder"; the folder's contents do not tell a
subfolder made by `folder use` apart from a history made by `init`.

The code knows the shape can belong to the user. The docstring of
`looks_like_computer_history` says so (`claude_cfg/history_folder.py:119-124`: "A folder
of the user's own can look like this too (``claude-202610``), so ``folder scan`` only
hints at the parent folder for it"), and `tests/test_history_scan.py:177-187` pins that
for `folder scan`. For `folder use` the tests pin only the empty, alone case:
`tests/test_folder_switch_refusals.py:157-162` chooses an empty `backup-c0ffee` and
succeeds, and `tests/test_folder_switch_guarantees.py:141-142` checks that an empty id-shaped
folder with no sibling is not a computer subfolder. No test chooses an id-shaped folder
that holds a history, or one with an id-shaped sibling that does, without expecting the
refusal.

## Why it matters

Low. The refusal is safe: nothing is changed, the message says so, and the usual reason
for the shape is a real subfolder, where choosing it would nest a new subfolder inside
another computer's history. The cost is a false refusal for a user who named their own
folder with a trailing six digits, such as a dated folder `claude-202611` (year and
month) or `backup-c0ffee`, and who has to rename it. The message names the parent as
the likely intent and says "looks like", so it does not claim to know.

## Scope to decide

- Leave as is: the rename is a small step and the refusal protects the common case.
- OR tighten the shape so that dates do not match, for example require at least one letter among the six characters. This would also reject real ids: `new_id_suffix` draws three random bytes (`claude_cfg/computer_id.py:39-40`), and 10^6 of the 16^6 possible suffixes are all digits, about 6 in 100.
- OR let the user confirm: refuse once with the same text and accept the folder when the command is run again with a flag that says it is the user's own folder.
- OR use what the folder holds, not only its name, for example the subfolder's `index.json` or a marker file written by `folder use`, and treat a folder without that marker as the user's own.

No code change made by this ticket. It is an observation on the record.
