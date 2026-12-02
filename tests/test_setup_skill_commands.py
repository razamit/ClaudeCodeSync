"""Every command, option, JSON key and ``setup`` value in the setup skill is
one the tool has, and each command does what the skill expects of it.

The commands are taken from the skill's own text, with the placeholders
filled with scratch paths, and run through the CLI in a scratch world (see
:mod:`tests.setup_skill_world`). A renamed flag, a key the JSON does not
have or a command that fails where the skill expects it to work fails here.
"""

import json
import re
import shlex
from pathlib import Path

import pytest

from claude_cfg.cli import output
from claude_cfg.history_folder_status import SETUP_BACKEND, SETUP_DEFAULT, SETUP_FOLDER, SETUP_NONE
from claude_cfg.history_scan import KIND_ROOT
from claude_cfg.paths import claude_dir, config_file
from tests import setup_skill_situations as situations
from tests.setup_skill_world import PROGRAM, SetupSkillText, SetupWorld

SKILL = SetupSkillText()
# The encryption options of step 8 and the extra backend option, as the skill spells them.
_STEP_8_CHOICES = re.compile(r"followed by exactly one of (.+?), as chosen")
_BACKEND_OPTION = re.compile(r'Add `(--[a-z-]+)` only when `setup` was "backend"')


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


@pytest.fixture
def world(tmp_path, monkeypatch, fake_machine_identity):
    return SetupWorld(tmp_path / "world", monkeypatch, fake_machine_identity)


def fill(template: str, **values) -> str:
    """The skill's command with each placeholder replaced; N is a version number."""
    filled = template
    for name, value in values.items():
        filled = filled.replace(f"<{name.replace('_', ' ')}>", str(value))
    return re.sub(r"(?<= )N(?= |$)", str(values.get("N", 1)), filled)


def step_8_choices() -> list:
    sentence = _STEP_8_CHOICES.search(SKILL.text)
    assert sentence, "step 8 names the encryption options"
    return re.findall(r"`([^`]+)`", sentence.group(1))


def check_show(world, template):
    """Before setup it says so and names the setup skill, and writes no config."""
    world.use("a")
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and "not set up yet" in ran.text, ran.output
    assert "/config-history:setup" in ran.text and not config_file().exists()
    world.save("a-1", "first")
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and "History folder" in ran.text, ran.output


def check_show_json(world, template):
    world.use("a")
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and ran.json()["setup"] == SETUP_NONE, ran.output
    assert ran.json()["versions"] == 0 and ran.json()["autosave"] is False
    assert not config_file().exists()
    world.save("a-1", "first")
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and ran.json()["setup"] == SETUP_DEFAULT, ran.output


def check_scan(world, template):
    subfolder, _ = situations.computer_a_on_drive(world)
    situations.computer_b_with_files_of_its_own(world)
    ran = world.run_skill_command(fill(template, path=world.drive))
    assert ran.exit_code == 0, ran.output
    assert [found["path"] for found in ran.json()["histories"]] == [str(subfolder)]


def check_history(world, template):
    subfolder, _ = situations.computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    situations.computer_b_with_files_of_its_own(world)
    ran = world.run_skill_command(fill(template, history=subfolder) + f' --key-file "{key_of_a}"')
    assert ran.exit_code == 0 and '"second"' in ran.text, ran.output
    assert not config_file().exists(), "B is not set up, and reading A's history does not set it up"


def check_preview(world, template):
    subfolder, _ = situations.computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    situations.computer_b_with_files_of_its_own(world)
    before = (claude_dir() / "settings.json").read_text()
    ran = world.run_skill_command(fill(template, history=subfolder, N=2) + f' --key-file "{key_of_a}"')
    assert ran.exit_code == 0 and "Dry run: nothing was written." in ran.text, ran.output
    ran = world.run_skill_command(
        fill(template, history=subfolder, N=2) + f' --key-file "{key_of_a}" --only "settings.json"'
    )
    assert ran.exit_code == 0 and "Only: settings.json" in ran.text, ran.output
    assert (claude_dir() / "settings.json").read_text() == before
    assert not config_file().exists()


