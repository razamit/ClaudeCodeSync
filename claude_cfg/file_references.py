"""Files under ~/.claude that a tracked file refers to, and which of them a
snapshot may add.

Push adds a file to the snapshot when a tracked file names it, so hook and
status-line scripts, or a template CLAUDE.md points at, travel with the
config however they are spelled (``~/.claude``, ``${CLAUDE_HOME}`` or an
absolute path, with either separator).

These rules keep a reference from capturing what it should not:

* Text inside the ``permissions`` section of a Claude settings file is never
  a source of references. A path named in an allow, deny or ask rule is being
  fenced off, not asked to be saved.
* A reference adds only a script or a Markdown file (see
  :data:`REFERENCE_RULES`): a file with a script extension, one that starts
  with ``#!``, a ``.md`` file, or one inside a top-level ``hooks/``,
  ``scripts/`` or ``bin/`` folder. The execute bit decides nothing, since
  some file systems mark every file executable.
* A reference never adds what the deny list names: session history, caches,
  logs, machine state, secrets (``.env`` files, ``.pem`` and ``.key``
  files), or anything the exclusion filter already excludes. The deny list
  wins over the allow list.
* In a settings file, a path a command writes its output to (right after
  ``>``, ``>>``, ``>|``, ``&>`` or ``tee`` and its options) is not a
  reference, so a hook's own log of every shell command is not captured
  even inside ``hooks/``. Only settings files hold commands; in Markdown
  and other files a ``>`` is a quote, an arrow or a tag, so it decides
  nothing there.

A referenced symlink is judged by its own name and by the file it resolves
to, and both must pass. A tracked root can still name any file on purpose.
"""

import json
import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import FrozenSet, Optional, Tuple

from claude_cfg.exclusion_filter import is_excluded
from claude_cfg.path_identity import path_identity
from claude_cfg.paths import CLAUDE_TOKEN
from claude_cfg.snapshot_names import platform_relative_path

_SEPARATORS = r"[/\\]+"

# Settings files whose ``permissions`` section is not scanned for references.
SETTINGS_FILE_NAMES = frozenset({"settings.json", "settings.local.json"})
PERMISSIONS_KEY = "permissions"
# The first bytes of a file that runs through an interpreter line, which
# may follow a UTF-8 byte order mark.
SHEBANG = b"#!"
UTF8_BYTE_ORDER_MARK = b"\xef\xbb\xbf"
# Text right before a reference in a settings file that makes it the target
# of an output redirection, then an optional opening quote, escaped the way
# JSON escapes it or not: ``>``, ``>>``, ``>|``, ``>&``, ``&>`` or ``&>>``
# (and ``2>``), or ``tee`` with any options and earlier file arguments
# (``tee -a``, ``tee --append --``, ``tee one.log``). Shell variables are not
# followed. ``> >(script)`` runs the script, so it does not count.
_SHELL_WORD = r"""(?:\\?["'][^"'\\]*\\?["']|[^\s;|&<>()`'"\\]+)"""
_OUTPUT_TARGET_BEFORE = re.compile(
    r"(?:>[|&]?|(?<![\w.-])tee(?:\s+" + _SHELL_WORD + r")*)" + r"""\s*(?:\\?["'])?$"""
)
# How far back to look for a redirection before a reference.
_OUTPUT_TARGET_LOOKBACK = 256


@dataclass(frozen=True)
class ReferenceRules:
    """What a reference may add (a script, a document or a file in a tooling
    folder) and what it never adds (every ``denied_*`` rule, checked first).
    Names and folders are compared by path identity, so case and trailing
    dots or spaces do not matter."""

    script_extensions: FrozenSet[str]
    document_extensions: FrozenSet[str]
    allowed_top_folders: FrozenSet[str]
    denied_names: FrozenSet[str]
    denied_name_prefixes: Tuple[str, ...]
    denied_suffixes: Tuple[str, ...]
    denied_top_folders: FrozenSet[str]

    @property
    def allowed_extensions(self) -> FrozenSet[str]:
        return self.script_extensions | self.document_extensions


REFERENCE_RULES = ReferenceRules(
    script_extensions=frozenset({
        ".sh", ".bash", ".zsh", ".fish", ".py", ".js", ".mjs", ".cjs", ".ts", ".rb",
        ".pl", ".php", ".ps1", ".psm1", ".bat", ".cmd", ".lua", ".awk", ".ksh", ".csh", ".nu",
        ".tsx", ".jsx", ".applescript",
    }),
    document_extensions=frozenset({".md"}),
    allowed_top_folders=frozenset({"hooks", "scripts", "bin"}),
    denied_names=frozenset({
        "stats-cache.json", "settings.local.json", ".claude.json", "mcp-needs-auth-cache.json",
        ".env",
    }),
    denied_name_prefixes=(".claude.json.backup", ".env."),
    denied_suffixes=(".jsonl", ".log", ".pem", ".key"),
    denied_top_folders=frozenset({
        "debug", "sessions", "paste-cache", "file-history", "telemetry", "usage-data", "cache",
    }),
)


