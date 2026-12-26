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
from settings_gui import SettingsView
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
    import tkinter as tk

    class LocalPipe:
        def send(self, command):
            app._post(*command)

    window = tk.Tk()
    window.withdraw()
    view = SettingsView(window, LocalPipe(), app.gui.icon_path, host.SCENE_PRESETS, app.gui.snapshot())
    window.update()
    for secondary in range(min(3, len(app.monitors))):
        view.activate("slot", secondary)
        for row, (key, _) in enumerate(host.SCENE_LIST):
            view.activate(("scene", "scene2", "scene3")[secondary], key)
            app._handle_commands()
            for idx in range(len(host.SCENE_PRESETS[key])):
                view.activate(("set_color", "set_color2", "set_color3")[secondary], idx)
                app._handle_commands()
                view.state = app.gui.snapshot()
                view.paint()
                assert view.photo_id == (key, idx)
                assert view.photo and view.sheet
                bounds = (idx*312, row*176, (idx+1)*312, (row+1)*176)
                assert view.sheet.crop(bounds).getbbox()
    # Simulate an actual press, drag and release without moving the OS cursor.
    from types import SimpleNamespace
    def slide(a, b, y):
        pos = lambda x: SimpleNamespace(x=view.px(x), y=view.px(y))
        view.press(pos(a))
        view.drag(pos(b))
        view.release(pos(b))
        app._handle_commands()
    for secondary in range(min(3, len(app.monitors))):
        view.activate("slot", secondary)
        key = view.scene()
        slide(579, 806, 282)
        slide(577, 554, 326)
        slide(600, 554, 370)
        view.activate("style", "blocks")
        for index in (0, 1):
            view.activate("color", index)
            slide(510, 535 + index*200, 479)
            slide(526, 763, 314)
        view.activate("done_color")
        app._handle_commands()
        look = app.cfg["looks"][key]
        assert (look["speed"], look["zoom"], look["brightness"]) == (2.5, .7, .05)
        assert look["style"] == "blocks" and look["custom"]
        assert look["colors"][0] != look["colors"][1]
        view.activate("color", 1)
        slide(750, 804, 478)
        view.activate("cancel_color")
        app._handle_commands()
        assert app.cfg["looks"][key] == look
        view.activate("reset_look", key)
        app._handle_commands()
        assert key not in app.cfg["looks"]
        view.state = app.gui.snapshot()
    view.activate("tab", "system")
    for minutes in (15, 30, 60, 0):
        view.activate("interval", minutes)
        app._handle_commands()
        assert app.cfg["interval"] == minutes
    for value in (0.65, 1.0, 1.35):
        view.set_density(value)
        view.flush_density()
        app._handle_commands()
        assert app.density == value
    for key in ("auto", "30", "60", "120", "auto"):
        view.activate("fps_mode", key)
        app._handle_commands()
        assert app.fps_mode == key
    for action, attr in (("toggle_autopause", "auto_pause_enabled"), ("toggle_pause", "manual_paused"),
                         ("toggle_battery_eco", "battery_eco_enabled")):
        for _ in range(2):
            old = getattr(app, attr)
            view.activate(action)
            app._handle_commands()
            assert getattr(app, attr) != old
    for idx in range(3):
        view.activate("pupil_mode", idx)
        app._handle_commands()
        assert app._pupil_mode == idx
    view.activate("help")
    view.close()
    print("GUI controls and palettes OK", flush=True)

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

    with patch.object(DXGIOutput, "present", flaky), patch.object(host, "poll_ctrl_alt_key", return_value=False):
        app.run()
    assert calls >= 12 and not NativeWin32Window._windows
    print("Tray, windowed mode and recovery after access denial/device loss OK", flush=True)


def shortcuts():
    app = host.WallpaperApp(windowed=True)
    app.monitor_mode = "dual_sync"
    events = iter("123456789HCMPPSSQ")
    current = None
    seen = []

    def key_down(vk):
        nonlocal current
        if vk == 0x31:
            current = None if current else next(events, "Q")
        return current is not None and vk == ord(current)

    def post(cmd, val=None):
        seen.append((cmd, val))
        app.cmd_queue.put((cmd, val))

    # Inject only at the keyboard input boundary. Do not send keys to other apps.
    with patch.object(host, "poll_ctrl_alt_key", key_down), patch.object(app, "_post", post), \
            patch.object(app.gui, "open_or_focus") as focus:
        app.run()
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
