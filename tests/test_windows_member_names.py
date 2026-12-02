"""Names split the Windows way: no ``:`` anywhere, no device names, and the
delete gate splits its roots the same way it splits the name.

The checker's findings (reasoned, Windows only): ``check_member_name``
refused a ``:`` only at position 1, so ``commands/x.md::$DATA`` and
``.credentials.json::$DATA`` passed every name rule while NTFS would read
them as a hidden stream of ``commands/x.md`` and ``.credentials.json``. And
undo passed its roots to the delete gate unsplit, so a created file named
``tools\\run.sh`` (its own root) was refused on Windows.
"""

import pytest

from claude_cfg.errors import UnsafeSnapshotEntryError
from claude_cfg.restore_writer import SafeDeleter
from claude_cfg.snapshot_names import check_member_name, is_member_name_in_normal_form
from tests.sync_helpers import write_files

STREAM_FORMS = [
    "commands/x.md::$DATA", "commands/x.md:stream", ".credentials.json::$DATA",
    "history.jsonl::$DATA", "commands\\x.md:stream", "x.md:", "commands/x.md:..\\..\\y",
]
DEVICE_FORMS = [
    "CON", "commands/con", "commands/Prn.md", "aux.tar.gz", "commands/NUL", "nul.txt",
    "commands/COM1", "commands/com9.json", "LPT1", "commands/lpt9.md", "COM¹",
    "commands/lpt³.txt", "NUL .txt", "con/x.md", "commands\\AUX\\x.md",
]
ORDINARY_FORMS = [
    "commands/console.md", "commands/com10.md", "commands/lpt0.md", "commands/com.md",
    "commands/nul_device.md", "commands/a.con", "commands/my-aux.md", "connect.json",
]


@pytest.mark.parametrize("name", STREAM_FORMS + DEVICE_FORMS)
def test_a_name_windows_cannot_hold_is_refused_with_the_windows_split(name):
    with pytest.raises(UnsafeSnapshotEntryError):
        check_member_name(name, windows=True)


@pytest.mark.parametrize("name", ["commands/x.md:stream", "commands/con", "aux.tar.gz", "COM1"])
def test_the_same_names_stay_legal_with_the_posix_split(name):
    check_member_name(name, windows=False)


@pytest.mark.parametrize("name", ORDINARY_FORMS)
def test_names_that_only_look_like_devices_are_accepted(name):
    check_member_name(name, windows=True)


@pytest.mark.parametrize("name", STREAM_FORMS + DEVICE_FORMS)
def test_the_delete_gate_refuses_them_on_windows(tmp_path, name):
    deleter = SafeDeleter(tmp_path, ["commands", "x.md", ".credentials.json", "history.jsonl"], windows=True)
    assert not deleter.may_delete(name)
    assert not is_member_name_in_normal_form(name, windows=True)


def test_a_root_and_a_name_split_the_same_way_on_windows(tmp_path):
    """A created file is its own root in undo; on this test system the file
    is literally named ``tools\\run.sh`` in the folder itself."""
    write_files(tmp_path, {"tools\\run.sh": "x"})
    assert SafeDeleter(tmp_path, ["commands", "tools\\run.sh"], windows=True).may_delete("tools\\run.sh")
    assert SafeDeleter(tmp_path, ["tools/run.sh"], windows=True).may_delete("tools\\run.sh")


def test_a_backslash_name_is_accepted_on_windows_because_it_splits_under_a_root(tmp_path):
    """Without the platform split ``commands\\x.md`` is not under ``commands``;
    with it, it is, so this acceptance depends on the split."""
    write_files(tmp_path, {"commands\\x.md": "x"})
    assert SafeDeleter(tmp_path, ["commands"], windows=True).may_delete("commands\\x.md")
    assert not SafeDeleter(tmp_path, ["commands"], windows=False).may_delete("commands\\x.md")
