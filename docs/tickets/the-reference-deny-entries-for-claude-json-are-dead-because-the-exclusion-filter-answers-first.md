# The reference deny entries for `.claude.json` and the prefix `.claude.json.backup` are dead, because the exclusion filter already excludes both and is asked first

Status: OPEN · Priority: LOW · Type: dead code, reasoned from the code · Cost: none

> Update 2026-11-30, a third dead entry of the same kind: the `.log` suffix in
> `denied_suffixes` (`claude_cfg/file_references.py:103`, as of 8d676c0) is dead
> in the same way. `is_denied_for_reference` asks the exclusion filter first
> (`claude_cfg/file_references.py:118`), and the filter already excludes any
> name ending in `.log` in any folder (`claude_cfg/exclusion_filter.py:56-61`,
> applied to the last component at `:75`). Both sides compare through
> `path_identity`, so `RUN.LOG` and `run.log.` match the same way. The other
> suffixes in that tuple (`.jsonl`, `.pem`, `.key`) are not in the filter and
> do real work. Nothing else reads `denied_suffixes` (`grep -rn denied_suffixes
> claude_cfg tests` finds only the field, its value and the one use at
> `file_references.py:125`), and the tests that name a `.log` file go through
> the whole check, so the filter answers for them
> (`tests/test_reference_rules.py:63`, `debug.log`; `tests/test_reference_allow_list.py:87-88`,
> `hooks/run.log`). Removing the suffix should fail no test: reasoned from
> reading the code and the tests, not by removing it. The line numbers in
> the Evidence section below are as of `b58ba24`; the deny entries are now
> at `file_references.py:98-103`. The Scope to decide applies to this entry too.

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Reasoned from the code, not run: the claim that no test fails if the entries are removed
> comes from reading the tests, not from removing them. Not fixed in 0.3.0. Lines are as of
> commit `b58ba24`.

## Symptom

`REFERENCE_RULES` names `.claude.json` in `denied_names` and `.claude.json.backup` in
`denied_name_prefixes`. Neither entry can change an answer, because `is_denied_for_reference`
asks the exclusion filter first and the filter already excludes both names in any folder.

## Evidence

The entries, `claude_cfg/file_references.py:86-90`:

```
denied_names=frozenset({
    "stats-cache.json", "settings.local.json", ".claude.json", "mcp-needs-auth-cache.json",
    ".env",
}),
denied_name_prefixes=(".claude.json.backup", ".env."),
```

The filter's own entries, `claude_cfg/exclusion_filter.py:36-37`:

```
EXCLUDED_NAMES = frozenset({".credentials.json", ".ds_store", "thumbs.db", ".claude.json"})
EXCLUDED_NAME_PREFIXES = (".claude.json.backup",)
```

applied to the last component of the path in any folder (`claude_cfg/exclusion_filter.py:56-61`,
`:71-76`). The deny check runs it first, `claude_cfg/file_references.py:98-114`:

```
posix_path = platform_relative_path(relative_path, windows)
if is_excluded(posix_path):
    return True
parts = path_identity(posix_path).split("/")
...
name in rules.denied_names or name.startswith(rules.denied_name_prefixes) or ...
```

Both sides compare through `path_identity`, so case and trailing dots match the same way.

Nothing else reads these two fields: the only other use of `REFERENCE_RULES` is
`denied_top_folders` in `claude_cfg/restore_member_policy.py:56`.

The tests that name these files go through the whole check, not the rule fields, so the filter
answers for them: `tests/test_reference_rules.py:61-73` (`.claude.json` and
`.claude.json.backup.1700000000` in the blocked list) and
`tests/test_reference_secrets_and_scripts.py:84-92` (the same names under `hooks/`). The one test
that reads the fields asserts `mcp-needs-auth-cache.json` only
(`tests/test_reference_allow_list.py:133`). So removing the two entries should fail no test.

## Why it matters

Nothing is wrong today. The cost is that a reader sees the deny list name `.claude.json` and takes it
as the protection, when the exclusion filter is what does the work (its docstring says the file is
excluded because `CLAUDE_CONFIG_DIR` can put it inside the tracked folder,
`claude_cfg/exclusion_filter.py:21-23`). If the filter's entry were ever removed, the deny entries
would start to matter again, so they are a spare layer that nobody has marked as one.

## Scope to decide

- Remove the two entries from `REFERENCE_RULES`.
- OR keep them as a second line of defence and say so in a comment beside them.

No code change made by this ticket. It is an observation on the record.
