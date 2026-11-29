"""Showing a session notice at most once a day.

The session-start hook runs at every session. A notice about something the
user may not be able to fix right away, such as a history folder whose sync
app is not running, would otherwise repeat in every session. The day it was
last shown is kept per kind of notice in a small file in the tool's folder.
"""

import json
from datetime import date
from pathlib import Path
from typing import Callable

from claude_cfg.private_file import read_json_or_none, write_private_bytes


def _today_text() -> str:
    return date.today().isoformat()


class DailyNoticeGate:
    """Says whether a notice of one kind may be shown today, and records it."""

    def __init__(self, path: Path, today: Callable[[], str] = _today_text) -> None:
        self._path = path
        self._today = today

    def allow(self, kind: str) -> bool:
        """True the first time ``kind`` is asked about on a given day.

        When the record cannot be read or written the notice is shown,
        since showing it twice is better than never.
        """
        today = self._today()
        record = read_json_or_none(self._path)
        record = record if isinstance(record, dict) else {}
        if record.get(kind) == today:
            return False
        record[kind] = today
        try:
            write_private_bytes(self._path, json.dumps(record).encode("utf-8"))
        except OSError:
            pass
        return True
