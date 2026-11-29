"""Reading this machine's identifier on macOS, Linux and Windows, and keeping
only a hash of it. Every source is given a fake, so nothing real is read."""

import hashlib
import os
import socket
import subprocess
import sys

import pytest

from claude_cfg import machine_identity
from claude_cfg.machine_fingerprint import FINGERPRINT_PREFIX, MachineFingerprintStore, fingerprint_of
from claude_cfg.machine_identity import (
    IOREG_ARGUMENTS,
    LinuxMachineIdSource,
    MacPlatformUuidSource,
    PlatformMachineIdentity,
    WindowsMachineGuidSource,
    cleaned_identifier,
    read_for_platform,
    source_for_platform,
)
from tests.conftest import FAKE_MACHINE_IDENTIFIER

IOREG_OUTPUT = """+-o J316sAP  <class IOPlatformExpertDevice, id 0x100000215, registered>
    {
      "IOPlatformSerialNumber" = "SERIAL1234"
      "IOPlatformUUID" = "1A2B3C4D-0000-4E5F-8A9B-0C1D2E3F4A5B"
      "IOPolledInterface" = "AppleARMWatchdogTimerHibernateHandler is not serializable"
    }
"""


def _raise(error):
    def fail(*_arguments, **_options):
        raise error
    return fail


def test_mac_reads_the_platform_uuid():
    source = MacPlatformUuidSource(run_command=lambda: IOREG_OUTPUT)
    assert source.read() == "1a2b3c4d-0000-4e5f-8a9b-0c1d2e3f4a5b"


@pytest.mark.parametrize(
    "run_command",
    [
        lambda: "",
        lambda: '"IOPlatformUUID" = ""',
        lambda: "no such key here",
        _raise(FileNotFoundError("/usr/sbin/ioreg")),
        _raise(subprocess.TimeoutExpired(list(IOREG_ARGUMENTS), 2.0)),
        _raise(PermissionError("denied")),
    ],
)
def test_mac_gives_none_on_any_failure(run_command):
    assert MacPlatformUuidSource(run_command=run_command).read() is None


def test_mac_runs_ioreg_by_full_path_with_a_short_timeout(monkeypatch):
    seen = {}

    def fake_run(arguments, **options):
        seen.update(arguments=arguments, **options)
        return subprocess.CompletedProcess(arguments, 0, stdout=IOREG_OUTPUT, stderr="")

    monkeypatch.setattr(machine_identity.subprocess, "run", fake_run)
    assert MacPlatformUuidSource().read() == "1a2b3c4d-0000-4e5f-8a9b-0c1d2e3f4a5b"
    assert seen["arguments"] == ["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"]
    assert 0 < seen["timeout"] <= 3 and seen["check"] is False


def test_mac_gives_none_when_ioreg_fails(monkeypatch):
    failed = subprocess.CompletedProcess([], 1, stdout=IOREG_OUTPUT, stderr="error")
    monkeypatch.setattr(machine_identity.subprocess, "run", lambda *a, **k: failed)
    assert MacPlatformUuidSource().read() is None


def test_linux_reads_etc_machine_id_first(tmp_path):
    etc, dbus = tmp_path / "machine-id", tmp_path / "dbus-machine-id"
    etc.write_text("0123456789abcdef0123456789abcdef\n")
    dbus.write_text("fedcba9876543210fedcba9876543210\n")
    assert LinuxMachineIdSource([etc, dbus]).read() == "0123456789abcdef0123456789abcdef"


@pytest.mark.parametrize("etc_text", [None, "", "\n", "uninitialized\n", "00000000000000000000000000000000\n"])
def test_linux_falls_back_to_the_dbus_machine_id(tmp_path, etc_text):
    etc, dbus = tmp_path / "machine-id", tmp_path / "dbus-machine-id"
    if etc_text is not None:
        etc.write_text(etc_text)
    dbus.write_text("fedcba9876543210fedcba9876543210\n")
    assert LinuxMachineIdSource([etc, dbus]).read() == "fedcba9876543210fedcba9876543210"


def test_linux_gives_none_when_neither_file_has_an_id(tmp_path):
    empty = tmp_path / "empty"
    empty.write_text("")
    unreadable_folder = tmp_path / "a-folder"
    unreadable_folder.mkdir()
    assert LinuxMachineIdSource([tmp_path / "missing", empty, unreadable_folder]).read() is None


