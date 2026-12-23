import os
import signal
import sys
import tempfile

from pynput import keyboard, mouse
from PySide6.QtCore import QLockFile, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from gui import MainWindow, create_app_icon, create_tray_icon
from overlay import ScreenOverlay
from settings import (
    DEFAULT_SETTINGS,
    is_start_with_windows_enabled,
    load_settings,
    parse_mouse_shortcut,
    qt_to_pynput_hotkey,
    save_settings,
    set_start_with_windows,
)

PYNPUT_MOUSE_BUTTONS = {
    "middle": mouse.Button.middle,
    "x1": mouse.Button.x1,
    "x2": mouse.Button.x2,
}

MOD_KEY_GROUPS = {
    keyboard.Key.ctrl: "ctrl",
    keyboard.Key.ctrl_l: "ctrl",
    keyboard.Key.ctrl_r: "ctrl",
    keyboard.Key.alt: "alt",
    keyboard.Key.alt_l: "alt",
    keyboard.Key.alt_r: "alt",
    keyboard.Key.alt_gr: "alt",
    keyboard.Key.shift: "shift",
    keyboard.Key.shift_l: "shift",
    keyboard.Key.shift_r: "shift",
    keyboard.Key.cmd: "meta",
    keyboard.Key.cmd_l: "meta",
    keyboard.Key.cmd_r: "meta",
}


class HotkeyBridge(QObject):
    """Safely forwards the global hotkey event to the Qt UI thread."""

    activated = Signal()


def main():
    # Allow Ctrl+C in the terminal to stop the app cleanly.
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # Prevent two copies of the app from running at once.
    lock_path = os.path.join(tempfile.gettempdir(), "word-lookup-app.lock")
    lock_file = QLockFile(lock_path)
    lock_file.setStaleLockTime(0)
    if not lock_file.tryLock(100):
        QMessageBox.information(
            None,
            "Word Lookup",
            "Word Lookup is already running in the system tray.",
        )
        sys.exit(0)

    current_settings = load_settings()
    current_settings["start_with_windows"] = is_start_with_windows_enabled()
    start_hidden = "--hidden" in sys.argv
    icon = create_app_icon()
    app.setWindowIcon(icon)

    window = MainWindow(icon, current_settings)
    overlay = ScreenOverlay()
    overlay.history_updated.connect(window.refresh_history)
    bridge = HotkeyBridge()
    bridge.activated.connect(overlay.freeze)

    hotkey_state = {"kb": None, "mouse": None}

    def stop_listener():
        for key in ("kb", "mouse"):
            old = hotkey_state[key]
            if old is not None:
                hotkey_state[key] = None
                old.stop()
                old.join(timeout=1.0)

    def apply_shortcuts(capture_str, close_str):
        mouse_spec = parse_mouse_shortcut(capture_str)
        new_kb = None
        new_mouse = None

        try:
            if mouse_spec is not None:
                req_mods, btn_name = mouse_spec
                target_btn = PYNPUT_MOUSE_BUTTONS[btn_name]
                held_mods = set()

                if req_mods:
                    def on_press(k):
                        mod = MOD_KEY_GROUPS.get(k)
                        if mod:
                            held_mods.add(mod)

                    def on_release(k):
                        mod = MOD_KEY_GROUPS.get(k)
                        if mod:
                            held_mods.discard(mod)

                    new_kb = keyboard.Listener(on_press=on_press, on_release=on_release)
                    new_kb.start()

                def on_click(x, y, button, pressed):
                    if pressed and button == target_btn and held_mods == req_mods:
                        bridge.activated.emit()

                new_mouse = mouse.Listener(on_click=on_click)
                new_mouse.start()
            else:
                pynput_hotkey = qt_to_pynput_hotkey(capture_str)
                if not pynput_hotkey:
                    return f"Shortcut '{capture_str}' is not supported."

                new_kb = keyboard.GlobalHotKeys(
                    {pynput_hotkey: bridge.activated.emit}
                )
                new_kb.start()
        except Exception as exc:
            if new_kb is not None:
                new_kb.stop()
            if new_mouse is not None:
                new_mouse.stop()
            return f"Could not register '{capture_str}': {exc}"

        stop_listener()
        hotkey_state["kb"] = new_kb
        hotkey_state["mouse"] = new_mouse
        overlay.set_close_shortcut(close_str)
        return ""

    # Apply saved shortcuts (fall back to defaults if invalid).
    startup_err = apply_shortcuts(
        current_settings["capture_shortcut"],
        current_settings["close_shortcut"],
    )
    if startup_err:
        current_settings["capture_shortcut"] = DEFAULT_SETTINGS["capture_shortcut"]
        current_settings["close_shortcut"] = DEFAULT_SETTINGS["close_shortcut"]
        apply_shortcuts(
            current_settings["capture_shortcut"],
            current_settings["close_shortcut"],
        )
        window.update_shortcut_labels(
            current_settings["capture_shortcut"],
            current_settings["close_shortcut"],
        )

    def on_shortcuts_requested(capture_str, close_str):
        err = apply_shortcuts(capture_str, close_str)
        if err:
            window.update_shortcut_labels(
                current_settings["capture_shortcut"],
                current_settings["close_shortcut"],
            )
            window.show_settings_status(err, is_error=True)
            return

        current_settings["capture_shortcut"] = capture_str
        current_settings["close_shortcut"] = close_str
        save_err = save_settings(current_settings)
        if save_err:
            window.show_settings_status(save_err, is_error=True)
            return

        window.update_shortcut_labels(capture_str, close_str)
        window.show_settings_status(
            f"Saved! Capture: {capture_str}  •  Close: {close_str}"
        )

    def on_startup_toggled(enabled):
        err = set_start_with_windows(enabled)
        if err:
            window.set_startup_checked(is_start_with_windows_enabled())
            window.show_settings_status(err, is_error=True)
            return

        current_settings["start_with_windows"] = enabled
        save_err = save_settings(current_settings)
        if save_err:
            window.show_settings_status(save_err, is_error=True)
            return

        state = "enabled" if enabled else "disabled"
        window.show_settings_status(f"Start with Windows {state}.")

    window.shortcuts_requested.connect(on_shortcuts_requested)
    window.startup_toggled.connect(on_startup_toggled)

    def quit_app():
        overlay.hide()
        tray.hide()
        stop_listener()
        lock_file.unlock()
        app.quit()

    tray = create_tray_icon(
        icon,
        app,
        on_open=window.show_and_focus,
        on_quit=quit_app,
    )
    app.aboutToQuit.connect(stop_listener)
    app.aboutToQuit.connect(tray.hide)

    # Periodic no-op timer lets Python process Ctrl+C while Qt runs.
    keepalive = QTimer()
    keepalive.start(200)
    keepalive.timeout.connect(lambda: None)

    if not start_hidden:
        window.show()
    if sys.stdout:
        print(
            f"Running. Press {current_settings['capture_shortcut']} to freeze, "
            f"{current_settings['close_shortcut']} to close, or use the tray icon."
        )

    try:
        sys.exit(app.exec())
    finally:
        stop_listener()
        tray.hide()
        lock_file.unlock()


if __name__ == "__main__":
    main()
