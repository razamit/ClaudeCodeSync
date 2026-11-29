"""A stable identifier of the machine this runs on, or None.

It tells a computer apart from a copy of its files: the tool's folder can be
copied to another computer (Migration Assistant, a backup restore, a disk
clone, dotfile sync), but the identifier stays with the machine.

- macOS: ``IOPlatformUUID`` of the ``IOPlatformExpertDevice`` entry in the
  I/O Registry (``kIOPlatformUUIDKey`` in ``IOKit/IOKitKeys.h``), read with
  ``/usr/sbin/ioreg -rd1 -c IOPlatformExpertDevice``. The full path is used
  because a hook's PATH may not include ``/usr/sbin``.
- Linux: ``/etc/machine-id``, then ``/var/lib/dbus/machine-id`` (machine-id(5)).
  An empty file or the first-boot marker ``uninitialized`` counts as none.
- Windows: ``MachineGuid`` under ``HKLM\\SOFTWARE\\Microsoft\\Cryptography``,
  opened in the 64-bit view, since ``HKLM\\SOFTWARE`` is redirected for a
  32-bit Python on 64-bit Windows and the redirected key has no such value.

The hostname is never used: it changes with the network (``name.lan``,
``name.local``). Every failure, a missing tool, a timeout or an empty value
gives None and never raises. The raw value is confidential (machine-id(5)
says so); callers keep only a hash of it, see :mod:`machine_fingerprint`.
"""

import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional, Protocol, Sequence

IOREG_ARGUMENTS = ("/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice")
IOREG_TIMEOUT_SECONDS = 2.0
LINUX_MACHINE_ID_PATHS = (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id"))
WINDOWS_CRYPTOGRAPHY_KEY = r"SOFTWARE\Microsoft\Cryptography"
WINDOWS_MACHINE_GUID_VALUE = "MachineGuid"
FIRST_BOOT_MARKER = "uninitialized"

_PLATFORM_UUID_PATTERN = re.compile(r'"IOPlatformUUID"\s*=\s*"([^"]*)"')


class MachineIdentitySource(Protocol):
    def read(self) -> Optional[str]:
        """This machine's identifier, or None when it cannot be read."""
        ...


def cleaned_identifier(raw: Optional[str]) -> Optional[str]:
    """``raw`` trimmed and lowercased, or None when it carries no identity:
    empty, the first-boot marker, or only zeros (an unset GUID)."""
    if not raw:
        return None
    text = raw.strip().strip("{}").strip().lower()
    if not text or text == FIRST_BOOT_MARKER or set(text) <= set("0-"):
        return None
    return text


def run_ioreg() -> str:
    """The output of ``ioreg`` for the platform device, or "" on failure."""
    completed = subprocess.run(
        list(IOREG_ARGUMENTS),
        capture_output=True,
        text=True,
        timeout=IOREG_TIMEOUT_SECONDS,
        check=False,
    )
    return completed.stdout if completed.returncode == 0 else ""


class MacPlatformUuidSource:
    def __init__(self, run_command: Callable[[], str] = run_ioreg) -> None:
        self._run_command = run_command

    def read(self) -> Optional[str]:
        try:
            match = _PLATFORM_UUID_PATTERN.search(self._run_command() or "")
        except Exception:  # noqa: BLE001 - missing tool, timeout, anything
            return None
        return cleaned_identifier(match.group(1)) if match else None


class LinuxMachineIdSource:
    def __init__(self, paths: Sequence[Path] = LINUX_MACHINE_ID_PATHS) -> None:
        self._paths = tuple(paths)

    def read(self) -> Optional[str]:
        for path in self._paths:
            try:
                identifier = cleaned_identifier(path.read_text(encoding="ascii", errors="replace"))
            except (OSError, ValueError):
                continue
            if identifier is not None:
                return identifier
        return None


def read_windows_machine_guid() -> Optional[str]:
    """``MachineGuid`` from the 64-bit registry view. Raises off Windows."""
    import winreg  # noqa: PLC0415 - exists only on Windows

    access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, WINDOWS_CRYPTOGRAPHY_KEY, 0, access) as key:
        value, value_type = winreg.QueryValueEx(key, WINDOWS_MACHINE_GUID_VALUE)
    return value if value_type == winreg.REG_SZ and isinstance(value, str) else None


class WindowsMachineGuidSource:
    def __init__(self, read_registry: Callable[[], Optional[str]] = read_windows_machine_guid) -> None:
        self._read_registry = read_registry

    def read(self) -> Optional[str]:
        try:
            return cleaned_identifier(self._read_registry())
        except Exception:  # noqa: BLE001 - no winreg, no access, no value
            return None


def source_for_platform(platform: str) -> Optional[MachineIdentitySource]:
    if platform == "darwin":
        return MacPlatformUuidSource()
    if platform.startswith("linux"):
        return LinuxMachineIdSource()
    if platform == "win32":
        return WindowsMachineGuidSource()
    return None


class PlatformMachineIdentity:
    """The source for the platform this runs on. The test suite replaces
    :meth:`read` with a fake, so no test runs ``ioreg`` or reads the real id."""

    def __init__(self, platform: str = sys.platform) -> None:
        self._platform = platform

    def read(self) -> Optional[str]:
        return read_for_platform(self._platform)


def read_for_platform(platform: str) -> Optional[str]:
    """The identifier from ``platform``'s source; None for any other platform."""
    source = source_for_platform(platform)
    if source is None:
        return None
    try:
        return source.read()
    except Exception:  # noqa: BLE001 - never raise
        return None
