"""On-demand settings process. Tk and the preview sheet live only in the child."""
from __future__ import annotations

import ctypes
import os

from localization import LANGUAGES, translate
from scene_catalog import CATALOG, DEFAULT_LOOK, HOTKEYS, INTERVALS, LIMITS, STYLES, SWATCHES, rgb


PALETTE_NAMES = {
    "crimson": ("Багрянец", "Янтарь", "Арктика", "Ультрафиолет", "Монохром"),
    "ferro": ("Расплав", "Сталь", "Перламутр", "Лёд", "Золото"),
    "waves": ("Лагуна", "Перламутр", "Закат", "Монохром", "Аметист"),
    "skyline": ("Синий час", "Неон", "Медь", "Полярная ночь", "Монохром"),
    "genesis": ("Синтез", "Импульс", "Янтарь", "Лёд и пламя", "Монохром"),
    "kronos": ("Лёд и янтарь", "Солнечный ветер", "Аметист", "Полярное сияние", "Иней"),
    "rift": ("Расплав", "Холодный синтез", "Сверхновая", "Спектр", "Белое золото"),
    "blackhole": ("Аккреция", "Рубин", "Сверхгигант", "Платина"),
    "hyperdrive": ("Форсаж", "Спектр", "Вспышка", "Ионный след", "Синтвейв"),
}


