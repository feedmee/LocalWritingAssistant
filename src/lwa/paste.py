"""Clipboard and key injection, through whichever pair of programs is here.

A Wayland session has wl-clipboard and ydotool, an X11 one has xclip and
xdotool, and a session is one or the other. Which it is gets decided in one
place, and each desktop is a small group of functions below it: another desktop,
or another operating system, adds a group and a line to the chooser rather than
a branch inside every function here.
"""

import collections
import ctypes
import ctypes.wintypes
import os
import shutil
import subprocess
import time

from i18n import t
from platform_support import WINDOWS

# Linux input event codes (linux/input-event-codes.h), which is what ydotool
# takes. They are also the list of keys a paste shortcut may be built from, so
# xdotool is held to the same table rather than being handed the text as typed.
KEYCODES = {
    "ctrl": 29, "control": 29, "shift": 42, "alt": 56, "super": 125, "meta": 125,
    "c": 46, "v": 47, "insert": 110, "enter": 28, "return": 28,
}

# xdotool speaks X keysyms, which spell some of those differently.
KEYSYMS = {"control": "ctrl", "meta": "super", "insert": "Insert",
           "enter": "Return", "return": "Return"}


class PasteError(Exception):
    pass


def _open_windows_clipboard():
    for _ in range(10):
        if ctypes.windll.user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def _windows_read_clipboard():
    if not _open_windows_clipboard():
        return None
    try:
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        user32.GetClipboardData.argtypes = [ctypes.wintypes.UINT]
        user32.GetClipboardData.restype = ctypes.c_void_p
        handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            return None
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.wstring_at(pointer).encode("utf-8")
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        ctypes.windll.user32.CloseClipboard()


