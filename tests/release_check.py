"""Isolated release checks. No registry writes or OS display changes."""
import ctypes as c
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

with patch.object(c, "WinDLL", wraps=c.WinDLL) as loaded:
    import desktop_wallpaper as host
    import d3d11_core as d
assert not any("d3dcompiler" in str(args).lower() for args in loaded.call_args_list)
import settings_gui
import win_desktop as win
import wallpaper_renderer as renderer
from scene_catalog import STYLES


def profile(work):
    portable = work / "Без прав на запись"
    local = work / "Профиль пользователя"
    portable.mkdir()
    assert host.data_directory(str(portable)) == str(portable)
    original = portable / "settings.json"
    original.write_text("{}", encoding="utf-8")
    original.chmod(stat.S_IREAD)
    try:
        with patch.dict(os.environ, LOCALAPPDATA=str(local)):
            host.HERE = host.data_directory(str(portable))
            assert Path(host.HERE) == local / "ASCII-Desktop"
    finally:
        original.chmod(stat.S_IWRITE)
    path = Path(host.HERE) / "settings.json"
    host.SETTINGS_PATH = str(path)
    host.PID_PATH = str(path.with_name("running.pid"))
    for broken in [b'\xff', b'{', b'[]', b'null', b'{"density":NaN}', b'{"density":1e900}',
                   b'{"density":' + b'9' * 500 + b'}']:
        path.write_bytes(broken)
        assert host.load_settings(False, 1)["density"] == 1.0
    path.write_text(json.dumps(dict(scene3="unknown", pupil_mode=True, presets={"rift": True},
                                    auto_pause="no", battery_eco=0, looks=["wrong"])), encoding="utf-8-sig")
    cfg = host.load_settings(False, 3)
    assert cfg["scene3"] == "rift" and cfg["auto_pause"] and cfg["battery_eco"]
    assert not cfg["looks"] and not cfg["presets"] and cfg["pupil_mode"] == 0
    assert host.save_settings(cfg)
    with patch.object(os, "replace", side_effect=PermissionError):
        assert not host.save_settings(dict(cfg, scene="waves"))
    assert host.load_settings(False, 3) == cfg
    assert list(path.parent.iterdir()) == [path] and original.read_bytes() == b'{}'
    pid = Path(host.PID_PATH)
    for value in (os.getpid() + 1, os.getpid()):
        pid.write_text(str(value))
        host.clear_pid_file()
        assert pid.exists() == (value != os.getpid())
    print("Unicode, read-only directory, invalid JSON, atomic save and PID OK")


def unsupported():
    def low_level(*args):
        assert args[5] == 1 and c.cast(args[4], c.POINTER(c.c_uint))[0] == 0xB000
        c.cast(args[8], c.POINTER(c.c_uint))[0] = 0xA100
        return 0

    for create in [low_level, lambda *args: -2005270524]:
        app = host.WallpaperApp(windowed=True)
        with patch.object(d, "_device_factory", return_value=create), patch.object(app, "_start_tray"), \
                patch.object(app.shortcuts, "poll", return_value=()), \
                patch.object(c.windll.user32, "MessageBoxW") as box:
            try:
                app.run()
            except d.UnsupportedGraphics as exc:
                host.report_failure(exc)
            else:
                raise AssertionError("Unexpected device acceptance")
            box.assert_called_once()
            assert "Shader Model 5.0" in box.call_args.args[1]
            assert "UnsupportedGraphics" in (Path(host.HERE) / "error.log").read_text(encoding="utf-8")
    print("Unsupported DXGI adapter and feature level 10.1 rejected, error dialog OK")


def shell(work):
    with patch.dict(os.environ, WINDIR=str(work)):
        for style, _ in STYLES:
            image = d.style_atlas(style)
            assert image.getbbox() and image.size == (18 * len(d.ASCII_RAMP), 28)
    assert host.hotkeys.modifiers(lambda vk: 0x8000 if vk in (17, 18, 0xA5) else 0) == -1
    assert host.hotkeys.modifiers(lambda vk: 0x8000 if vk in (17, 18, 0xA4) else 0) == 3
    with patch.object(sys, "frozen", True, create=True), \
            patch.object(sys, "executable", str(work / "Новая папка" / "ASCII-Desktop.exe")), \
            patch.object(win, "winreg") as registry:
        assert win.set_autostart(True)
        assert registry.SetValueEx.call_args.args[-1] == f'"{sys.executable}"'
        registry.QueryValueEx.return_value = ("gone.exe", 1)
        assert not win.is_autostart_enabled()
        registry.QueryValueEx.return_value = (f'"{sys.executable}"', 1)
        assert win.is_autostart_enabled() and win.set_autostart(False)
        registry.DeleteValue.assert_called_once()
    for dpi in (96, 120, 144, 168, 192):
        assert settings_gui.fit_scale(dpi, 3840, 2100) == dpi / 96
        assert settings_gui.fit_scale(dpi, 1280, 680) * settings_gui.HEIGHT <= 626.01
    print("Missing system fonts, AltGr, quoted autorun and 100-200% layout calculations OK")


