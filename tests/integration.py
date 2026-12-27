"""Windows desktop smoke test. Uses temporary settings and leaves autostart untouched."""
import json
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import desktop_wallpaper as host
from d3d11_core import DXGIOutput, D3D11Device, GraphicsError, NativeWin32Window
from settings_view import SettingsView
from glass_window import Window
from win_desktop import user32


def legacy_config():
    path = Path(host.SETTINGS_PATH)
    stale = {"scene": "retired", "scene2": "gone", "presets": {"retired": 2, "kronos": 4},
             "density": 1.35, "obsolete_option": True, "monitor_mode": "independent"}
    path.write_text(json.dumps(stale), encoding="utf-8")
    cfg = host.load_settings(False, 2)
    assert cfg["scene"] == "abyssal" and cfg["scene2"] == "kronos"
    assert cfg["presets"] == {"kronos": 4} and "obsolete_option" not in cfg
    assert cfg["monitor_mode"] == "independent" and cfg["density"] == 1.35
    host.save_settings(cfg)
    assert host.load_settings(False, 2) == cfg
    path.unlink()
    print("Retired scenes and settings fallback OK", flush=True)


def settings(app):
    class LocalPipe:
        def send(self, command):
            app._post(*command)
            app._handle_commands()

    view = SettingsView(LocalPipe(), app.gui.icon_path, app.gui.snapshot())
    window = Window(view, app.gui.icon_path, hidden=True)

    def sync():
        view.state = app.gui.snapshot()
        window.draw()

    def select(action, value=None):
        view.activate(action, value)
        sync()

    def slide(name, u, v=.5):
        x, y, width, height = view.bounds((name, None))
        view.press(x+width*.4, y+height*.4)
        view.pointer(x+u*width, y+v*height)
        view.release()
        sync()

    try:
        for secondary in range(min(3, len(app.monitors))):
            select("slot", secondary)
            for key, _ in host.SCENE_LIST:
                select("select", key)
                assert view.scene() == key
                for idx in range(len(host.SCENE_PRESETS[key])):
                    select("preset", idx)
                    assert view.index(key) == idx
                    assert view.tiles[key, idx].getbbox()
        select("page", "look")
        for secondary in range(min(3, len(app.monitors))):
            select("slot", secondary)
            key = view.scene()
            slide("speed", 1)
            slide("zoom", 0)
            slide("brightness", 0)
            select("style", "blocks")
            for index in (0, 1):
                select("color", index)
                slide("hue", .25+index*.4)
                slide("shade", .8, .25)
            select("done_color")
            look = app.cfg["looks"][key]
            assert (look["speed"], look["zoom"], look["brightness"]) == (2.5, .7, .05)
            assert look["style"] == "blocks" and look["custom"]
            assert look["colors"][0] != look["colors"][1]
            select("color", 1)
            slide("hue", .95)
            select("cancel_color")
            assert app.cfg["looks"][key] == look
            select("reset_look", key)
            assert key not in app.cfg["looks"]
        for value in (.65, 1., 1.35):
            slide("density", (value-.65)/.7)
            assert app.density == value
        for idx in range(3):
            select("pupil_mode", idx)
            assert app._pupil_mode == idx
        select("page", "screens")
        for minutes in (0, 15, 30, 60, 0):
            select("interval", minutes)
            assert app.cfg["interval"] == minutes
        for key in (*host.frame_rates.options(app.native_hz), "auto"):
            select("fps_mode", key)
            assert app.fps_mode == key
        for action, attr in (("toggle_autopause", "auto_pause_enabled"), ("toggle_pause", "manual_paused"),
                             ("toggle_battery_eco", "battery_eco_enabled")):
            for _ in range(2):
                old = getattr(app, attr)
                select(action)
                assert getattr(app, attr) != old
        select("page", "keys")
        select("page", "settings")
    finally:
        window.close()
        view.close()
    print("Native controls and palettes OK", flush=True)

    for _ in range(2):
        app.gui.open_or_focus()
        pid = app.gui.process.pid
        deadline = time.monotonic() + 10
        while not app.gui.ready and app.gui.process and time.monotonic() < deadline:
            app.gui.poll()
            time.sleep(0.05)
        assert app.gui.ready
        app.gui.open_or_focus()
        assert app.gui.process.pid == pid
        app.gui.close()
        assert app.gui.process is None
    print("GUI process start/focus/close OK", flush=True)


def tray(app):
    menus = [item.submenu for item in app._build_tray_menu() if item.submenu]
    count = min(3, len(app.monitors))
    for submenu, attr in zip(menus[:count], ("scene_key", "scene2_key", "scene3_key")):
        entries = list(submenu)
        assert len(entries) == len(host.SCENE_LIST)
        for item, (key, label) in zip(entries, host.SCENE_LIST):
            assert host.translate(app.cfg["language"], label) in item.text
            item(None)
            app._handle_commands()
            assert getattr(app, attr) == key and item.checked
    print(f"Tray selection on {count} display(s) OK", flush=True)


