"""Versions an earlier setup left on a computer that lost its config.

Deleting ``config.json`` is the only way to start over. These helpers set a
computer up for real, save a second version, spoil what was saved in one of
the ways a setup from nothing must never trip over (decision row 37), then
delete the config. Every kind leaves two versions.
"""

import json
import os
import stat
import sys
from pathlib import Path
from typing import Dict, List

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.passphrase_verifier import create_verifier
from claude_cfg.paths import claude_dir, config_file, history_key_file
from tests.sync_helpers import write_files

runner = CliRunner()

PLAIN = "plain"
KEY_GONE = "encrypted, key file gone"
PASSPHRASE = "encrypted with a passphrase"
DAMAGED = "damaged"
UNREADABLE = "unreadable"
SPOILED_KINDS = [KEY_GONE, PASSPHRASE, DAMAGED, UNREADABLE]


def invoke(*arguments):
    result = runner.invoke(app, [str(argument) for argument in arguments])
    return result.exit_code, result.output


def _save(model: str, label: str) -> None:
    write_files(claude_dir(), {"settings.json": json.dumps({"model": model})})
    code, text = invoke("save", label)
    assert code == 0, text


def _encrypt_with_passphrase(monkeypatch) -> None:
    """The next save is encrypted with a passphrase this config does not
    keep, given only in the variable, which goes away afterwards."""
    config = json.loads(config_file().read_text())
    config["encryption"] = {"enabled": True, "passphrase_verifier": create_verifier("only in the variable")}
    config_file().write_text(json.dumps(config))
    monkeypatch.setenv(PASSPHRASE_ENV_VAR, "only in the variable")


def leave_versions(kind: str, setup: List, history: Path, monkeypatch) -> Dict[str, bytes]:
    """Set up with ``setup`` (a ``folder`` command), save a second version
    into ``history``, spoil the versions as ``kind`` says, forget the setup.
    Returns each version file's name and bytes, as :func:`contents` does."""
    encrypt = ["--encrypt"] if kind == KEY_GONE else (["--no-encrypt"] if setup[1] == "use" else [])
    code, text = invoke(*setup, *encrypt)
    assert code == 0, text
    if kind == PASSPHRASE:
        _encrypt_with_passphrase(monkeypatch)
    _save("sonnet", "second")
    monkeypatch.delenv(PASSPHRASE_ENV_VAR, raising=False)
    config_file().unlink()
    if kind == KEY_GONE:
        history_key_file().unlink()
    if kind == DAMAGED:
        for version in version_paths(history):
            version.write_bytes(b"damaged")
    left = contents(history)
    assert len(left) == 2
    if kind == UNREADABLE:
        for version in version_paths(history):
            version.chmod(0)
    return left


def skip_unless_possible(kind: str) -> None:
    if kind != UNREADABLE:
        return
    if sys.platform == "win32" or os.geteuid() == 0:
        pytest.skip("an unreadable file needs POSIX modes and a user other than root")


def version_paths(history: Path) -> List[Path]:
    return sorted((history / "snapshots").iterdir())


def contents(history: Path) -> Dict[str, bytes]:
    """Each version file's name and bytes, made readable again first."""
    found = {}
    for version in version_paths(history):
        version.chmod(stat.S_IRUSR | stat.S_IWUSR)
        found[version.name] = version.read_bytes()
    return found
