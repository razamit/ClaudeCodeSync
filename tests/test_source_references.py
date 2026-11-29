"""Comments in the shipped code that name a test point at a test that exists."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_FOLDERS = ("claude_cfg", "scripts")
TEST_REFERENCE = re.compile(r"(tests/[A-Za-z0-9_/]+\.py)(?:::([A-Za-z0-9_]+))?")


def named_test_references():
    for folder in SOURCE_FOLDERS:
        for source in sorted((REPO_ROOT / folder).rglob("*.py")):
            for match in TEST_REFERENCE.finditer(source.read_text(encoding="utf-8")):
                yield source, match.group(1), match.group(2)


def test_named_test_files_and_tests_exist():
    references = list(named_test_references())
    assert references, "the time budget comment names its test"
    for source, test_file, test_name in references:
        target = REPO_ROOT / test_file
        assert target.is_file(), f"{source.name} names {test_file}, which does not exist"
        if test_name:
            assert f"def {test_name}(" in target.read_text(encoding="utf-8"), (source.name, test_name)