def monitors(app):
    renderer = host.Renderer()
    cursor = (100, 230)
    try:
        for row, (key, _) in enumerate(host.SCENE_LIST):
            app._post("scene", key)
            app._post("scene2", host.SCENE_LIST[row - 1][0])
            if len(app.monitors) > 2:
                app._post("scene3", host.SCENE_LIST[row - 2][0])
            for mode in ("dual_sync", "primary_only", "span", "independent"):
                app._post("monitor_mode", mode)
                app._handle_commands()
                renderer.configure(app, 1.0, cursor)
                for i in range(5):
                    now = time.perf_counter()
                    renderer.frame(app, now, 1 + i * 0.02, 200, [False] * len(app.monitors),
                                   cursor)
                    NativeWin32Window.pump_messages()
                assert all(s.frames and user32.IsWindowVisible(s.win.hwnd) for s in renderer.screens)
        if len(app.monitors) > 1:
            first = renderer.screens[0]
            count = first.frames
            renderer.frame(app, time.perf_counter(), 2.0, 200, [True] + [False] * (len(app.monitors)-1),
                           cursor)
            assert first.frames == count
            app.monitor_mode = "primary_only"
            with patch.object(D3D11Device, "create_output", side_effect=GraphicsError("test", 0x80070005)):
                try:
                    renderer.configure(app, 2.0, cursor)
                except GraphicsError as exc:
                    assert exc.hr == 0x80070005
                else:
                    raise AssertionError("Expected failed layout change")
                assert first.win.hwnd and user32.IsWindowVisible(first.win.hwnd)
            renderer.configure(app, 2.0, cursor)
            assert len(renderer.screens) == 1
        # Simulate the shell removing a wallpaper HWND without restarting Explorer.
        renderer.screens[0].win.destroy()
        renderer.check_layer(time.perf_counter())
        assert renderer.invalid
        renderer.configure(app, 2.1, cursor)
        assert renderer.screens[0].win.hwnd
        print("Desktop layouts, coverage, failed replacement and HWND recovery OK", flush=True)
    finally:
        renderer.destroy()
    assert not NativeWin32Window._windows


def recovery():
    app = host.WallpaperApp(windowed=True)
    present = DXGIOutput.present
    calls = 0

    def flaky(output, *args):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise GraphicsError("Present", 0x80070005)
        if calls == 7:
            raise GraphicsError("Present", host.DXGI_ERROR_DEVICE_REMOVED)
        if calls == 12:
            app._post("quit")
        return present(output, *args)

    with patch.object(DXGIOutput, "present", flaky), patch.object(app.shortcuts, "poll", return_value=()):
        app.run()
    assert calls >= 12 and not NativeWin32Window._windows
    print("Tray, windowed mode and recovery after access denial/device loss OK", flush=True)


def shortcuts():
    app = host.WallpaperApp(windowed=True)
    app.monitor_mode = "dual_sync"
    events = iter("123456789HCMPPSSQ")
    seen = []
    pump = NativeWin32Window.pump_messages
    dll = host.ctypes.windll

    def messages(callback):
        if app.shortcuts.registered:
            vk = ord(next(events))
            ident = next(i for i, (_, mask, code) in app.shortcuts.registered.items() if code == vk)
            assert dll.user32.PostThreadMessageW(dll.kernel32.GetCurrentThreadId(),
                                                 0x312, ident, (vk << 16) | 3)
        pump(callback)

    def post(cmd, val=None):
        seen.append((cmd, val))
        app.cmd_queue.put((cmd, val))

    # Post to our own test thread. Do not reserve shortcuts or send keys to other apps.
    with patch.object(dll.user32, "RegisterHotKey", return_value=True), \
            patch.object(dll.user32, "UnregisterHotKey"), patch.object(host.hotkeys, "_text_chord", return_value=False), \
            patch.object(NativeWin32Window, "pump_messages", messages), patch.object(app, "_post", post), \
            patch.object(app.gui, "open_or_focus") as focus:
        app.run()
    assert not app.shortcuts.registered
    assert [v for k, v in seen if k == "scene"] == [k for k, _ in host.SCENE_LIST]
    assert [k for k, _ in seen[len(host.SCENE_LIST):]] == [
        "next_color", "cycle_monitor_mode", "toggle_pause", "toggle_pause", "open_gui", "open_gui", "quit"]
    assert focus.call_count == 2 and not app.manual_paused
    print("Hotkey routing OK", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        host.SETTINGS_PATH = str(Path(work) / "settings.json")
        legacy_config()
        app = host.WallpaperApp()
        host.HERE = work
        settings(app)
        tray(app)
        monitors(app)
        recovery()
        shortcuts()