def is_denied_for_reference(relative_path: str, windows: Optional[bool] = None) -> bool:
    """True for a path the deny list names, or the exclusion filter excludes.

    The path is split the way the platform will split it (``windows``, as in
    :func:`claude_cfg.snapshot_names.member_name_parts`), so ``debug\\x.md``
    counts as inside ``debug/`` on Windows.
    """
    posix_path = platform_relative_path(relative_path, windows)
    if is_excluded(posix_path):
        return True
    parts = path_identity(posix_path).split("/")
    name, rules = parts[-1], REFERENCE_RULES
    return (
        name in rules.denied_names
        or name.startswith(rules.denied_name_prefixes)
        or name.endswith(rules.denied_suffixes)
        or (len(parts) > 1 and parts[0] in rules.denied_top_folders)
    )


def is_script(relative_path: str, first_bytes: bytes) -> bool:
    """True for a file with a known script extension, or one that starts
    with ``#!``, directly or after a UTF-8 byte order mark. Save and restore
    both use this one definition; the execute bit is not part of it."""
    extension = os.path.splitext(path_identity(relative_path).split("/")[-1])[1]
    return extension in REFERENCE_RULES.script_extensions or first_bytes.startswith(
        (SHEBANG, UTF8_BYTE_ORDER_MARK + SHEBANG)
    )


def is_allowed_for_reference(
    relative_path: str, first_bytes: bytes = b"", windows: Optional[bool] = None
) -> bool:
    """True for a script, a Markdown file, or a file in a tooling folder.
    ``first_bytes`` is the start of the file's content."""
    parts = path_identity(platform_relative_path(relative_path, windows)).split("/")
    extension = os.path.splitext(parts[-1])[1]
    return (
        is_script(parts[-1], first_bytes)
        or extension in REFERENCE_RULES.document_extensions
        or (len(parts) > 1 and parts[0] in REFERENCE_RULES.allowed_top_folders)
    )


def may_add_by_reference(
    relative_path: str, first_bytes: bytes = b"", windows: Optional[bool] = None
) -> bool:
    """True when a reference may add the file at ``relative_path``: the deny
    list does not name it and the allow list does. ``first_bytes`` is the
    start of the file's content (see :func:`is_script`)."""
    if is_denied_for_reference(relative_path, windows):
        return False
    return is_allowed_for_reference(relative_path, first_bytes, windows)


def first_bytes_of(path: Path) -> bytes:
    """The first bytes of a file (after symlinks), enough for a ``#!`` after
    a byte order mark, or none when it cannot be read."""
    try:
        with open(path, "rb") as handle:
            return handle.read(len(UTF8_BYTE_ORDER_MARK + SHEBANG))
    except OSError:
        return b""


def is_output_target(text: str, reference_start: int) -> bool:
    """True when the reference starting at ``reference_start`` is where a
    command writes its output (``>> ~/.claude/log.txt``, ``| tee -a ...``).
    Meant for the commands in a settings file; in prose a ``>`` is not a
    redirection (see :func:`_references_in`)."""
    window_start = max(0, reference_start - _OUTPUT_TARGET_LOOKBACK)
    return _OUTPUT_TARGET_BEFORE.search(text, window_start, reference_start) is not None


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
    skips_output_targets = is_settings_file(path)
    found: set[str] = set()
    for match in _reference_pattern(claude_dir).finditer(text):
        if skips_output_targets and is_output_target(text, match.start()):
            continue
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
    first_bytes = first_bytes_of(resolved)
    both_pass = all(
        may_add_by_reference(relative, first_bytes, windows=False)
        for relative in (named_relative, resolved_relative)
    )
    return resolved_relative if both_pass else None


def is_settings_file(path: Path) -> bool:
    """True for a Claude settings file, whose text holds the hook and
    status-line commands."""
    return path_identity(path.name) in SETTINGS_FILE_NAMES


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
    if not is_settings_file(path):
        return text
    try:
        settings = json.loads(text)
    except ValueError:
        return text
    if isinstance(settings, dict):
        settings = {key: value for key, value in settings.items() if key != PERMISSIONS_KEY}
    return json.dumps(settings, ensure_ascii=False)
