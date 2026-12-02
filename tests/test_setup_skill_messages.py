"""Every output fragment the setup skill waits for comes from the situation
the skill says it comes from.

The skill tells the model what to do when a command's output says a given
thing (decision rows 23, 24, 28 and 29). Finding that text somewhere in the
source proves nothing: the message could belong to another situation, or
another command. So each fragment is checked against the real output of the
situation the skill handles it in, built with the CLI in a scratch world.
"""

import pytest

from claude_cfg.cli import output
from tests import setup_skill_situations as situations
from tests.setup_skill_world import SetupSkillText, SetupWorld

# Each fragment, the situation that prints it, and the exit code there.
FRAGMENT_SITUATIONS = {
    "Already saving to": (situations.already_on_default, 0),
    "History folder set": (lambda world: situations.computer_a_on_drive(world)[1], 0),
    "Automatic saving is": (lambda world: situations.computer_a_on_drive(world)[1], 0),
    "A copy of the old config is at": (situations.backend_replaced, 0),
    "add --no-copy": (situations.drive_missing_on_going_back, 1),
    "cannot write to": (situations.folder_not_writable, 1),
    "looks like the history of one computer": (situations.computer_subfolder_given, 1),
    "running on this computer right now": (situations.switch_while_busy, 1),
    "A different key file is already set up": (situations.other_key_file_after_going_back, 1),
    "Nothing was copied and nothing was switched": (situations.back_to_the_drive_after_no_copy, 1),
    "no key on this computer opens it": (situations.key_file_lost_then_no_encryption, 1),
    "does not open with this key": (situations.key_file_lost_then_new_key, 1),
    "that file is damaged": (situations.damaged_version_in_the_target, 1),
    "are encrypted": (situations.preview_without_key_file, 1),
    "This key file does not open": (situations.list_with_wrong_key_file, 1),
    "is not encrypted although other versions there are": (situations.plain_version_in_encrypted_history, 1),
    "Kept": (situations.preview_keeping_files_of_this_computer, 0),
    "Saved version": (situations.first_setup_on_drive, 0),
    "Kept the": (situations.set_up_again_in_the_same_folder, 0),
    "Moved the": (situations.earlier_versions_moved_on_setup_in_the_own_folder, 0),
    "Encrypted with a new key file:": (situations.first_setup_on_drive, 0),
    "Encrypted with the key file:": (situations.set_up_again_in_the_same_folder, 0),
    "is inside the tool's own folder": (situations.own_folder_chosen_after_restoring_from_moved_versions, 1),
    "could not be moved aside": (situations.earlier_history_that_cannot_be_moved, 1),
    "config-history has not finished installing": (situations.command_before_the_install_finished, 1),
}


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


@pytest.fixture
def world(tmp_path, monkeypatch, fake_machine_identity):
    return SetupWorld(tmp_path / "world", monkeypatch, fake_machine_identity)


def test_every_fragment_the_skill_waits_for_has_a_situation_here():
    """A fragment changed in the skill, or a new one, needs its situation."""
    assert SetupSkillText().fragments() == set(FRAGMENT_SITUATIONS)


@pytest.mark.parametrize("fragment", sorted(FRAGMENT_SITUATIONS))
def test_the_fragment_is_in_the_output_of_its_situation(world, fragment):
    situation, exit_code = FRAGMENT_SITUATIONS[fragment]
    ran = situation(world)
    assert ran.exit_code == exit_code, ran.output
    assert fragment in ran.text, ran.output


def test_a_scan_of_one_computers_subfolder_lists_it_with_the_parent_hint_the_skill_asks_about(world):
    """Step 4 asks about `parent_hint` before anything else; the scan itself
    does not fail, and the refusal line belongs to `folder use` only."""
    assert "`parent_hint`" in SetupSkillText().text
    ran = situations.computer_subfolder_scanned(world)
    assert ran.exit_code == 0, ran.output
    assert ran.json()["parent_hint"] == str(world.drive)
    assert "looks like the history of one computer" not in ran.output


def test_after_does_not_open_with_this_key_the_right_key_file_works(world):
    """The skill offers the key file those versions were saved with."""
    situations.key_file_lost_then_new_key(world)
    moved = world.root / "moved-away.key"
    ran = world.run("folder", "use", world.drive, "--key-file", moved)
    assert ran.exit_code == 0, ran.output


def test_after_does_not_open_with_this_key_do_not_encrypt_works_when_this_computer_opens_them(world):
    """Versions saved with the passphrase in the variable: encryption never
    consults it, and "Do not encrypt" does."""
    ran = situations.passphrase_versions_then_new_key(world)
    assert ran.exit_code == 1 and "does not open with this key" in ran.text, ran.output
    ran = world.run("folder", "use", world.drive, "--no-encrypt")
    assert ran.exit_code == 0, ran.output


