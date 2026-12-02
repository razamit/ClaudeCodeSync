"""Telling a real change to a volatile file from one Claude Code made by itself.

Claude Code rewrites the ``lastUpdated`` value of a marketplace in
``plugins/known_marketplaces.json`` whenever it refreshes that marketplace,
which is on most session starts (see :mod:`claude_cfg.volatile_paths`). Two
copies of the file that differ only there hold the same marketplaces, so the
restore plan treats them as matching: it neither lists nor writes the file.

Each rule reduces a parsed file to the part that matters. When either copy is
not valid JSON, or does not have the shape the rule expects, the copies do
not count as matching here and the plain byte comparison decides.
"""

import json
from typing import Callable, Dict, Optional

from claude_cfg.content_hashing import sha256_hex
from claude_cfg.path_identity import path_identity

MARKETPLACE_TIMESTAMP_KEY = "lastUpdated"

# Reduces a parsed JSON document to the values a user sets, or returns None
# when the document does not have the expected shape.
StableValuesRule = Callable[[object], Optional[object]]


def marketplaces_without_timestamps(parsed: object) -> Optional[dict]:
    """Every marketplace entry without its ``lastUpdated`` value.

    The expected shape is an object that maps each marketplace name to an
    object. Anything else returns None.
    """
    if not isinstance(parsed, dict):
        return None
    if not all(isinstance(entry, dict) for entry in parsed.values()):
        return None
    return {
        name: {key: value for key, value in entry.items() if key != MARKETPLACE_TIMESTAMP_KEY}
        for name, entry in parsed.items()
    }


# Keyed by the path's comparison form (see :func:`path_identity`).
STABLE_VALUES_RULES: Dict[str, StableValuesRule] = {
    "plugins/known_marketplaces.json": marketplaces_without_timestamps,
}


def same_apart_from_volatile_values(
    relative_path: str, first_content: bytes, second_content: bytes
) -> bool:
    """True when both copies of ``relative_path`` differ at most in values
    Claude Code rewrites by itself. False for a path with no rule, for a
    real difference, and whenever either copy cannot be read by the rule."""
    rule = STABLE_VALUES_RULES.get(path_identity(relative_path))
    if rule is None:
        return False
    first_values = _stable_values_text(rule, first_content)
    second_values = _stable_values_text(rule, second_content)
    return first_values is not None and first_values == second_values


def stable_values_hash(relative_path: str, content: bytes) -> Optional[str]:
    """A hash of the values in ``content`` that Claude Code does not rewrite
    by itself, or None for a path with no rule or content the rule cannot
    read. Two copies with the same hash differ at most in volatile values.

    A restore records it for each file it writes that has a rule, so undo
    can tell Claude Code's own refresh from an edit (see
    :meth:`claude_cfg.undo_manager.UndoManager.changed_since_pull`).
    """
    rule = STABLE_VALUES_RULES.get(path_identity(relative_path))
    if rule is None:
        return None
    values = _stable_values_text(rule, content)
    return None if values is None else sha256_hex(values.encode("utf-8"))


def _stable_values_text(rule: StableValuesRule, content: bytes) -> Optional[str]:
    """The rule's values as canonical JSON text, so ``1``, ``1.0`` and
    ``true`` stay different. None when the content is not usable JSON."""
    try:
        parsed = json.loads(content)
    except (ValueError, RecursionError):
        return None
    stable_values = rule(parsed)
    if stable_values is None:
        return None
    return json.dumps(stable_values, sort_keys=True)
