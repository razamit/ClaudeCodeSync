# The Windows machine identifier read (`MachineGuid` through `winreg`) has never run on Windows, and the suite's fake hides it on CI's Windows runner

Status: OPEN · Priority: LOW · Type: verification gap · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Not fixed in 0.3.0. Lines are as of commit `b58ba24`. The reader serves the guard in
> decision row 29 in `docs/DECISIONS.md`. Related, same area:
> `plugin-launcher-untested-on-windows-and-linux.md` (Windows is mostly unrun) and
> `the-copied-tool-folder-guard-misses-two-clones-from-before-it-and-machines-that-share-an-id.md`.

## Symptom

On Windows the guard reads `MachineGuid` from the registry. That code has never run on a
Windows machine, and no Microsoft page documenting the value was found, only third-party
descriptions (the implementer's report; not searched again here). The CI Windows runner does
not run it either, because every test replaces the reader with a fake. If the read fails on
real Windows, it returns `None` and the guard does nothing, silently.

## Evidence

The reader, `claude_cfg/machine_identity.py:95-102`:

```
def read_windows_machine_guid() -> Optional[str]:
    import winreg
    access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, WINDOWS_CRYPTOGRAPHY_KEY, 0, access) as key:
        value, value_type = winreg.QueryValueEx(key, WINDOWS_MACHINE_GUID_VALUE)
    return value if value_type == winreg.REG_SZ and isinstance(value, str) else None
```

with the key `SOFTWARE\Microsoft\Cryptography` and the value `MachineGuid`
(`claude_cfg/machine_identity.py:32-33`). Any exception, such as a missing key or no access,
gives `None` (`claude_cfg/machine_identity.py:105-113`, `WindowsMachineGuidSource.read`), and a `None`
identifier means no check (`claude_cfg/machine_binding.py:13`, `:76-79`).

The fake, `tests/conftest.py:71-76`, applied to every test (`autouse=True`):

```
@pytest.fixture(autouse=True)
def fake_machine_identity(monkeypatch):
    fake = FakeMachineIdentity()
    monkeypatch.setattr(PlatformMachineIdentity, "read", lambda self: fake.value)
```

CI runs the suite on `windows-latest` (`.github/workflows/ci.yml:20`, `pytest -v` at the end of the
job), so the real `read_windows_machine_guid` is not called there either. The one test that touches
the real reader is skipped on Windows:

```
@pytest.mark.skipif(sys.platform == "win32", reason="winreg exists on Windows")
def test_the_real_windows_reader_gives_none_elsewhere():
```

(`tests/test_machine_identity.py:124-126`). The other Windows tests pass a fake `read_registry`
(`tests/test_machine_identity.py:105-121`). The same holds for the other two systems: the tests
pass a fake command runner for `ioreg` and temporary paths for `machine-id`, so the real reads
there are not run by the suite either (whether anyone ran them by hand is not shown by the code).

## Why it matters

If the registry read fails on Windows for any reason (the 64-bit view flag, a different value
type, a locked-down account), the guard is off on Windows with no message, and a copied tool
folder there is not detected. Nothing else depends on it, and a failed read behaves as the code
says it will. The risk is a feature that looks active and is not.

## Scope to decide

- Add a test that runs only on the Windows runner (`skipif(sys.platform != "win32")`) and calls the real `read_windows_machine_guid` and `WindowsMachineGuidSource().read()`, asserting a non-empty value that is the same on two calls and is never printed.
- OR accept it and say in the README that the copied-folder check is untested on Windows.

No code change made by this ticket. It is an observation on the record.
