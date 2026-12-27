"""Refresh changes, tray / settings agreement and idle pacing on real DXGI outputs."""
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop_wallpaper as host
from glass_window import Window
from settings_view import SettingsView


def displays(*rates):
    return [host.MonitorInfo(str(i), i*1920, 0, 1920, 1080, i == 0, hz)
            for i, hz in enumerate(rates)]


def controls(app):
    app.tray = Mock()
    app.gui.pipe = Mock()
    view = SettingsView(None, app.gui.icon_path, app.gui.snapshot())
    view.page = "screens"
    window = Window(view, app.gui.icon_path, hidden=True)

    def choose(key, value):
        app._post(key, value)
        app._handle_commands()

    def refresh(*hz):
        app.gui.dirty = app.layout_dirty = False
        app._replace_monitors(displays(*hz))
        assert app.layout_dirty and app.gui.dirty

    def buttons():
        view.state = app.gui.snapshot()
        window.canvas.bounds = []
        window.draw()
        return [v for _, (action, v) in view.regions if action == "fps_mode"]

    def tray():
        menu = next(item for item in app.tray.menu if item.submenu and
                    item.text == host.translate(app.cfg["language"], "Частота / Нагрузка"))
        return list(menu.submenu)

    try:
        choose("monitor_mode", "dual_sync")
        for language in ("ru", "en"):
            choose("language", language)
            for hz in (24, 30, 59, 60, 75, 120, 144, 165, 200, 240, 360, 480):
                refresh(hz)
                modes = ["auto", "native"] + [str(n) for n in (120, 60, 30) if n < hz]
                assert buttons() == modes
                entries = tray()
                assert len(entries) == len(modes)
                for i, item in enumerate(entries):
                    item(None)
                    app._handle_commands()
                    assert app.fps_mode == modes[i] and item.checked
                    assert sum(row.checked for row in entries) == 1
                    if not i:
                        assert app._compute_target_fps(True) == hz
                        assert app._compute_target_fps(False) == min(hz, 45)
                    else:
                        expected = hz if i == 1 else int(modes[i])
                        assert item.text.startswith(f"{expected} FPS")
                        assert app._compute_target_fps(True) == app._compute_target_fps(False) == expected
                choose("fps_mode", "native")
                buttons()
                labels = [text for text, *_ in window.canvas.bounds]
                assert labels.count(f"{hz} FPS") == 1
                assert any(("even when idle" if language == "en" else "даже в покое") in t for t in labels)
        assert host.WallpaperApp().fps_mode == "native"
        refresh(60, 360)
        assert app.native_hz == 360 and app._compute_target_fps(False) == 360
        choose("monitor_mode", "primary_only")
        assert buttons() == ["auto", "native", "30"] and tray()[1].text.startswith("60 FPS")
        choose("monitor_mode", "span")
        assert app.native_hz == 360 and tray()[1].text.startswith("360 FPS")
        choose("fps_mode", "120")
        refresh(60)
        assert tray()[1].checked and app._compute_target_fps(False) == 60
        refresh(240)
        assert tray()[2].checked and app._compute_target_fps(False) == 120
        choose("fps_mode", "native")
        app.has_battery = app.battery_eco_enabled = app.on_battery = True
        assert app._compute_target_fps(False) == app._compute_target_fps(True) == 30
        app.battery_eco_enabled = False
        assert app._compute_target_fps(False) == 240
        print("24–480 Hz, refresh changes, persistence, bilingual menus and power policy OK")
    finally:
        app.gui.pipe = app.tray = None
        window.close()


def idle():
    app = host.WallpaperApp()
    app.has_battery = False
    app.fps_mode, app.monitor_mode = "native", "dual_sync"
    renderer = host.Renderer()
    host.enable_high_res_timer(True)
    try:
        cursor = (100, 100)
        renderer.configure(app, 0, cursor, hidden=True)
        start = time.perf_counter()
        covered = [False]*len(app.monitors)
        while (now := time.perf_counter()) - start < 3.5:
            host.NativeWin32Window.pump_messages()
            fps = app._compute_target_fps(now-start < 2)
            delay = renderer.frame(app, now, now-start, fps, covered, cursor)
            if delay > .0002:
                time.sleep(delay-.0001)
        for screen in renderer.screens:
            assert screen.period == 1/screen.view.hz and screen.frames
            print(f"{screen.view.hz} Hz, stationary cursor: {screen.frames/(now-start):.1f} FPS submitted")
    finally:
        renderer.destroy()
        host.enable_high_res_timer(False)


if __name__ == "__main__":
    host.enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as folder:
        host.SETTINGS_PATH = str(Path(folder)/"settings.json")
        app = host.WallpaperApp()
        app.has_battery = False
        controls(app)
        idle()
