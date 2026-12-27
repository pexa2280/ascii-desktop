"""Native settings state and interaction. Only imported by the settings window."""
from __future__ import annotations

import colorsys
import math
import os
import time

from PIL import Image
import hotkeys
import saved_colors
from localization import translate
from scene_catalog import CATALOG, DEFAULT_LOOK, LIMITS, SWATCHES, rgb
from settings_gui import UI_DEFAULTS, has_message
from settings_paint import Paint
from glass_controls import RANGES, hex_color

KEYS = ("scene", "scene2", "scene3")
SLIDERS = (*RANGES, "shade", "hue")
SEGMENTS = ("monitor_mode", "fps_mode", "interval", "language", "pupil_mode")


def clamp(v):
    return max(0, min(1, v))


class SettingsView(Paint):
    def __init__(self, pipe, icon_path, state):
        self.pipe, self.state = pipe, state
        self.slot = 0
        self.page = "scenes"
        self.closed = self.focus_requested = self.minimize_requested = False
        self.dirty = self.glass = True
        self.regions, self.tweens = [], {}
        self.highlights_active = set()
        self.hover = self.focus = self.dragging = None
        self.editing = self.hex_input = self.hsv = None
        self.channel = 0
        self.library = False
        self.color_page = 0
        self.original_pair = self.confirm_delete = None
        self.recording = None
        self.shortcut_error = ""
        self.revision = 0
        self.pending_segments = {}
        self.animating = self.gpu = self.moving = False
        self.velocities = {}
        self.pressed = None
        self.pressed_rect = self.switch_lens = self.lens = (0, 0, 0, 0)
        self.press_amount = self.press_until = 0.
        self.nav_y, self.nav_speed = 131.5, 0
        self.cursor = (450, 160)
        self.inside, self.specular = False, 0.
        self.theme_time = 0.
        self.theme_speed = float(state["ui_animations"])
        self.now = self.last_paint = time.perf_counter()
        self.page_start = 0
        self.material_time = self.now
        self.next_material = 0
        self.next_density = 0
        self.assets = os.path.join(os.path.dirname(icon_path), "assets", "scene_previews.png")
        self.tiles = {}
        try:
            with Image.open(self.assets) as sheet:
                for i, (scene, _, _, _) in enumerate(CATALOG):
                    for j in range(len(SWATCHES[scene])):
                        tile = sheet.crop((j*312, i*176, (j+1)*312, (i+1)*176))
                        self.tiles[scene, j] = tile.convert("RGB")
        except OSError:
            pass

    def tr(self, msg):
        return translate(self.state["language"], msg)

    @property
    def title(self):
        return "ASCII Desktop  •  " + self.tr("Настройки")

    def active_slot(self):
        # A secondary display mirrors the primary until a separate scene is picked.
        return self.slot if self.state["monitor_mode"] == "independent" else 0

    def slot_count(self):
        return min(len(KEYS), len(self.state["monitors"]))

    def scene(self):
        return self.state[KEYS[self.active_slot()]]

    def look(self):
        return self.state["looks"].get(self.scene(), DEFAULT_LOOK)

    def index(self, key):
        return self.state["presets"].get(key, 0)

    def pair(self):
        look, key = self.look(), self.scene()
        if look["custom"] and look["colors"]:
            return look["colors"]
        return list(SWATCHES[key][self.index(key)])

    def set_look(self, **changes):
        key = self.scene()
        look = dict(self.look(), **changes)
        if look != self.look():
            self.state["looks"] = dict(self.state["looks"], **{key: look})
            self.revision += 1
            self.pipe.send(("preview_look" if self.editing else "look", (key, look, self.revision)))
            self.dirty = True

    def saved(self):
        return self.state["saved_colors"].get(self.scene(), [])

    def save_pair(self, pair, original=None):
        key = self.scene()
        saved_colors.change(self.state, key, pair, original)
        self.revision += 1
        self.pipe.send(("saved_color", (key, pair, original, self.revision)))
        if pair:
            self.color_page = self.saved().index(pair)//5
        else:
            self.color_page = min(self.color_page, max(0, (len(self.saved())-1)//5))
        self.dirty = True

    def finish_color(self, save=False, copy=False):
        if not self.editing:
            return
        if save and (self.look()["custom"] or self.library):
            self.save_pair(self.pair(), None if copy else self.original_pair)
        elif not save and self.editing == self.scene():
            self.state["looks"] = {**self.state["looks"], self.editing: self.previous}
            self.revision += 1
            self.pipe.send(("preview_look", (self.editing, None, self.revision)))
        self.editing = self.hex_input = self.original_pair = None
        self.dirty = True

    def capture(self, action):
        self.recording, self.shortcut_error = action, ""
        self.pipe.send(("capture_hotkey", action is not None))
        self.dirty = True

    def change_shortcuts(self, bindings, enabled):
        self.state["hotkeys"], self.state["hotkeys_enabled"] = bindings, enabled
        self.revision += 1
        self.pipe.send(("shortcuts", (enabled, bindings, self.revision)))
        self.shortcut_error = ""
        self.dirty = True

    def capture_key(self, vk, mask):
        if not self.recording or vk in (16, 17, 18, 91, 92):
            return
        if vk == 27:
            self.capture(None)
            return
        bindings = self.state["hotkeys"].copy()
        value = hotkeys.combination(vk, mask)
        self.dirty = True
        if vk in (8, 46):
            value = None
        elif not value:
            self.shortcut_error = "Выберите другое сочетание с Ctrl, Alt или Shift"
            return
        elif any(k != self.recording and v == value for k, v in bindings.items()):
            self.shortcut_error = "Уже назначено другой команде"
            return
        elif not hotkeys.available(value):
            self.shortcut_error = "Сочетание занято в Windows"
            return
        bindings[self.recording] = value
        self.change_shortcuts(bindings, self.state["hotkeys_enabled"])
        self.capture(None)

    def set_ui(self, key, value):
        self.state[key] = value
        self.revision += 1
        self.pipe.send(("ui", ({k: self.state[k] for k in UI_DEFAULTS}, self.revision)))
        self.dirty = True

    def poll(self):
        while has_message(self.pipe):
            action, data = self.pipe.recv()
            if action == "close":
                self.closed = True
                return
            if action == "focus":
                self.focus_requested = True
            elif action == "state":
                old_scene = self.scene()
                old_palette = self.index(old_scene), self.look()["custom"], self.pair()
                data.setdefault("saved_colors", self.state["saved_colors"])
                if data["revision"] < self.revision:
                    for key in (*UI_DEFAULTS, "density", "looks", "presets", "saved_colors",
                                "hotkeys", "hotkeys_enabled"):
                        data[key] = self.state[key]
                for key, revision in tuple(self.pending_segments.items()):
                    if data["revision"] < revision:
                        data[key] = self.state[key]
                    else:
                        del self.pending_segments[key]
                if self.dragging and self.dragging[0] == "density":
                    data["density"] = self.state["density"]
                # Most replies during a slider drag just acknowledge the
                # frame already drawn locally. Don't repaint the whole UI.
                self.pipe.send(("ready", None))
                self.state["revision"] = data["revision"]
                if self.state == data:
                    continue
                self.state = data
                if self.slot >= self.slot_count():
                    self.slot = 0
                # A tray shortcut can change the palette while the picker is open.
                palette = self.index(self.scene()), self.look()["custom"], self.pair()
                if self.scene() != old_scene or (self.editing and palette != old_palette):
                    self.dragging = self.editing = self.hex_input = self.original_pair = None
                    self.library, self.color_page, self.confirm_delete = False, 0, None
                elif self.library and palette != old_palette:
                    self.confirm_delete = None
                    if self.look()["custom"] and self.pair() in self.saved():
                        self.color_page = self.saved().index(self.pair())//5
                self.dirty = True

    def tick(self, now):
        if self.animating:
            self.dirty = True

    def advance_material(self, now):
        dt = max(0., min(.08, now-self.material_time))
        self.material_time = now
        target = float(self.state["ui_animations"])
        self.theme_speed += (target-self.theme_speed)*(1-math.exp(-dt*8))
        if abs(self.theme_speed-target) < .003:
            self.theme_speed = target
        self.theme_time += dt*self.theme_speed*.65
        self.next_material = now + 1/40

    def close(self):
        self.closed = True

    def hit(self, x, y):
        for (left, top, w, h), ident in reversed(self.regions):
            if left <= x <= left+w and top <= y <= top+h:
                return ident
        return None

    def bounds(self, ident):
        return next((rect for rect, item in self.regions if item == ident), None)

    def leave(self):
        self.inside = False
        self.dirty = True
        if self.hover:
            self.hover = None
            self.dirty = True

    def pointer(self, x, y):
        if self.inside and self.cursor == (x, y) and not self.dragging:
            return
        self.cursor, self.inside = (x, y), True
        if self.state["ui_animations"] and self.gpu:
            # Only the shader highlight follows the pointer inside a control.
            self.next_material = 0
            if self.specular < 1:
                self.dirty = True
        hit = self.hit(x, y)
        if hit != self.hover:
            self.hover = hit
            self.dirty = True
        if self.dragging:
            self.drag(x, y)

    def press(self, x, y):
        self.focus = None
        hit = self.hit(x, y)
        if self.recording and not hit:
            self.capture(None)
        if hit and hit[0] in SLIDERS:
            self.dragging = hit
            self.drag(x, y)
        elif hit:
            left, top, width, height = self.bounds(hit)
            # Sliding selections already provide press feedback. An additional
            # stationary lens at the destination looks like two selected items.
            if hit[0] not in ("page", "slot", "style", *SEGMENTS, "show_look", "select",
                               "hide", "quit", "minimize"):
                self.pressed = hit
                self.press_until = time.perf_counter()+.09 if self.state["ui_animations"] else 0
                if width <= 245 and height <= 50:
                    self.pressed_rect = left+width*.5, top+height*.5, width*.5, height*.5
                else:
                    self.pressed_rect = (0, 0, 0, 0)
            self.activate(*hit)
        self.dirty = True

    def release(self):
        self.pressed = None
        if self.dragging and self.dragging[0] == "density":
            self.pipe.send(("density", self.state["density"]))
        self.dragging = None
        self.dirty = True

    def adjust(self, key, value):
        low, high = RANGES[key]
        value = round(min(high, max(low, value)), 2)
        if key in LIMITS:
            self.set_look(**{key: value})
        elif self.state[key] != value:
            if key == "density":
                self.state[key] = value
                now = time.perf_counter()
                if self.dragging and now < self.next_density:
                    self.dirty = True
                    return
                self.next_density = now + .045
                self.revision += 1
                self.pipe.send(("adjust_density", (value, self.revision)))
            else:
                self.set_ui(key, value)
            self.dirty = True

    def drag(self, x, y):
        region = self.bounds(self.dragging)
        if not region:
            self.release()
            return
        left, top, w, h = region
        key = self.dragging[0]
        u = clamp((x-left)/w)
        if key in RANGES:
            low, high = RANGES[key]
            self.adjust(key, low+(high-low)*u)
        elif self.editing:
            hue, sat, val = self.hsv
            if key == "hue":
                self.hsv = (u, sat, val)
            else:
                self.hsv = (hue, u, 1-clamp((y-top)/h))
            self.change_color(hex_color(self.hsv))

    def change_color(self, code):
        pair = list(self.pair())
        self.hex_input = None
        if pair[self.channel] != code:
            pair[self.channel] = code
            self.set_look(custom=True, colors=pair)
        self.dirty = True

    def paste(self, code):
        code = code.upper()
        if self.editing and len(code) == 6 and all(ch in "0123456789ABCDEF" for ch in code):
            self.hsv = colorsys.rgb_to_hsv(*rgb(code))
            self.change_color(code)

    def activate(self, action, value=None):
        self.dirty = True
        # Input arrives in bursts. A queued click may still refer to the
        # previous layout after deleting a row or disconnecting a display.
        if action == "slot" and not 0 <= value < self.slot_count():
            return
        if action in ("select_pair", "edit_pair", "delete_pair"):
            if not self.library or self.editing or (value is not None and not 0 <= value < len(self.saved())):
                return
        if self.recording and action not in ("bind", "clear_binding"):
            self.capture(None)
        if action != "delete_pair":
            self.confirm_delete = None
        if action in ("page", "slot", "hide", "preset", "library"):
            self.finish_color()
            if action != "library":
                self.library = False
        if action == "minimize":
            self.minimize_requested = True
        elif action == "show_look":
            self.activate("page", "look")
        elif action == "select":
            self.pipe.send((KEYS[self.slot], value))
        elif action == "preset":
            self.editing = self.hex_input = None
            # Opening the picker immediately must already see this preset,
            # even if the parent is between frames.
            key = self.scene()
            self.state["presets"] = dict(self.state["presets"], **{key: value})
            if self.look()["custom"]:
                self.state["looks"] = dict(self.state["looks"], **{key: dict(self.look(), custom=False)})
            self.revision += 1
            self.pipe.send(("preset", (key, value, self.revision)))
        elif action == "page":
            if self.page != value:
                self.editing = self.hex_input = self.dragging = None
                self.page = value
                self.page_start = time.perf_counter()
                self.hover = None
        elif action == "slot":
            self.editing = self.hex_input = None
            self.slot = value
        elif action == "style":
            self.set_look(style=value)
        elif action == "library":
            self.library = not self.library
            self.color_page = self.saved().index(self.pair())//5 if self.pair() in self.saved() else 0
        elif action == "color_page":
            self.color_page = value
        elif action == "select_pair":
            self.save_pair(self.saved()[value])
        elif action == "edit_pair":
            self.activate("color", 0)
            if value is not None:
                self.original_pair = self.saved()[value]
                self.set_look(custom=True, colors=self.original_pair)
                self.hsv = colorsys.rgb_to_hsv(*rgb(self.original_pair[0]))
        elif action == "delete_pair":
            if self.confirm_delete == self.saved()[value]:
                self.save_pair(None, self.saved()[value])
                self.confirm_delete = None
                self.focus = None
            else:
                self.confirm_delete = self.saved()[value]
        elif action == "bind":
            self.capture(value if self.recording != value else None)
        elif action == "clear_binding":
            self.capture_key(46, 0)
        elif action == "hotkeys_enabled":
            self.change_shortcuts(self.state["hotkeys"], not self.state["hotkeys_enabled"])
        elif action == "reset_keys":
            self.change_shortcuts(hotkeys.DEFAULTS.copy(), self.state["hotkeys_enabled"])
        elif action in SEGMENTS:
            # Start sliding on mouse-down even if the wallpaper is idle or paused.
            self.state[action] = value
            self.revision += 1
            self.pending_segments[action] = self.revision
            self.pipe.send(("segment", (action, value, self.revision)))
        elif action == "color":
            if not self.editing:
                # Merely inspecting a preset must preserve its lighting effects.
                self.previous = self.look()
                self.editing = self.scene()
            self.channel = value
            self.hex_input = None
            self.hsv = colorsys.rgb_to_hsv(*rgb(self.pair()[value]))
        elif action == "hex":
            self.hex_input = ""
        elif action == "cancel_color":
            self.finish_color()
        elif action in ("done_color", "copy_color"):
            self.finish_color(save=True, copy=action == "copy_color")
        elif action == "hide":
            self.closed = True
        elif action in UI_DEFAULTS:
            self.set_ui(action, not self.state[action] if value is None else value)
        elif action not in (*SLIDERS, "minimize"):
            self.pipe.send((action, value))
            if action == "quit":
                self.closed = True

    def key(self, vk, shift=False):
        if vk == 27 and self.library and not self.editing:
            self.activate("library")
            return
        if self.editing and self.hex_input is not None:
            if vk == 27:
                self.hex_input = None
            elif vk == 8:
                self.hex_input = self.hex_input[:-1]
            elif vk == 13:
                self.paste(self.hex_input)
                self.hex_input = None
            elif 48 <= vk <= 57 or 65 <= vk <= 70 or 96 <= vk <= 105:
                self.hex_input += chr(vk if vk < 96 else vk-48)
                if len(self.hex_input) == 6:
                    self.paste(self.hex_input)
            self.dirty = True
            return
        if vk == 27:
            self.activate("cancel_color" if self.editing else "hide")
        elif vk == 112:
            self.activate("page", "scenes" if self.page == "keys" else "keys")
        elif vk == 9:
            controls = [item for _, item in self.regions if item[0] not in ("shade", "hue")]
            pos = controls.index(self.focus) if self.focus in controls else (0 if shift else -1)
            self.focus = controls[(pos+(-1 if shift else 1)) % len(controls)]
            self.dirty = True
        elif self.focus and self.bounds(self.focus):
            name = self.focus[0]
            if vk in (37, 38, 39, 40) and name in RANGES:
                value = self.look()[name] if name in LIMITS else self.state[name]
                self.adjust(name, value + (-.05 if vk in (37, 40) else .05))
                if name == "density":
                    self.pipe.send(("density", self.state[name]))
            elif vk in (13, 32):
                self.activate(*self.focus)

    def spring(self, key, target, frequency, damping):
        """Exact damped oscillator integration, continuous velocity on retarget."""
        x = self.tweens.get(key, target)
        v = self.velocities.get(key, 0.)
        distance = x-target
        if not self.motion or (abs(distance) < .001 and abs(v) < .012):
            x, v = target, 0.
        else:
            decay = frequency*damping
            omega = frequency*math.sqrt(1-damping*damping)
            phase = omega*self.dt
            attenuation = math.exp(-decay*self.dt)
            a, b = math.cos(phase)*attenuation, math.sin(phase)*attenuation/omega
            x = target + distance*a + (v+decay*distance)*b
            v = v*a - (decay*v+frequency*frequency*distance)*b
            self.animating = True
        self.velocities[key], self.tweens[key] = v, x
        return x

    def tween(self, key, target):
        """Time-based easing. After settling the window stops animating."""
        current = self.tweens.get(key, target)
        if not self.motion or abs(current-target) < .003:
            current = target
        else:
            current += (target-current)*(1-math.exp(-self.dt*22))
            self.animating = True
        self.tweens[key] = current
        return current
