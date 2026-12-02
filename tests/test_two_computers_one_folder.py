"""G3: two computers, each with its own settings, share one chosen folder and
both auto-save. Each subfolder holds only its own computer's versions."""

import io
import json
import zipfile

from typer.testing import CliRunner

from claude_cfg.cli import app
from claude_cfg.paths import CLAUDE_CFG_HOME_ENV, CLAUDE_CONFIG_DIR_ENV, computer_id_file

runner = CliRunner()


def _as_computer(monkeypatch, root, name):
    monkeypatch.setenv(CLAUDE_CFG_HOME_ENV, str(root / name / "tool"))
    monkeypatch.setenv(CLAUDE_CONFIG_DIR_ENV, str(root / name / "claude"))
    return root / name / "claude"


def _write_settings(claude, value):
    claude.mkdir(parents=True, exist_ok=True)
    (claude / "settings.json").write_text(json.dumps({"computer": value}))


def _start():
    output = runner.invoke(app, ["session-hook", "start"]).output
    return json.loads(output)["systemMessage"] if output else ""


def _settings_in(version_file) -> dict:
    with zipfile.ZipFile(io.BytesIO(version_file.read_bytes())) as archive:
        return json.loads(archive.read("settings.json"))


def test_each_computer_keeps_only_its_own_versions(tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    drive.mkdir()
    ids = {}
    for name in ("a", "b"):
        claude = _as_computer(monkeypatch, tmp_path, name)
        _write_settings(claude, f"{name}-1")
        assert "not set up" in _start(), "nothing is saved before setup (decision row 34)"
        result = runner.invoke(app, ["folder", "use", str(drive), "--no-encrypt"])
        assert result.exit_code == 0, result.output
        assert "Saved version 1, the first version of your settings." in result.output
        assert _start() == "", "setup saved version 1, and nothing changed since"
        ids[name] = computer_id_file().read_text().strip()
    assert ids["a"] != ids["b"]
    for round_number in (2, 3):
        for name in ("a", "b"):
            claude = _as_computer(monkeypatch, tmp_path, name)
            _write_settings(claude, f"{name}-{round_number}")
            assert f"saved version {round_number}" in _start()
            runner.invoke(app, ["session-hook", "end"])
    assert sorted(p.name for p in drive.iterdir()) == sorted(ids.values())
    for name, computer_id in ids.items():
        files = sorted((drive / computer_id / "snapshots").iterdir())
        assert [_settings_in(f)["computer"] for f in files] == [f"{name}-1", f"{name}-2", f"{name}-3"]
