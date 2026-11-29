"""The keys that keep earlier encrypted versions readable after a switch.

A switch to a history without encryption can leave versions there that are
still encrypted: copies made by an earlier switch, or the versions of the
history it switches within. The config must keep naming whatever opens
them, or a restore of one fails although the key is on this computer. The
candidates, in the order they are tried:

1. the key file the config names;
2. the passphrase the config saves;
3. the tool's own key file;
4. the passphrase and the key file in each copy of an old config
   (:mod:`claude_cfg.config_backup`), newest first, kept when a switch
   dropped them, so the way back opens those versions on the same computer
   with no further step. A copy that cannot be read is passed over;
5. ``CLAUDE_CFG_PASSPHRASE``, when it is set.

Each one carries the encryption settings that keep it. A passphrase a copy
holds comes before the variable, so when both hold the same one it is
carried as a saved passphrase. The variable's passphrase is never written
into the config: with it, the settings are empty, the variable keeps being
what opens those versions, and :attr:`ReadingKey.from_environment` says so.
The key text and the passphrase are never part of a repr.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Mapping, Optional, Tuple

from claude_cfg.config import KEY_FILE_SETTING, VERIFIER_KEY, configured_key_file, encryption_settings
from claude_cfg.encryption import SnapshotCipher
from claude_cfg.history_key_file import read_private_key
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR

PASSPHRASE_SETTING = "passphrase"
CipherFactory = Callable[[str], SnapshotCipher]


class _LazyCipher:
    """A cipher whose key is read the first time a version is opened."""

    def __init__(self, key_source: Callable[[], str], cipher_factory: CipherFactory) -> None:
        self._key_source = key_source
        self._cipher_factory = cipher_factory
        self._cipher: Optional[SnapshotCipher] = None

    def __repr__(self) -> str:
        return "_LazyCipher()"

    def _resolved(self) -> SnapshotCipher:
        if self._cipher is None:
            self._cipher = self._cipher_factory(self._key_source())
        return self._cipher

    def encrypt(self, plaintext: bytes) -> bytes:
        return self._resolved().encrypt(plaintext)

    def decrypt(self, envelope: bytes) -> bytes:
        return self._resolved().decrypt(envelope)


@dataclass(frozen=True)
class ReadingKey:
    """One way this computer opens encrypted versions, and the settings
    that keep it in a config whose encryption is off."""

    cipher: SnapshotCipher = field(repr=False)
    settings: dict = field(repr=False)
    # Only CLAUDE_CFG_PASSPHRASE holds this one; it is never saved.
    from_environment: bool = False


@dataclass(frozen=True)
class ReadingKeySources:
    """Where reading keys come from besides the config itself."""

    tool_key_path: Path
    cipher_factory: CipherFactory = field(repr=False)
    environment: Mapping[str, str] = field(default_factory=lambda: os.environ, repr=False)
    # Every copy of an old config, newest first.
    old_configs: Tuple[Path, ...] = ()


def _key_file_reader(path: Path, cipher_factory: CipherFactory) -> ReadingKey:
    return ReadingKey(
        _LazyCipher(lambda: read_private_key(path), cipher_factory), {KEY_FILE_SETTING: str(path)}
    )


def _passphrase_reader(section: dict, cipher_factory: CipherFactory) -> Optional[ReadingKey]:
    passphrase = section.get(PASSPHRASE_SETTING)
    if not passphrase:
        return None
    settings = {PASSPHRASE_SETTING: str(passphrase)}
    if section.get(VERIFIER_KEY):
        settings[VERIFIER_KEY] = section[VERIFIER_KEY]
    return ReadingKey(_LazyCipher(lambda: str(passphrase), cipher_factory), settings)


def _old_config_section(path: Path) -> dict:
    """The encryption section of an old config copy; empty when unreadable."""
    try:
        old_config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return encryption_settings(old_config) if isinstance(old_config, dict) else {}


class _ReadingKeyList:
    """Collects reading keys, each passphrase and key file once."""

    def __init__(self, cipher_factory: CipherFactory) -> None:
        self.found: List[ReadingKey] = []
        self._cipher_factory = cipher_factory
        self._passphrases: set = set()
        self._key_files: set = set()

    def add_key_file(self, path: Optional[Path], must_exist: bool = True) -> None:
        """``must_exist`` false keeps a key file the config names even when it
        is missing, so opening a version says so instead of skipping it."""
        if path is None or path in self._key_files or (must_exist and not path.is_file()):
            return
        self._key_files.add(path)
        self.found.append(_key_file_reader(path, self._cipher_factory))

    def add_passphrase(self, section: dict) -> None:
        reader = _passphrase_reader(section, self._cipher_factory)
        passphrase = str(section.get(PASSPHRASE_SETTING) or "")
        if reader is None or passphrase in self._passphrases:
            return
        self._passphrases.add(passphrase)
        self.found.append(reader)

    def add_environment_passphrase(self, passphrase: str) -> None:
        if not passphrase or passphrase in self._passphrases:
            return
        self._passphrases.add(passphrase)
        self.found.append(ReadingKey(_LazyCipher(lambda: passphrase, self._cipher_factory), {}, from_environment=True))


def reading_keys(current: dict, sources: ReadingKeySources) -> List[ReadingKey]:
    """The keys this computer has for ``current``'s encrypted versions, in
    the order they are tried."""
    keys = _ReadingKeyList(sources.cipher_factory)
    keys.add_key_file(configured_key_file(current), must_exist=False)
    keys.add_passphrase(encryption_settings(current))
    keys.add_key_file(sources.tool_key_path)
    for old_config in sources.old_configs:
        old_section = _old_config_section(old_config)
        keys.add_passphrase(old_section)
        keys.add_key_file(_absolute_path(old_section.get(KEY_FILE_SETTING)))
    keys.add_environment_passphrase(sources.environment.get(PASSPHRASE_ENV_VAR, ""))
    return keys.found


def _absolute_path(raw: object) -> Optional[Path]:
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw).expanduser()
    return path if path.is_absolute() else None