def check_restore(world, template):
    subfolder, _ = situations.computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    situations.computer_b_with_files_of_its_own(world)
    ran = world.run_skill_command(fill(template, history=subfolder, N=2) + f' --key-file "{key_of_a}"')
    assert ran.exit_code == 0 and "Version 2 restored" in ran.text, ran.output
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"value": "a-2"}
    assert "not set up yet" in ran.text and not config_file().exists()


def check_use(world, template):
    """Each encryption option of step 8, on a computer of its own, and the backend option."""
    situations.computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    for index, choice in enumerate(step_8_choices()):
        world.use(f"new-{index}")
        world.save("new", "first")
        command = fill(f"{template} {choice}", path=world.drive, key_file=key_of_a)
        ran = world.run_skill_command(command)
        assert ran.exit_code == 0 and "History folder set" in ran.text, (command, ran.output)
        assert "Automatic saving is on." in ran.text, ran.output
    backend_option = _BACKEND_OPTION.search(SKILL.text)
    assert backend_option, "step 8 names the backend option"
    world.use("k")
    world.save("k-1", "first")
    world.make_backend(world.root / "backend")
    ran = world.run_skill_command(fill(f"{template} --encrypt {backend_option.group(1)}", path=world.drive))
    assert ran.exit_code == 0 and "A copy of the old config is at" in ran.text, ran.output


def check_use_default(world, template):
    """From nothing it sets this computer up in the plugin's own folder; from
    a chosen folder it goes back to that folder."""
    world.use("new")
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and "History folder set" in ran.text, ran.output
    assert "Automatic saving is on." in ran.text and config_file().is_file()
    situations.computer_a_on_drive(world)
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and "Back to the default history folder" in ran.text, ran.output


def check_use_default_no_copy(world, template):
    assert situations.drive_missing_on_going_back(world).exit_code == 1
    ran = world.run_skill_command(template)
    assert ran.exit_code == 0 and "were not copied" in ran.text, ran.output


COMMAND_CHECKS = {
    f"{PROGRAM} folder show": check_show,
    f"{PROGRAM} folder show --json": check_show_json,
    f'{PROGRAM} folder scan "<path>" --json': check_scan,
    f'{PROGRAM} history --from "<history>"': check_history,
    f'{PROGRAM} restore --dry-run --from "<history>" --point N': check_preview,
    f'{PROGRAM} restore --from "<history>" --point N': check_restore,
    f'{PROGRAM} folder use "<path>"': check_use,
    f"{PROGRAM} folder use-default": check_use_default,
    f"{PROGRAM} folder use-default --no-copy": check_use_default_no_copy,
}


def test_every_command_in_the_skill_has_a_check_here():
    """A command changed in the skill, or a new one, needs its check."""
    assert set(SKILL.commands()) == set(COMMAND_CHECKS)


@pytest.mark.parametrize("template", list(COMMAND_CHECKS))
def test_the_command_does_what_the_skill_expects(world, template):
    assert template in SKILL.commands(), template
    COMMAND_CHECKS[template](world, template)


def _command_words(template: str) -> list:
    """The command's name words, such as ``["folder", "use"]``."""
    words = []
    for word in shlex.split(template)[1:]:
        if word.startswith("-") or not re.fullmatch(r"[a-z-]+", word):
            break
        words.append(word)
    return words


def _help(world, words: list) -> str:
    ran = world.run(*words, "--help")
    assert ran.exit_code == 0, ran.output
    return ran.output


def test_every_option_in_a_command_is_in_that_commands_help(world):
    for template in SKILL.commands():
        help_text = _help(world, _command_words(template))
        for option in re.findall(r"(?<![\w-])--[a-z][a-z-]*", template):
            assert option in help_text, (template, option)


def test_every_option_the_skill_names_is_in_the_help_of_a_command_it_runs(world):
    help_text = "\n".join(_help(world, _command_words(template)) for template in SKILL.commands())
    for option in sorted(SKILL.options()):
        assert option in help_text, option


