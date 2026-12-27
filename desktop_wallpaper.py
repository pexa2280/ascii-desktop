"""ASCII Desktop for Windows 10/11. One D3D11 device, one output per visible view."""

from __future__ import annotations

# Dispatch the packaged settings subprocess before importing the renderer.
if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()

import argparse
import ctypes
from ctypes import wintypes
import json
import math
import tempfile
import os
import queue
import shutil
import sys
import threading
import time
from typing import Any, Dict, List, Tuple

import pystray
from PIL import Image, ImageDraw

from d3d11_core import (
    GraphicsError, NativeWin32Window, UnsupportedGraphics,
    DXGI_ERROR_DEVICE_REMOVED, DXGI_ERROR_DEVICE_RESET,
)
from d3d11_scenes import SCENE_PRESETS
import frame_rates
import hotkeys
import saved_colors
from localization import LANGUAGES, detect_language, error_message, translate
from scene_catalog import DEFAULT_LOOK, INTERVALS, SCENE_LIST, normalize_look
from settings_gui import SettingsGUIController, normalize_ui
from wallpaper_renderer import Renderer
from win_desktop import (
    DesktopUnavailable, MonitorInfo, enable_dpi_awareness, enable_high_res_timer, get_cursor_position,
    get_monitors, get_monitors_covered, get_power_status,
    is_autostart_enabled, repaint_desktop, set_autostart,
)

MONITOR_MODES = [
    ("dual_sync", "Синхронно (взгляд через рамку / Два глаза)"),
    ("span", "Единая панорама 32:9"),
    ("independent", "Разные обои на каждом мониторе"),
    ("primary_only", "Только главный монитор"),
]


def get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def data_directory(app_dir: str) -> str:
    """Prefer portable storage. Test actual write/delete rights, including ACLs."""
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/AppData/Local")
    fallback = os.path.join(local, "ASCII-Desktop")
    for directory in (app_dir, fallback):
        try:
            os.makedirs(directory, exist_ok=True)
            for filename in ("settings.json", "running.pid", "status.log", "error.log"):
                path = os.path.join(directory, filename)
                if os.path.exists(path) and (not os.path.isfile(path) or not os.access(path, os.W_OK)):
                    raise PermissionError(path)
            with tempfile.TemporaryFile(dir=directory) as probe:
                probe.write(b"1")
                probe.flush()
            return directory
        except OSError:
            continue
    # If the user profile is locked too, allow read-only startup.
    return fallback


APP_DIR = get_app_dir()
HERE = data_directory(APP_DIR)
SETTINGS_PATH = os.path.join(HERE, "settings.json")
PID_PATH = os.path.join(HERE, "running.pid")


