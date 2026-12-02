"""A long label makes a short file name, never "File name too long", and the
full label is still what the history shows."""

import unicodedata

from claude_cfg import core
from claude_cfg.paths import claude_dir
from claude_cfg.providers import get_provider
from claude_cfg.snapshot_keys import (
    MAX_SLUG_BYTES,
    MAX_SLUG_CHARACTERS,
    format_snapshot_key,
    parse_snapshot_key,
    slugify,
)
from tests.sync_helpers import write_files

LONG_WORD = "x" * 300


def test_a_long_word_is_cut_to_the_slug_limit():
    assert len(slugify(LONG_WORD)) == MAX_SLUG_CHARACTERS


def test_the_cut_never_ends_in_a_hyphen():
    slug = slugify("a" * (MAX_SLUG_CHARACTERS - 1) + " bcd")
    assert slug == "a" * (MAX_SLUG_CHARACTERS - 1)


def test_wide_characters_are_cut_whole_and_stay_short_in_bytes():
    for character in ("é", "가", "\U0001d400", "中"):
        slug = slugify(character * 300)
        assert slug and set(slug) == {character}
        assert len(unicodedata.normalize("NFD", slug).encode("utf-8")) <= MAX_SLUG_BYTES


def test_a_key_with_a_cut_slug_still_parses():
    key = format_snapshot_key(1, "2026-05-06T14:32:00Z", LONG_WORD, "abcdef", encrypted=True)
    parsed = parse_snapshot_key(key)
    assert parsed is not None and parsed.slug == "x" * MAX_SLUG_CHARACTERS


def test_save_with_a_300_character_label_works_and_keeps_the_label(isolated_home):
    write_files(claude_dir(), {"CLAUDE.md": "# mine"})
    cfg = {"storage": "local", "tracked": ["CLAUDE.md"], "local": {"path": str(isolated_home / "store")}}
    provider = get_provider(cfg)
    core.push(LONG_WORD, cfg, provider)
    assert core.list_snapshots(provider)[0]["message"] == LONG_WORD
