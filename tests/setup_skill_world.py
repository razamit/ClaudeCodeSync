"""What the setup skill's text says, and computers to check it against.

:class:`SetupSkillText` pulls out of ``skills/setup/SKILL.md`` the commands,
option names, JSON keys, ``setup`` values and output fragments the skill
tells the model to use or look for. :class:`SetupWorld` gives each test a
chosen folder and several computers (each its own tool folder, Claude folder
and fake machine identifier), and runs the CLI the way the plugin does, as
``config-history``. The tests in ``test_setup_skill_commands.py`` and
``test_setup_skill_messages.py`` tie one to the other, so a skill that names
a flag, a key or a message the tool does not have fails a test.
"""

import errno
import json
import os
import re
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Set

from typer.testing import CliRunner

from claude_cfg.cli import app
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.passphrase_verifier import create_verifier
from claude_cfg.paths import (
    CLAUDE_CFG_HOME_ENV,
    CLAUDE_CONFIG_DIR_ENV,
    autosave_lock_file,
    claude_dir,
    computer_id_file,
    config_file,
    history_key_file,
)
from claude_cfg.program_name import PLUGIN_PROGRAM_NAME, PROGRAM_NAME_ENV
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import write_files
from tests.test_plugin_manifest import skill_body

PROGRAM = PLUGIN_PROGRAM_NAME
_COMMAND = re.compile(r"`(" + PROGRAM + r" [^`]+)`")
_OPTION = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
_BACKTICKED_WORD = re.compile(r"`([a-z][a-z_]*)`")
# `setup` is "folder", `setup` was not "backend", or "... when it is "default"".
_SETUP_VALUE = re.compile(r'(?:`setup`|when it) (?:is|was)(?: not)? "([a-z]+)"')
# A fragment the skill waits for: `says "x"`, `starts with "x"`, `says "x" or "y"`,
# or `the "x" line`.
_KEYED = re.compile(r'(?:says|starts with) ((?:"[^"]+"(?: or )?)+)')
_LINE = re.compile(r'the "([^"]+)" line')
_QUOTED = re.compile(r'"([^"]+)"')
# Backticked lowercase words in the skill that are not JSON keys.
NOT_JSON_KEYS = {"cat"}


class SetupSkillText:
    """The parts of the setup skill that name something in the tool."""

    def __init__(self, text: Optional[str] = None) -> None:
        self.text = skill_body("setup") if text is None else text

    def commands(self) -> List[str]:
        """Every backticked ``config-history ...`` command, in order, once each."""
        return list(dict.fromkeys(_COMMAND.findall(self.text)))

    def options(self) -> Set[str]:
        return set(_OPTION.findall(self.text))

    def json_keys(self) -> Set[str]:
        return set(_BACKTICKED_WORD.findall(self.text)) - NOT_JSON_KEYS

    def setup_values(self) -> Set[str]:
        return set(_SETUP_VALUE.findall(self.text))

    def fragments(self) -> Set[str]:
        found = set(_LINE.findall(self.text))
        for group in _KEYED.findall(self.text):
            found.update(_QUOTED.findall(group))
        return found


@dataclass(frozen=True)
class Ran:
    exit_code: int
    output: str

    @property
    def text(self) -> str:
        """The output on one line, so a wrapped message still matches."""
        return " ".join(self.output.split())

    def json(self) -> dict:
        return json.loads(self.output)


class SetupWorld:
    """A chosen folder and computers named by short strings."""

    def __init__(self, root: Path, monkeypatch, identity) -> None:
        self.root = root
        self.drive = root / "Google Drive" / "My Drive" / "Backups"
        self.drive.mkdir(parents=True)
        self._monkeypatch = monkeypatch
        self._identity = identity
        monkeypatch.setenv(PROGRAM_NAME_ENV, PROGRAM)

    def use(self, name: str) -> None:
        self._monkeypatch.setenv(CLAUDE_CFG_HOME_ENV, str(self.root / name / "tool"))
        self._monkeypatch.setenv(CLAUDE_CONFIG_DIR_ENV, str(self.root / name / "claude"))
        self._identity.value = f"machine-identifier-of-{name}"

    def copy_computer(self, source: str, target: str) -> None:
        shutil.copytree(self.root / source, self.root / target)

    def run(self, *arguments) -> Ran:
        result = CliRunner().invoke(app, [str(argument) for argument in arguments])
        return Ran(result.exit_code, result.output)

    def run_skill_command(self, filled: str) -> Ran:
        """A filled skill command, such as ``config-history folder show --json``."""
        words = shlex.split(filled)
        assert words[0] == PROGRAM, filled
        return self.run(*words[1:])

    def save(self, settings: str, label: str) -> None:
        """Save a version on the current computer. A computer that saves has
        been set up (decision row 34): with no config yet, it is set up with
        the default local history first, as ``folder use-default`` does."""
        set_up_default_history()
        write_files(claude_dir(), {"settings.json": json.dumps({"value": settings})})
        ran = self.run("save", label)
        assert ran.exit_code == 0, ran.output

    def write_claude_file(self, relative: str, text: str) -> None:
        write_files(claude_dir(), {relative: text})

    def subfolder(self) -> Path:
        """The current computer's subfolder of the chosen folder."""
        return self.drive / computer_id_file().read_text().strip()

    def key_copy(self, name: str) -> Path:
        """A copy of the current computer's key file, as a user keeps one."""
        copy = self.root / f"{name}-key-copy.key"
        shutil.copyfile(history_key_file(), copy)
        copy.chmod(0o600)
        return copy

    def move_key_away(self) -> Path:
        moved = self.root / "moved-away.key"
        history_key_file().rename(moved)
        return moved

    def forget_setup(self) -> None:
        """Delete the current computer's config, the only way to start over:
        what the earlier setup saved stays (decision row 37)."""
        config_file().unlink()

    def refuse_renaming(self, folder: Path) -> None:
        """Renaming ``folder`` fails, as for a folder this user may not
        rename, such as one marked immutable or denied by an access list."""
        rename = os.rename

        def refused(source, destination):
            if Path(source) == folder:
                raise PermissionError(errno.EPERM, "Operation not permitted")
            rename(source, destination)

        self._monkeypatch.setattr(os, "rename", refused)

    def hold_switch_lock(self) -> None:
        autosave_lock_file().parent.mkdir(parents=True, exist_ok=True)
        autosave_lock_file().write_text("12345\n")

    def encrypt_with_variable_passphrase(self, passphrase: str) -> None:
        """Encryption with a passphrase this config does not save, given in
        CLAUDE_CFG_PASSPHRASE for the rest of the test."""
        config = json.loads(config_file().read_text())
        config["encryption"] = {"enabled": True, "passphrase_verifier": create_verifier(passphrase)}
        config_file().write_text(json.dumps(config))
        self._monkeypatch.setenv(PASSPHRASE_ENV_VAR, passphrase)

    def make_backend(self, backend: Path) -> None:
        """Turn the current computer's config into a local backend set up with ``init``."""
        config = json.loads(config_file().read_text())
        config.pop("automatic_default", None)
        config["local"] = {"path": str(backend)}
        config.setdefault("autosave", {}).pop("enabled", None)
        config_file().write_text(json.dumps(config))
