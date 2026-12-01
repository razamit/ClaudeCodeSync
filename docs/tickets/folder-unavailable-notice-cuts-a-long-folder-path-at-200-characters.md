# The once-a-day "folder not available" notice cuts its reason at 200 characters, so a folder path over about 165 characters is cut in the middle

Status: OPEN · Priority: LOW · Type: cosmetic, cut text · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. The cut was observed through failing tests; the
> user-facing line was read from the code, not captured.

## Symptom

When the chosen history folder is not available, the session-start notice names the
folder. The reason text it is built from is cut at 200 characters, ending in "...".
A real folder path longer than about 165 characters is cut in the middle, so the
notice names a path that does not exist.

## Evidence

The cut, `claude_cfg/autosave_manager.py:106-108`:

```
problem = self._actions.storage_problem()
if problem:
    return AutoSaveResult(AutoSaveOutcome.FOLDER_UNAVAILABLE, reason=shortened(problem, REASON_LIMIT))
```

with `REASON_LIMIT = 200` (`claude_cfg/autosave_manager.py:19`) and
`claude_cfg/display_text.py:21-23`:

```
def shortened(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."
```

The text being cut is the output of `folder_problem`
(`claude_cfg/history_folder.py:116-132`). For a missing folder it is
`the history folder <path> is not available`, which is 36 characters around the path,
so the text is cut once the path is longer than 164 characters. For a missing
computer subfolder it is `this computer's folder <id> is missing from the history folder <path>`,
which leaves less room (it also holds the computer id).

The reason becomes the user's line in `claude_cfg/session_hook_lines.py:40-50`
(`folder_unavailable_line`: "<program>: <reason>, so nothing was saved. ..."), so the
cut text appears in the middle of that sentence.

Observed by the reviewer through three tests in `tests/test_folder_unavailable.py` that
fail when pytest's temporary path is long, not re-run here. Three asserts in that file
put the full folder path into checked text: line 53 (`assert str(chosen) in result.reason`),
line 70 (`assert str(chosen) in message and "nothing was saved" in message`) and line 125
(`assert str(chosen) in text and "--no-copy" in text ...`). The first two read text that
goes through `shortened`. The third reads the `use-default` error, which is built in
`claude_cfg/history_folder_manager.py:113-123` and does not go through `shortened`; which
three tests the reviewer saw fail was not given in the report, so that mapping is not
confirmed here. The tests are being made robust against a long temporary path in 0.3.0;
the cut itself stays.

## Why it matters

Cosmetic. The notice still says that nothing was saved and which setup skill or command
to use, and it appears once a day. A user with a deep Google Drive path
(`~/Library/CloudStorage/GoogleDrive-name@example.com/My Drive/...`) would see a
shortened path, which could look like a different folder.

## Scope to decide

- Cut the folder text as a whole, or keep the path whole and cut only the words
  around it (a longer limit for this one reason, or no limit, since the text is
  built by the tool and never holds untrusted output).
- OR leave as is, and say so beside `REASON_LIMIT` so a later session does not
  take the failing tests for a regression.

No code change made by this ticket. It is an observation on the record.
