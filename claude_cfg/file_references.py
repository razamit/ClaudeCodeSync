"""Files under ~/.claude that a tracked file refers to, and which of them a
snapshot may add.

Push adds a file to the snapshot when a tracked file names it, so hook and
status-line scripts, or a template CLAUDE.md points at, travel with the
config however they are spelled (``~/.claude``, ``${CLAUDE_HOME}`` or an
absolute path, with either separator).

Three rules keep a reference from capturing what it should not:

* Text inside the ``permissions`` section of a Claude settings file is never
  a source of references. A path named in an allow, deny or ask rule is being
  fenced off, not asked to be saved.
* A reference adds only a script or a Markdown file (see
  :data:`REFERENCE_RULES`): a file with an execute bit, a script extension or
  ``.md``, or one inside a top-level ``hooks/``, ``scripts/`` or ``bin/``
  folder. A hook's own output file, such as a log of every shell command,
  is none of these, so a hook command that names it does not capture it.
* A reference never adds what the deny list names: session history, caches,
  logs, machine state, or anything the exclusion filter already excludes.
  The deny list wins over the allow list.

A referenced symlink is judged by its own name and by the file it resolves
to, and both must pass. A tracked root can still name any file on purpose.
"""

import json
import os
import posixpath
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import FrozenSet, Optional, Tuple

from claude_cfg.exclusion_filter import is_excluded
from claude_cfg.file_modes import modes_supported
from claude_cfg.path_identity import path_identity
from claude_cfg.paths import CLAUDE_TOKEN

_SEPARATORS = r"[/\\]+"

# Settings files whose ``permissions`` section is not scanned for references.
SETTINGS_FILE_NAMES = frozenset({"settings.json", "settings.local.json"})
PERMISSIONS_KEY = "permissions"


@dataclass(frozen=True)
class ReferenceRules:
    """What a reference may add (any one ``allowed_*`` rule) and what it
    never adds (every ``denied_*`` rule, checked first). Names and folders
    are compared by path identity, so case and trailing dots or spaces do
    not matter."""

    allowed_extensions: FrozenSet[str]
    allowed_top_folders: FrozenSet[str]
    denied_names: FrozenSet[str]
    denied_name_prefixes: Tuple[str, ...]
    denied_suffixes: Tuple[str, ...]
    denied_top_folders: FrozenSet[str]


REFERENCE_RULES = ReferenceRules(
    allowed_extensions=frozenset({
        ".sh", ".bash", ".zsh", ".fish", ".py", ".js", ".mjs", ".cjs", ".ts", ".rb",
        ".pl", ".php", ".ps1", ".bat", ".cmd", ".md",
    }),
    allowed_top_folders=frozenset({"hooks", "scripts", "bin"}),
    denied_names=frozenset({
        "stats-cache.json", "settings.local.json", ".claude.json", "mcp-needs-auth-cache.json",
    }),
    denied_name_prefixes=(".claude.json.backup",),
    denied_suffixes=(".jsonl", ".log"),
    denied_top_folders=frozenset({
        "debug", "sessions", "paste-cache", "file-history", "telemetry", "usage-data", "cache",
    }),
)


def is_denied_for_reference(relative_path: str) -> bool:
    """True for a path the deny list names, or the exclusion filter excludes."""
    if is_excluded(relative_path):
        return True
    parts = path_identity(relative_path).split("/")
    name, rules = parts[-1], REFERENCE_RULES
    return (
        name in rules.denied_names
        or name.startswith(rules.denied_name_prefixes)
        or name.endswith(rules.denied_suffixes)
        or (len(parts) > 1 and parts[0] in rules.denied_top_folders)
    )


def is_allowed_for_reference(relative_path: str, executable: bool) -> bool:
    """True for a script or a Markdown file, by mode, extension or folder."""
    parts = path_identity(relative_path).split("/")
    extension = os.path.splitext(parts[-1])[1]
    return (
        executable
        or extension in REFERENCE_RULES.allowed_extensions
        or (len(parts) > 1 and parts[0] in REFERENCE_RULES.allowed_top_folders)
    )


