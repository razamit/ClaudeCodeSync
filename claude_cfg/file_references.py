"""Files under ~/.claude that a tracked file refers to, and which of them a
snapshot may add.

Push adds a file to the snapshot when a tracked file names it, so hook and
status-line scripts, or a template CLAUDE.md points at, travel with the
config however they are spelled (``~/.claude``, ``${CLAUDE_HOME}`` or an
absolute path, with either separator).

Two rules keep a reference from capturing what it should not:

* Text inside the ``permissions`` section of a Claude settings file is never
  a source of references. A path named in an allow, deny or ask rule is being
  fenced off, not asked to be saved.
* A reference never adds a file :func:`may_add_by_reference` refuses: session
  history, caches, logs, machine state, or anything the exclusion filter
  already excludes. A tracked root can still name such a file on purpose.
"""

import json
import re
from pathlib import Path
from typing import Optional

from claude_cfg.exclusion_filter import is_excluded
from claude_cfg.path_identity import path_identity
from claude_cfg.paths import CLAUDE_TOKEN

_SEPARATORS = r"[/\\]+"

# Settings files whose ``permissions`` section is not scanned for references.
SETTINGS_FILE_NAMES = frozenset({"settings.json", "settings.local.json"})
PERMISSIONS_KEY = "permissions"

# The files a reference may never add, compared by path identity (so case
# and trailing dots or spaces do not matter). Anything the exclusion filter
# excludes is refused as well.
NEVER_ADDED_BY_REFERENCE_NAMES = frozenset(
    {"stats-cache.json", "settings.local.json", ".claude.json"}
)
NEVER_ADDED_BY_REFERENCE_NAME_PREFIXES = (".claude.json.backup",)
NEVER_ADDED_BY_REFERENCE_SUFFIXES = (".jsonl", ".log")


def may_add_by_reference(relative_path: str) -> bool:
    """False for a file a reference must never pull into a snapshot."""
    if is_excluded(relative_path):
        return False
    name = path_identity(relative_path).split("/")[-1]
    return not (
        name in NEVER_ADDED_BY_REFERENCE_NAMES
        or name.startswith(NEVER_ADDED_BY_REFERENCE_NAME_PREFIXES)
        or name.endswith(NEVER_ADDED_BY_REFERENCE_SUFFIXES)
    )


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
        referenced_path = (claude_dir / _relative_reference(match.group(1))).resolve()
        try:
            safe_relative = referenced_path.relative_to(base).as_posix()
        except ValueError:
            continue
        if referenced_path.is_file() and may_add_by_reference(safe_relative):
            found.add(safe_relative)
    return found


def _scannable_text(path: Path) -> Optional[str]:
    """The text to look for references in, or None when it cannot be read.

    For a settings file that parses as a JSON object, the object is written
    back out without its ``permissions`` key; ``json.dumps`` doubles
    backslashes the way the raw file does. A settings file that is not valid
    JSON (half edited, say) is scanned as plain text, as before: its scripts
    still travel, and :func:`may_add_by_reference` still applies.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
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
