"""Small on-demand settings controller. Rendering libraries stay in the child."""
from __future__ import annotations

import math
from multiprocessing.connection import PipeConnection
from _winapi import PeekNamedPipe

WIDTH, HEIGHT = 1032, 684
THEMES = ("smoke", "polychrome", "estrellist", "endothermic", "solaris", "pearl")
OLD_THEMES = {"nebula": "estrellist", "jade": "endothermic", "amber": "solaris",
              "rose": "polychrome", "liquid": "pearl"}
# Maximum fraction of the background visible through the body of the window.
MAX_TRANSPARENCY = .24
UI_DEFAULTS = dict(ui_theme="smoke", ui_glass=True, ui_transparency=.12, ui_animations=True)


def normalize_ui(raw):
    clean = UI_DEFAULTS.copy()
    if raw.get("ui_theme") in THEMES:
        clean["ui_theme"] = raw["ui_theme"]
    elif isinstance(raw.get("ui_theme"), str) and raw["ui_theme"] in OLD_THEMES:
        clean["ui_theme"] = OLD_THEMES[raw["ui_theme"]]
    for key in ("ui_glass", "ui_animations"):
        if type(raw.get(key)) is bool:
            clean[key] = raw[key]
    value = raw.get("ui_transparency")
    if "ui_transparency" not in raw:
        # Preserve the old slider's position relative to its 40–100% opacity range.
        old = raw.get("ui_opacity")
        if type(old) in (int, float) and 0 <= old <= 1:
            value = (1 - max(.4, old)) / .6 * MAX_TRANSPARENCY
    if type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value):
        clean["ui_transparency"] = min(MAX_TRANSPARENCY, round(value, 2))
    return clean


def fit_scale(dpi, width, height):
    return max(.25, min(max(1, dpi / 96), (width-18)/WIDTH, (height-54)/HEIGHT))


def has_message(pipe):
    # Each protocol message is a nonempty pickle. A zero-timeout poll on an
    # empty Windows PipeConnection otherwise starts and cancels an overlapped read.
    if isinstance(pipe, PipeConnection):
        return PeekNamedPipe(pipe.fileno())[0] != 0
    return pipe.poll()


class SettingsGUIController:
    def __init__(self, app, icon_path):
        self.app = app
        self.icon_path = icon_path
        self.process = self.pipe = None
        self.ready = self.dirty = False
        self.capturing = False
        self.revision = 0

    def snapshot(self):
        a = self.app
        looks = a.cfg["looks"]
        if a.preview_look:
            key, look = a.preview_look
            looks = {**looks, key: look}
        return dict(a.cfg, looks=looks, revision=self.revision, paused=a.manual_paused, autostart=a.autostart_enabled,
                    hotkey_conflicts=sorted(a.shortcuts.conflicts),
                    monitors=[(m.primary, m.hz) for m in a.monitors],
                    auto_active=int(a._auto_fps(True)), auto_idle=int(a._auto_fps(False)),
                    battery_limit=a.has_battery and a.battery_eco_enabled and a.on_battery)

    def open_or_focus(self):
        self.poll()
        if self.process is not None:
            self._send("focus")
            return
        from multiprocessing import get_context

        self.revision = 0
        ctx = get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(target=_run, args=(child, self.icon_path, self.snapshot()),
                                   name="ASCII Settings", daemon=True)
        try:
            self.process.start()
        except OSError as exc:
            self.pipe.close()
            self.process = self.pipe = None
            self.app._status(f"settings process: {exc}")
        finally:
            child.close()

    def _send(self, action, payload=None):
        try:
            self.pipe.send((action, payload))
        except (EOFError, OSError):
            pass  # The user just closed the window.

    def notify_changed(self):
        if self.pipe is not None:
            self.dirty = True

    def poll(self):
        if self.pipe is None:
            return
        try:
            while has_message(self.pipe):
                cmd, value = self.pipe.recv()
                if cmd == "ready":
                    self.ready = True
                elif cmd == "capture_hotkey":
                    self.capturing = value
                    self.app.shortcuts.close()
                    self.app.shortcuts.wait_release = True
                else:
                    self.app._post(cmd, value)
        except (EOFError, OSError):
            pass
        if not self.process.is_alive():
            self._dispose()
        elif self.dirty and self.ready:
            # Keep at most one snapshot in flight, even if the child is busy.
            self.ready = False
            state = self.snapshot()
            # Only the settings window edits the library, applying the same
            # operation locally. A full library can exceed the pipe buffer
            # and stall the render thread on every slider movement.
            del state["saved_colors"]
            self._send("state", state)
            self.dirty = False

    def _dispose(self):
        self.capturing = False
        # Queue after the last pipe messages, including any final Save click.
        self.app._post("settings_closed")
        self.pipe.close()
        self.process.join()
        self.process.close()
        self.process = self.pipe = None
        self.ready = self.dirty = False
        self.revision = 0

    def close(self):
        if self.process is not None:
            self._send("close")
            self.process.join(1)
            if self.process.is_alive():
                self.process.terminate()
            self._dispose()


def _run(pipe, icon_path, state):
    view = window = None
    try:
        from glass_window import Window
        from settings_view import SettingsView
        view = SettingsView(pipe, icon_path, state)
        window = Window(view, icon_path)
        pipe.send(("ready", None))
        window.run()
    except (EOFError, BrokenPipeError):
        pass
    except Exception:
        import traceback
        try:
            pipe.send(("ui_error", traceback.format_exc()))
        except OSError:
            pass
    finally:
        if view:
            view.close()
        if window:
            window.close()
        pipe.close()
