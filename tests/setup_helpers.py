"""Setting the tool up in a test, the way ``folder use-default`` does.

Nothing is saved until the user has set the tool up (decision row 34), so
a test that needs a history sets one up first. :func:`set_up_default_history`
writes the same config ``folder use-default`` writes on a computer with no
config, without running the command, so tests about other things stay fast.
"""

from claude_cfg import config as cfg_mod
from claude_cfg.default_history import build_default_config
from claude_cfg.paths import history_dir
from claude_cfg.private_file import make_private_folder


def set_up_default_history() -> dict:
    """The saved config, or, with none yet, the default local history set up now."""
    try:
        return cfg_mod.load()
    except FileNotFoundError:
        pass
    cfg = build_default_config()
    cfg_mod.save(cfg)
    make_private_folder(history_dir())
    return cfg