def test_the_no_op_line_is_the_only_one_that_starts_with_already_saving_to(world):
    """The skill treats "Already saving to" as success and everything else
    that is not a success as a failure, even when it says "Nothing was changed"."""
    ran = situations.computer_subfolder_given(world)
    assert "Nothing was changed" in ran.text and not ran.text.startswith("Already saving to")
    ran = world.run("folder", "use", world.drive, "--encrypt")
    assert ran.exit_code == 0 and ran.text.startswith("Already saving to"), ran.output


def test_the_wrong_key_file_is_caught_before_a_version_is_picked(world):
    """Step 5 asks for the key file before listing, so the list itself fails."""
    ran = situations.list_with_wrong_key_file(world)
    assert "This key file does not open" in ran.text and "What changed" not in ran.text, ran.output


def test_the_plain_version_is_restored_with_allow_plain_after_a_yes(world):
    subfolder, key_of_a = situations.partly_encrypted_history(world)
    ran = world.run("restore", "--dry-run", "--from", subfolder, "--point", "3",
                    "--key-file", key_of_a, "--allow-plain")
    assert ran.exit_code == 0 and "Dry run: nothing was written." in ran.text, ran.output
    scanned = world.run("folder", "scan", world.drive, "--json").json()["histories"][0]
    assert scanned["encrypted"] is False and scanned["encrypted_versions"] == 2, "partly encrypted"


def test_automatic_saving_keeps_its_setting_and_a_backend_replacement_turns_it_on(world):
    world.use("a")
    world.save("a-1", "first")
    assert world.run("config", "autosave", "--disable").exit_code == 0
    ran = world.run("folder", "use", world.drive, "--encrypt")
    assert "Automatic saving is off." in ran.text, ran.output
    ran = situations.backend_replaced(world)
    assert "Automatic saving is on." in ran.text, ran.output


def test_a_computer_set_up_again_finds_its_own_history_in_the_scan(world):
    """Step 7 tells a computer that is not set up whether its versions in the
    folder are kept, from `this_computer` in the scan."""
    situations.set_up_again_in_the_same_folder(world)
    world.forget_setup()
    found = world.run("folder", "scan", world.drive, "--json").json()["histories"]
    assert [history["this_computer"] for history in found] == [True]


def test_the_moved_earlier_versions_can_be_restored_through_the_restore_choice(world):
    """Step 10 says the setup's restore choice reaches the folder the output
    names: step 3 scans it, step 4 recommends its parent, whose scan lists
    it, and step 5 lists and previews its versions."""
    ran = situations.earlier_versions_moved_on_setup_in_the_own_folder(world)
    moved = next(line for line in ran.output.splitlines() if "Moved the" in line).split(" to ")[1].split(". ")[0]
    scanned = world.run("folder", "scan", moved, "--json").json()
    parent = scanned["parent_hint"]
    [history] = world.run("folder", "scan", parent, "--json").json()["histories"]
    assert history["path"] == moved and history["versions"] == 2
    assert '"second"' in world.run("history", "--from", moved).text
    preview = world.run("restore", "--dry-run", "--from", moved, "--point", "2")
    assert preview.exit_code == 0, preview.output


def test_a_setup_in_the_drive_also_says_where_the_earlier_versions_were_moved(world):
    """Step 8 reports the "Moved the" line too (decision row 38 point 1)."""
    ran = situations.earlier_versions_moved_on_setup_in_the_drive(world)
    assert ran.exit_code == 0 and "Moved the 2 earlier version(s) on this computer to " in ran.text, ran.output


def test_nothing_was_switched_also_follows_a_setup_again_that_saved_elsewhere(world):
    """The second way the skill's handler names for this refusal."""
    ran = situations.set_up_again_elsewhere_then_back_to_the_drive(world)
    assert ran.exit_code == 1 and "Nothing was copied and nothing was switched" in ran.text, ran.output


def test_after_going_back_to_the_default_folder_from_a_setup_in_the_drive_that_refusal_is_not_reached(world):
    """Decision row 38 point 1: the default folder is empty after any setup,
    so going back from the drive works, and so does returning to it."""
    situations.earlier_versions_moved_on_setup_in_the_drive(world)
    world.save("e-3", "third, on the drive")
    ran = world.run("folder", "use-default")
    assert ran.exit_code == 0 and "Copied 2 version(s)." in ran.text, ran.output
    ran = world.run("folder", "use", world.drive, "--encrypt")
    assert ran.exit_code == 0, ran.output
