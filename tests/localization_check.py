"""Exercise Windows locale selection, a native Direct2D window, tray menus and native dialogs."""

import ast
import ctypes
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import desktop_wallpaper as host
import localization as loc
from scene_catalog import CATALOG
from settings_view import SettingsView
from glass_window import Window

CYRILLIC = re.compile("[А-Яа-яЁё]")


def selection():
    for ui, country in (("ru-RU", "DE"), ("ru", ""), ("en-US", "KZ"), ("kk_KZ", ""),
                        ("hy-AM", ""), ("az-Latn-AZ", ""), ("be-BY", "PL"), ("ro-MD", ""),
                        ("tg-Cyrl-TJ", ""), ("tk-TM", ""), ("uz-Latn-UZ", ""), ("ky-KG", "")):
        assert loc.language_for_locale(ui, country) == "ru", (ui, country)
    for ui in ("en-US", "de-DE", "es-419", "fr", "ja-JP", "ro-RO", "zh-Hant-TW", ""):
        assert loc.language_for_locale(ui, "US") == "en", ui

    # Exercise both Win32 lookups without changing the user's language or region.
    class Kernel:
        def GetUserDefaultUILanguage(self):
            return 0x409

        def LCIDToLocaleName(self, lang_id, name, size, flags):
            assert lang_id == 0x409
            name.value = "en-US"
            return 6

        def GetUserGeoID(self, kind):
            return 42

        def GetGeoInfoW(self, geo_id, kind, buf, size, lang):
            assert geo_id == 42 and kind == 4
            buf.value = "BY"
            return 3

    with patch.object(ctypes, "WinDLL", return_value=Kernel()):
        assert loc.detect_language() == "ru"
    with patch.object(ctypes, "WinDLL", side_effect=OSError):
        assert loc.detect_language() == "en"

    for value in (None, "fr", ["en"], {}, 1):
        with patch.object(host, "detect_language", return_value="en"):
            assert host.load_settings(False, 2, data={"language": value})["language"] == "en"
    print("Windows language and region selection, fallback and invalid settings OK")


def coverage():
    # Russian is the source language. Fail when a new UI string lacks a translation.
    for filename in ("desktop_wallpaper.py", "hotkeys.py", "settings_gui.py", "scene_catalog.py", "d3d11_core.py",
                     "settings_view.py", "settings_paint.py", "glass_controls.py"):
        tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and CYRILLIC.search(node.value):
                assert node.value in loc.EN, (filename, node.lineno, node.value)
    for source, target in loc.EN.items():
        assert target.strip() and not CYRILLIC.search(target), target
        assert sorted(re.findall(r"{\w+}", source)) == sorted(re.findall(r"{\w+}", target))
    print(f"{len(loc.EN)} messages and format placeholders OK")


def startup():
    path = Path(host.SETTINGS_PATH)
    for old in (None, '{"scene":"rift","density":1.35,"presets":{"rift":3}}'):
        if old is not None:
            path.write_text(old, encoding="utf-8")
        with patch.object(host, "detect_language", return_value="ru"):
            app = host.WallpaperApp(windowed=True, initial_scene="ferro")
            assert (path.read_text() if path.exists() else None) == old
            app.running = False
            with patch.object(app, "_start_tray"):
                app.run()
        saved = host.read_settings()
        assert saved["language"] == "ru"
        assert saved["scene"] == ("rift" if old else "abyssal")
        if old:
            assert saved["density"] == 1.35 and saved["presets"]["rift"] == 3
    print("First launch and existing profile migration OK")


def menu_text(menu):
    for item in menu:
        yield item.text
        if item.submenu:
            yield from menu_text(item.submenu)


def live_switch():
    class Pipe:
        state = None

        def poll(self):
            return self.state is not None

        def recv(self):
            data, self.state = self.state, None
            return "state", data

        def send(self, command):
            if command[0] != "ready":
                app._post(*command)
                app._handle_commands()
                self.state = app.gui.snapshot()

    app = host.WallpaperApp(windowed=True)
    app.monitors = [SimpleNamespace(primary=(i == 0), hz=hz) for i, hz in enumerate((200, 60, 75))]
    app.tray = Mock()
    view = SettingsView(Pipe(), app.gui.icon_path, app.gui.snapshot())
    window = Window(view, app.gui.icon_path, hidden=True)

    def labels():
        window.canvas.bounds = []
        window.draw()
        strings = [row[0] for row in window.canvas.bounds]
        if app.cfg["language"] == "en":
            assert not CYRILLIC.search(" ".join(strings)), strings
        return strings

    def select(action, value=None):
        view.activate(action, value)
        if view.pipe.poll():
            view.poll()
        return labels()

    try:
        for lang in ("en", "ru"):
            english = lang == "en"
            select("page", "look")
            view.activate("color", 1)
            view.poll()
            before = view.look().copy()
            assert ("Done" if english else "Готово") in select("language", lang)
            assert view.editing == view.scene() and view.look() == before
            assert window.last_title.endswith("Settings" if english else "Настройки")
            assert app.tray.title == app._tray_title()
            assert app.tray.update_menu.called
            items = list(menu_text(app.tray.menu))
            assert bool(CYRILLIC.search(" ".join(items))) != english
            for key in "SCMPQ":
                assert any("Ctrl+Alt+" + key in text for text in items)
            select("cancel_color")
            select("page", "scenes")
            for _, short, extended, key in CATALOG:
                assert loc.translate(lang, short) in labels()
                name = loc.translate(lang, extended)
                assert items.count(name) == 2 and f"{name}\tCtrl+Alt+{key}" in items
            with patch.object(host, "detect_language", side_effect=AssertionError):
                assert host.load_settings(False, 3)["language"] == lang
            select("page", "look")
            for scene, presets in host.SCENE_PRESETS.items():
                select("scene", scene)
                for i in range(len(presets)):
                    select("set_color", i)
            assert ("Displays" if english else "Экраны") in select("page", "screens")
            select("toggle_pause")
            select("toggle_pause")
            select("fps_mode", "60")
            select("fps_mode", "auto")
            select("slot", 2)
            select("slot", 0)
            keys = select("page", "keys")
            assert all(combo in keys for combo in host.hotkeys.DEFAULTS.values())
            select("page", "settings")
            select("language", "invalid")
            assert host.read_settings()["language"] == lang
            for exc in (host.GraphicsError("Test", -1), OSError("System error"),
                        RuntimeError("Повреждён архив шейдеров. Скачайте ASCII-Desktop.exe заново.")):
                with patch.object(ctypes.windll.user32, "MessageBoxW") as box:
                    host.report_failure(exc)
                message = box.call_args.args[1]
                assert ("Error log" if english else "Журнал ошибки") in message
                assert bool(CYRILLIC.search(message.split("\n")[0])) != english
                if english:
                    assert not CYRILLIC.search(message.rsplit("\n", 1)[0])
    finally:
        window.close()
        view.close()
    print("EN / RU switching, all palettes, three displays, shortcuts, tray and dialogs OK")


if __name__ == "__main__":
    selection()
    coverage()
    with tempfile.TemporaryDirectory(prefix="Язык ") as folder:
        host.SETTINGS_PATH = str(Path(folder) / "settings.json")
        host.HERE = folder
        startup()
        live_switch()