class SettingsGUIController:
    def __init__(self, app, icon_path):
        self.app = app
        self.icon_path = icon_path
        self.process = self.pipe = None
        self.ready = self.dirty = False
        self.revision = 0

    def snapshot(self):
        a = self.app
        return dict(a.cfg, revision=self.revision, paused=a.manual_paused, autostart=a.autostart_enabled,
                    monitors=[(m.primary, m.hz) for m in a.monitors],
                    auto_active=int(a._compute_target_fps(True)) if a.fps_mode == "auto" else 0,
                    auto_idle=int(a._compute_target_fps(False)) if a.fps_mode == "auto" else 0)

    def open_or_focus(self):
        self.poll()
        if self.process is not None:
            self._send("focus")
            return
        from multiprocessing import get_context
        from d3d11_scenes import SCENE_PRESETS

        ctx = get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(target=_run, args=(child, self.icon_path, SCENE_PRESETS, self.snapshot()),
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
            while self.pipe.poll():
                cmd, value = self.pipe.recv()
                if cmd == "ready":
                    self.ready = True
                else:
                    self.app._post(cmd, value)
        except (EOFError, OSError):
            pass
        if not self.process.is_alive():
            self._dispose()
        elif self.dirty and self.ready:
            # Do not fill the pipe and stall rendering while Tk is moving a window.
            self.ready = False
            self._send("state", self.snapshot())
            self.dirty = False

    def _dispose(self):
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


SCENES = [(key, name) for key, name, _, _ in CATALOG]
MODES = [("dual_sync", "Синхронно"), ("span", "Панорама"),
         ("independent", "Разные"), ("primary_only", "Главный")]
DARK, PANEL, LINE = "#0e1117", "#151a22", "#2a3240"
NORMAL, HOVER, SELECTED = "#202732", "#303a49", "#193535"
FG, MUTED, ACCENT = "#f3f5f8", "#a1afc2", "#62e4c2"
WIDTH, HEIGHT = 920, 660


def fit_scale(dpi, width, height):
    return max(0.25, min(max(1, dpi / 96), (width - 18) / WIDTH, (height - 54) / HEIGHT))


class SettingsView:
    """One event-driven canvas, logical sizes scaled to the current work area."""

    def __init__(self, root, pipe, icon_path, palettes, state):
        import tkinter as tk
        from PIL import Image, ImageTk
        from ctypes import wintypes

        self.root, self.pipe, self.palettes, self.state = root, pipe, palettes, state
        self.slot = 0
        self.help = False
        self.tab = "scene"
        self.revision = 0
        self.editing = self.dragging = None
        self.wheel = self.shade = self.shade_id = None
        self.live = self.live_sig = None
        self.hover = self.focus = None
        self.drag_at = self.drag_id = None
        self.regions = []
        self.pending_density = self.after_id = None
        self.photo = self.photo_id = self.sheet = None
        self.image_tk = ImageTk
        area = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0)
        sw = area.right - area.left or root.winfo_screenwidth()
        sh = area.bottom - area.top or root.winfo_screenheight()
        self.scale = fit_scale(root.winfo_fpixels("1i"), sw, sh)
        w, h = self.px(WIDTH), self.px(HEIGHT)
        x, y = area.left + (sw - w) // 2, area.top + max(4, (sh - h - 36) // 2)
        self.set_title()
        root.resizable(False, False)
        root.geometry(f"{w}x{h}+{x}+{y}")
        root.configure(bg=DARK)
        if os.path.isfile(icon_path):
            try:
                root.iconbitmap(icon_path)
            except tk.TclError:
                pass
        sheet = os.path.join(os.path.dirname(icon_path), "assets", "scene_previews.png")
        if os.path.isfile(sheet):
            try:
                with Image.open(sheet) as image:
                    self.sheet = image.convert("RGB")
            except OSError:
                pass
        self.canvas = tk.Canvas(root, bg=DARK, bd=0, highlightthickness=0, takefocus=True)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Motion>", self.motion)
        self.canvas.bind("<Leave>", self.leave)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        root.bind("<KeyPress>", self.key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.paint()
        root.update_idletasks()
        user = ctypes.windll.user32
        user.GetParent.restype = wintypes.HWND
        hwnd = wintypes.HWND(user.GetParent(wintypes.HWND(root.winfo_id())))
        for attr in (20, 19):
            if not ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(1)), 4):
                break
        self.hwnd = hwnd.value
        self.last_metrics = None
        self.bring_forward()
        root.after(150, self.check_display)

    def check_display(self):
        from win_desktop import user32, window_metrics
        metrics = window_metrics(self.hwnd) if self.root.winfo_viewable() else None
        if metrics and self.last_metrics != metrics and not self.dragging:
            self.last_metrics = metrics
            dpi, left, top, right, bottom = metrics
            scale = fit_scale(dpi, right - left, bottom - top)
            if scale != self.scale:
                self.scale = scale
                self.root.geometry(f"{self.px(WIDTH)}x{self.px(HEIGHT)}")
                self.wheel = self.shade = self.shade_id = None
                self.photo = self.photo_id = self.live_sig = None
                self.paint()
                self.root.update_idletasks()
            # Also keep the title bar reachable after unplugging a display.
            r = ctypes.wintypes.RECT()
            if user32.GetWindowRect(self.hwnd, ctypes.byref(r)):
                x = max(left, min(r.left, right - (r.right - r.left)))
                y = max(top, min(r.top, bottom - (r.bottom - r.top)))
                if (x, y) != (r.left, r.top):
                    user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x15)
        self.root.after(450, self.check_display)

    def bring_forward(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.canvas.focus_force()
        self.root.after(120, lambda: self.root.attributes("-topmost", False))

    def close(self):
        self.release(None)
        self.flush_density()
        self.stop_live()
        self.root.destroy()

    def poll(self):
        changed = False
        try:
            while self.pipe.poll():
                action, state = self.pipe.recv()
                if action == "close":
                    self.close()
                    return
                if action == "focus":
                    self.bring_forward()
                if action == "state":
                    if self.dragging or self.pending_density is not None:
                        state["density"] = self.state["density"]
                    if state["revision"] < self.revision:
                        state["looks"] = self.state["looks"]
                    old_key = self.scene()
                    old_language = self.state["language"]
                    self.state = state
                    if old_language != state["language"]:
                        self.set_title()
                    if self.slot >= len(state["monitors"]):
                        self.slot = 0
                    if self.scene() != old_key:
                        self.dragging = self.drag_at = None
                    self.pipe.send(("ready", None))
                    if self.editing and (self.scene() != self.editing or not self.look()["custom"]):
                        self.editing = self.dragging = None
                    changed = True
        except (EOFError, OSError):
            self.stop_live()
            self.root.destroy()
            return
        if changed:
            self.paint()
        self.root.after(25, self.poll)

    def tr(self, message):
        return translate(self.state["language"], message)

    def set_title(self):
        self.root.title("ASCII Desktop  •  " + self.tr("Настройки"))

    def px(self, n):
        return round(n * self.scale)

    def text(self, x, y, label, size=14, color=FG, bold=False, anchor="w", mono=False):
        font = "Consolas" if mono else ("Segoe UI Semibold" if bold else "Segoe UI")
        self.canvas.create_text(self.px(x), self.px(y), anchor=anchor, text=self.tr(label),
                                fill=color, font=(font, -self.px(size)))

    def line(self, x1, y1, x2, y2, color=LINE, width=1):
        self.canvas.create_line(*map(self.px, (x1, y1, x2, y2)), fill=color,
                                width=max(1, self.px(width)), capstyle="round")

    def box(self, x, y, w, h, color, r=8):
        pts = (x+r,y, x+w-r,y, x+w,y, x+w,y+r, x+w,y+h-r, x+w,y+h,
               x+w-r,y+h, x+r,y+h, x,y+h, x,y+h-r, x,y+r, x,y)
        self.canvas.create_polygon(*map(self.px, pts), smooth=True, splinesteps=12, fill=color)

    def dot(self, x, y, r, color):
        self.canvas.create_oval(*map(self.px, (x-r, y-r, x+r, y+r)), fill=color, outline="")

    def region(self, x, y, w, h, action, value=None):
        ident = (action, value)
        self.regions.append((x, y, w, h, ident))
        return self.hover == ident or self.focus == ident

    def button(self, x, y, w, h, label, cmd, val=None, selected=False, fg=FG):
        hot = self.region(x, y, w, h, cmd, val)
        self.box(x, y, w, h, ACCENT if selected else HOVER if hot else NORMAL, 7)
        self.text(x+w/2, y+h/2-1, label, 14, DARK if selected else fg, True, "center")

    def segments(self, x, y, w, options, cmd, current):
        bw = (w + 5) / len(options)
        for i, (val, label) in enumerate(options):
            self.button(x + i*bw, y, bw-5, 35, label, cmd, val, val == current)

    def preview(self, scene, color):
        if self.sheet is None:
            if self.photo is not None and self.photo_id == (scene, color):
                self.canvas.create_image(self.px(196), self.px(225), image=self.photo, tags="preview")
            else:
                self.text(196, 226, dict(SCENES)[scene], 24, ACCENT, True, "center")
                self.canvas.create_image(self.px(196), self.px(225), tags="preview")
            return
        if self.photo_id != (scene, color):
            row = next(idx for idx, item in enumerate(SCENES) if scene == item[0])
            x, y = color * 312, row * 176
            tile = self.sheet.crop((x, y, x + 312, y + 176))
            self.photo = self.image_tk.PhotoImage(tile.resize((self.px(312), self.px(176))))
            self.photo_id = (scene, color)
        self.canvas.create_image(self.px(196), self.px(225), image=self.photo, tags="preview")

    def paint(self):
        self.canvas.delete("all")
        self.regions.clear()
        s = self.state
        # Header
        self.box(22, 18, 38, 38, ACCENT, 10)
        self.line(32, 29, 40, 36, DARK, 3)
        self.line(40, 36, 32, 43, DARK, 3)
        self.line(42, 44, 50, 44, DARK, 3)
        self.text(74, 35, "ASCII Desktop", 23, FG, True)
        mons = sorted(s["monitors"], key=lambda monitor: not monitor[0])
        unit = self.tr("Гц")
        self.text(248, 37, "  /  ".join(f"{hz} {unit}" for _, hz in mons), 14, MUTED)
        self.segments(486, 19, 118, [(lang, lang.upper()) for lang in LANGUAGES],
                      "language", s["language"])
        pause = s["paused"]
        self.dot(638, 37, 4, "#ffc874" if pause else ACCENT)
        self.text(651, 36, "На паузе" if pause else "Работает", 14, MUTED)
        self.button(746, 18, 152, 38, "Продолжить" if pause else "Пауза", "toggle_pause",
                    selected=pause)
        self.box(20, 74, 352, 524, PANEL, 16)
        self.box(388, 74, 512, 524, PANEL, 16)
        slots = ([(0, "Главный"), (1, "Второй"), (2, "Третий")] if len(mons) >= 3 else
                 [(0, "Главный экран"), (1, "Второй экран")][:len(mons)])
        self.segments(40, 90, 312, slots, "slot", self.slot)
        scene = s[("scene", "scene2", "scene3")[self.slot]]
        idx = s["presets"].get(scene, 0)
        self.preview(scene, idx)
        # Reserve enough height for every scene, even on a 720p work area.
        step = 271 / len(SCENES)
        for i, (key, name) in enumerate(SCENES):
            y = 319 + step*i
            cy = y + step/2
            active = scene == key
            hot = self.region(40, y, 312, step, ("scene", "scene2", "scene3")[self.slot], key)
            if active or hot:
                self.box(40, y, 312, step-1, SELECTED if active else HOVER, 6)
            self.text(57, cy, HOTKEYS[key], 13, ACCENT if active else MUTED, anchor="center", mono=True)
            self.text(79, cy-1, name, 14, ACCENT if active else FG, active)
            if active:
                self.line(322, cy, 326, cy+4, ACCENT, 2)
                self.line(326, cy+4, 334, cy-5, ACCENT, 2)
        if self.help:
            self.shortcuts()
        else:
            self.controls(scene, idx)
        self.button(20, 612, 188, 34,
                    "К настройкам" if self.help else self.tr("Горячие клавиши") + "   ?", "help")
        hint = "Изменения применяются сразу"
        if self.slot and len(mons) > 1 and s["monitor_mode"] != "independent":
            hint = "Выбор сцены включит режим «Разные»"
        self.text(228, 628, hint, 13, MUTED)
        self.button(612, 612, 154, 34, "Скрыть в трей", "hide")
        self.button(776, 612, 124, 34, "Выход", "quit", fg="#ff949e")
        for x, y, w, h, ident in self.regions:
            if self.focus == ident:
                self.line(x+6, y+h, x+w-6, y+h, FG, 2)

    def color_panel(self, pair):
        from PIL import Image
        import colorsys
        hue, sat, val = self.hsv
        if self.wheel is None:
            colors = [tuple(round(255*c) for c in colorsys.hsv_to_rgb(x/359, 1, 1))
                      for x in range(360)]
            strip = Image.new("RGB", (360, 1))
            strip.putdata(colors)
            self.wheel = self.image_tk.PhotoImage(strip.resize((self.px(468), self.px(20))))
        if self.shade_id != hue:
            w, h = self.px(468), self.px(193)
            rgb = tuple(round(255*c) for c in colorsys.hsv_to_rgb(hue, 1, 1))
            # Bilinear corner interpolation from white through saturated hue to black.
            top = Image.new("RGB", (2, 1))
            top.putdata([(255, 255, 255), rgb])
            band = top.resize((w*2, 1), Image.Resampling.BILINEAR).crop((w//2, 0, w//2+w, 1))
            corners = Image.new("RGB", (w, 2))
            corners.paste(band)
            plane = corners.resize((w, h*2), Image.Resampling.BILINEAR).crop((0, h//2, w, h//2+h))
            self.shade = self.image_tk.PhotoImage(plane)
            self.shade_id = hue
        self.canvas.create_image(self.px(410), self.px(254), image=self.shade, anchor="nw")
        self.canvas.create_image(self.px(410), self.px(468), image=self.wheel, anchor="nw")
        self.region(410, 254, 468, 193, "shade")
        self.region(410, 462, 468, 32, "hue")
        for x, y in ((410 + sat*468, 254 + (1-val)*193), (410 + hue*468, 478)):
            self.dot(x, y, 10, DARK)
            self.dot(x, y, 9, "#ffffff")
            self.dot(x, y, 6, "#" + pair[self.channel] if y != 478 else DARK)
        self.text(410, 519, "Выберите оттенок и яркость", 14, MUTED)
        self.button(410, 546, 150, 36, "Отменить", "cancel_color")
        self.button(728, 546, 150, 36, "Готово", "done_color", selected=True)

    def set_look(self, **changes):
        key = self.scene()
        look = dict(self.look(), **changes)
        if look == self.look():
            return
        self.state["looks"] = dict(self.state["looks"], **{key: look})
        self.revision += 1
        self.pipe.send(("look", (key, look, self.revision)))
        self.paint()

    def set_hsv(self, channel, x, y):
        import colorsys
        hue, sat, val = self.hsv
        clamp = lambda v: min(1, max(0, v))
        if channel == "hue":
            hue = clamp((x-410)/468)
        else:
            sat, val = clamp((x-410)/468), clamp(1-(y-254)/193)
        self.hsv = hue, sat, val
        pair = list(self.look()["colors"])
        pair[self.channel] = "".join(f"{round(255*v):02X}" for v in colorsys.hsv_to_rgb(*self.hsv))
        if pair == self.look()["colors"]:
            self.paint()
        else:
            self.set_look(colors=pair, custom=True)

    def select_color(self, channel):
        import colorsys
        key = self.scene()
        if not self.editing:
            self.previous = self.look()
        self.editing, self.channel = key, channel
        idx = self.state["presets"].get(key, 0)
        pair = list(self.look()["colors"] or SWATCHES[key][idx])
        self.hsv = colorsys.rgb_to_hsv(*rgb(pair[channel]))
        self.set_look(colors=pair, custom=True)

    def scene(self):
        return self.state[("scene", "scene2", "scene3")[self.slot]]

    def look(self):
        return self.state["looks"].get(self.scene(), DEFAULT_LOOK)

    def live_frame(self):
        if not self.root.winfo_viewable():
            self.root.after(300, self.live_frame)
            return
        key = self.scene()
        idx = self.state["presets"].get(key, 0)
        paused = self.state["paused"]
        sig = (key, idx, self.look(), self.state["pupil_mode"])
        try:
            if self.live is None:
                from live_preview import LivePreview
                self.live = LivePreview()
            if not paused or self.live_sig != sig:
                img = self.live.frame(*sig, (self.px(312), self.px(176)), paused)
                self.photo = self.image_tk.PhotoImage(img)
                self.photo_id = (key, idx)
                self.canvas.itemconfigure("preview", image=self.photo)
                self.live_sig = sig
        except (RuntimeError, OSError):
            # Keep the baked sheet usable during a display driver reset.
            self.stop_live()
            self.photo_id = None
            self.paint()
            self.root.after(5000, self.live_frame)
            return
        self.root.after(70 if not paused else 120, self.live_frame)

    def stop_live(self):
        if self.live:
            self.live.close()
            self.live = self.live_sig = None

    def slider(self, y, name, label, value):
        hot = self.region(546, y-17, 268, 34, "slider", name)
        self.text(410, y-1, label, 14, FG, True)
        lo, hi = LIMITS[name]
        xpos = lambda v: 554 + 252 * (v-lo)/(hi-lo)
        x = xpos(value)
        self.line(554, y, 806, y, HOVER, 5)
        self.line(554, y, x, y, ACCENT, 5)
        mid = xpos(1.0)
        self.line(mid, y-4, mid, y+4, MUTED, 1)
        self.dot(x, y, 9 if hot else 7, ACCENT)
        label = f"{value:.0%}" if name == "brightness" else f"{value:.2f}×"
        self.text(878, y-1, label, 15, ACCENT, anchor="e", mono=True)

    def controls(self, scene, idx):
        self.segments(410, 90, 468, [("scene", "Вид сцены"), ("system", "Экраны и система")],
                      "tab", self.tab)
        if self.tab == "system":
            self.system_controls()
            return
        look = self.look()
        if self.editing is not None and self.editing != scene:
            self.editing = None
        self.text(410, 160, "Палитра", 17, FG, True)
        for j, pair in enumerate(SWATCHES[scene]):
            x = 535 + j*46
            hot = self.region(x-20, 140, 40, 40, ("set_color", "set_color2", "set_color3")[self.slot], j)
            if hot or (j == idx and not look["custom"]):
                self.dot(x, 160, 18, FG if j == idx and not look["custom"] else MUTED)
                self.dot(x, 160, 16, PANEL)
            for part, hue in enumerate(pair):
                self.canvas.create_arc(*map(self.px, (x-13, 147, x+13, 173)), start=45+180*part,
                                       extent=181, fill="#" + hue, outline="")
        self.button(760, 143, 118, 34, "Своя палитра", "custom", selected=look["custom"])
        pair = look["colors"] or SWATCHES[scene][idx]
        for i, label in enumerate(("Основной", "Акцент")):
            x = 410 + 239*i
            hot = self.region(x, 195, 229, 39, "color", i)
            selected = self.editing and i == self.channel
            self.box(x, 195, 229, 39, SELECTED if selected else HOVER if hot else NORMAL)
            self.dot(x+20, 214, 9, "#" + pair[i])
            self.text(x+40, 213, label, 14, ACCENT if selected else FG, True)
            self.text(x+212, 214, "#" + pair[i], 14, MUTED, anchor="e", mono=True)
        if self.editing:
            self.color_panel(pair)
            return
        self.line(410, 253, 878, 253)
        self.slider(282, "speed", "Скорость", look["speed"])
        self.slider(326, "zoom", "Масштаб", look["zoom"])
        self.slider(370, "brightness", "Яркость", look["brightness"])
        self.text(410, 414, "Стиль символов", 16, FG, True)
        self.segments(410, 437, 468, STYLES, "style", look["style"])
        if scene == "abyssal":
            self.text(410, 505, "Зрачки", 14, FG, True)
            self.segments(585, 488, 293, [(0, "Авто"), (1, "Круг"), (2, "Щель")],
                          "pupil_mode", self.state["pupil_mode"])
        else:
            label = "Своя палитра" if look["custom"] else PALETTE_NAMES[scene][idx]
            self.text(410, 505, "Палитра", 14, MUTED)
            self.text(878, 505, label, 14, ACCENT, anchor="e")
        self.line(410, 535, 878, 535)
        name = self.tr(dict(SCENES)[scene])
        self.text(410, 564, self.tr("Для сцены «{scene}»").format(scene=name), 13, MUTED)
        self.button(703, 548, 175, 34, "Сбросить вид", "reset_look", scene)

    def system_controls(self):
        s = self.state
        self.text(410, 153, "Мониторы", 16, FG, True)
        hint = "Подключён один экран" if len(s["monitors"]) == 1 else "Ctrl + Alt + M"
        self.text(878, 154, hint, 13, MUTED, anchor="e")
        self.segments(410, 173, 468, MODES, "monitor_mode", s["monitor_mode"])
        self.text(410, 237, "Автосмена сцен", 16, FG, True)
        self.text(878, 238, "Плавный переход", 13, MUTED, anchor="e")
        unit = self.tr("мин")
        self.segments(410, 257, 468, [(m, f"{m} {unit}" if m else "Выкл.") for m in INTERVALS],
                      "interval", s["interval"])
        self.text(410, 321, "Частота кадров", 16, FG, True)
        info = "Фиксированная частота"
        if s["fps_mode"] == "auto":
            info = self.tr("До {active} FPS  /  {idle} в покое").format(
                active=s["auto_active"], idle=s["auto_idle"])
        self.text(878, 322, info, 13, MUTED, anchor="e")
        self.segments(410, 341, 468, [("auto", "Авто-Эко"), ("120", "120 FPS"),
                      ("60", "60 FPS"), ("30", "30 FPS")], "fps_mode", s["fps_mode"])
        self.text(410, 410, "Плотность ASCII", 14, FG, True)
        self.text(878, 410, f'{s["density"]:.2f}×', 15, ACCENT, anchor="e", mono=True)
        hot = self.region(546, 391, 268, 38, "density")
        pos = 554 + (s["density"] - 0.65) * 360
        self.line(554, 411, 806, 411, HOVER, 5)
        self.line(554, 411, pos, 411, ACCENT, 5)
        self.dot(pos, 411, 9 if hot else 7, ACCENT)
        self.line(410, 444, 878, 444)
        self.text(410, 470, "Поведение", 18, FG, True)
        for j, (name, state, action) in enumerate([
            ("Автопауза под окнами и играми", "auto_pause", "toggle_autopause"),
            ("Экономия энергии от батареи", "battery_eco", "toggle_battery_eco"),
            ("Запуск с Windows", "autostart", "toggle_autostart"),
        ]):
            x, y = 410, 504 + j*34
            hot = self.region(x, y-16, 468, 32, action)
            self.text(x, y-1, name, 14, ACCENT if hot else FG)
            on = s[state]
            self.box(x+428, y-11, 40, 22, ACCENT if on else "#475264", 11)
            self.dot(x+(457 if on else 439), y, 8, DARK if on else FG)

    def shortcuts(self):
        self.text(414, 111, "Горячие клавиши", 20, FG, True)
        for j, (key, name) in enumerate([
            ("1…9, H", "Сцена на главном экране"), ("C", "Следующая палитра"),
            ("M", "Режим мониторов"), ("P", "Пауза или продолжение"),
            ("S", "Открыть настройки"), ("Q", "Выйти из приложения"),
        ]):
            y = 170 + j*55
            self.text(414, y, name, 15)
            self.text(872, y, "Ctrl + Alt + " + key, 16, ACCENT, anchor="e", mono=True)
            self.line(414, y+26, 872, y+26)
        self.text(414, 533, "Tab — выбор     Enter — применить     Esc — скрыть", 14, MUTED)

    def hit(self, event):
        px, py = event.x / self.scale, event.y / self.scale
        for x, y, w, h, ident in self.regions:
            if x <= px < x+w and y <= py < y+h:
                return ident
        return None

    def motion(self, event):
        hit = self.hit(event)
        if hit != self.hover:
            self.hover = hit
            self.canvas.configure(cursor="hand2" if hit else "")
            self.paint()

    def leave(self, _event):
        if self.hover:
            self.hover = None
            self.paint()

    def press(self, event):
        self.focus = None
        hit = self.hit(event)
        if hit and hit[0] in ("density", "slider", "shade", "hue"):
            self.dragging = hit
            self.drag(event)
        elif hit:
            self.activate(*hit)

    def drag(self, event):
        if self.dragging:
            self.drag_at = (event.x / self.scale, event.y / self.scale)
            if self.drag_id is None:
                self.drag_id = self.root.after(12, self.apply_drag)

    def apply_drag(self):
        self.drag_id = None
        if self.dragging and self.drag_at:
            action, name = self.dragging
            x, y = self.drag_at
            self.drag_at = None
            if action == "density":
                self.set_density(0.65 + (x - 554) / 360)
            elif action == "slider":
                lo, hi = LIMITS[name]
                self.set_slider(name, lo + (x - 554) * (hi-lo) / 252)
            elif self.editing:
                self.set_hsv(action, x, y)

    def set_slider(self, name, value):
        lo, hi = LIMITS[name]
        self.set_look(**{name: min(hi, max(lo, round(value * 20) / 20))})

    def set_density(self, value):
        value = min(1.35, max(0.65, round(value * 20) / 20))
        if self.state["density"] != value:
            self.state["density"] = self.pending_density = value
            self.paint()
            if self.after_id is None:
                self.after_id = self.root.after(80, self.flush_density)

    def release(self, _event):
        if self.dragging:
            if self.drag_id is not None:
                self.root.after_cancel(self.drag_id)
                self.apply_drag()
            self.dragging = None
            self.flush_density()

    def flush_density(self):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        if self.pending_density is not None:
            self.pipe.send(("density", self.pending_density))
            self.pending_density = None

    def activate(self, action, value=None):
        if action in ("slot", "tab", "scene", "scene2", "scene3", "set_color", "set_color2", "set_color3",
                      "reset_look", "done_color", "help"):
            self.editing = None
        if action == "tab":
            self.tab = value
        elif action == "style":
            self.set_look(style=value)
        elif action == "color":
            self.select_color(value)
        elif action == "custom":
            if self.look()["colors"] and not self.look()["custom"]:
                self.set_look(custom=True)
            else:
                self.select_color(0)
        elif action == "cancel_color":
            self.editing = None
            self.set_look(**self.previous)
        elif action in ("done_color", "slider", "hue", "shade"):
            pass
        elif action == "slot":
            self.slot = value
        elif action == "help":
            self.help = not self.help
        elif action == "hide":
            self.close()
            return
        elif action != "density":
            self.pipe.send((action, value))
            if action == "quit":
                self.close()
                return
        self.paint()

    def key(self, event):
        if event.keysym == "Escape":
            self.activate("cancel_color" if self.editing else "help" if self.help else "hide")
        elif event.keysym in ("question", "F1"):
            self.activate("help")
        elif event.keysym == "Tab":
            items = [r[-1] for r in self.regions]
            step = -1 if event.state & 1 else 1
            old = items.index(self.focus) if self.focus in items else (-1 if step > 0 else 0)
            self.focus = items[(old + step) % len(items)]
            self.paint()
            return "break"
        elif self.focus and self.focus[0] == "slider" and event.keysym in ("Left", "Right"):
            name = self.focus[1]
            self.set_slider(name, self.look()[name] + (-0.05 if event.keysym == "Left" else 0.05))
        elif self.focus == ("density", None) and event.keysym in ("Left", "Right"):
            self.set_density(self.state["density"] + (-0.05 if event.keysym == "Left" else 0.05))
        elif event.keysym in ("Return", "space") and self.focus in [r[-1] for r in self.regions]:
            self.activate(*self.focus)


def _run(pipe, icon_path, palettes, state):
    import tkinter as tk
    from win_desktop import enable_dpi_awareness

    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    try:
        view = SettingsView(root, pipe, icon_path, palettes, state)
        pipe.send(("ready", None))
        view.poll()
        root.after(120, view.live_frame)
        root.mainloop()
        view.stop_live()
    finally:
        pipe.close()
