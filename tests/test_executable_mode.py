"""A file restore creates keeps the executable bit it was saved with.

Only re-created files get it; an overwritten file keeps the mode it has on
disk. Snapshots made before modes were stored restore exactly as before.
"""

import io
import os
import stat
import sys
import zipfile

import pytest

from claude_cfg import core
from claude_cfg import snapshot as snap
from claude_cfg.paths import claude_dir
from claude_cfg.snapshot_contents import SnapshotContents
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import build_v3_zip, store_raw_zip, write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no executable bit; modes are left alone there"
)

CFG = {"storage": "local", "tracked": ["CLAUDE.md", "hooks/"]}
ENCRYPTED_CFG = {**CFG, "encryption": {"enabled": True, "passphrase": "s3cret"}}


def permission_bits(relative_path: str) -> int:
    return stat.S_IMODE((claude_dir() / relative_path).stat().st_mode)


def save_script(mode: int = 0o755) -> None:
    write_files(claude_dir(), {"CLAUDE.md": "# mine", "hooks/done.sh": "#!/bin/sh\necho done\n"})
    os.chmod(claude_dir() / "hooks/done.sh", mode)


@pytest.mark.parametrize("cfg", [CFG, ENCRYPTED_CFG], ids=["plain", "encrypted"])
def test_recreated_script_is_executable_again(cfg):
    save_script()
    provider = MemoryProvider()
    core.push("one", cfg, provider)
    (claude_dir() / "hooks/done.sh").unlink()
    core.pull(1, cfg, provider)
    assert permission_bits("hooks/done.sh") & stat.S_IXUSR


def test_recreated_plain_file_does_not_become_executable():
    write_files(claude_dir(), {"CLAUDE.md": "# mine", "hooks/notes.md": "x"})
    os.chmod(claude_dir() / "hooks/notes.md", 0o644)
    provider = MemoryProvider()
    core.push("one", CFG, provider)
    (claude_dir() / "hooks/notes.md").unlink()
    core.pull(1, CFG, provider)
    assert not permission_bits("hooks/notes.md") & 0o111


def test_overwritten_file_keeps_its_mode_on_disk():
    save_script()
    provider = MemoryProvider()
    core.push("one", CFG, provider)
    (claude_dir() / "hooks/done.sh").write_text("#!/bin/sh\necho edited\n")
    os.chmod(claude_dir() / "hooks/done.sh", 0o644)
    core.pull(1, CFG, provider)
    assert permission_bits("hooks/done.sh") == 0o644


def test_execute_bits_follow_read_bits_and_never_add_write(monkeypatch):
    """A stored 0o777 gives execute only where the new file can be read."""
    save_script(0o777)
    provider = MemoryProvider()
    core.push("one", CFG, provider)
    (claude_dir() / "hooks/done.sh").unlink()
    old_umask = os.umask(0o077)
    try:
        core.pull(1, CFG, provider)
    finally:
        os.umask(old_umask)
    assert permission_bits("hooks/done.sh") == 0o700


def test_snapshot_from_an_older_version_restores_as_before():
    """Older snapshots were written with writestr, which stores 0o600."""
    provider = MemoryProvider()
    write_files(claude_dir(), {"CLAUDE.md": "# mine"})
    store_raw_zip(provider, build_v3_zip({"CLAUDE.md": "# mine", "hooks/done.sh": "#!/bin/sh"}))
    core.pull(1, CFG, provider)
    expected = 0o666 & ~_current_umask()
    assert permission_bits("hooks/done.sh") == expected


def test_mode_from_a_non_unix_zip_entry_is_ignored():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        entry = zipfile.ZipInfo("hooks/done.sh")
        entry.create_system = 0
        entry.external_attr = 0o755 << 16
        archive.writestr(entry, "#!/bin/sh")
        archive.writestr("manifest.json", '{"schema_version": 3, "id": 1}')
    assert SnapshotContents.from_zip(buffer.getvalue()).member_modes == {}


def test_stored_mode_does_not_change_the_hashes(tmp_path):
    source = tmp_path / ".claude"
    write_files(source, {"hooks/done.sh": "#!/bin/sh"})
    os.chmod(source / "hooks/done.sh", 0o644)
    plain = snap.read_manifest(snap.create_zip(["hooks/"], source, 1, "m"))
    os.chmod(source / "hooks/done.sh", 0o755)
    executable = snap.read_manifest(snap.create_zip(["hooks/"], source, 1, "m"))
    assert plain["file_hashes"] == executable["file_hashes"]
    assert plain["content_hash"] == executable["content_hash"]


def _current_umask() -> int:
    current = os.umask(0)
    os.umask(current)
    return current
