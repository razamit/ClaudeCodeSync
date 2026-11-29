"""The keys that keep earlier encrypted versions readable after a switch.

A switch to a history without encryption can leave versions there that are
still encrypted: copies made by an earlier switch, or the versions of the
history it switches within. The config must keep naming whatever opens
them, or a restore of one fails although the key is on this computer. The
candidates are the key file the config names, the passphrase it saves, and
the tool's own key file, in that order. Each one carries the encryption
settings that keep it. The key text and the passphrase are never part of a
repr.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from claude_cfg.config import KEY_FILE_SETTING, VERIFIER_KEY, configured_key_file, encryption_settings
from claude_cfg.encryption import SnapshotCipher
from claude_cfg.history_key_file import read_private_key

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


def reading_keys(current: dict, tool_key_path: Path, cipher_factory: CipherFactory) -> List[ReadingKey]:
    """The keys this computer has for ``current``'s encrypted versions, in
    the order they are tried."""
    found: List[ReadingKey] = []
    named = configured_key_file(current)
    if named is not None:
        found.append(_key_file_reader(named, cipher_factory))
    from_passphrase = _passphrase_reader(encryption_settings(current), cipher_factory)
    if from_passphrase is not None:
        found.append(from_passphrase)
    if tool_key_path != named and tool_key_path.is_file():
        found.append(_key_file_reader(tool_key_path, cipher_factory))
    return found
