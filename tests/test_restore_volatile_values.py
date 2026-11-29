"""A restore leaves ``plugins/known_marketplaces.json`` alone when it differs
from the version only in the ``lastUpdated`` values Claude Code rewrites."""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg import core
from claude_cfg import snapshot as snap
from claude_cfg.backup_manager import BackupManager
from claude_cfg.cli import app, output
from claude_cfg.content_transform import PathTokenTransform
from claude_cfg.default_history import load_or_create_config
from claude_cfg.paths import backups_dir, claude_dir
from claude_cfg.providers import get_provider
from claude_cfg.restore_plan import RestorePlanner
from claude_cfg.snapshot_contents import SnapshotContents
from claude_cfg.volatile_paths import VOLATILE_PATHS
from claude_cfg.volatile_values import (
    STABLE_VALUES_RULES,
    marketplaces_without_timestamps,
    same_apart_from_volatile_values,
)
from tests.sync_helpers import write_files

runner = CliRunner()
MARKETPLACES = "plugins/known_marketplaces.json"
OFFICIAL_SOURCE = {"source": "github", "repo": "anthropics/claude-plugins-official"}


def marketplaces_text(last_updated: str, extra: bool = False) -> str:
    """The file as Claude Code writes it, with the install path inside this
    machine's Claude folder, so the snapshot stores it as a token."""
    entries = {"official": _entry(OFFICIAL_SOURCE, "official", last_updated)}
    if extra:
        entries["mine"] = _entry({"source": "github", "repo": "me/mine"}, "mine", last_updated)
    return json.dumps(entries, indent=2)


def _entry(source: dict, name: str, last_updated: str) -> dict:
    return {
        "source": source,
        "installLocation": str(claude_dir() / "plugins" / "marketplaces" / name),
        "lastUpdated": last_updated,
    }


def as_bytes(parsed: object) -> bytes:
    return json.dumps(parsed).encode("utf-8")


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def two_versions(isolated_home):
    """Version 1 and 2 differ in CLAUDE.md. Since version 2 Claude Code has
    refreshed the marketplace again, so only its ``lastUpdated`` differs."""
    write_files(claude_dir(), {"CLAUDE.md": "# one", MARKETPLACES: marketplaces_text("2026-11-01")})
    load_or_create_config()
    invoke("save", "first")
    write_files(claude_dir(), {"CLAUDE.md": "# two", MARKETPLACES: marketplaces_text("2026-11-28")})
    invoke("save", "second")
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-29")})
    assert b"${CLAUDE_HOME}" in stored_marketplaces(1), "the snapshot holds a token"
    return claude_dir()


def invoke(*args, expected_exit=0):
    result = runner.invoke(app, list(args))
    assert result.exit_code == expected_exit, result.output
    return result.output


def stored_marketplaces(point: int) -> bytes:
    cfg = load_or_create_config()
    prepared = core.prepare_pull(point, cfg, get_provider(cfg))
    return prepared.contents.stored_files[MARKETPLACES]


def text_of(relative_path: str) -> str:
    return (claude_dir() / relative_path).read_text()


def parsed_marketplaces() -> dict:
    return json.loads(text_of(MARKETPLACES))


# The rule on its own.


def test_only_last_updated_differs():
    first = as_bytes({"official": {"source": OFFICIAL_SOURCE, "lastUpdated": "1"}})
    second = as_bytes({"official": {"lastUpdated": "2", "source": OFFICIAL_SOURCE}})
    assert same_apart_from_volatile_values(MARKETPLACES, first, second)


def test_a_case_variant_of_the_path_uses_the_same_rule():
    first, second = as_bytes({"m": {"lastUpdated": "1"}}), as_bytes({"m": {"lastUpdated": "2"}})
    assert same_apart_from_volatile_values("Plugins/Known_Marketplaces.json", first, second)


@pytest.mark.parametrize("second", [
    {"official": {"source": {"source": "github", "repo": "fork/official"}, "lastUpdated": "2"}},
    {"official": {"source": OFFICIAL_SOURCE, "lastUpdated": "2"}, "mine": {"lastUpdated": "2"}},
    {},
    {"official": {"source": OFFICIAL_SOURCE, "lastUpdated": "2", "autoUpdate": True}},
])
def test_a_real_difference_is_not_ignored(second):
    first = as_bytes({"official": {"source": OFFICIAL_SOURCE, "lastUpdated": "1"}})
    assert not same_apart_from_volatile_values(MARKETPLACES, first, as_bytes(second))


def test_values_that_python_calls_equal_stay_different():
    first, second = as_bytes({"m": {"autoUpdate": True}}), as_bytes({"m": {"autoUpdate": 1}})
    assert not same_apart_from_volatile_values(MARKETPLACES, first, second)


