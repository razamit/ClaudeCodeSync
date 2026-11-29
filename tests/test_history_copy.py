"""Copying this computer's versions into a new history: write-once, verified,
encrypted or decrypted to match the target, never clashing with what is there."""

import pytest

from claude_cfg.encryption import PassphraseCipher, is_encrypted
from claude_cfg.errors import HistoryCopyError
from claude_cfg.history_copy import HistoryCopyManager, base_key
from claude_cfg.providers.local import LocalProvider
from claude_cfg.snapshot import read_manifest
from claude_cfg.snapshot_index import SnapshotIndexManager
from claude_cfg.snapshot_store import SnapshotStore
from tests.folder_helpers import save_versions
from tests.sync_helpers import read_tree

KEY = "k" * 43


def _store(root, cipher=None, allow_plain=True) -> SnapshotStore:
    provider = LocalProvider({"local": {"path": str(root)}})
    return SnapshotStore(provider, read_cipher=cipher, refuse_plain=not allow_plain)


def _target(root):
    return LocalProvider({"local": {"path": str(root)}})


def test_plain_copy_keeps_ids_names_and_bytes(tmp_path):
    entries = save_versions(tmp_path / "old", tmp_path / "src", ["one", "two"])
    report = HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None).copy_all()
    assert report.copied == 2 and report.already_there == 0
    for entry in entries:
        assert (tmp_path / "new" / entry.key).read_bytes() == (tmp_path / "old" / entry.key).read_bytes()
        assert report.key_map[entry.key] == entry.key
    listed = SnapshotIndexManager(_target(tmp_path / "new")).load_entries()
    assert [e.message for e in listed] == ["one", "two"]
    assert (tmp_path / "new" / "index.json").is_file()


def test_encrypted_copy_is_encrypted_and_opens_with_the_key(tmp_path):
    entries = save_versions(tmp_path / "old", tmp_path / "src", ["one", "two"])
    cipher = PassphraseCipher(KEY, scrypt_n=2**14)
    report = HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), cipher).copy_all()
    assert report.copied == 2
    for entry in entries:
        new_key = report.key_map[entry.key]
        assert new_key == base_key(entry.key) + ".zip.enc"
        blob = (tmp_path / "new" / new_key).read_bytes()
        assert is_encrypted(blob)
        assert cipher.decrypt(blob) == (tmp_path / "old" / entry.key).read_bytes()
    assert not list((tmp_path / "new" / "snapshots").glob("*.zip"))


def test_decrypting_copy_back_to_plain(tmp_path):
    entries = save_versions(tmp_path / "old", tmp_path / "src", ["one"], key_text=KEY)
    source = _store(tmp_path / "old", PassphraseCipher(KEY))
    report = HistoryCopyManager(source, _target(tmp_path / "new"), None).copy_all()
    new_key = report.key_map[entries[0].key]
    assert new_key.endswith(".zip") and read_manifest((tmp_path / "new" / new_key).read_bytes())["id"] == 1


def test_running_again_copies_nothing_and_writes_nothing(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one", "two"])
    manager = HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None)
    manager.copy_all()
    before = read_tree(tmp_path / "new")
    report = manager.copy_all()
    assert (report.copied, report.already_there) == (0, 2)
    assert read_tree(tmp_path / "new") == before


def test_a_different_version_with_the_same_number_stops_before_writing(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one", "two"])
    save_versions(tmp_path / "new", tmp_path / "src2", ["someone else"])
    before = read_tree(tmp_path / "new")
    with pytest.raises(HistoryCopyError) as raised:
        HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None).copy_all()
    assert "Nothing was copied" in str(raised.value)
    assert read_tree(tmp_path / "new") == before


def test_plain_versions_already_there_are_left_and_counted(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one"])
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None).copy_all()
    cipher = PassphraseCipher(KEY, scrypt_n=2**14)
    report = HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), cipher).copy_all()
    assert (report.copied, report.left_plain) == (0, 1)


def test_unreadable_source_version_stops_the_copy(tmp_path):
    entries = save_versions(tmp_path / "old", tmp_path / "src", ["one"], key_text=KEY)
    with pytest.raises(HistoryCopyError) as raised:
        HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None).copy_all()
    assert "Version 1" in str(raised.value) and "Nothing was switched" in str(raised.value)
    assert not (tmp_path / "new" / entries[0].key).exists()


class _ChangingProvider(LocalProvider):
    """A target whose stored copies read back changed, like a bad disk."""

    def download(self, key: str) -> bytes:
        content = super().download(key)
        return content + b"changed" if key.startswith("snapshots/") else content


def test_a_copy_that_does_not_read_back_the_same_is_removed_and_stops(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one"])
    target = _ChangingProvider({"local": {"path": str(tmp_path / "new")}})
    with pytest.raises(HistoryCopyError) as raised:
        HistoryCopyManager(_store(tmp_path / "old"), target, None).copy_all()
    assert str(raised.value) == (
        "The copy of version 1 did not read back the same, so it was removed. Nothing was switched."
    )
    assert not list((tmp_path / "new" / "snapshots").iterdir())


def test_a_version_already_there_under_another_key_stops_the_copy(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one"])
    other = PassphraseCipher("o" * 43, scrypt_n=2**14)
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), other).copy_all()
    cipher = PassphraseCipher(KEY, scrypt_n=2**14)
    with pytest.raises(HistoryCopyError) as raised:
        HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), cipher).copy_all()
    assert str(raised.value) == (
        "Version 1 is already in the target but does not open with this key. Nothing was switched."
    )


def test_an_encrypted_version_left_in_a_plain_target_is_opened_by_the_first_key_that_fits(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one", "two"])
    cipher = PassphraseCipher(KEY, scrypt_n=2**14)
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), cipher).copy_all()
    wrong = PassphraseCipher("w" * 43, scrypt_n=2**14)
    report = HistoryCopyManager(
        _store(tmp_path / "old"), _target(tmp_path / "new"), None, [wrong, cipher]
    ).copy_all()
    assert (report.left_encrypted, report.reader_index, report.already_there) == (2, 1, 2)


def test_an_encrypted_version_no_key_opens_stops_the_copy(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one"])
    cipher = PassphraseCipher(KEY, scrypt_n=2**14)
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), cipher).copy_all()
    with pytest.raises(HistoryCopyError) as raised:
        HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None).copy_all()
    assert str(raised.value).endswith(
        "no key on this computer opens it. It needs the key file or the passphrase it was saved "
        "with: give a copy of the key file with --key-file, or set CLAUDE_CFG_PASSPHRASE to the "
        "passphrase and run this again. Nothing was switched."
    )


def test_the_copy_reports_each_file_it_wrote_and_nothing_else(tmp_path):
    save_versions(tmp_path / "old", tmp_path / "src", ["one", "two"])
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None).copy_all()
    save_versions(tmp_path / "old", tmp_path / "src", ["three"])
    written = []
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "new"), None, written=written.append).copy_all()
    assert [key.split("_")[0] for key in written] == ["snapshots/003"]
    fresh = []
    HistoryCopyManager(_store(tmp_path / "old"), _target(tmp_path / "fresh"), None, written=fresh.append).copy_all()
    assert [key.split("_")[0] for key in fresh] == ["snapshots/001", "snapshots/002", "snapshots/003", "index.json"]