def recovery(work):
    with patch.object(host, "SETTINGS_PATH", str(work / "library.json")):
        path = Path(host.SETTINGS_PATH)
        original = b'{"language": "en", "scene": "ferro",'
        path.write_bytes(original)
        app = host.WallpaperApp(windowed=True)
        app.running = False
        with patch.object(app, "_start_tray"):
            app.run()
        assert path.read_bytes() == original
        app._post("scene", "waves")
        app._handle_commands()
        assert host.read_settings()["scene"] == "waves"
        assert [p.read_bytes() for p in work.glob("settings-*.bak")] == [original]
        pairs = [[f"{i:06X}", "112233"] for i in range(20000)]
        app.cfg["saved_colors"] = {"waves": pairs}
        app._save()
        assert path.stat().st_size > 1024*1024
        assert host.WallpaperApp(windowed=True).cfg["saved_colors"]["waves"] == pairs
    print("Damaged profile recovery and round-trip of 20,000 saved pairs OK")


def displays():
    app = host.WallpaperApp()
    app.density = 1.35
    left = win.MonitorInfo("Left", -540, -40, 540, 960, False, 60)
    center = win.MonitorInfo("Main", 0, 0, 1280, 720, True, 200)
    right = win.MonitorInfo("Right", 1280, 90, 800, 600, False, 75)
    top = win.MonitorInfo("Top", 1280, -510, 800, 600, False, 120)
    draw = renderer.Renderer()
    try:
        for monitors in ([center], [left, center], [left, center, right], [left, center, right, top]):
            app.monitors = monitors
            for mode, _ in host.MONITOR_MODES:
                app._post("monitor_mode", mode)
                app._handle_commands()
                with patch.object(renderer, "get_virtual_desktop_rect", return_value=(-540, -40, 2620, 960)):
                    draw.configure(app, 0, (0, 0), hidden=True)
                separate = mode in ("dual_sync", "independent")
                assert len(draw.screens) == (len(monitors) if separate else 1)
                if separate and len(monitors) > 1:
                    assert [s.view.scene_index for s in draw.screens] == [1, 0, 2, 2][:len(monitors)]
                for i, (key, _) in enumerate(host.SCENE_LIST):
                    app.scene_key = key
                    for screen in draw.screens:
                        draw.draw(app, screen, .01, i * .05, (-10, 90))
                        screen.output.present()
        app._post("scene3", "waves")
        app._post("set_color3", 2)
        app._handle_commands()
        assert app.cfg["presets"]["waves"] == 2
        draw.configure(app, 1, (0, 50), hidden=True)
        assert draw.mgr.get("waves", 2).preset_idx == 2
        app.cfg["interval"] = 15
        app.tick_scenes(3)
        app.tick_scenes(904)
        assert app.transition[-1] == "waves" and app.scene3_key != "waves"
        for screen in draw.screens:
            draw.draw(app, screen, .01, 904.7, (1600, 90))
        win0 = draw.screens[0].win
        d.NativeWin32Window._dispatch(win0.hwnd, 0x218, 18, 0)
        assert win0.resumed
        waves = draw.mgr.get("waves", 2)
        for i in range(1500):
            waves._wake(1000 + i / 200, i * .02, 0)
            assert waves.cb.count <= 12
        assert waves.cb.count > 0
        waves._wake(1012, *waves.last_drop[1:])
        assert waves.cb.count == 0
    finally:
        draw.destroy()
    assert not d.NativeWin32Window._windows
    print("10 scenes, 4 modes, 1-4 simulated monitors, transition, resume and wave decay OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Обои тест ") as folder:
        work = Path(folder)
        profile(work)
        recovery(work)
        unsupported()
        shell(work)
        from bake_shaders import bake
        bake()
        d.compile_hlsl.cache_clear()
        with patch.object(sys, "_MEIPASS", str(ROOT / "build"), create=True), \
                patch.object(d, "_compiler", side_effect=AssertionError("Runtime compiler call")):
            displays()
        print("Complete packaged shader set without D3DCompile OK")

