import json
import os
import subprocess
import sys
import tempfile
import winreg
from xml.sax.saxutils import escape as xml_escape

from pynput import keyboard

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "WordLookup"
TASK_NAME = "WordLookup"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DEFAULT_SETTINGS = {
    "capture_shortcut": "Alt+Q",
    "close_shortcut": "Esc",
    "start_with_windows": False,
}

MODIFIER_MAP = {
    "ctrl": "<ctrl>",
    "control": "<ctrl>",
    "alt": "<alt>",
    "shift": "<shift>",
    "meta": "<cmd>",
    "win": "<cmd>",
}

SPECIAL_KEY_MAP = {
    "esc": "<esc>",
    "escape": "<esc>",
    "space": "<space>",
    "tab": "<tab>",
    "return": "<enter>",
    "enter": "<enter>",
    "backspace": "<backspace>",
    "delete": "<delete>",
    "del": "<delete>",
    "insert": "<insert>",
    "ins": "<insert>",
    "home": "<home>",
    "end": "<end>",
    "pgup": "<page_up>",
    "pageup": "<page_up>",
    "pgdown": "<page_down>",
    "pagedown": "<page_down>",
    "up": "<up>",
    "down": "<down>",
    "left": "<left>",
    "right": "<right>",
}

MOUSE_BUTTON_MAP = {
    "middle": "middle",
    "middleclick": "middle",
    "mouse3": "middle",
    "mouse4": "x1",
    "xbutton1": "x1",
    "mouse5": "x2",
    "xbutton2": "x2",
}


def parse_mouse_shortcut(shortcut_str):
    """Return (required_mods_set, button_name) if shortcut uses a mouse button, else None."""
    cleaned = normalize_shortcut(shortcut_str)
    if not cleaned:
        return None

    parts = [p.strip().lower() for p in cleaned.split("+") if p.strip()]
    if not parts or parts[-1] not in MOUSE_BUTTON_MAP:
        return None

    mods = set()
    for part in parts[:-1]:
        if part in ("ctrl", "control"):
            mods.add("ctrl")
        elif part == "alt":
            mods.add("alt")
        elif part == "shift":
            mods.add("shift")
        elif part in ("meta", "win"):
            mods.add("meta")
        else:
            return None

    return mods, MOUSE_BUTTON_MAP[parts[-1]]


def load_settings():
    """Load settings.json from the app folder, falling back to defaults."""
    settings = dict(DEFAULT_SETTINGS)
    if not os.path.isfile(SETTINGS_FILE):
        return settings

    try:
        with open(SETTINGS_FILE, mode="r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    settings[key] = data[key]
    except (OSError, ValueError):
        pass

    return settings


def save_settings(settings):
    """Save settings dict to settings.json in the app folder."""
    try:
        with open(SETTINGS_FILE, mode="w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    except OSError as exc:
        return f"Could not save settings.json: {exc}"
    return ""


def normalize_shortcut(shortcut_str):
    """Normalize a Qt key sequence string for clean display and storage."""
    first = shortcut_str.split(",")[0].strip()
    if first.lower() == "escape":
        return "Esc"
    return first


def qt_to_pynput_hotkey(shortcut_str):
    """Convert a Qt shortcut like 'Alt+Q' to pynput format like '<alt>+q'."""
    cleaned = normalize_shortcut(shortcut_str)
    if not cleaned:
        return None

    parts = [p.strip() for p in cleaned.split("+") if p.strip()]
    if not parts:
        return None

    converted = []
    for part in parts:
        low = part.lower()
        if low in MODIFIER_MAP:
            converted.append(MODIFIER_MAP[low])
        elif low in SPECIAL_KEY_MAP:
            converted.append(SPECIAL_KEY_MAP[low])
        elif low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
            converted.append(f"<{low}>")
        elif len(low) == 1:
            converted.append(low)
        else:
            return None

    hotkey = "+".join(converted)
    try:
        keyboard.HotKey.parse(hotkey)
    except ValueError:
        return None
    return hotkey


def _startup_target():
    """Return (command, arguments, working_dir) to start hidden in tray with no console."""
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable), "--hidden", APP_DIR

    python_dir = os.path.dirname(sys.executable)
    pythonw = os.path.join(python_dir, "pythonw.exe")
    exe = pythonw if os.path.isfile(pythonw) else sys.executable
    main_script = os.path.join(APP_DIR, "main.py")
    return exe, f'"{main_script}" --hidden', APP_DIR


def _build_task_xml(command, arguments, working_dir):
    """Build a Task Scheduler XML that runs elevated at logon with no time limit."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{xml_escape(command)}</Command>
      <Arguments>{xml_escape(arguments)}</Arguments>
      <WorkingDirectory>{xml_escape(working_dir)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _delete_old_run_key():
    """Remove any legacy HKCU Run entry (Windows blocks elevated apps in Run)."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, RUN_VALUE_NAME)
    except OSError:
        pass


def is_start_with_windows_enabled():
    """Return True if the elevated Windows startup task currently exists."""
    try:
        result = subprocess.run(
            ["schtasks", "/Query", "/TN", TASK_NAME],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
        return result.returncode == 0
    except OSError:
        return False


def set_start_with_windows(enabled):
    """Create or remove the elevated Task Scheduler logon task."""
    _delete_old_run_key()

    if not enabled:
        if not is_start_with_windows_enabled():
            return ""
        try:
            result = subprocess.run(
                ["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
                capture_output=True,
                text=True,
                creationflags=NO_WINDOW,
            )
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                return f"Could not remove startup task: {detail}"
        except OSError as exc:
            return f"Could not remove startup task: {exc}"
        return ""

    command, arguments, working_dir = _startup_target()
    xml_content = _build_task_xml(command, arguments, working_dir)
    temp_path = ""
    try:
        fd, temp_path = tempfile.mkstemp(suffix=".xml")
        os.close(fd)
        with open(temp_path, mode="w", encoding="utf-16") as f:
            f.write(xml_content)

        result = subprocess.run(
            ["schtasks", "/Create", "/F", "/TN", TASK_NAME, "/XML", temp_path],
            capture_output=True,
            text=True,
            creationflags=NO_WINDOW,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            return (
                f"Could not enable Start with Windows (run as Administrator): {detail}"
            )
    except OSError as exc:
        return f"Could not enable Start with Windows: {exc}"
    finally:
        if temp_path and os.path.isfile(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
    return ""
