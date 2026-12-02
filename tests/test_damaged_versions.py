"""G2: a version file that is empty, cut short or not an archive never crashes
listing, and restore or diff fail with one plain line saying what to do."""

import pytest
from typer.testing import CliRunner

from claude_cfg import core
from claude_cfg.cli import app, output
from claude_cfg.encryption import PassphraseCipher
from claude_cfg.errors import SnapshotDamagedError
from claude_cfg.paths import claude_dir, history_dir
from claude_cfg.providers.local import LocalProvider
from claude_cfg.snapshot_store import SnapshotStore
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import write_files


@pytest.fixture(autouse=True)
def set_up_default_history_here(isolated_home):
    """Every test here starts on a computer set up with the default local
    history, as ``folder use-default`` leaves it: nothing is saved before
    setup (decision row 34)."""
    set_up_default_history()


runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


def _history_with_two_versions() -> list:
    write_files(claude_dir(), {"settings.json": '{"a": 1}', "CLAUDE.md": "# one"})
    assert runner.invoke(app, ["save", "first"]).exit_code == 0
    write_files(claude_dir(), {"settings.json": '{"a": 2}'})
    assert runner.invoke(app, ["save", "second"]).exit_code == 0
    return sorted((history_dir() / "snapshots").iterdir())


def _damage(path, how: str) -> None:
    original = path.read_bytes()
    if how == "empty":
        path.write_bytes(b"")
    elif how == "truncated":
        path.write_bytes(original[: len(original) // 2])
    else:
        path.write_bytes(b"this is a cloud placeholder, not a zip")


@pytest.mark.parametrize("how", ["empty", "truncated", "garbage"])
def test_listing_survives_a_damaged_version(isolated_home, how):
    newest = _history_with_two_versions()[-1]
    _damage(newest, how)
    (history_dir() / "index.json").unlink()  # force a rebuild from the files
    result = runner.invoke(app, ["history"])
    assert result.exit_code == 0, result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("command", [["restore", "--point", "2"], ["diff", "--point", "2"],
                                     ["restore", "--dry-run", "--point", "2"]])
@pytest.mark.parametrize("how", ["empty", "truncated", "garbage"])
def test_restore_and_diff_say_the_file_is_not_downloaded(isolated_home, command, how):
    newest = _history_with_two_versions()[-1]
    _damage(newest, how)
    result = runner.invoke(app, command)
    assert result.exit_code == 1
    text = " ".join(result.output.split())
    assert "not fully downloaded on this computer, or it is damaged" in text
    assert "available offline" in text
    assert "BadZipFile" not in result.output and "Traceback" not in result.output
    assert len(result.output.strip().splitlines()) <= 3


def test_damaged_encrypted_version_is_reported_the_same_way(isolated_home):
    cfg = set_up_default_history()
    provider = LocalProvider(cfg)
    write_files(claude_dir(), {"settings.json": "{}"})
    cipher = PassphraseCipher("pw", scrypt_n=2**14)
    store = SnapshotStore(provider, write_cipher=cipher, read_cipher=cipher)
    from claude_cfg import snapshot as snap

    stored = store.store_zip(lambda i: snap.create_zip(["settings.json"], claude_dir(), i, "m"))
    path = history_dir() / stored.entry.key
    for damaged in (b"", path.read_bytes()[:20]):
        path.write_bytes(damaged)
        with pytest.raises(SnapshotDamagedError):
            store.fetch(stored.entry)


def test_status_and_core_listing_do_not_crash(isolated_home):
    newest = _history_with_two_versions()[-1]
    _damage(newest, "empty")
    cfg = set_up_default_history()
    assert len(core.list_snapshots(LocalProvider(cfg))) == 2
