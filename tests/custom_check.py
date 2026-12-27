"""Exercise the actual settings pipe, native input handlers and a disposable profile."""
from multiprocessing import Pipe
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from glass_check import SettingsView, SWATCHES, host, verify_text, win
import hotkeys


def profile():
    pair = ["112233", "aabbcc"]
    old = {"looks": {"waves": {"colors": pair}, "ferro": {"colors": pair, "custom": True}}}
    cfg = host.load_settings(False, 2, data=old)
    for key in ("waves", "ferro"):
        assert cfg["saved_colors"][key] == [["112233", "AABBCC"]]
    assert not cfg["looks"]["waves"]["custom"] and cfg["looks"]["ferro"]["custom"]
    old["saved_colors"] = {"waves": [None, [], ["ZZZZZZ"]*2, pair, pair], "other": [pair]}
    cfg = host.load_settings(False, 2, data=old)
    assert cfg["saved_colors"] == {"waves": [["112233", "AABBCC"]]}
    assert hotkeys.normalize({"quit": "Ctrl+Alt+C"})["next_color"] is None
    assert hotkeys.normalize({"quit": []}) == hotkeys.DEFAULTS
    for mask in range(8):
        for vk in hotkeys.KEYS:
            value = hotkeys.combination(vk, mask)
            if value:
                assert hotkeys.parse(value) == (mask, vk)
    print("Legacy pairs, malformed settings and shortcut serialization OK")


def registration():
    user = hotkeys.ctypes.windll.user32
    shortcuts = hotkeys.Shortcuts()
    cfg = dict(hotkeys_enabled=True, hotkeys={"quit": "Ctrl+Alt+Q", "next_color": "F8"})
    with patch.object(user, "RegisterHotKey", side_effect=[False, True, True, True]) as register, \
            patch.object(user, "UnregisterHotKey") as release, \
            patch.object(hotkeys, "_text_chord", return_value=False):
        assert not shortcuts.poll(cfg, False) and shortcuts.conflicts == {"quit"}
        assert register.call_args.args[2] == 0x4000
        shortcuts.message(2, 0x77 << 16)
        assert shortcuts.poll(cfg, False) == [("next_color", None)]
        shortcuts.message(2, 0x77 << 16)
        assert not shortcuts.poll(cfg, True) and not shortcuts.registered
        release.assert_called_once_with(None, 2)
        assert not shortcuts.poll(cfg, False) and not shortcuts.conflicts
        cfg["hotkeys_enabled"] = False
        assert not shortcuts.poll(cfg, False) and not shortcuts.registered
        assert release.call_count == 3
    print("System conflicts, short taps, suspension and Windows hotkey cleanup OK")