def claim_instance():
    """Never terminate an arbitrary process using a stale running.pid."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateEventW.restype = wintypes.HANDLE
    ctypes.set_last_error(0)
    handle = kernel.CreateEventW(None, False, False, r"Local\ASCII_Desktop_D3D11_Settings")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        kernel.SetEvent(wintypes.HANDLE(handle))
        kernel.CloseHandle(wintypes.HANDLE(handle))
        return None
    try:
        with open(PID_PATH, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    return wintypes.HANDLE(handle)


def clear_pid_file() -> None:
    try:
        if os.path.exists(PID_PATH):
            with open(PID_PATH, "r", encoding="utf-8") as f:
                own_pid = f.read(64).strip() == str(os.getpid())
            if own_pid:
                os.remove(PID_PATH)
    except Exception:
        pass


def _read_profile() -> Dict[str, Any] | None:
    """Distinguish first launch from an existing but unreadable profile."""
    try:
        # A palette library can legitimately grow beyond the former 1 MiB cut-off.
        with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        pass
    return None


def read_settings() -> Dict[str, Any]:
    return _read_profile() or {}


def load_settings(is_laptop: bool, num_monitors: int, *, data=None) -> Dict[str, Any]:
    defaults: Dict[str, Any] = {
        "language": None,
        "scene": "abyssal",
        "scene2": "kronos",
        "scene3": "rift",
        "monitor_mode": "dual_sync" if num_monitors >= 2 else "primary_only",
        "fps_mode": "auto",
        "density": 0.75 if is_laptop else 1.0,
        "auto_pause": True,
        "battery_eco": True,
        "pupil_mode": 0,
        "presets": {},
        "looks": {},
        "interval": 0,
    }
    data = read_settings() if data is None else data
    defaults.update((k, data[k]) for k in defaults if k in data)
    defaults.update(normalize_ui(data))
    defaults["hotkeys_enabled"] = data.get("hotkeys_enabled") is not False
    defaults["hotkeys"] = hotkeys.normalize(data.get("hotkeys"))
    if defaults["fps_mode"] == "eco200":
        defaults["fps_mode"] = "auto"
    if defaults["language"] not in LANGUAGES:
        defaults["language"] = detect_language()
    for flag in ("auto_pause", "battery_eco"):
        if type(defaults[flag]) is not bool:
            defaults[flag] = True
    for key, fallback in (("scene", "abyssal"), ("scene2", "kronos"), ("scene3", "rift")):
        if not isinstance(defaults[key], str) or defaults[key] not in SCENE_PRESETS:
            defaults[key] = fallback
    if defaults["monitor_mode"] not in [key for key, _ in MONITOR_MODES]:
        defaults["monitor_mode"] = "dual_sync"
    if defaults["fps_mode"] not in frame_rates.MODES:
        defaults["fps_mode"] = "auto"
    if not isinstance(defaults["presets"], dict):
        defaults["presets"] = {}
    defaults["presets"] = {
        key: idx % len(SCENE_PRESETS[key]) for key, idx in defaults["presets"].items()
        if key in SCENE_PRESETS and type(idx) is int
    }
    looks = defaults["looks"]
    defaults["looks"] = {k: normalize_look(v) for k, v in looks.items()
                         if k in SCENE_PRESETS} if isinstance(looks, dict) else {}
    defaults["saved_colors"] = saved_colors.load(data, defaults["looks"])
    if type(defaults["interval"]) is not int or defaults["interval"] not in INTERVALS:
        defaults["interval"] = 0
    if type(defaults["pupil_mode"]) is not int or defaults["pupil_mode"] not in (0, 1, 2):
        defaults["pupil_mode"] = 0
    try:
        density = float(defaults["density"])
        if type(defaults["density"]) is bool or not math.isfinite(density):
            raise ValueError
        defaults["density"] = min(1.35, max(0.65, density))
    except (ValueError, TypeError, OverflowError):
        defaults["density"] = 0.75 if is_laptop else 1.0
    return defaults


def save_settings(cfg: Dict[str, Any]) -> bool:
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=os.path.dirname(SETTINGS_PATH),
                                         encoding="utf-8", delete=False) as f:
            tmp = f.name
            json.dump(cfg, f, indent=2, ensure_ascii=False, allow_nan=False)
        os.replace(tmp, SETTINGS_PATH)
        return True
    except (OSError, ValueError, TypeError):
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return False


def make_tray_icon_image(size: int = 64) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 64.0
    d.ellipse((2 * s, 2 * s, 62 * s, 62 * s), fill=(12, 10, 14, 255), outline=(220, 25, 45, 255), width=max(1, int(3 * s)))
    d.polygon([(8 * s, 32 * s), (32 * s, 14 * s), (56 * s, 32 * s), (32 * s, 50 * s)], fill=(235, 235, 240, 255))
    d.ellipse((20 * s, 20 * s, 44 * s, 44 * s), fill=(215, 18, 38, 255))
    d.ellipse((27 * s, 23 * s, 37 * s, 41 * s), fill=(5, 5, 8, 255))
    d.ellipse((24 * s, 24 * s, 30 * s, 30 * s), fill=(255, 255, 255, 255))
    return img


class WallpaperApp:
    def __init__(self, windowed: bool = False, initial_scene: str | None = None) -> None:
        enable_dpi_awareness()
        self.windowed = windowed
        self.monitors: List[MonitorInfo] = get_monitors()
        self.has_battery, self.on_battery, self.battery_saver = get_power_status()

        raw = _read_profile()
        self._preserve_profile = raw is None
        raw = raw or {}
        self.cfg = load_settings(self.has_battery, len(self.monitors), data=raw)
        # Never let a benchmark, duplicate launch or --scene override write the initial profile.
        migrate = raw.get("language") not in LANGUAGES or (
            "saved_colors" not in raw and self.cfg["saved_colors"])
        self.initial_profile = self.cfg.copy() if migrate and not self._preserve_profile else None
        self.preview_look = None
        if initial_scene in SCENE_PRESETS:
            self.cfg["scene"] = initial_scene

        self.cmd_queue: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
        self.running = True
        self.manual_paused = False
        self.save_due = 0
        self.save_attempts = 0
        self.transition = self.next_change = None

        self.scene_key: str = str(self.cfg.get("scene", "abyssal"))
        self.scene2_key: str = str(self.cfg["scene2"])
        self.scene3_key: str = str(self.cfg["scene3"])
        self.monitor_mode: str = str(self.cfg.get("monitor_mode", "dual_sync"))
        self.fps_mode: str = str(self.cfg.get("fps_mode", "auto"))
        self.density: float = float(self.cfg.get("density", 0.85 if self.has_battery else 1.0))
        self.auto_pause_enabled: bool = bool(self.cfg.get("auto_pause", True))
        self.battery_eco_enabled: bool = bool(self.cfg.get("battery_eco", True))
        self.autostart_enabled: bool = is_autostart_enabled()
        self._pupil_mode = int(self.cfg["pupil_mode"])
        self.tray: pystray.Icon | None = None
        icon = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "app_icon.ico")
        self.gui = SettingsGUIController(self, icon)
        self.shortcuts = hotkeys.Shortcuts()
        self.layout_dirty = True
        self.refresh = True

    def _post(self, cmd: str, val: Any = None) -> None:
        self.cmd_queue.put((cmd, val))

    def _action(self, cmd: str, val: Any = None):
        def _cb(_icon, _item):
            self._post(cmd, val)
        return _cb

    def _effective_mode(self) -> str:
        if self.windowed or len(self.monitors) < 2:
            return "primary_only"
        return self.monitor_mode

    def _primary_monitor(self) -> MonitorInfo:
        for m in self.monitors:
            if m.primary:
                return m
        return self.monitors[0]

    def _replace_monitors(self, monitors):
        self.monitors = monitors
        self.preview_look = None
        self.layout_dirty = self.refresh = True
        self.transition = None
        self._update_tray(rebuild=True)
        self.gui.notify_changed()

    def _hint(self, action, tab=False):
        if action in self.shortcuts.conflicts:
            return ""
        shortcut = self.cfg["hotkeys"].get(action) if self.cfg["hotkeys_enabled"] else None
        return ("\t" + shortcut if tab else f" ({shortcut})") if shortcut else ""

    def _tray_title(self):
        return "ASCII Desktop · " + translate(self.cfg["language"], "Настройки") + self._hint("open_gui")

    def _build_tray_menu(self) -> pystray.Menu:
        def tr(message):
            return translate(self.cfg["language"], message)

        scene_items = [
            pystray.MenuItem(
                tr(label) + self._hint(key, tab=True),
                self._action("scene", key),
                checked=(lambda k: lambda _it: self.scene_key == k)(key),
                radio=True,
            )
            for key, label in SCENE_LIST
        ]

        extra_screens = []
        for index in range(2, min(3, len(self.monitors)) + 1):
            command = f"scene{index}"
            items = [
                pystray.MenuItem(tr(label), self._action(command, key), radio=True,
                                 checked=lambda _it, k=key, cmd=command: self.cfg[cmd] == k)
                for key, label in SCENE_LIST
            ]
            extra_screens.append(pystray.MenuItem(
                tr("Обои — {index}-й экран (режим «Разные»)").format(index=index), pystray.Menu(*items)))

        mon_items = [
            pystray.MenuItem(
                tr(label),
                self._action("monitor_mode", mode),
                checked=(lambda m: lambda _it: self.monitor_mode == m)(mode),
                radio=True,
            )
            for mode, label in MONITOR_MODES
        ]

        hz = self.native_hz
        fps_labels = {
            "auto": tr("Авто-Эко ({active} FPS / {idle} в покое)").format(
                active=int(self._auto_fps(True)), idle=int(self._auto_fps(False))),
            "native": tr("{hz} FPS (частота экрана)").format(hz=hz),
            "120": tr("120 FPS (Плавно)"),
            "60": tr("60 FPS (Тихий / Ноутбук)"),
            "30": tr("30 FPS (Макс. экономия батареи)"),
        }
        fps_items = [
            pystray.MenuItem(
                fps_labels[mode],
                self._action("fps_mode", mode),
                checked=lambda _it, m=mode: frame_rates.selected(self.fps_mode, hz) == m,
                radio=True,
            )
            for mode in frame_rates.options(hz)
        ]

        dens_modes = [
            (0.75, "Крупнее (0.75x — мин. нагрузка GPU)"),
            (0.85, "Ноутбук (0.85x — баланс Iris Xe)"),
            (1.0, "Высокая (1.0x — ПК)"),
            (1.25, "Ультра-мелкая (1.25x)"),
            (1.35, "Максимальная (1.35x)"),
        ]
        dens_items = [
            pystray.MenuItem(
                tr(label),
                self._action("density", val),
                checked=(lambda d: lambda _it: abs(self.density - d) < 0.04)(val),
                radio=True,
            )
            for val, label in dens_modes
        ]

        pupil_modes = [
            (0, "Динамический (Круг -> Щель)"),
            (1, "Всегда круглые"),
            (2, "Всегда хищная щель"),
        ]
        pupil_items = [
            pystray.MenuItem(
                tr(label),
                self._action("pupil_mode", val),
                checked=(lambda pm: lambda _it: self._pupil_mode == pm)(val),
                radio=True,
            )
            for val, label in pupil_modes
        ]

        top_items = []
        if self.gui is not None:
            top_items.append(
                pystray.MenuItem(tr("Открыть настройки") + self._hint("open_gui"),
                                 self._action("open_gui"), default=True)
            )
            top_items.append(pystray.Menu.SEPARATOR)

        return pystray.Menu(
            *top_items,
            pystray.MenuItem(tr("Обои — Главный экран"), pystray.Menu(*scene_items)),
            *extra_screens,
            pystray.MenuItem(tr("Мониторы ({count})").format(count=len(self.monitors)) + self._hint("cycle_monitor_mode"),
                             pystray.Menu(*mon_items)),
            pystray.MenuItem(tr("Следующая палитра") + self._hint("next_color"), self._action("next_color")),
            pystray.MenuItem(tr("Зрачки (Рой Бездны)"), pystray.Menu(*pupil_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(tr("Частота / Нагрузка"), pystray.Menu(*fps_items)),
            pystray.MenuItem(tr("Плотность ASCII"), pystray.Menu(*dens_items)),
            pystray.MenuItem(
                tr("Автопауза под окнами и играми"),
                self._action("toggle_autopause"),
                checked=lambda _it: self.auto_pause_enabled,
            ),
            pystray.MenuItem(
                tr("Эко-режим от батареи (30 FPS / Пауза)"),
                self._action("toggle_battery_eco"),
                checked=lambda _it: self.battery_eco_enabled,
            ),
            pystray.MenuItem(
                tr("Запуск с Windows"),
                self._action("toggle_autostart"),
                checked=lambda _it: self.autostart_enabled,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                tr("Пауза") + self._hint("toggle_pause"),
                self._action("toggle_pause"),
                checked=lambda _it: self.manual_paused,
            ),
            pystray.MenuItem(tr("Выход") + self._hint("quit"), self._action("quit")),
        )

    def _start_tray(self) -> None:
        self.tray = pystray.Icon(
            "ascii_desktop_d3d11",
            make_tray_icon_image(),
            self._tray_title(),
            menu=self._build_tray_menu(),
        )
        threading.Thread(target=self.tray.run, daemon=True).start()

    @property
    def native_hz(self):
        if self.monitor_mode == "primary_only":
            return self._primary_monitor().hz
        return max(m.hz for m in self.monitors)

    def _auto_fps(self, active: bool) -> float:
        if self.has_battery:
            if self.battery_eco_enabled and self.on_battery:
                return 24.0 if active else 15.0
            return float(min(self.native_hz, 45)) if active else 24.0
        return float(self.native_hz) if active else min(45.0, float(self.native_hz))

    def _compute_target_fps(self, active: bool) -> float:
        if self.fps_mode == "auto":
            return self._auto_fps(active)
        rate = self.native_hz if self.fps_mode == "native" else min(int(self.fps_mode), self.native_hz)
        if self.has_battery and self.battery_eco_enabled and self.on_battery:
            rate = min(30, rate)
        return float(rate)

    def apply_preset(self, sc, key):
        sc.look = (self.preview_look[1] if self.preview_look and self.preview_look[0] == key
                   else self.cfg["looks"].get(key, DEFAULT_LOOK))
        sc.preset_idx = self.cfg["presets"].get(key, 0)
        if key == "abyssal":
            sc.pupil_mode = self._pupil_mode

    def tick_scenes(self, elapsed):
        """Use playback time, so a suspended desktop never skips scenes."""
        minutes = self.cfg["interval"]
        if not minutes:
            return
        if self.transition and elapsed - self.transition[0] >= 1.4:
            self.transition = None
        if self.next_change is None:
            self.next_change = elapsed + minutes * 60
        elif elapsed >= self.next_change:
            self.preview_look = None
            keys = [key for key, _ in SCENE_LIST]
            self.transition = (elapsed, self.scene_key, self.scene2_key)
            if len(self.monitors) >= 3:
                self.transition += (self.scene3_key,)
            self.scene_key = self.cfg["scene"] = keys[(keys.index(self.scene_key) + 1) % len(keys)]
            if self._effective_mode() == "independent":
                self.scene2_key = self.cfg["scene2"] = keys[(keys.index(self.scene2_key) + 1) % len(keys)]
                if len(self.monitors) >= 3:
                    self.scene3_key = self.cfg["scene3"] = keys[(keys.index(self.scene3_key) + 1) % len(keys)]
            self.next_change = elapsed + minutes * 60
            self.save_due = time.perf_counter() + 1.5
            self.gui.notify_changed()
            self._update_tray()

    def _use_preset(self, key, idx):
        self.cfg["presets"][key] = idx % len(SCENE_PRESETS[key])
        look = self.cfg["looks"].get(key)
        if look and look["custom"]:
            self.cfg["looks"][key] = dict(look, custom=False)

    def _handle_commands(self):
        previous_hz = self.native_hz
        changed = save = update_menu = rebuild = False
        while not self.cmd_queue.empty():
            cmd, val = self.cmd_queue.get_nowait()
            if cmd == "segment":
                cmd, val, self.gui.revision = val
            if cmd == "quit":
                self.running = False
                break
            if cmd == "open_gui":
                self.gui.open_or_focus()
                continue
            if cmd == "ui_error":
                self._status("settings window: " + val)
                continue
            if cmd == "ui":
                # Settings chrome never invalidates a wallpaper or rebuilds the tray.
                values, self.gui.revision = val
                self.cfg.update(normalize_ui(values))
                self.save_due = time.perf_counter() + .15
                self.gui.notify_changed()
                continue
            if cmd == "adjust_density":
                value, self.gui.revision = val
                self.density = self.cfg["density"] = min(1.35, max(.65, value))
                self.refresh = True
                self.save_due = time.perf_counter() + .15
                self.gui.notify_changed()
                continue
            if cmd == "settings_closed":
                if self.preview_look:
                    self.preview_look = None
                    self.refresh = True
                    self.gui.notify_changed()
                continue
            changed = True
            if cmd == "preview_look":
                # The renderer and sidebar see picker drags, but a save for
                # another setting must never commit a half-edited palette.
                key, raw, self.gui.revision = val
                self.preview_look = (key, normalize_look(raw)) if raw is not None else None
                continue
            if cmd == "saved_color":
                key, pair, original, self.gui.revision = val
                if key in SCENE_PRESETS:
                    self.preview_look = None
                    saved_colors.change(self.cfg, key, pair, original)
                    save = True
                continue
            if cmd == "shortcuts":
                enabled, bindings, self.gui.revision = val
                self.cfg["hotkeys_enabled"] = enabled
                self.cfg["hotkeys"] = hotkeys.normalize(bindings)
                save = update_menu = rebuild = True
                continue
            if cmd == "look":
                key, raw, self.gui.revision = val
                if key in SCENE_PRESETS:
                    self.cfg["looks"][key] = normalize_look(raw)
                    self.save_due = time.perf_counter() + 0.2
                continue
            update_menu = True
            if cmd == "toggle_pause":
                self.manual_paused = not self.manual_paused
                continue
            if cmd == "toggle_autostart":
                if set_autostart(not self.autostart_enabled):
                    self.autostart_enabled = not self.autostart_enabled
                continue
            if cmd == "cycle_monitor_mode":
                if len(self.monitors) < 2:
                    continue
                modes = list(dict(MONITOR_MODES))
                cmd, val = "monitor_mode", modes[(modes.index(self.monitor_mode) + 1) % len(modes)]
            if cmd in ("scene", "scene2", "scene3", "interval", "monitor_mode"):
                self.transition = self.next_change = None
            if cmd in ("scene", "scene2", "scene3", "monitor_mode", "next_color",
                       "reset_look", "preset", "set_color", "set_color2", "set_color3"):
                self.preview_look = None
            if cmd == "language" and val in LANGUAGES and val != self.cfg["language"]:
                self.cfg["language"] = val
                rebuild = True
            elif cmd == "interval" and val in INTERVALS:
                self.cfg["interval"] = val
            elif cmd == "reset_look" and val in SCENE_PRESETS:
                self.cfg["looks"].pop(val, None)
                self.cfg["presets"].pop(val, None)
                if val == "abyssal":
                    self._pupil_mode = self.cfg["pupil_mode"] = 0
            elif cmd in ("scene", "scene2", "scene3") and val in SCENE_PRESETS:
                setattr(self, cmd + "_key", val)
                self.cfg[cmd] = val
                if cmd != "scene" and len(self.monitors) >= 2:
                    self.monitor_mode = self.cfg["monitor_mode"] = "independent"
                    self.layout_dirty = True
            elif cmd == "monitor_mode" and val in dict(MONITOR_MODES):
                self.monitor_mode = self.cfg[cmd] = val
                self.layout_dirty = True
            elif cmd == "next_color":
                keys = {self.scene_key}
                if self._effective_mode() == "independent":
                    keys.add(self.scene2_key)
                    if len(self.monitors) >= 3:
                        keys.add(self.scene3_key)
                for key in keys:
                    saved_colors.next_pair(self.cfg, key)
            elif cmd == "preset":
                key, index, self.gui.revision = val
                self._use_preset(key, index)
            elif cmd in ("set_color", "set_color2", "set_color3"):
                key = self.cfg[cmd.replace("set_color", "scene")]
                self._use_preset(key, int(val))
            elif cmd == "fps_mode" and val in frame_rates.MODES:
                self.fps_mode = self.cfg[cmd] = val
            elif cmd == "density":
                self.density = self.cfg[cmd] = min(1.35, max(0.65, float(val)))
            elif cmd == "pupil_mode" and val in (0, 1, 2):
                self._pupil_mode = self.cfg[cmd] = val
            elif cmd == "toggle_autopause":
                self.auto_pause_enabled = self.cfg["auto_pause"] = not self.auto_pause_enabled
            elif cmd == "toggle_battery_eco":
                self.battery_eco_enabled = self.cfg["battery_eco"] = not self.battery_eco_enabled
                rebuild = True
            else:
                continue
            save = True
        if changed:
            if save:
                self._save()
            self.refresh = True
            if update_menu:
                self._update_tray(rebuild=rebuild or previous_hz != self.native_hz)
            self.gui.notify_changed()

    def _write_profile(self):
        if self._preserve_profile:
            # Only an explicit change can get here after a failed load. Keep
            # the original bytes for recovery before replacing the file.
            try:
                with open(SETTINGS_PATH, "rb") as src, tempfile.NamedTemporaryFile(
                        dir=os.path.dirname(SETTINGS_PATH), prefix="settings-", suffix=".bak",
                        delete=False) as backup:
                    shutil.copyfileobj(src, backup)
            except FileNotFoundError:
                pass
            except OSError:
                return False
            self._preserve_profile = False
        return save_settings(self.cfg)

    def _save(self):
        self.save_due = 0
        if self._write_profile():
            self.save_attempts = 0
        elif self.save_attempts < 3:
            # Scanners and editors can hold the previous file open without
            # FILE_SHARE_DELETE. Retry without sleeping on the render thread.
            self.save_attempts += 1
            self.save_due = time.perf_counter() + 0.25 * self.save_attempts
        else:
            self.save_attempts = 0
            self._status("settings write failed")

    def _update_tray(self, rebuild=False):
        if self.tray:
            try:
                if rebuild:
                    self.tray.menu = self._build_tray_menu()
                    self.tray.title = self._tray_title()
                self.tray.update_menu()
            except OSError:
                # Explorer may be restarting. pystray listens for TaskbarCreated.
                pass

    def _status(self, message):
        try:
            with open(os.path.join(HERE, "status.log"), "w", encoding="utf-8") as f:
                f.write(f"{message}\nmode={self._effective_mode()} monitors={self.monitors}\n")
        except OSError:
            pass

    def run(self) -> None:
        instance = None if self.windowed else claim_instance()
        if not self.windowed and not instance:
            return
        enable_high_res_timer(True)
        renderer = None
        last_tick = last_motion = time.perf_counter()
        elapsed = next_gui = 0.0
        next_poll = next_power = next_cover = retry = 0
        prev_cursor = (0, 0)
        covered = []
        pending_monitors = None
        started = False
        failures = 0
        try:
            if self.initial_profile is not None:
                if not save_settings(self.initial_profile):
                    self.save_due = time.perf_counter() + 0.25
                self.initial_profile = None
            self._start_tray()
            while self.running:
                now = time.perf_counter()
                poll_keys = now >= next_poll
                if poll_keys:
                    next_poll = now + 0.045
                    NativeWin32Window.pump_messages(self.shortcuts.message)
                    if renderer and (now - last_tick > 2 or any(s.win.resumed for s in renderer.screens)):
                        for screen in renderer.screens:
                            screen.win.resumed = False
                        renderer.next_layer_check = next_power = retry = 0
                        if not self.windowed:
                            renderer.invalid = True
                        self.refresh = True
                        last_tick = now
                    if instance and ctypes.windll.kernel32.WaitForSingleObject(instance, 0) == 0:
                        self._post("open_gui")
                gui_polled = self.gui.pipe is not None and (poll_keys or now >= next_gui)
                if gui_polled:
                    self.gui.poll()
                    next_gui = now + 0.012
                if self.save_due and now >= self.save_due:
                    self._save()
                if not self.cmd_queue.empty():
                    self._handle_commands()
                    if not self.running:
                        break
                if poll_keys or gui_polled:
                    old_conflicts = self.shortcuts.conflicts
                    commands = self.shortcuts.poll(self.cfg, self.gui.capturing)
                    if self.shortcuts.conflicts != old_conflicts:
                        self.gui.notify_changed()
                        self._update_tray(rebuild=True)
                    for command in commands:
                        self._post(*command)
                    if commands:
                        self._handle_commands()
                        if not self.running:
                            break
                if now >= next_power:
                    next_power = now + 2.0
                    power = get_power_status()
                    if power != (self.has_battery, self.on_battery, self.battery_saver):
                        self.has_battery, self.on_battery, self.battery_saver = power
                        self._update_tray(rebuild=True)
                        self.gui.notify_changed()
                    monitors = get_monitors(allow_fallback=False)
                    if monitors and monitors != self.monitors:
                        # Ignore transient single-display/empty snapshots at lock and wake.
                        if monitors != pending_monitors:
                            pending_monitors = monitors
                            next_power = now + 0.35
                        else:
                            self._replace_monitors(monitors)
                            pending_monitors = None
                    else:
                        pending_monitors = None

                if renderer and renderer.check_layer(now):
                    break
                if now < retry:
                    time.sleep(min(0.05, retry - now))
                    continue
                try:
                    if renderer is None:
                        renderer = Renderer()
                    if renderer.invalid or self.layout_dirty:
                        renderer.configure(self, elapsed, get_cursor_position())
                        started = True
                        self.layout_dirty = False
                        self.refresh = True
                        self._status(f"attached={renderer.host} effects={[s.output.swap_effect for s in renderer.screens]}")
                    mode = self._effective_mode()
                    active = [self._primary_monitor()] if mode == "primary_only" else self.monitors
                    if self.refresh or len(covered) != len(active):
                        covered = [False] * len(active)
                        next_cover = now + 0.25
                        for screen in renderer.screens:
                            screen.due = 0
                    elif now >= next_cover:
                        next_cover = now + 0.25
                        if not self.windowed and self.auto_pause_enabled:
                            covered = get_monitors_covered(active, renderer.screens[0].win.hwnd)
                    self.refresh = False
                    if self.manual_paused or all(covered) or (
                            self.has_battery and self.battery_eco_enabled and self.battery_saver):
                        for screen in renderer.screens:
                            screen.last = screen.due = 0
                        last_tick = now
                        time.sleep(0.025 if self.gui.pipe else 0.055)
                        continue

                    cursor = get_cursor_position()
                    if cursor != prev_cursor:
                        last_motion = now
                    prev_cursor = cursor
                    fps = self._compute_target_fps(now - last_motion < 2.0)
                    elapsed += min(0.1, now - last_tick)
                    last_tick = now
                    self.tick_scenes(elapsed)
                    delay = renderer.frame(self, now, elapsed, fps, covered, cursor)
                    failures = 0
                    if delay > 0.0002:
                        time.sleep(delay - 0.0001)
                except (GraphicsError, UnsupportedGraphics, OSError) as exc:
                    failures += 1
                    if not started and (isinstance(exc, UnsupportedGraphics) or
                                        (failures >= 4 and not isinstance(exc, DesktopUnavailable))):
                        raise
                    self._status(f"retry={exc}")
                    # Keep pumping messages and serving the tray while Explorer or
                    # the display driver is unavailable. Never draw via a dead context.
                    if renderer:
                        if isinstance(exc, GraphicsError) and (
                                exc.hr in (DXGI_ERROR_DEVICE_REMOVED, DXGI_ERROR_DEVICE_RESET, 0x887A0006, 0x887A0020)
                                or not renderer.screens or renderer.invalid):
                            renderer.destroy()
                            renderer = None
                        else:
                            renderer.invalid = True
                    retry = time.perf_counter() + (0.4 if failures < 10 else 2.0)
        finally:
            self.shortcuts.close()
            if self.save_due:
                self._save()
            self.gui.close()
            if self.tray:
                try:
                    self.tray.stop()
                except OSError:
                    pass
            if renderer:
                parent = renderer.host[0]
                renderer.destroy()
                if not self.windowed:
                    repaint_desktop(parent)
            enable_high_res_timer(False)
            if instance:
                clear_pid_file()
                ctypes.windll.kernel32.CloseHandle(instance)


# =============================================================================
# Real Hardware Self-Test & Dual-Monitor CPU/RAM Benchmark on Direct3D 11
# =============================================================================

def run_self_test() -> None:
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.GetProcessTimes.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]

    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), wintypes.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL

    def proc_times():
        a, b, k, u = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
        k32.GetProcessTimes(k32.GetCurrentProcess(), ctypes.byref(a), ctypes.byref(b), ctypes.byref(k), ctypes.byref(u))
        return k.value * 1e-7, u.value * 1e-7

    def ram_mb() -> float:
        p = PMC(); p.cb = ctypes.sizeof(p)
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(p), p.cb):
            return p.WorkingSetSize / (1024.0 * 1024.0)
        return 0.0

    enable_dpi_awareness()
    enable_high_res_timer(True)
    cores = os.cpu_count() or 8
    app = WallpaperApp()
    app.fps_mode = "auto"
    renderer = None
    try:
        renderer = Renderer()
        print(f"Monitors={app.monitors} density={app.density:.2f}", flush=True)
        for mode, _ in MONITOR_MODES:
            app.monitor_mode = mode
            renderer.configure(app, 0, (0, 0), hidden=True)
            for i, (key, _) in enumerate(SCENE_LIST):
                app.scene_key = key
                app.scene2_key = SCENE_LIST[i - 1][0]
                app.scene3_key = SCENE_LIST[i - 2][0]
                for screen in renderer.screens:
                    renderer.draw(app, screen, 0.01, 0, (0, 0))
                    screen.output.present()
                    screen.frames = 0
                    screen.due = 0
                k0, u0 = proc_times()
                t0 = time.perf_counter()
                while (now := time.perf_counter()) - t0 < 0.8:
                    NativeWin32Window.pump_messages()
                    cursor = (int((now - t0) * 4000) - 1600, 540)
                    delay = renderer.frame(app, now, now - t0, app.native_hz,
                                           [False] * len(app.monitors), cursor)
                    if delay > 0.0002:
                        time.sleep(delay - 0.0001)
                dt = time.perf_counter() - t0
                k1, u1 = proc_times()
                rates = [round(s.frames / dt, 1) for s in renderer.screens]
                print(f"{mode:12s} {key:10s} FPS={rates} CPU={(k1-k0+u1-u0)/dt/cores*100:.2f}% "
                      f"RAM={ram_mb():.1f} MB", flush=True)
    finally:
        if renderer:
            renderer.destroy()
        enable_high_res_timer(False)


def main() -> None:
    parser = argparse.ArgumentParser(description="ASCII D3D11 Multi-Monitor Desktop Wallpaper")
    parser.add_argument("--windowed", action="store_true", help="Run in normal test window.")
    parser.add_argument("--settings", action="store_true", help="Open settings on launch.")
    parser.add_argument("--scene", type=str, default=None, help="Initial scene key.")
    parser.add_argument("--test", action="store_true", help="Benchmark dual-monitor D3D11 CPU% and RAM.")
    parser.add_argument("--autostart", choices=("on", "off"))
    args = parser.parse_args()
    if args.autostart:
        if not set_autostart(args.autostart == "on"):
            raise OSError("Не удалось изменить автозагрузку текущего пользователя.")
        return

    if args.test:
        if sys.stdout is None:
            from contextlib import redirect_stdout
            with open(os.path.join(HERE, "benchmark.log"), "w", encoding="utf-8") as log, redirect_stdout(log):
                run_self_test()
        else:
            run_self_test()
        return

    app = WallpaperApp(windowed=args.windowed, initial_scene=args.scene)
    if args.settings:
        app._post("open_gui")
    app.run()


def report_failure(exc: Exception, interactive=True) -> None:
    import traceback
    language = read_settings().get("language")
    if language not in LANGUAGES:
        language = detect_language()

    def tr(message):
        return translate(language, message)

    if isinstance(exc, GraphicsError):
        detail = tr("Требуется Direct3D 11 (Feature Level 11_0, Shader Model 5.0). "
                    "Проверьте драйвер видеокарты.") + f"\n\nHRESULT {exc.hr:#010x}"
    else:
        detail = error_message(language, exc)
    path = os.path.join(HERE, "error.log")
    try:
        with open(path, "w", encoding="utf-8") as f:
            traceback.print_exception(type(exc), exc, exc.__traceback__, file=f)
        detail += "\n\n" + tr("Журнал ошибки") + "\n" + path
    except OSError:
        pass
    if interactive:
        ctypes.windll.user32.MessageBoxW(None, tr("Не удалось запустить обои.") + "\n\n" + detail,
                                         "ASCII Desktop", 0x10 | 0x10000)
    elif sys.stderr:
        traceback.print_exception(type(exc), exc, exc.__traceback__)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        report_failure(exc, interactive="--test" not in sys.argv)
        raise SystemExit(1)
