# On Windows the history key file's access is not checked at all, so it may be readable by other users when `CLAUDE_CFG_HOME` points outside the user profile

Status: OPEN · Priority: LOW · Type: missing check on one platform, reasoned from the code · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. Reasoned from the code, not reproduced; no
> Windows machine was used. Related by area: `plugin-launcher-untested-on-windows-and-linux.md`
> and `drive-less-tool-home-on-windows-accepted-by-the-plugin-and-refused-by-the-tool.md`.

## Symptom

On POSIX the key file is checked after it is written and removed if group or other
can read it. On Windows the check returns at once, so no test of any kind is made.

## Evidence

Reasoned from the code, not reproduced.

`claude_cfg/history_key_file.py:46-55` (`_require_owner_only`):

```
def _require_owner_only(path: Path) -> None:
    """On POSIX, refuse a key file that others could read. Windows relies on
    per-user profile permissions and has no mode bits to check."""
    if os.name == "nt":
        return
    if _permission_bits(path) & _GROUP_AND_OTHER_BITS:
        raise KeyFileError(
            f"The key file {path} could not be written with owner-only permissions, "
            "so it was removed and nothing was changed."
        )
```

It is called from `_write_exclusive` (`claude_cfg/history_key_file.py:58-73`, at line 70)
after the file is created with `os.open(..., PRIVATE_FILE_MODE)`, where the mode is
`0o600` (`claude_cfg/private_file.py:8`). On Windows that mode has little effect beyond
the read-only flag, so the file gets the access list of the folder it is in. Both
the freshly generated key (`write_new_key_file`, line 80-86) and a copy installed from
`--key-file` (`install_key_copy`, line 125-142) go through the same function.

The default location, `~/.claude-cfg` (`claude_cfg/paths.py:85-91`, `config_dir`), sits
in the user profile, whose folder access is private to the user on a normal Windows
setup; that is the assumption in the docstring. `CLAUDE_CFG_HOME` replaces it with any
absolute path (`claude_cfg/paths.py:76-82`), including one on another drive or a shared
folder whose access list is wider.

`SECURITY.md:71` says "The file is created owner-only (0600) and the setup stops, with
nothing changed, if it cannot be." It does not mention that on Windows nothing is
checked. `SECURITY.md:91` does say that for `config.json` Windows "relies on per-user
profile ACLs".

## Why it matters

Low. It needs Windows, a `CLAUDE_CFG_HOME` outside the profile, and a folder that
other users can read. The key file is the only thing that protects an encrypted
history in a synced folder, so on that setup anyone who can read it can open the
history (`SECURITY.md:71`: "Anyone who can read the key file and the folder can open that
history"). On POSIX the same setup would be refused.

## Scope to decide

- Check the access list on Windows after the file is written, and refuse and remove
  the file as on POSIX when anyone but the owner has access.
- OR state it in `SECURITY.md`: on Windows the key file's access is not checked, so
  keep `CLAUDE_CFG_HOME` inside the user profile or set the folder's access by hand.

No code change made by this ticket. It is an observation on the record.
