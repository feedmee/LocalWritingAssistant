"""Small operating-system adapters shared by LWA's runtime modules."""

import getpass
import hashlib
import os
import pathlib
import subprocess
import sys


WINDOWS = sys.platform == "win32"


def config_home():
    """Per-user configuration root, while honouring XDG in tests and Linux."""
    if os.environ.get("XDG_CONFIG_HOME"):
        return pathlib.Path(os.environ["XDG_CONFIG_HOME"])
    if WINDOWS:
        return pathlib.Path(os.environ.get("APPDATA") or pathlib.Path.home() / "AppData/Roaming")
    return pathlib.Path.home() / ".config"


def data_home():
    """Per-user application-data root, while honouring XDG overrides."""
    if os.environ.get("XDG_DATA_HOME"):
        return pathlib.Path(os.environ["XDG_DATA_HOME"])
    if WINDOWS:
        return pathlib.Path(
            os.environ.get("LOCALAPPDATA") or pathlib.Path.home() / "AppData/Local"
        )
    return pathlib.Path.home() / ".local/share"


def user_token():
    """Stable, non-secret token used to keep local IPC names user-specific."""
    if hasattr(os, "getuid"):
        return str(os.getuid())
    identity = "|".join((
        os.environ.get("USERDOMAIN", ""),
        os.environ.get("USERNAME", "") or getpass.getuser(),
        str(pathlib.Path.home()),
    )).casefold()
    return hashlib.sha256(identity.encode("utf-8", "replace")).hexdigest()[:16]


def hidden_process_kwargs():
    """Popen keyword arguments that keep helper servers out of the taskbar."""
    if not WINDOWS:
        return {}
    return {"creationflags": subprocess.CREATE_NO_WINDOW}


def executable_name(name):
    return name + ".exe" if WINDOWS and not name.lower().endswith(".exe") else name