@pytest.mark.parametrize("unusable", [b"not json {", b"\xff\xfe", b"[]", b'{"m": "x"}', b"null"])
def test_invalid_json_or_an_unexpected_shape_is_left_to_the_plain_comparison(unusable):
    valid = as_bytes({"m": {"lastUpdated": "1"}})
    assert not same_apart_from_volatile_values(MARKETPLACES, valid, unusable)
    assert not same_apart_from_volatile_values(MARKETPLACES, unusable, valid)
    assert not same_apart_from_volatile_values(MARKETPLACES, unusable, unusable)


def test_other_files_have_no_rule():
    first, second = as_bytes({"m": {"lastUpdated": "1"}}), as_bytes({"m": {"lastUpdated": "2"}})
    assert not same_apart_from_volatile_values("plugins/installed_plugins.json", first, second)
    assert not same_apart_from_volatile_values("settings.json", first, second)


def test_every_rule_is_for_a_volatile_path():
    assert set(STABLE_VALUES_RULES) <= VOLATILE_PATHS
    assert marketplaces_without_timestamps({"m": {"lastUpdated": "1", "a": 2}}) == {"m": {"a": 2}}


def test_the_planner_takes_the_check_it_is_given(tmp_path):
    source, target = tmp_path / "a" / ".claude", tmp_path / "b" / ".claude"
    write_files(source, {"notes.md": "old"})
    write_files(target, {"notes.md": "new"})
    contents = SnapshotContents.from_zip(snap.create_zip(["notes.md"], source, 1, "m"))
    transform = PathTokenTransform(home=target.parent, sep="/", python="python3")
    calls = []

    def always_same(relative_path, first, second):
        calls.append(relative_path)
        return True

    planner = RestorePlanner(transform, volatile_values_check=always_same)
    plan = planner.plan(contents, target, ["notes.md"], exact=False)
    assert plan.unchanged == ["notes.md"] and calls == ["notes.md"]


# What the commands do with the file.


def test_dry_run_and_restore_leave_a_timestamp_only_change_alone(two_versions):
    before = text_of(MARKETPLACES)
    preview = invoke("restore", "--dry-run", "--point", "1")
    assert "~ CLAUDE.md" in preview and MARKETPLACES not in preview
    restored = invoke("restore", "--point", "1")
    assert "1 overwritten" in restored
    assert text_of("CLAUDE.md") == "# one"
    assert text_of(MARKETPLACES) == before
    [backup] = BackupManager(backups_dir()).list_backups()
    assert backup.manifest.overwritten == ["CLAUDE.md"]
    assert MARKETPLACES not in backup.manifest.written_hashes


def test_diff_counts_it_as_unchanged(two_versions):
    shown = invoke("diff", "--point", "1")
    assert "~ CLAUDE.md" in shown and MARKETPLACES not in shown


def test_only_plugins_folder_finds_nothing_to_change(two_versions):
    before = text_of(MARKETPLACES)
    preview = invoke("restore", "--dry-run", "--point", "1", "--only", "plugins/")
    assert MARKETPLACES not in preview.replace("Only: plugins/", "")
    restored = invoke("restore", "--point", "1", "--only", "plugins/")
    assert "0 overwritten" in restored and "Nothing changed, so no backup was made." in restored
    assert text_of(MARKETPLACES) == before


def test_exact_neither_rewrites_nor_deletes_it(two_versions):
    before = text_of(MARKETPLACES)
    invoke("restore", "--point", "1", "--exact", "--yes")
    assert text_of("CLAUDE.md") == "# one"
    assert text_of(MARKETPLACES) == before


def test_undo_after_another_refresh_reverts_the_rest(two_versions):
    invoke("restore", "--point", "1")
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-30")})
    invoke("undo")
    assert text_of("CLAUDE.md") == "# two"
    assert parsed_marketplaces()["official"]["lastUpdated"] == "2026-11-30"


def test_a_real_marketplace_change_is_listed_and_restored(two_versions):
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-29", extra=True)})
    preview = invoke("restore", "--dry-run", "--point", "1")
    assert f"~ {MARKETPLACES}" in preview
    invoke("restore", "--point", "1")
    assert parsed_marketplaces() == json.loads(marketplaces_text("2026-11-01"))
    [backup] = BackupManager(backups_dir()).list_backups()
    assert sorted(backup.manifest.overwritten) == ["CLAUDE.md", MARKETPLACES]


def test_invalid_json_on_disk_falls_back_to_the_plain_comparison(two_versions):
    write_files(claude_dir(), {MARKETPLACES: "not json {"})
    preview = invoke("restore", "--dry-run", "--point", "1")
    assert f"~ {MARKETPLACES}" in preview
    invoke("restore", "--point", "1")
    assert parsed_marketplaces() == json.loads(marketplaces_text("2026-11-01"))