def test_every_json_key_the_skill_names_is_in_the_real_output(world):
    subfolder_of_a, _ = situations.partly_encrypted_history(world)
    shown = world.run("folder", "show", "--json").json()
    scanned = world.run("folder", "scan", world.drive, "--json").json()
    one_computer = world.run("folder", "scan", subfolder_of_a, "--json").json()
    keys = set(shown) | set(scanned) | set(scanned["histories"][0]) | set(one_computer)
    for key in SKILL.json_keys() - {KIND_ROOT}:
        assert key in keys, key
    assert f"`{KIND_ROOT}`" in SKILL.text


def test_the_setup_values_the_skill_names_are_the_ones_in_the_code():
    assert SKILL.setup_values() == {SETUP_NONE, SETUP_DEFAULT, SETUP_FOLDER, SETUP_BACKEND}


def test_a_missing_key_file_is_put_back_with_the_folder_in_history_folder(world):
    """Step 1: `encrypted` true and `key_file_present` false, then a copy of the key file."""
    situations.computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    world.move_key_away()
    shown = world.run("folder", "show", "--json").json()
    assert shown["setup"] == SETUP_FOLDER and shown["encrypted"] and not shown["key_file_present"]
    template = f'{PROGRAM} folder use "<path>"'
    command = fill(f'{template} --key-file "<key file>"', path=shown["history_folder"], key_file=key_of_a)
    ran = world.run_skill_command(command)
    assert ran.exit_code == 0 and "History folder set" in ran.text, ran.output
    assert world.run("folder", "show", "--json").json()["key_file_present"] is True


def test_a_copied_computer_gets_its_own_subfolder_in_history_folder(world):
    """Step 1: `copied_from_another_computer`, then the same folder, `history_folder`."""
    old_subfolder, _ = situations.computer_a_on_drive(world, "--no-encrypt")
    before = sorted(p.name for p in (old_subfolder / "snapshots").iterdir())
    world.copy_computer("a", "copy")
    world.use("copy")
    shown = world.run("folder", "show", "--json").json()
    assert shown["copied_from_another_computer"] is True
    assert Path(shown["history_folder"]) == world.drive
    command = fill(f'{PROGRAM} folder use "<path>" --no-encrypt', path=shown["history_folder"])
    ran = world.run_skill_command(command)
    assert ran.exit_code == 0 and "Copied 2 version(s)." in ran.text, ran.output
    assert world.subfolder() != old_subfolder
    assert sorted(p.name for p in (old_subfolder / "snapshots").iterdir()) == before
    assert world.run("folder", "show", "--json").json()["copied_from_another_computer"] is False


# What `folder use` prints for each kind of encryption choice the skill offers.
_CHOICE = re.compile(r'"([^"\n]+)"[^"\n]*?(?:This|which) uses `([^`]+)`')
CHOICE_RESULTS = {
    "Do not encrypt": "Encrypted: no.",
    "a new key": "Encrypted with a new key file:",
    "this computer's key": "Encrypted with the key file:",
    "same key as": "Encrypted with the key from",
}


def _expected_result(choice: str) -> str:
    matches = [printed for words, printed in CHOICE_RESULTS.items() if words in choice]
    assert len(matches) == 1, choice
    return matches[0]


def _computer_for(world, index: int, choice: str) -> None:
    """A fresh computer; for "this computer's key" one that already has a key file."""
    world.use(f"chooser-{index}")
    world.save("chooser", "first")
    if "this computer's key" in choice:
        earlier = world.root / f"Earlier folder {index}"
        earlier.mkdir()
        assert world.run("folder", "use", earlier, "--encrypt").exit_code == 0
        assert world.run("folder", "use-default").exit_code == 0


def test_each_encryption_choice_uses_the_option_that_does_what_it_says(world):
    situations.computer_a_on_drive(world)
    key_of_a = world.key_copy("a")
    choices = _CHOICE.findall(SKILL.text)
    assert {_expected_result(choice) for choice, _ in choices} == set(CHOICE_RESULTS.values())
    for index, (choice, option) in enumerate(choices):
        _computer_for(world, index, choice)
        command = fill(f'{PROGRAM} folder use "<path>" {option}', path=world.drive, key_file=key_of_a)
        ran = world.run_skill_command(command)
        assert ran.exit_code == 0 and _expected_result(choice) in ran.text, (choice, ran.output)
