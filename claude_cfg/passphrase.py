"""Find the snapshot passphrase from the places a user may have put it."""

import getpass
import os
import sys
from typing import Callable, Mapping, Optional

from claude_cfg.config import configured_key_file, encryption_settings, is_encryption_enabled
from claude_cfg.errors import PassphraseMismatchError, PassphraseUnavailableError
from claude_cfg.history_key_file import read_private_key
from claude_cfg.passphrase_verifier import VERIFIER_KEY, verifier_matches
from claude_cfg.program_name import terminal_command_text, uses_slash_commands
from claude_cfg.setup_gate import is_set_up

PASSPHRASE_ENV_VAR = "CLAUDE_CFG_PASSPHRASE"


def mismatch_message() -> str:
    return (
        "This passphrase does not match the one set up on this machine. Nothing was pushed. "
        f"If the passphrase changed, run {terminal_command_text('config encrypt')} to set it again."
    )


def unavailable_message() -> str:
    """No passphrase and no one to type it. Inside the plugin the command
    itself cannot run in a terminal, so that way is left out. Before setup
    ``config encrypt`` is refused, so the message names ``--key-file``,
    which the commands that read a history before setup take."""
    message = (
        "This snapshot is encrypted and no passphrase is available. "
        f"Set the {PASSPHRASE_ENV_VAR} environment variable"
    )
    if not is_set_up():
        if uses_slash_commands():
            return message + (
                ", or ask Claude to use a copy of its key file (it adds `--key-file <copy>` to the command)."
            )
        return message + ", give a copy of its key file with --key-file, or run the command in a terminal."
    message += f", save one with {terminal_command_text('config encrypt')}"
    if uses_slash_commands():
        return message + "."
    return message + ", or run the command in a terminal."


REPEAT_MISMATCH_MESSAGE = "The two passphrases you typed do not match. Nothing was pushed."

# Called with a push passphrase when the config has no verifier to check it with.
UnverifiedPassphraseCheck = Callable[[str], None]


def _prompt_with_getpass() -> str:
    return getpass.getpass("Snapshot passphrase: ")


def _stdin_is_tty() -> bool:
    stream = sys.stdin
    return bool(stream is not None and stream.isatty())


def passphrase_available_without_prompt(
    cfg: dict, environ: Optional[Mapping[str, str]] = None
) -> bool:
    """Whether a push could run with no one to type a passphrase: encryption
    is off, or the env var or the config supplies one."""
    if not is_encryption_enabled(cfg):
        return True
    source = os.environ if environ is None else environ
    if source.get(PASSPHRASE_ENV_VAR) or configured_key_file(cfg) is not None:
        return True
    return bool(encryption_settings(cfg).get("passphrase"))


class PassphraseResolver:
    """Resolve the passphrase in a fixed order.

    1. The key file named by ``encryption.key_file``. When one is named, the
       environment variable is ignored, since the key file is what that
       history was encrypted with. A named key file that cannot be read is
       a :class:`KeyFileError`, never a prompt.
    2. The ``CLAUDE_CFG_PASSPHRASE`` environment variable.
    3. ``encryption.passphrase`` in the config file.
    4. An interactive hidden prompt, only when stdin is a terminal.
    5. Otherwise a :class:`PassphraseUnavailableError` naming the env var.

    Empty values count as unset. With ``check_before_push`` set, the
    passphrase is compared with the verifier in the config, whichever source
    it came from. With no verifier, a prompted passphrase is asked for twice,
    and ``check_unverified`` (when given) is called with it, which checks it
    against the backend.
    """

    def __init__(
        self,
        cfg: dict,
        environ: Optional[Mapping[str, str]] = None,
        prompt: Optional[Callable[[], str]] = None,
        stdin_is_tty: Optional[Callable[[], bool]] = None,
        check_before_push: bool = False,
        repeat_prompt: Optional[Callable[[], str]] = None,
        check_unverified: Optional[UnverifiedPassphraseCheck] = None,
    ) -> None:
        self._cfg = cfg
        self._environ = os.environ if environ is None else environ
        self._prompt = prompt or _prompt_with_getpass
        self._repeat_prompt = repeat_prompt or self._prompt
        self._stdin_is_tty = stdin_is_tty or _stdin_is_tty
        self._check_before_push = check_before_push
        self._check_unverified = check_unverified

    def resolve(self) -> str:
        passphrase, prompted = self._find()
        if self._check_before_push:
            self._check(passphrase, prompted)
        return passphrase

    def _find(self) -> tuple[str, bool]:
        """The passphrase, and whether it was typed at the prompt."""
        key_file = configured_key_file(self._cfg)
        if key_file is not None:
            return read_private_key(key_file), False
        from_env = self._environ.get(PASSPHRASE_ENV_VAR, "")
        if from_env:
            return from_env, False
        from_config = encryption_settings(self._cfg).get("passphrase") or ""
        if from_config:
            return str(from_config), False
        if self._stdin_is_tty():
            entered = self._prompt()
            if entered:
                return entered, True
        raise PassphraseUnavailableError(unavailable_message())

    def _check(self, passphrase: str, prompted: bool) -> None:
        verifier = encryption_settings(self._cfg).get(VERIFIER_KEY)
        result = verifier_matches(verifier, passphrase)
        if result is False:
            raise PassphraseMismatchError(mismatch_message())
        if result is True:
            return
        if prompted and self._repeat_prompt() != passphrase:
            raise PassphraseMismatchError(REPEAT_MISMATCH_MESSAGE)
        if self._check_unverified is not None:
            self._check_unverified(passphrase)


class RememberedPassphrase:
    """A passphrase source that asks once and keeps the answer for this run,
    so a verifier can be stored after the passphrase opened a snapshot."""

    def __init__(self, source: Callable[[], str]) -> None:
        self._source = source
        self.value: Optional[str] = None

    def __call__(self) -> str:
        if self.value is None:
            self.value = self._source()
        return self.value
