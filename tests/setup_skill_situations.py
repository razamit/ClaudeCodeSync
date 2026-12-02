"""The situations the setup skill handles, each built for real and run.

Every function takes a :class:`SetupWorld`, builds one situation with the
CLI itself (saves, folder switches, a key file moved away, a folder that
went missing) and returns what the command the skill runs there printed.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Tuple

import pytest

from claude_cfg.paths import config_dir, history_dir, history_key_file
from tests.setup_skill_world import Ran, SetupWorld

WRAPPER = Path(__file__).resolve().parent.parent / "bin" / "config-history"


def computer_a_on_drive(world: SetupWorld, *options: str) -> Tuple[Path, Ran]:
    """Computer A saves two versions, then moves its history to the drive."""
    world.use("a")
    world.save("a-1", "first")
    world.save("a-2", "second")
    ran = world.run("folder", "use", world.drive, *(options or ("--encrypt",)))
    assert ran.exit_code == 0, ran.output
    return world.subfolder(), ran


def computer_b_with_files_of_its_own(world: SetupWorld) -> None:
    world.use("b")
    world.write_claude_file("settings.json", '{"value": "b"}')
    world.write_claude_file("CLAUDE.md", "# only on b")


def key_of_another_history(world: SetupWorld) -> Path:
    """A real key file that opens nothing on the drive, from computer W."""
    world.use("w")
    world.save("w-1", "first on w")
    other = world.root / "Other folder"
    other.mkdir()
    assert world.run("folder", "use", other, "--encrypt").exit_code == 0
    return world.key_copy("w")


def already_on_default(world: SetupWorld) -> Ran:
    world.use("a")
    world.save("a-1", "first")
    return world.run("folder", "use-default")


def backend_replaced(world: SetupWorld) -> Ran:
    world.use("k")
    world.save("k-1", "first")
    world.make_backend(world.root / "backend")
    world.save("k-2", "on the backend")
    return world.run("folder", "use", world.drive, "--encrypt", "--replace-backend")


def folder_not_writable(world: SetupWorld) -> Ran:
    if sys.platform == "win32" or os.geteuid() == 0:
        pytest.skip("needs POSIX modes and a user other than root")
    world.use("a")
    world.save("a-1", "first")
    read_only = world.root / "Read only"
    read_only.mkdir()
    read_only.chmod(0o555)
    try:
        return world.run("folder", "use", read_only, "--encrypt")
    finally:
        read_only.chmod(0o755)


def computer_subfolder_given(world: SetupWorld) -> Ran:
    subfolder, _ = computer_a_on_drive(world)
    return world.run("folder", "use", subfolder, "--encrypt")


def computer_subfolder_scanned(world: SetupWorld) -> Ran:
    """Step 3 scans the path the user gave, which is one computer's subfolder."""
    subfolder, _ = computer_a_on_drive(world)
    return world.run("folder", "scan", subfolder, "--json")


def switch_while_busy(world: SetupWorld) -> Ran:
    world.use("a")
    world.save("a-1", "first")
    world.hold_switch_lock()
    return world.run("folder", "use", world.drive, "--encrypt")


def other_key_file_after_going_back(world: SetupWorld) -> Ran:
    """W has a key file of its own, went back to the default folder, and is
    then given A's key file: ``folder show`` could not have told."""
    computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    key_of_another_history(world)
    assert world.run("folder", "use-default").exit_code == 0
    return world.run("folder", "use", world.drive, "--key-file", key_of_a)


def drive_missing_on_going_back(world: SetupWorld) -> Ran:
    computer_a_on_drive(world)
    world.drive.rename(world.drive.with_name("Backups away"))
    return world.run("folder", "use-default")


def back_to_the_drive_after_no_copy(world: SetupWorld) -> Ran:
    """Going back without copying, saving once, then returning: refused."""
    computer_a_on_drive(world)
    world.save("a-3", "third, on the drive")
    away = world.drive.with_name("Backups away")
    world.drive.rename(away)
    assert world.run("folder", "use-default", "--no-copy").exit_code == 0
    world.save("a-3 again", "third, in the default folder")
    away.rename(world.drive)
    return world.run("folder", "use", world.drive, "--encrypt")


def key_file_lost_then_no_encryption(world: SetupWorld) -> Ran:
    computer_a_on_drive(world)
    world.move_key_away()
    return world.run("folder", "use", world.drive, "--no-encrypt")


def key_file_lost_then_new_key(world: SetupWorld) -> Ran:
    computer_a_on_drive(world)
    world.move_key_away()
    ran = world.run("folder", "use", world.drive, "--encrypt")
    assert not history_key_file().exists(), "the key file made by the failed switch is removed"
    return ran


def passphrase_versions_then_new_key(world: SetupWorld) -> Ran:
    """A version in the subfolder saved with a passphrase that only the
    variable holds, then a new key is chosen for that folder."""
    world.use("v")
    world.save("v-1", "first")
    assert world.run("folder", "use", world.drive, "--no-encrypt").exit_code == 0
    world.encrypt_with_variable_passphrase("passphrase-only-in-the-variable")
    world.save("v-2", "second, with the passphrase")
    assert world.run("folder", "use-default", "--no-encrypt").exit_code == 0
    return world.run("folder", "use", world.drive, "--encrypt")


def damaged_version_in_the_target(world: SetupWorld) -> Ran:
    world.use("p")
    world.save("p-1", "first")
    assert world.run("folder", "use", world.drive, "--no-encrypt").exit_code == 0
    assert world.run("folder", "use-default").exit_code == 0
    for version_file in (world.subfolder() / "snapshots").iterdir():
        version_file.write_bytes(b"damaged")
    return world.run("folder", "use", world.drive, "--no-encrypt")