def _windows_copy(text):
    payload = (str(text) + "\0").encode("utf-16-le")
    kernel32, user32 = ctypes.windll.kernel32, ctypes.windll.user32
    kernel32.GlobalAlloc.argtypes = [ctypes.wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    handle = kernel32.GlobalAlloc(0x0002, len(payload))  # GMEM_MOVEABLE
    if not handle:
        raise PasteError(t("Could not allocate memory for the clipboard."))
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        kernel32.GlobalFree(handle)
        raise PasteError(t("Could not lock clipboard memory."))
    ctypes.memmove(pointer, payload, len(payload))
    kernel32.GlobalUnlock(handle)
    if not _open_windows_clipboard():
        kernel32.GlobalFree(handle)
        raise PasteError(t("Could not open the Windows clipboard."))
    owned = False
    try:
        if not user32.EmptyClipboard():
            raise PasteError(t("Could not clear the Windows clipboard."))
        if not user32.SetClipboardData(13, handle):
            raise PasteError(t("Could not copy text to the Windows clipboard."))
        owned = True  # Windows owns and frees the allocation after this call.
    finally:
        user32.CloseClipboard()
        if not owned:
            kernel32.GlobalFree(handle)


def _keys(shortcut):
    """'Ctrl+V' -> ['ctrl', 'v'], every one of them a key we know."""
    parts = [key.strip().lower() for key in str(shortcut).split("+") if key.strip()]
    for key in parts:
        if key not in KEYCODES:
            raise PasteError(t("Unknown key: {key}", key=key))
    return parts


def _ydotool_command(shortcut):
    """ydotool wants a press event per key, then a release in reverse."""
    codes = [KEYCODES[key] for key in _keys(shortcut)]
    return ["ydotool", "key", *[f"{code}:1" for code in codes],
            *[f"{code}:0" for code in reversed(codes)]]


def _xdotool_command(shortcut):
    """xdotool takes the whole combination as one argument."""
    keys = [KEYSYMS.get(key, key) for key in _keys(shortcut)]
    return ["xdotool", "key", "--clearmodifiers", "+".join(keys)]


Desktop = collections.namedtuple(
    "Desktop",
    # The two programs, the packages to install them from, how to build the key
    # press, and what else to say when the key press fails.
    "clipboard keyboard packages read_command copy_command key_command key_hint",
)

WAYLAND = Desktop(
    clipboard="wl-copy",
    keyboard="ydotool",
    packages="wl-clipboard and ydotool",
    read_command=["wl-paste", "--no-newline"],
    copy_command=["wl-copy"],
    key_command=_ydotool_command,
    key_hint="Is ydotoold running? (systemctl --user status ydotool)",
)

X11 = Desktop(
    clipboard="xclip",
    keyboard="xdotool",
    packages="xclip and xdotool",
    read_command=["xclip", "-selection", "clipboard", "-out"],
    copy_command=["xclip", "-selection", "clipboard", "-in"],
    key_command=_xdotool_command,
    key_hint="",
)


def desktop():
    """The pair of programs this session's clipboard and keyboard go through.

    Read every time rather than settled at import: a session started before the
    display server was up would otherwise be stuck with the wrong answer, and a
    test would have nowhere to say which one it means.
    """
    if os.environ.get("XDG_SESSION_TYPE") == "x11":
        return X11
    if os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        return X11
    return WAYLAND


# --- the clipboard ---------------------------------------------------------

def read_clipboard():
    if WINDOWS:
        try:
            return _windows_read_clipboard()
        except OSError:
            return None
    here = desktop()
    if not shutil.which(here.read_command[0]):
        return None
    try:
        res = subprocess.run(here.read_command, capture_output=True, timeout=5)
    except (subprocess.SubprocessError, OSError):
        return None
    return res.stdout if res.returncode == 0 else None


def _run_copy(payload):
    """The clipboard owner forks to keep holding the selection; leaving its
    pipes open makes subprocess.run wait for EOF forever, hence DEVNULL."""
    return subprocess.run(
        desktop().copy_command,
        input=payload,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=10,
    )


def copy(text):
    if WINDOWS:
        try:
            _windows_copy(text)
            return
        except PasteError:
            raise
        except OSError as exc:
            raise PasteError(t("Could not copy to clipboard: {error}", error=exc)) from exc
    here = desktop()
    if not shutil.which(here.clipboard):
        raise PasteError(t("{tool} not found. Install {packages}.",
                           tool=here.clipboard, packages=here.packages))
    try:
        res = _run_copy(text.encode("utf-8"))
    except (subprocess.SubprocessError, OSError) as exc:
        raise PasteError(t("Could not copy to clipboard: {error}", error=exc)) from exc
    if res.returncode != 0:
        raise PasteError(t("{tool} exited with code {code}.",
                           tool=here.clipboard, code=res.returncode))


def copy_bytes(data):
    if WINDOWS:
        if data is None:
            return
        try:
            _windows_copy(data.decode("utf-8"))
        except (UnicodeDecodeError, OSError, PasteError):
            pass
        return
    if data is None or not shutil.which(desktop().clipboard):
        return
    try:
        _run_copy(data)
    except (subprocess.SubprocessError, OSError):
        pass


# --- the key press ---------------------------------------------------------

_WINDOWS_MODIFIER_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, Win


def wait_for_modifier_release(timeout=1.5, poll_interval=0.01):
    """Wait until physical modifiers cannot alter a synthetic key chord."""
    if not WINDOWS:
        return True
    deadline = time.monotonic() + max(0.0, float(timeout))
    user32 = ctypes.windll.user32
    while True:
        if not any(user32.GetAsyncKeyState(key) & 0x8000
                   for key in _WINDOWS_MODIFIER_KEYS):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(max(0.0, float(poll_interval)))

def paste_ready():
    if WINDOWS:
        return True
    return shutil.which(desktop().keyboard) is not None


def press(shortcut="ctrl+v", delay=0.12):
    """Press a key combination, e.g. 'ctrl+v'."""
    if WINDOWS:
        keys = _keys(shortcut)
        virtual = {
            "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12,
            "super": 0x5B, "meta": 0x5B, "c": 0x43, "v": 0x56,
            "insert": 0x2D,
            "enter": 0x0D, "return": 0x0D,
        }
        time.sleep(delay)
        INPUT_KEYBOARD, KEYEVENTF_KEYUP = 1, 0x0002

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", ctypes.wintypes.LONG),
                        ("dy", ctypes.wintypes.LONG),
                        ("mouseData", ctypes.wintypes.DWORD),
                        ("dwFlags", ctypes.wintypes.DWORD),
                        ("time", ctypes.wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", ctypes.wintypes.WORD),
                        ("wScan", ctypes.wintypes.WORD),
                        ("dwFlags", ctypes.wintypes.DWORD),
                        ("time", ctypes.wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [("uMsg", ctypes.wintypes.DWORD),
                        ("wParamL", ctypes.wintypes.WORD),
                        ("wParamH", ctypes.wintypes.WORD)]

        class INPUT_UNION(ctypes.Union):
            # INPUT is a tagged union.  Keeping all three members is
            # important on 64-bit Windows: MOUSEINPUT makes the union 32
            # bytes, so sizeof(INPUT) is the 40 bytes SendInput requires.
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT),
                        ("hi", HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _anonymous_ = ("u",)
            _fields_ = [("type", ctypes.wintypes.DWORD), ("u", INPUT_UNION)]

        events = []
        for key in keys:
            events.append(INPUT(type=INPUT_KEYBOARD,
                                ki=KEYBDINPUT(virtual[key], 0, 0, 0, 0)))
        for key in reversed(keys):
            events.append(INPUT(type=INPUT_KEYBOARD,
                                ki=KEYBDINPUT(virtual[key], 0, KEYEVENTF_KEYUP, 0, 0)))
        batch = (INPUT * len(events))(*events)
        send_input = ctypes.windll.user32.SendInput
        send_input.argtypes = [ctypes.wintypes.UINT,
                               ctypes.POINTER(INPUT), ctypes.c_int]
        send_input.restype = ctypes.wintypes.UINT
        sent = send_input(len(events), batch, ctypes.sizeof(INPUT))
        if sent != len(events):
            raise PasteError(t("Windows could not inject the paste shortcut."))
        return
    here = desktop()
    if not paste_ready():
        raise PasteError(t("{tool} not found, cannot paste automatically.",
                           tool=here.keyboard))

    command = here.key_command(shortcut)
    time.sleep(delay)  # let the selection settle and focus come back
    try:
        res = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (subprocess.SubprocessError, OSError) as exc:
        raise PasteError(t("Could not run {tool}: {error}",
                           tool=here.keyboard, error=exc)) from exc
    if res.returncode != 0:
        message = t("{tool} failed: {error}", tool=here.keyboard,
                    error=res.stderr.strip() or "unknown error")
        raise PasteError(f"{message}\n{t(here.key_hint)}" if here.key_hint
                         else message)
