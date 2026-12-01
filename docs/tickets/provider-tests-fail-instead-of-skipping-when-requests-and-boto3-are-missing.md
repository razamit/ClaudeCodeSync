# 14 provider tests fail with an import error, not a skip, in an environment without `requests` and `boto3`

Status: OPEN · Priority: LOW · Type: test setup gap · Cost: none

> Reported 2026-11-29 by an implementer as: the test suite on Python 3.9 needs
> `requests` and `boto3` installed, and 14 provider tests fail without them.
> Differs from that wording in two ways: nothing here is specific to Python 3.9 (any
> environment without the two libraries behaves the same), and CI is not affected, because
> it installs `.[dev]`, which lists them. Evidence below was gathered by reading files
> and by checking whether the libraries import in this machine's default `python3`;
> the suite was not run. Related, different: `remote-backends-and-mcp-cli-exercised-with-mocks-only.md`.

## Symptom

`pytest` in an environment that has the package and `pytest` but not the optional
backend libraries fails 14 tests in `tests/test_providers/`. The failure is an error
raised from the provider's constructor, not a skip, so a contributor who forgot the
dev extra sees red tests that look like real defects.

## Evidence

The count, from the two test files that build a real provider object:

```
tests/test_providers/test_gist_limits.py    10 tests, each calls GistProvider(...) in _provider()  (line 15)
tests/test_providers/test_remote_delete.py   4 tests:
    test_s3_delete_calls_delete_object                   S3Provider(cfg)    under patch("boto3.client")  (lines 15-16)
    test_gist_delete_sets_file_to_null                   GistProvider(...)  (via _gist_provider, line 22)
    test_gist_delete_missing_is_not_an_error[2 cases]    GistProvider(...)  (via _gist_provider)
```

`10 + 1 + 1 + 2 = 14`, which matches the report. The two SFTP tests in the same file do not count: they
build the object with `SFTPProvider.__new__` (line 46) and never import `paramiko`.

Why they fail without the libraries: the constructors import the library at once,
`claude_cfg/providers/gist.py:40` (`self._requests = import_backend_library("gist")`) and
`claude_cfg/providers/s3.py:9` (`boto3 = import_backend_library(storage)`), which raises
`BackendLibraryMissingError` (`claude_cfg/backend_library.py`, `errors.py:109`). The S3 test also
needs `boto3` importable for `patch("boto3.client")`. Nothing in `tests/` calls `pytest.importorskip`,
and `grep -rn "importorskip\|skipif" tests/test_providers` returns nothing, and `importorskip` appears nowhere under `tests/`.

The declarations, `pyproject.toml:35-46`:

```
[project.optional-dependencies]
s3   = ["boto3>=1.34"]
gist = ["requests>=2.31"]
sftp = ["paramiko>=3.4"]
all  = [...]
dev  = ["pytest>=8.0", "pytest-mock>=3.12", "boto3>=1.34", "requests>=2.31", "paramiko>=3.4"]
```

so the dev extra already carries all three. `CONTRIBUTING.md:28` says `pip install -e ".[dev]"`, and
CI does the same, `.github/workflows/ci.yml:50` (`run: pip install -e ".[dev]"`), on every row of the matrix
including 3.9 (`ubuntu-24.04` and `macos-15-intel`). The failure therefore appears only when the dev extra is
skipped, for example in the system Python 3.9.6 on macOS that the comment in `.github/workflows/ci.yml` and `docs/DECISIONS.md` row 20 name as the
reason 3.9 is supported, or in a plain `pip install -e .` plus `pip install pytest`.

Checked on this machine (default `python3` is 3.15.2; no other Python was installed or tried):

```
$ python3 -c "import requests"   ->  ModuleNotFoundError: No module named 'requests'
$ python3 -c "import boto3"      ->  ModuleNotFoundError: No module named 'boto3'
$ python3 -c "import paramiko"   ->  ModuleNotFoundError: No module named 'paramiko'
```

## Why it matters

Small. A new contributor or an implementer on a bare interpreter gets 14 failures with a
`BackendLibraryMissingError` text and may chase a real bug. It also means the suite's result depends on
which extras happen to be installed, with nothing in the output that says so.

## Scope to decide

- Guard those two files with `pytest.importorskip("requests")` and `pytest.importorskip("boto3")`, so a bare environment skips with a reason. A skip hides a missing dev extra in CI, so pair it with a CI check that the three libraries import.
- OR make the provider tests not need the libraries at all (build the provider without the constructor, as the SFTP tests already do, and patch the import).
- OR leave the suite as it is and state "install `.[dev]` first" in the `tests/conftest.py` docstring or as a failing-early check there.

No code change made by this ticket. It is an observation on the record.
