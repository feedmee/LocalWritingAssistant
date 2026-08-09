"""Per-user Windows startup registration; no administrator rights required."""

import os
import subprocess
import sys

from app_identity import IDENTITY
from platform_support import WINDOWS

VALUE_NAME = IDENTITY.run_value_name
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def command():
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable, "--gui"])
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lwa.py")
    return subprocess.list2cmdline([sys.executable, script, "--gui"])


def configure(enabled):
    """Create or remove the current user's Run value. Returns an error string."""
    if not WINDOWS:
        return ""
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return ""
    except OSError as exc:
        return str(exc)


def enabled():
    if not WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
        return bool(str(value).strip())
    except OSError:
        return False
