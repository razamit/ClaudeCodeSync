"""A snapshot archive opened in memory: its manifest and its stored files.

Works for every schema version. Fields that only schema v4 writes
(``tracked``, ``file_hashes``, ``content_hash``) are computed from the zip
when an older snapshot lacks them, except ``tracked``, which stays None so
the caller can fall back to the local config.
"""

import io
import zipfile
from dataclasses import dataclass, field
from typing import Optional

from claude_cfg.content_hashing import content_hash, sha256_hex
from claude_cfg.file_modes import stored_permission_bits
from claude_cfg.snapshot import MANIFEST_NAME, check_member_name, read_manifest


@dataclass(frozen=True)
class SnapshotContents:
    """``member_modes`` holds the saved permission bits of each member that
    has them (see :mod:`claude_cfg.file_modes`); restore uses them only for
    files it creates."""

    manifest: dict
    stored_files: dict[str, bytes]
    member_modes: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_zip(cls, zip_bytes: bytes) -> "SnapshotContents":
        """Read every member, refusing unsafe names before anything is used."""
        manifest = read_manifest(zip_bytes)
        stored_files: dict[str, bytes] = {}
        member_modes: dict[str, int] = {}
        with zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r") as archive:
            for entry in archive.infolist():
                name = entry.filename
                if name == MANIFEST_NAME or name.endswith("/"):
                    continue
                check_member_name(name)
                stored_files[name] = archive.read(entry)
                bits = stored_permission_bits(entry)
                if bits is not None:
                    member_modes[name] = bits
        return cls(manifest=manifest, stored_files=stored_files, member_modes=member_modes)

    @property
    def schema_version(self) -> int:
        return int(self.manifest.get("schema_version", 1))

    @property
    def tracked(self) -> Optional[list[str]]:
        """The tracked list recorded at push, or None for schema 1 to 3."""
        tracked = self.manifest.get("tracked")
        if isinstance(tracked, list) and all(isinstance(t, str) for t in tracked):
            return tracked
        return None

    def file_hashes(self) -> dict[str, str]:
        """``{path: sha256}`` of the stored bytes, always computed from the zip.

        The manifest's own copy is not trusted for restore decisions, since
        the bytes in the archive are what actually gets written.
        """
        return {name: sha256_hex(content) for name, content in sorted(self.stored_files.items())}

    def content_hash(self) -> str:
        return content_hash(self.file_hashes())
