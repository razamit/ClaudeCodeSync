"""The machine fingerprint kept in the tool's folder beside the computer id.

Only a SHA-256 hash of the machine identifier is kept, taken over a fixed
label followed by the identifier, so the stored text is useless anywhere
else and the identifier itself is never written or shown. The file lives in
the tool's own folder, which a chosen history folder may never contain
(see :func:`claude_cfg.history_folder.resolve_chosen_folder`), and versions
hold only the Claude folder, so it never reaches the chosen folder or a version.
"""

import hashlib
import re
from pathlib import Path
from typing import Optional

from claude_cfg.private_file import write_private_bytes

FINGERPRINT_LABEL = "config-history machine fingerprint v1\n"
FINGERPRINT_PREFIX = "sha256:"
_FINGERPRINT_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")


def fingerprint_of(machine_identifier: str) -> str:
    """``sha256:<hex>`` of the label and ``machine_identifier``."""
    digest = hashlib.sha256((FINGERPRINT_LABEL + machine_identifier).encode("utf-8")).hexdigest()
    return FINGERPRINT_PREFIX + digest


def is_fingerprint(text: str) -> bool:
    return bool(_FINGERPRINT_PATTERN.match(text))


class MachineFingerprintStore:
    """Loads and saves the fingerprint of the machine this tool folder belongs to."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> Optional[str]:
        """The saved fingerprint, or None when there is none or it is not valid."""
        try:
            text = self._path.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            return None
        return text if is_fingerprint(text) else None

    def save(self, fingerprint: str) -> None:
        write_private_bytes(self._path, (fingerprint + "\n").encode("utf-8"))