def preview_without_key_file(world: SetupWorld) -> Ran:
    subfolder, _ = computer_a_on_drive(world)
    computer_b_with_files_of_its_own(world)
    return world.run("restore", "--dry-run", "--from", subfolder, "--point", "1")


def list_with_wrong_key_file(world: SetupWorld) -> Ran:
    subfolder, _ = computer_a_on_drive(world)
    wrong_key = key_of_another_history(world)
    computer_b_with_files_of_its_own(world)
    return world.run("history", "--from", subfolder, "--key-file", wrong_key)


def partly_encrypted_history(world: SetupWorld) -> Tuple[Path, Path]:
    """A saved two encrypted versions, then one without encryption. B is
    current. Returns A's subfolder and B's copy of A's key file."""
    subfolder, _ = computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    assert world.run("folder", "use", world.drive, "--no-encrypt").exit_code == 0
    world.save("a-3", "third, not encrypted")
    computer_b_with_files_of_its_own(world)
    return subfolder, key_of_a


def plain_version_in_encrypted_history(world: SetupWorld) -> Ran:
    subfolder, key_of_a = partly_encrypted_history(world)
    return world.run("restore", "--dry-run", "--from", subfolder, "--point", "3", "--key-file", key_of_a)


def preview_keeping_files_of_this_computer(world: SetupWorld) -> Ran:
    subfolder, _ = computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    computer_b_with_files_of_its_own(world)
    return world.run("restore", "--dry-run", "--from", subfolder, "--point", "1", "--key-file", key_of_a)


def first_setup_on_drive(world: SetupWorld) -> Ran:
    """Computer C, never set up, sets up in the drive: the first version is
    saved at once (decision row 35 point 3)."""
    world.use("c")
    world.write_claude_file("settings.json", '{"value": "c"}')
    return world.run("folder", "use", world.drive, "--encrypt")


def earlier_versions_left_in_the_own_folder(world: SetupWorld) -> None:
    """Computer E was set up in the plugin's own folder and saved two
    versions, then lost its config."""
    world.use("e")
    world.write_claude_file("settings.json", '{"value": "e-1"}')
    assert world.run("folder", "use-default").exit_code == 0
    world.save("e-2", "second")
    world.forget_setup()


def earlier_versions_moved_on_setup_in_the_drive(world: SetupWorld) -> Ran:
    """E is set up in the drive: its earlier versions are moved aside too
    (decision row 38 point 1)."""
    earlier_versions_left_in_the_own_folder(world)
    return world.run("folder", "use", world.drive, "--encrypt")


def earlier_versions_moved_on_setup_in_the_own_folder(world: SetupWorld) -> Ran:
    """E is set up in the plugin's own folder again: its earlier versions
    are moved aside (decision row 37)."""
    earlier_versions_left_in_the_own_folder(world)
    return world.run("folder", "use-default")


def set_up_again_in_the_same_folder(world: SetupWorld) -> Ran:
    """Computer F was set up straight into the drive and saved there, then
    lost its config and is set up in the drive again (decision row 37
    point 2): its versions there are kept, unread."""
    world.use("f")
    world.write_claude_file("settings.json", '{"value": "f-1"}')
    assert world.run("folder", "use", world.drive, "--encrypt").exit_code == 0
    world.save("f-2", "second")
    world.forget_setup()
    return world.run("folder", "use", world.drive, "--encrypt")


def command_before_the_install_finished(world: SetupWorld) -> Ran:
    """The plugin's command before its private environment is installed:
    the wrapper finds no pointer file in a fresh home."""
    if not os.path.exists("/bin/sh"):
        pytest.skip("the plugin's command is a POSIX shell script")
    home = world.root / "fresh home"
    home.mkdir()
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home)}
    result = subprocess.run(
        ["/bin/sh", str(WRAPPER), "folder", "show", "--json"], env=env, capture_output=True, text=True, timeout=30
    )
    return Ran(result.returncode, result.stdout + result.stderr)


def set_up_again_elsewhere_then_back_to_the_drive(world: SetupWorld) -> Ran:
    """Computer G was set up in the drive, lost its config, was set up in the
    plugin's own folder, which saved its own version 1, and then chooses
    the drive again: the two version 1s differ, so the switch is refused."""
    world.use("g")
    world.write_claude_file("settings.json", '{"value": "g-1"}')
    assert world.run("folder", "use", world.drive, "--encrypt").exit_code == 0
    world.forget_setup()
    world.write_claude_file("settings.json", '{"value": "g-2"}')
    assert world.run("folder", "use-default").exit_code == 0
    return world.run("folder", "use", world.drive, "--encrypt")


def own_folder_chosen_after_restoring_from_moved_versions(world: SetupWorld) -> Ran:
    """Step 5 restored from a moved ``history-earlier-*`` folder through its
    parent, the tool's own folder, then offers to save "in this folder too"."""
    ran = earlier_versions_moved_on_setup_in_the_own_folder(world)
    assert ran.exit_code == 0, ran.output
    return world.run("folder", "use", config_dir(), "--encrypt")


def earlier_history_that_cannot_be_moved(world: SetupWorld) -> Ran:
    """The earlier history in the tool's own folder cannot be renamed."""
    earlier_versions_left_in_the_own_folder(world)
    world.refuse_renaming(history_dir())
    return world.run("folder", "use-default")
