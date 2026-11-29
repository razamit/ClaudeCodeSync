"""Two restore rules no test could make fail before.

* A file this computer tracks whose name the deny list also names, such as
  ``history.jsonl`` in its own tracked list, lands on its own name, so the
  landing check lets it be written (``denied_destination``'s exemption).
* ``restore --from`` of another computer's history writes the files inside
  a folder that computer tracked, the same as a restore of its own history,
  while a single file only that computer tracked is still held back.
"""

from claude_cfg import core
from claude_cfg.other_history import OtherHistory
from claude_cfg.paths import claude_dir
from claude_cfg.providers.local import LocalProvider
from claude_cfg.restore_member_policy import NOT_TRACKED_REASON
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, store_raw_zip, write_files, zip_from_an_earlier_build


def test_a_denied_name_this_computer_tracks_is_restored_onto_itself():
    cfg = {"storage": "local", "tracked": ["settings.json", "notes/", "history.jsonl"]}
    provider = MemoryProvider()
    files = {"settings.json": "{}", "history.jsonl": "saved prompts", "notes/events.jsonl": "saved"}
    store_raw_zip(provider, zip_from_an_earlier_build(files, list(files)))
    write_files(claude_dir(), {"history.jsonl": "live prompts", "notes/events.jsonl": "live"})
    plan = core.prepare_pull(1, cfg, provider).plan
    assert plan.left_untouched == {}
    assert sorted(plan.to_overwrite) == ["history.jsonl", "notes/events.jsonl"]
    core.pull(1, cfg, provider)
    assert (claude_dir() / "history.jsonl").read_text() == "saved prompts"
    assert (claude_dir() / "notes/events.jsonl").read_text() == "saved"


def other_computer_with_a_folder_root(tmp_path):
    """Another computer's history: it tracks ``notes/`` and a custom single
    file, ``todo.txt``; this computer tracks only ``settings.json``."""
    source = tmp_path / "other-claude"
    write_files(source, {"settings.json": '{"other": 1}', "notes/todo.txt": "other notes",
                         "notes/deep/plan.txt": "other plan", "todo.txt": "other todo"})
    folder = tmp_path / "drive" / "laptop-aaaaaa"
    tracked = ["settings.json", "notes/", "todo.txt"]
    push_from_other_machine(LocalProvider({"local": {"path": str(folder)}}), source, tracked, "A")
    return OtherHistory(folder.resolve())


def test_restore_from_another_history_writes_inside_its_tracked_folders(tmp_path):
    cfg = {"storage": "local", "tracked": ["settings.json"]}
    prepared = core.prepare_pull_from_other(other_computer_with_a_folder_root(tmp_path), 1, cfg)
    assert sorted(prepared.plan.to_create) == ["notes/deep/plan.txt", "notes/todo.txt", "settings.json"]
    assert prepared.plan.left_untouched == {"todo.txt": NOT_TRACKED_REASON}
    core.apply_pull(prepared, cfg)
    assert (claude_dir() / "notes/deep/plan.txt").read_text() == "other plan"
    assert not (claude_dir() / "todo.txt").exists()
