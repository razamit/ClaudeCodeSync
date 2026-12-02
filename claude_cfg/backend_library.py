"""The library each sync backend needs, and what to say when it is missing.

The s3, r2, gist and sftp backends each need a library that ``claude-cfg``
installs only with an extra (``pip install 'claude-cfg[s3]'``). The
``config-history`` plugin installs none of them: its private environment
keeps a local history only. A user who set up such a backend with
``claude-cfg init`` and then installs the plugin would otherwise see a
message telling them to pip install into an environment they cannot reach.

This module is the one place that wording lives. Providers import their
library through :func:`import_backend_library`, and the session-start
notice asks :func:`missing_backend_library` before it suggests a save.
"""

import importlib
import importlib.util
import sys
from dataclasses import dataclass
from types import ModuleType
from typing import Optional

from claude_cfg.errors import BackendLibraryMissingError
from claude_cfg.program_name import (
    DEFAULT_PROGRAM_NAME,
    program_name,
    terminal_command_text,
    uses_slash_commands,
)


@dataclass(frozen=True)
class BackendLibrary:
    """``module_name`` is what the provider imports; ``extra`` the pip extra that installs it."""

    module_name: str
    extra: str

    @property
    def install_command(self) -> str:
        return f"pip install '{DEFAULT_PROGRAM_NAME}[{self.extra}]'"


BACKEND_LIBRARIES = {
    "s3": BackendLibrary("boto3", "s3"),
    "r2": BackendLibrary("boto3", "s3"),
    "gist": BackendLibrary("requests", "gist"),
    "sftp": BackendLibrary("paramiko", "sftp"),
}


def library_installed(module_name: str) -> bool:
    """Whether ``module_name`` can be imported, without importing it."""
    if module_name in sys.modules:
        return sys.modules[module_name] is not None
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError):
        return False


def missing_backend_library(cfg: dict) -> Optional[BackendLibrary]:
    """The library the configured backend needs and does not have, or None."""
    library = BACKEND_LIBRARIES.get(cfg.get("storage"))
    if library is None or library_installed(library.module_name):
        return None
    return library


def missing_library_message(storage: str, library: BackendLibrary) -> str:
    """The error for a backend whose library is missing. Kept within the
    200 characters an auto-save failure shows (``REASON_LIMIT``), so the
    session-start notice keeps the pip command."""
    if uses_slash_commands():
        return (
            f"The {program_name()} plugin keeps a local history only and does not include "
            f"{library.module_name}. The {storage} backend needs it and works through the "
            f"{DEFAULT_PROGRAM_NAME} command line tool: {library.install_command}"
        )
    return (
        f"The {storage} backend needs {library.module_name}, which is not installed. "
        f"Install it with: {library.install_command}"
    )


def save_unavailable_text(storage: str, library: BackendLibrary) -> str:
    """The end of a session-start notice that would otherwise suggest a save
    that cannot work, saying how to save instead."""
    if uses_slash_commands():
        return (
            f"The plugin cannot save with this backend: it keeps a local history only and does not include "
            f"{library.module_name}, which your {storage} backend needs. Install the "
            f"{DEFAULT_PROGRAM_NAME} command line tool with `{library.install_command}` and run "
            f"{terminal_command_text('save')}."
        )
    return (
        f"Saving needs {library.module_name} for the {storage} backend: install it with "
        f"`{library.install_command}`, then run `{program_name()} save`."
    )


def import_backend_library(storage: str) -> ModuleType:
    """Import the library ``storage`` needs, or raise :class:`BackendLibraryMissingError`.

    A library that is installed but fails to import keeps its own error,
    since installing it again would not help.
    """
    library = BACKEND_LIBRARIES[storage]
    try:
        return importlib.import_module(library.module_name)
    except ImportError as error:
        if library_installed(library.module_name):
            raise
        raise BackendLibraryMissingError(missing_library_message(storage, library)) from error