def check(app):
    gui = app.gui
    gui.pipe, child = Pipe()
    gui.process = Mock()
    gui.ready = True
    view = SettingsView(child, gui.icon_path, gui.snapshot())
    window = win.Window(view, gui.icon_path, hidden=True)

    def sync():
        gui.poll()
        app._handle_commands()
        gui.poll()
        view.poll()
        window.canvas.bounds = []
        window.draw()
        verify_text(window.canvas.bounds)
        assert not window.error
        assert view.saved() == app.cfg["saved_colors"].get(view.scene(), [])

    def click(action, value=None):
        rect = view.bounds((action, value))
        assert rect, (action, value, view.page)
        x, y, w, h = rect
        view.press(x+w/2, y+h/2)
        view.release()
        sync()

    def command(cmd, value=None):
        app._post(cmd, value)
        sync()

    def key(vk, *mods):
        with patch.object(win.user, "GetKeyState", lambda k: 0x8000 if k in mods else 0):
            window.event(window.hwnd, 0x104 if 18 in mods else 0x100, vk, 0)
        sync()

    def poll(*held):
        with patch.object(hotkeys.ctypes.windll.user32, "GetAsyncKeyState",
                          lambda k: 0x8000 if k in held else 0):
            return list(app.shortcuts.poll(app.cfg, gui.capturing))

    try:
        sync()
        click("page", "look")
        key1 = view.scene()
        original = view.pair()
        click("color", 0)
        view.paste("001122")
        sync()
        assert view.pair() == ["001122", original[1]]
        assert window.composer.preview_sig[2]["colors"] == view.pair()
        live = SimpleNamespace()
        app.apply_preset(live, key1)
        assert live.look["colors"] == view.pair()
        command("interval", 15)
        assert key1 not in host.read_settings()["looks"]
        click("done_color")
        assert host.read_settings()["looks"][key1]["colors"] == view.pair()
        assert app.preview_look is None
        click("library")
        for i in range(1, 7):
            click("edit_pair")
            view.paste(f"{i:06X}")
            click("done_color")
        assert len(view.saved()) == 7 and view.color_page == 1
        click("color_page", 0)
        click("select_pair", 1)
        previous = view.pair()
        click("edit_pair", 0)
        view.paste("FFEEDD")
        click("cancel_color")
        assert view.pair() == previous and view.saved()[0][0] == "001122"
        assert app.preview_look is None and host.read_settings()["looks"][key1]["colors"] == previous
        click("edit_pair", 0)
        click("color", 1)
        view.paste("AABBCC")
        click("done_color")
        assert view.saved()[0] == ["001122", "AABBCC"] and len(view.saved()) == 7
        click("edit_pair", 0)
        view.paste("DECADE")
        click("copy_color")
        assert view.pair() == ["DECADE", "AABBCC"] and len(view.saved()) == 8
        view.focus = ("delete_pair", 7)
        key(13)
        window.event(window.hwnd, 0x100, 13, 1 << 30)
        sync()
        assert len(view.saved()) == 8
        click("delete_pair", 7)
        assert len(view.saved()) == 7 and view.pair() == view.saved()[6]
        pairs = view.saved()
        assert host.WallpaperApp(windowed=True).cfg["saved_colors"][key1] == pairs
        command("next_color")
        assert not view.look()["custom"] and view.index(key1) == 0
        command("monitor_mode", "independent")
        command("scene2", key1)
        for i in range(1, len(SWATCHES[key1])):
            command("next_color")
            assert view.index(key1) == i and not view.look()["custom"]
        for i, pair in enumerate(pairs):
            command("next_color")
            assert view.pair() == pair and view.color_page == i//5
            assert window.composer.preview_sig[2]["colors"] == pair
        command("scene2", "ferro")
        click("slot", 1)
        click("library")
        click("edit_pair")
        view.paste("BBEEFF")
        click("done_color")
        click("delete_pair", 0)
        click("delete_pair", 0)
        assert not view.saved() and not view.look()["custom"]
        for action in ("edit_pair", "delete_pair", "select_pair"):
            view.activate(action, 0)
        assert not view.editing and not view.saved()
        click("slot", 0)
        assert view.saved() == pairs
        command("reset_look", key1)
        assert not view.look()["custom"] and view.saved() == pairs
        click("color", 0)
        view.paste("113355")
        sync()
        command("settings_closed")
        assert not view.editing and not view.look()["custom"] and not app.preview_look
        # A shortcut during an edit must cycle from the last committed pair.
        click("library")
        click("select_pair", 0)
        click("edit_pair", 0)
        view.paste("FEDCBA")
        sync()
        command("next_color")
        assert not view.editing and view.pair() == pairs[1] and app.preview_look is None
        assert host.read_settings()["saved_colors"][key1] == pairs
        print("Native picker, preview, paging, editing, copy, delete, restart and two displays OK")

        click("page", "keys")
        click("bind", "next_color")
        assert gui.capturing and not poll(17, 18, ord("Q"))
        key(ord("Q"), 17, 18)
        assert view.recording and "назначено" in view.shortcut_error
        with patch.object(hotkeys, "available", return_value=False):
            key(ord("J"), 17, 16)
            assert "Windows" in view.shortcut_error
        key(27)
        assert not gui.capturing and not view.recording
        click("bind", "quit")
        click("clear_binding")
        assert app.cfg["hotkeys"]["quit"] is None and not app._hint("quit")
        click("bind", "next_color")
        with patch.object(hotkeys, "available", return_value=True):
            key(ord("C"), 17, 16)
        assert app._hint("next_color") == " (Ctrl+Shift+C)"
        assert not poll(17, 16, ord("C")) and not poll()
        assert not poll(17, 18, ord("C"))
        assert poll(17, 16, ord("C")) == [("next_color", None)]
        assert not poll(17, 16, ord("C")) and not poll()
        click("hotkeys_enabled")
        assert not poll(17, 18, ord("P")) and not app._hint("open_gui")
        reloaded = host.WallpaperApp(windowed=True).cfg
        assert not reloaded["hotkeys_enabled"] and reloaded["hotkeys"] == app.cfg["hotkeys"]
        command("language", "en")
        click("hotkeys_enabled")
        click("bind", "open_gui")
        window.event(window.hwnd, 8, 0, 0)
        sync()
        assert not gui.capturing
        click("bind", "open_gui")
        with patch.object(hotkeys, "available", return_value=True):
            key(ord("P"), 17, 18, 16)
        assert not poll()
        assert poll(17, 18, 16, ord("P")) == [("open_gui", None)]
        assert not poll(17, 18, ord("P")) and not poll()
        assert not poll(17, 18, 0xA5, ord("P"))
        click("reset_keys")
        assert host.read_settings()["hotkeys"] == hotkeys.DEFAULTS
        assert poll(17, 18, ord("P")) == [("toggle_pause", None)]
        print("Capture, conflict protection, focus loss, reset, toggle, release, tray and restart OK")
    finally:
        window.close()
        child.close()
        gui._dispose()


if __name__ == "__main__":
    profile()
    registration()
    with TemporaryDirectory() as work:
        host.SETTINGS_PATH = str(Path(work) / "settings.json")
        app = host.WallpaperApp(windowed=True)
        app.cfg.update(language="ru", ui_animations=False)
        app.monitors = [SimpleNamespace(primary=True, hz=200), SimpleNamespace(primary=False, hz=60)]
        # Exercise the non-intercepting AltGr path without system registrations.
        with patch.object(hotkeys, "_text_chord", return_value=True), \
                patch.object(hotkeys, "available", return_value=True):
            check(app)