def test_windows_reads_the_machine_guid():
    source = WindowsMachineGuidSource(read_registry=lambda: "{6F1D2C3B-AAAA-4BBB-8CCC-1234567890AB}")
    assert source.read() == "6f1d2c3b-aaaa-4bbb-8ccc-1234567890ab"


@pytest.mark.parametrize(
    "read_registry",
    [
        lambda: None,
        lambda: "",
        lambda: "00000000-0000-0000-0000-000000000000",
        _raise(FileNotFoundError("no value")),
        _raise(PermissionError("access denied")),
        _raise(ModuleNotFoundError("winreg")),
    ],
)
def test_windows_gives_none_on_any_failure(read_registry):
    assert WindowsMachineGuidSource(read_registry=read_registry).read() is None


@pytest.mark.skipif(sys.platform == "win32", reason="winreg exists on Windows")
def test_the_real_windows_reader_gives_none_elsewhere():
    assert WindowsMachineGuidSource().read() is None


def test_each_platform_has_its_source():
    assert isinstance(source_for_platform("darwin"), MacPlatformUuidSource)
    assert isinstance(source_for_platform("linux"), LinuxMachineIdSource)
    assert isinstance(source_for_platform("win32"), WindowsMachineGuidSource)
    assert source_for_platform("freebsd14") is None


def test_an_unknown_platform_gives_none():
    assert read_for_platform("freebsd14") is None


def test_a_source_that_raises_gives_none(monkeypatch):
    class Broken:
        def read(self):
            raise RuntimeError("broken")

    monkeypatch.setattr(machine_identity, "source_for_platform", lambda platform: Broken())
    assert read_for_platform("darwin") is None


def test_the_suite_never_reads_the_real_machine():
    assert PlatformMachineIdentity().read() == FAKE_MACHINE_IDENTIFIER


def test_the_hostname_is_never_used(monkeypatch, tmp_path):
    monkeypatch.setattr(socket, "gethostname", _raise(AssertionError("hostname used")))
    path = tmp_path / "machine-id"
    path.write_text("0123456789abcdef0123456789abcdef\n")
    assert LinuxMachineIdSource([path]).read() == "0123456789abcdef0123456789abcdef"
    assert MacPlatformUuidSource(run_command=lambda: IOREG_OUTPUT).read() is not None
    assert "gethostname" not in open(machine_identity.__file__, encoding="utf-8").read()


def test_cleaned_identifier_rejects_what_carries_no_identity():
    assert cleaned_identifier("  ABC-123 \n") == "abc-123"
    assert [cleaned_identifier(text) for text in (None, "", "  ", "uninitialized", "0000-00")] == [None] * 5


def test_the_fingerprint_is_a_labelled_sha256_and_hides_the_identifier():
    fingerprint = fingerprint_of("0123456789abcdef0123456789abcdef")
    assert fingerprint.startswith(FINGERPRINT_PREFIX) and len(fingerprint) == len(FINGERPRINT_PREFIX) + 64
    assert "0123456789abcdef" not in fingerprint
    assert fingerprint == fingerprint_of("0123456789abcdef0123456789abcdef")
    assert fingerprint != fingerprint_of("0123456789abcdef0123456789abcdee")
    assert fingerprint[len(FINGERPRINT_PREFIX):] != hashlib.sha256(b"0123456789abcdef0123456789abcdef").hexdigest()


def test_the_fingerprint_store_keeps_one_owner_only_line(tmp_path):
    store = MachineFingerprintStore(tmp_path / "tool" / "machine-fingerprint")
    assert store.load() is None
    store.save(fingerprint_of("x"))
    assert store.load() == fingerprint_of("x")
    assert store.path.read_text() == fingerprint_of("x") + "\n"
    if os.name != "nt":
        assert store.path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("text", ["", "not a fingerprint", "sha256:abc", "raw-machine-id\n"])
def test_a_damaged_fingerprint_file_counts_as_none(tmp_path, text):
    path = tmp_path / "machine-fingerprint"
    path.write_text(text)
    assert MachineFingerprintStore(path).load() is None