def may_add_by_reference(relative_path: str, executable: bool = False) -> bool:
    """True when a reference may add the file at ``relative_path``: the deny
    list does not name it and the allow list does. ``executable`` says
    whether the file has an execute bit."""
    if is_denied_for_reference(relative_path):
        return False
    return is_allowed_for_reference(relative_path, executable)


def is_executable_file(path: Path) -> bool:
    """True when the file (after symlinks) has its owner execute bit. Never
    on Windows, which has no such bit."""
    if not modes_supported():
        return False
    try:
        return bool(os.stat(path).st_mode & stat.S_IXUSR)
    except OSError:
        return False


def _any_separator_pattern(path_text: str) -> str:
    """``path_text`` as a regex that accepts any run of / or \\ between parts.

    JSON spells a Windows path with doubled backslashes (``C:\\\\Users\\\\me``);
    this matches that spelling, the native one and the forward-slash one alike.
    """
    return _SEPARATORS.join(re.escape(part) for part in re.split(_SEPARATORS, path_text))


def _reference_pattern(claude_dir: Path) -> re.Pattern:
    """Match references to files under .claude by any spelling a config may use:
    the ~/.claude shortcut, the ${CLAUDE_HOME} token, or an absolute path."""
    bases = [
        _any_separator_pattern(str(claude_dir)),
        _any_separator_pattern("~/.claude"),
        re.escape(CLAUDE_TOKEN),
    ]
    return re.compile(r"(?:" + "|".join(bases) + r")" + _SEPARATORS + r"([\w./\\-]+)", re.IGNORECASE)


def _relative_reference(captured: str) -> str:
    """The captured tail as a posix path, with doubled separators collapsed."""
    return re.sub(_SEPARATORS, "/", captured)


def expand_referenced_files(tracked: list[str], claude_dir: Path) -> list[str]:
    """The tracked list plus every .claude file a tracked file refers to and
    a reference may add."""
    referenced: set[str] = set()
    for entry in tracked:
        path = claude_dir / entry.rstrip("/")
        if path.is_file():
            referenced.update(_references_in(path, claude_dir))
    seen = set(tracked)
    return tracked + [ref for ref in sorted(referenced) if ref not in seen]


def _references_in(path: Path, claude_dir: Path) -> set[str]:
    text = _scannable_text(path)
    if text is None:
        return set()
    base = claude_dir.resolve()
    found: set[str] = set()
    for match in _reference_pattern(claude_dir).finditer(text):
        added = _addable_reference(claude_dir, base, _relative_reference(match.group(1)))
        if added is not None:
            found.add(added)
    return found


def _addable_reference(claude_dir: Path, base: Path, named: str) -> Optional[str]:
    """The snapshot path for a reference, or None when it must not be added.

    The name as written (folded, without following symlinks) and the file it
    resolves to must both stay inside the folder and both pass
    :func:`may_add_by_reference`. The resolved path is what gets saved.
    """
    named_relative = posixpath.normpath(named)
    if named_relative.startswith("../") or named_relative in ("..", "."):
        return None
    resolved = (claude_dir / named).resolve()
    try:
        resolved_relative = resolved.relative_to(base).as_posix()
    except ValueError:
        return None
    if not resolved.is_file():
        return None
    executable = is_executable_file(resolved)
    if not may_add_by_reference(named_relative, executable):
        return None
    return resolved_relative if may_add_by_reference(resolved_relative, executable) else None


def _scannable_text(path: Path) -> Optional[str]:
    """The text to look for references in, or None when it cannot be read.

    Read as ``utf-8-sig``, so a byte order mark at the start does not stop a
    settings file from parsing. For a settings file that parses as a JSON
    object, the object is written back out without its ``permissions`` key;
    ``json.dumps`` doubles backslashes the way the raw file does. A settings
    file that is not valid JSON (half edited, say) is scanned as plain text,
    as before: its scripts still travel, and :func:`may_add_by_reference`
    still applies.
    """
    try:
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
    except OSError:
        return None
    if path_identity(path.name) not in SETTINGS_FILE_NAMES:
        return text
    try:
        settings = json.loads(text)
    except ValueError:
        return text
    if isinstance(settings, dict):
        settings = {key: value for key, value in settings.items() if key != PERMISSIONS_KEY}
    return json.dumps(settings, ensure_ascii=False)
