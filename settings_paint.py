"""Layout of the five settings pages, in device-independent pixels."""
from __future__ import annotations

import time

import frame_rates
from hotkeys import CONTROLS
from glass_controls import BLACK, WHITE, COLORS, Controls, hex_color
from scene_catalog import CATALOG, INTERVALS, STYLES, SWATCHES
from settings_gui import HEIGHT, WIDTH, THEMES

PAGES = {
    "scenes": "Сцены", "look": "Вид сцены", "screens": "Экраны",
    "keys": "Хоткеи", "settings": "Настройки",
}
NAMES = {key: name for key, name, _, _ in CATALOG}
MODES = (("dual_sync", "Синхронно"), ("span", "Панорама"),
         ("independent", "Разные"), ("primary_only", "Главный"))
GALLERY = ("blackhole", "kronos", "abyssal", "skyline", "genesis", "crimson",
           "ferro", "waves", "rift", "hyperdrive")
PALETTES = {
    "abyssal": ("Кармин", "Янтарь", "Арктика", "Ультрафиолет", "Монохром"),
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


def rate_label(rates, separator, unit=""):
    if len(rates) > 4:
        low, high = min(rates), max(rates)
        return f"{low}–{high}{unit}" if low != high else f"{low}{unit}"
    return separator.join(f"{rate}{unit}" for rate in rates)


class Paint(Controls):
    def paint(self, canvas):
        self.now = now = time.perf_counter()
        self.dt = max(.004, min(.025, now-self.last_paint))
        self.last_paint = now
        self.dirty = self.animating = False
        theme = self.state["ui_theme"]
        _, self.base, tint, self.accent, _ = COLORS[theme]
        self.light = theme == "pearl"
        self.fg = "0B1830" if self.light else "F7F8FE"
        self.motion = self.state["ui_animations"]

        # Layout and typography only change on input. Keep one device-local layer
        # for those, with preview, navigation, switches and hover on the live target.
        # Palette lists are replaced on edit. Keep a reference instead of
        # formatting every saved color on each frame of a 200 Hz transition.
        layout = self.state.copy()
        palettes = layout.pop("saved_colors")
        signature = (self.page, self.slot, self.editing, self.channel, self.hsv, self.hex_input,
                     self.library, self.color_page, self.original_pair, self.confirm_delete,
                     self.recording, self.shortcut_error, self.glass, palettes, repr(layout))
        if canvas.signature != signature or canvas.bounds is not None:
            self.d = layer = canvas.content()
            layer.bounds = canvas.bounds
            self.regions.clear()
            self.switches, self.knobs, self.tracks = [], {}, []
            layer.begin()
            self.sidebar()
            self.caption()
            if self.page in ("scenes", "look"):
                self.display_picker()
            getattr(self, "page_"+self.page)()
            layer.end()
            canvas.signature = signature

        self.d = d = canvas
        d.begin()
        if not self.gpu:
            self.surface(tint)
        else:
            d.box(0, 0, 218, HEIGHT, 0, WHITE if self.light else tint, .18 if self.light else .095)
            d.line(218, 0, 218, HEIGHT, self.fg, .18)
        pos, self.nav_speed = self.selection("page", list(PAGES).index(self.page))
        self.nav_y = 131.5+pos*55
        self.specular = self.tween("glint", float(self.inside and self.motion))
        self.press_amount = self.spring("pressed", float(self.motion and (bool(self.pressed) or now < self.press_until)), 29, .59)
        spread = self.nav_speed*2.7
        self.pane(15-spread, self.nav_y-22.5-spread, 188+spread*2, 45+spread*2, 17+spread, 1.07, True)
        t = min(1, max(0, (now-self.page_start)/.21)) if self.motion else 1
        ease = (1-t)**3
        offset, opacity = 10*ease, 1-.73*ease
        d.shift(offset, opacity)
        self.draw_tracks()
        d.shift()
        if t < 1:
            self.animating = True
            d.composite(0, 0, 221, HEIGHT)
            d.composite(221, 0, WIDTH, 90)
            d.composite(221, 90, WIDTH, HEIGHT, offset, opacity)
        else:
            d.composite(0, 0, WIDTH, HEIGHT)
        self.preview()
        d.shift(offset, opacity)
        self.switch_lens = self.lens = (0, 0, 0, 0)
        for name, (x, y) in self.knobs.items():
            swell = self.spring(("lens", name), float(self.dragging == (name, None)), 26, .58)
            r = 9+8*swell
            if swell > .01:
                self.lens = (x, y, r, swell)
            d.dot(x, y+1, r+1, BLACK, .17)
            d.dot(x, y, r, WHITE, 1-.82*swell)
            d.dot(x, y, r, "366099" if self.light else WHITE, .31+.43*swell, 1.3)
            if swell > .01:
                d.dot(x, y, r-2, WHITE, .45*swell, 1)
        for args in self.switches:
            self.switch(*args)
        d.shift()
        self.highlights()
        if self.focus and (rect := self.bounds(self.focus)):
            x, y, w, h = rect
            d.box(x-2, y-2, w+4, h+4, min(13, h/2), self.accent, .88, 1.5)
        d.end()

    def highlights(self):
        if self.hover:
            self.highlights_active.add(self.hover)
        for ident in tuple(self.highlights_active):
            rect = self.bounds(ident)
            t = self.tween(("hot", ident), int(ident == self.hover))
            if not t or not rect:
                self.highlights_active.discard(ident)
                continue
            action, key = ident
            x, y, w, h = rect
            if action in self.knobs:
                self.d.dot(*self.knobs[action], 15, self.accent, .17*t)
            elif action == "preset":
                self.d.dot(x+w/2, y+h/2, 18.5, self.fg, .65*t, 1.5)
            elif action == "ui_theme":
                self.d.dot(x+w/2, y+40, 28, self.fg, .65*t, 1.5)
            elif action == "show_look":
                self.d.box(21, 508, 176, 100, 13, self.fg, .57*t, 1.3)
            elif action == "select":
                self.d.box(x, y, w, h-36, 14, WHITE, .085*t)
                self.d.box(x, y, w, h-36, 14, WHITE, .5*t, 1)
            elif action not in ("hue", "shade") and not any(row[1] == action for row in self.switches):
                danger = action == "quit" or ident == ("hide", "caption")
                color = "EF5055" if danger else self.fg
                self.d.box(x, y, w, h, 14, color, t*(.25 if danger else .075))

    def surface(self, tint):
        d, w, h = self.d, WIDTH, HEIGHT
        d.box(0, 0, w, h, 21, self.base)
        d.box(0, 0, w, h, 21, d.gradient(
            120, 0, 530, h, (0, tint, .26), (.55, tint, .018), (1, tint, .13)))
        # Clip the rail at a straight divider while following the outer silhouette.
        rail = WHITE if self.light else tint
        d.clip(0, 0, 218, h)
        d.box(0, 0, w, h, 21, rail, .25 if self.light else .085)
        d.unclip()
        d.line(218, 1, 218, h-1, self.fg, .15)
        if self.light:
            # Wide blue and violet caustics with a fine opposing rim.
            film = d.gradient(5, 12, w*.95, h*.8, (0, WHITE, .48), (.29, "A1E2FF", .19),
                              (.5, WHITE, .02), (.84, "D9B8FF", .20), (1, WHITE, .34))
            d.box(0, 0, w, h, 21, film)
            d.box(3.5, 3.5, w-7, h-7, 18, "B4C8DB", .3, 4)
            d.box(5, 5, w-10, h-10, 17, WHITE, .32, 1.3)
        rim = d.gradient(28, 0, w*.8, h, (0, WHITE, .92), (.25, WHITE, .24),
                         (.64, WHITE, .11), (.98, WHITE, .8))
        d.box(1.3, 1.3, w-2.6, h-2.6, 20, rim, 1 if self.light else .50, 2.4 if self.light else 1.3)
        if self.light:
            gloss = d.gradient(0, 0, w, 0, (0, WHITE, .94), (.23, WHITE, .16),
                               (.58, WHITE, .74), (.85, WHITE, .07), (1, WHITE, .96))
            d.box(2.4, 2.4, w-4.8, h-4.8, 19, gloss, .93, 1.1)

    def caption(self):
        d = self.d
        self.label(252, 47, PAGES[self.page], 29, 650)
        self.rule(85)
        for x, name in ((935, "minimize"), (984, "close")):
            action = name if name == "minimize" else "hide"
            self.region(x-21, 27, 42, 38, action, "caption")
            self.icon(name, x, 46, 18)

    def sidebar(self):
        d = self.d
        # Striped aperture mark, drawn at native resolution.
        for i, height in enumerate((8, 17, 25, 31, 25, 17, 8)):
            x = 23+i*4.4
            top = 46-height/2
            if 2 <= i <= 4:
                d.box(x, top, 3, height/2-3.7, 1.5, self.fg)
                d.box(x, 49.7, 3, height/2-3.7, 1.5, self.fg)
            else:
                d.box(x, top, 3, height, 1.5, self.fg)
        self.label(63, 45, "ASCII Desktop", 19, 700)
        self.rule(85, 22, 196)
        index = list(PAGES).index(self.page)
        for i, (name, label) in enumerate(PAGES.items()):
            top = 109+i*55
            self.region(15, top, 188, 45, "page", name)
            self.icon(name, 42, top+22, 20, alpha=1 if i == index else .84)
            self.label(66, top+21.5, label, 16, 600 if i == index else 500,
                       alpha=1 if i == index else .88)

        scene = self.scene()
        # The live monitor stays in view while adjusting any control.
        if self.page != "look":
            self.region(21, 510, 176, 145, "show_look")
        self.label(22, 483, "На паузе" if self.state["paused"] else "Сейчас на экране", 13, 500, True)
        self.label(22, 633, NAMES[scene], 15, 600)
        if self.page != "look":
            self.icon("chevron", 187, 634, 16, alpha=.76)

    def preview(self):
        scene, d = self.scene(), self.d
        d.box(21, 508, 176, 100, 13, BLACK)
        key = (scene, self.index(scene))
        if not self.gpu and key in self.tiles:
            d.image(key, self.tiles[key], 21, 508, 176, 100, 13)
        d.box(21, 508, 176, 100, 13, self.fg, .16, 1)

    def display_picker(self):
        slots = self.slot_count()
        if slots > 1:
            # The renderer shares scene3 across the third and further outputs.
            entries = [(i, self.tr("Экран {n}").format(n=i+1)) for i in range(slots)]
            if len(self.state["monitors"]) > slots:
                entries[-1] = (slots-1, entries[-1][1]+"+")
            self.segments(252, 103, slots*120, entries, "slot", self.slot)
        else:
            self.icon("screens", 264, 123, 21)
            self.label(289, 122, "Главный экран", 15, 600)
        if self.page == "scenes":
            paused = self.state["paused"]
            self.button(842, 103, 156, "Продолжить" if paused else "Пауза", "toggle_pause",
                        icon="play" if paused else "pause")
            if self.slot and self.state["monitor_mode"] != "independent":
                self.label(824, 122, "Включится режим «Разные»", 13, 400, True, "right")
        else:
            self.label(998, 122, NAMES[self.scene()], 17, 600, align="right")

    def page_scenes(self):
        d = self.d
        for i, key in enumerate(GALLERY):
            if i < 2:
                x, y, w, h = 252+381*i, 166, 365, 153
            else:
                x = 252+190.5*((i-2) % 4)
                y, w, h = 374+153*((i-2)//4), 174.5, 98
            self.region(x, y, w, h+36, "select", key)
            selected = key == self.scene()
            tile = (key, self.index(key))
            d.box(x, y+2, w, h, 14, BLACK, .32)
            d.box(x, y, w, h, 14, BLACK)
            if self.gpu and self.state["looks"].get(key, {}).get("custom"):
                d.draw_image(("custom", key), x, y, w, h, 14)
            elif tile in self.tiles:
                d.image(tile, self.tiles[tile], x, y, w, h, 14)
            d.box(x, y, w, h, 14, WHITE, .19, 1)
            if selected:
                d.box(x-2, y-2, w+4, h+4, 16, self.accent, 1, 2)
                d.dot(x+w-21, y+21, 11, self.accent)
                self.icon("check", x+w-21, y+21, 16, self.base)
            self.label(x+2, y+h+19, NAMES[key], 15, 600 if selected else 500)
            binding = self.state["hotkeys"][key]
            if self.state["hotkeys_enabled"] and binding and key not in self.state["hotkey_conflicts"]:
                # The narrow tiles have space for a single physical key.
                name = binding.split("+")[-1]
                if 0 < len(name) <= 3:
                    self.label(x+w-3, y+h+19, name, 14, 500, True, "right", mono=True)

    def page_look(self):
        d, key, look = self.d, self.scene(), self.look()
        idx = self.index(key)
        self.label(252, 182, "Палитра", 16, 600)
        self.label(252, 205, "Свои цвета" if look["custom"] else PALETTES[key][idx], 14, muted=True)
        for i, (base, accent) in enumerate(SWATCHES[key]):
            x = 433+i*50
            self.region(x-23, 170, 46, 46, "preset", i)
            g = d.gradient(x-11, 180, 22, 25, (0, accent, 1), (.61, base, 1), (1, base, 1))
            d.dot(x, 193, 16, g)
            d.dot(x, 193, 16, self.fg, .26, 1)
            if not look["custom"] and idx == i:
                d.dot(x, 193, 20, self.fg, 1, 1.6)
        count = len(self.saved())
        self.button(672, 173, 98, self.tr("Мои · {n}").format(n=count if count < 100 else "99+"),
                    "library", active=self.library)
        if not self.editing:
            self.region(781, 173, 217, 40, "color", 0)
        self.pane(781, 173, 217, 40, 14, 1, look["custom"])
        for i, color in enumerate(self.pair()):
            d.dot(805+14*i, 193, 10, color)
            d.dot(805+14*i, 193, 10, WHITE, .6, 1)
        self.label(901, 192, "Изменить цвета", 14, 600, align="center")
        self.icon("edit", 976, 193, 15)
        self.rule(232)
        if self.editing:
            self.picker()
            return
        if self.library:
            self.palette_library()
            return
        for i, (name, label) in enumerate((("speed", "Скорость"), ("zoom", "Масштаб"),
                                           ("brightness", "Яркость"), ("density", "Плотность ASCII"))):
            self.slider(268+i*52, label, name, self.state[name] if name == "density" else look[name])
        self.rule(461)
        self.label(252, 502, "Стиль символов", 16, 500)
        self.segments(494, 483, 504, STYLES, "style", look["style"])
        if key == "abyssal":
            self.label(252, 560, "Зрачки", 16, 500)
            self.segments(494, 541, 504, [(0, "Авто"), (1, "Круг"), (2, "Щель")],
                          "pupil_mode", self.state["pupil_mode"])
        self.rule(599)
        self.label(252, 634, "Плотность общая для всех сцен", 14, muted=True)
        self.button(810, 615, 188, "Сбросить вид", "reset_look", key, "reset")

    def palette_library(self):
        rows = self.saved()
        self.label(252, 268, "Мои расцветки", 17, 600)
        self.button(822, 248, 176, "Новая расцветка", "edit_pair", icon="plus", active=True)
        start = self.color_page*5
        if not rows:
            self.label(625, 425, "Здесь появятся сохранённые пары цветов", 16, 500, True, "center")
        for i, pair in enumerate(rows[start:start+5], start):
            y = 325+(i-start)*61
            active = self.look()["custom"] and self.pair() == pair
            self.region(252, y-25, 532, 50, "select_pair", i)
            self.pane(252, y-25, 532, 50, 15, active=active)
            gradient = self.d.gradient(269, y, 150, 0, (0, pair[0], 1), (1, pair[1], 1))
            self.d.box(267, y-14, 156, 28, 10, gradient)
            self.d.box(267, y-14, 156, 28, 10, self.fg, .29, 1)
            for j, code in enumerate(pair):
                x = 451+j*134
                self.d.dot(x, y, 8, code)
                self.d.dot(x, y, 8, WHITE, .5, 1)
                self.label(x+17, y-1, "#"+code, 15, 500, mono=True)
            if active:
                self.icon("check", 755, y, 18, self.fg)
            self.region(797, y-20, 52, 40, "edit_pair", i)
            self.pane(797, y-20, 52, 40, 13)
            self.icon("edit", 823, y, 17)
            if self.confirm_delete == pair:
                self.button(861, y-20, 137, "Удалить?", "delete_pair", i, danger=True)
            else:
                self.button(861, y-20, 137, "Удалить", "delete_pair", i, "trash")
        self.rule(604)
        self.button(252, 618, 195, "К виду сцены", "library", icon="back")
        if len(rows) > 5:
            self.label(902, 637, f"{self.color_page+1} / {(len(rows)+4)//5}", 14, 500, align="center")
            for step, x, icon in ((-1, 807, "back"), (1, 957, "chevron")):
                if 0 <= start+5*step < len(rows):
                    self.region(x, 618, 41, 40, "color_page", self.color_page+step)
                    self.pane(x, 618, 41, 40, 13)
                    self.icon(icon, x+20, 638, 16)

    def picker(self):
        d = self.d
        for i, name in enumerate(("Основной", "Акцент")):
            x = 252+i*178
            self.region(x, 249, 166, 40, "color", i)
            self.pane(x, 249, 166, 40, 14, 1, i == self.channel)
            d.dot(x+23, 269, 10, self.pair()[i])
            d.dot(x+23, 269, 10, WHITE, .7, 1)
            self.label(x+46, 268, name, 15, 600)
        self.label(831, 268, "HEX", 14, muted=True, align="right", mono=True)
        self.region(847, 249, 151, 40, "hex")
        self.pane(847, 249, 151, 40, 14, active=self.hex_input is not None)
        text = self.pair()[self.channel] if self.hex_input is None else self.hex_input.ljust(6, "_")
        self.label(922, 269, "#"+text, 17, 500, align="center", mono=True)
        x, y, w, h = 252, 309, 746, 210
        hue, sat, val = self.hsv
        self.region(x, y, w, h, "shade")
        # Geometry stays fixed during a drag. Only the solid hue changes.
        d.box(x, y, w, h, 15, hex_color((hue, 1, 1)))
        d.box(x, y, w, h, 15, d.gradient(x, y, w, 0, (0, WHITE, 1), (1, WHITE, 0)))
        d.box(x, y, w, h, 15, d.gradient(x, y, 0, h, (0, BLACK, 0), (1, BLACK, 1)))
        self.region(x, 532, w, 40, "hue")
        spectrum = [(i/6, hex_color((i/6, 1, 1)), 1) for i in range(7)]
        d.box(x, 544, w, 16, 8, d.gradient(x, 544, w, 0, *spectrum))
        for cx, cy in ((x+sat*w, y+(1-val)*h), (x+hue*w, 552)):
            d.dot(cx, cy, 10, BLACK, .6, 3)
            d.dot(cx, cy, 9, WHITE, 1, 2.5)
        self.label(252, 597, "Введите HEX или вставьте цвет через Ctrl + V", 14, muted=True)
        self.button(252, 614, 138, "Отменить", "cancel_color")
        if self.original_pair:
            self.button(588, 614, 226, "Сохранить как новую", "copy_color", icon="plus")
        saving = self.library or (self.look()["custom"] and self.pair() not in self.saved())
        self.button(826, 614, 172, "Сохранить" if saving else "Готово",
                    "done_color", icon="check", active=True)

    def page_screens(self):
        s = self.state
        self.label(252, 125, "Режим мониторов", 17, 600)
        hz = self.tr("Гц")
        monitors = sorted(s["monitors"], key=lambda m: not m[0])
        self.label(998, 125, rate_label([m[1] for m in monitors], "   /   ", " "+hz), 14, 500,
                   True, "right", mono=True)
        self.segments(252, 153, 746, MODES, "monitor_mode", s["monitor_mode"])
        desc = {
            "dual_sync": "Одна сцена на всех экранах с общим движением курсора",
            "span": "Единая панорама на весь рабочий стол",
            "independent": "Выберите обои для каждого экрана в разделе «Сцены»",
            "primary_only": "Обои работают только на главном экране",
        }
        self.label(252, 218, desc[s["monitor_mode"]] if len(monitors) > 1 else
                   "Подключён один экран", 14, muted=True)
        self.rule(251)
        self.label(252, 294, "Частота кадров", 16, 500)
        rates = frame_rates.display_rates(monitors, s["monitor_mode"])
        ceiling = max(rates)
        mode = frame_rates.selected(s["fps_mode"], ceiling)
        buttons = [(key, "Авто-Эко" if key == "auto" else
                    f"{ceiling if key == 'native' else key} FPS") for key in frame_rates.options(ceiling)]
        self.segments(494, 275, 504, buttons, "fps_mode", mode)
        if mode == "auto":
            info = self.tr("До {active} FPS  /  {idle} в покое").format(
                active=s["auto_active"], idle=s["auto_idle"])
        elif s["battery_limit"] and ceiling > 30:
            info = "Экономия энергии от батареи ограничивает частоту до 30 FPS"
        elif mode == "native":
            info = self.tr("По частоте экрана · {rates} FPS даже в покое").format(
                rates=rate_label(rates, " / "))
        else:
            info = "Фиксированная частота"
        self.label(494, 339, info, 14, muted=True)
        self.rule(372)
        self.toggle(414, "Автопауза под окнами и играми", "toggle_autopause", s["auto_pause"])
        self.toggle(480, "Экономия энергии от батареи", "toggle_battery_eco", s["battery_eco"])
        self.rule(523)
        self.label(252, 573, "Автосмена сцен", 16, 500)
        unit = self.tr("мин")
        options = [(m, f"{m} {unit}" if m else "Выкл.") for m in INTERVALS]
        self.segments(494, 554, 504, options, "interval", s["interval"])
        self.label(252, 618, "Плавный переход", 14, muted=True)

    def keycap(self, x, y, key):
        w = 27 if len(key) == 1 else max(45, len(key)*9+14)
        self.pane(x-w, y-14, w, 28, 8)
        self.label(x-w/2, y, key, 14, 500, align="center", mono=True)
        return x-w-5

    def binding(self, x, right, y, action, label):
        current = self.recording == action
        shortcut = self.state["hotkeys"][action]
        enabled = self.state["hotkeys_enabled"]
        self.region(x-6, y-19, right-x+10, 38, "bind", action)
        self.label(x, y-1, label, 14, 500, not enabled)
        if current:
            self.region(right-32, y-16, 32, 32, "clear_binding")
            self.pane(right-32, y-16, 32, 32, 10)
            self.icon("close", right-16, y, 15)
            right -= 40
        text = self.tr("Нажмите…") if current else shortcut or self.tr("Не задано")
        width = max(76, len(text)*8+21)
        self.pane(right-width, y-15, width, 30, 10, active=current)
        self.label(right-width/2, y-1, text, 13, 600 if current else 500,
                   (not enabled or not shortcut) and not current, "center", mono=not current and bool(shortcut))
        if current:
            self.d.box(right-width, y-15, width, 30, 10, self.accent, .85, 1.4)
        elif enabled and action in self.state["hotkey_conflicts"]:
            self.d.box(right-width, y-15, width, 30, 10, "EA5267", .95, 1.6)

    def page_keys(self):
        self.toggle(122, "Глобальные хоткеи", "hotkeys_enabled", self.state["hotkeys_enabled"])
        self.button(701, 102, 222, "По умолчанию", "reset_keys", icon="reset")
        self.rule(155)
        self.label(252, 181, "Сцены", 16, 600)
        self.label(646, 181, "Управление", 16, 600)
        for i, (key, label, _, _) in enumerate(CATALOG):
            y = 220+i*42
            self.binding(252, 602, y, key, label)
            if i != 9:
                self.rule(y+21, 252, 602)
        for i, (action, label, _) in enumerate(CONTROLS):
            y = 220+i*42
            self.binding(646, 998, y, action, label)
            if i != 4:
                self.rule(y+21, 646, 998)
        self.label(646, 430, "В окне настроек", 16, 600)
        for i, (name, key) in enumerate((("Следующий элемент", "Tab"), ("Применить", "Enter"),
                                         ("Скрыть в трей", "Esc"), ("Хоткеи", "F1"))):
            y = 472+i*42
            self.label(646, y-1, name, 14)
            self.keycap(998, y, key)
            if i != 3:
                self.rule(y+21, 646, 998)
        self.rule(624)
        if self.recording:
            info = self.shortcut_error or "Нажмите сочетание · Del — очистить · Esc — отменить"
        elif self.state["hotkeys_enabled"] and self.state["hotkey_conflicts"]:
            info = "Выделенные сочетания заняты. Нажмите на команду, чтобы выбрать другое."
        else:
            info = "Нажмите на команду, чтобы изменить сочетание"
        self.label(252, 649, info, 14, 500, not self.recording)

    def page_settings(self):
        d, s = self.d, self.state
        self.label(252, 119, "Тема оформления", 17, 600)
        for i, key in enumerate(THEMES):
            name, base, middle, _, highlight = COLORS[key]
            x, y = 312+i*125, 181
            selected = key == s["ui_theme"]
            self.region(x-59, 141, 118, 103, "ui_theme", key)
            lens = d.gradient(x-14, y-27, 24, 56, (0, WHITE, 1), (.21, highlight, 1),
                              (.52, middle, 1), (.87, base, 1), (1, highlight, 1))
            if key == "polychrome":
                lens = d.gradient(x-22, y-15, 40, 35, (0, "FFF6B3", 1), (.24, "8BF6CD", 1),
                                  (.47, "6287FF", 1), (.73, "B360D4", 1), (1, "FF997E", 1))
            if key == "pearl":
                lens = d.gradient(x-19, y-21, 36, 42, (0, WHITE, 1), (.25, "A1ECEC", 1),
                                  (.48, "FFFBF2", 1), (.68, "FFD8E9", 1), (.88, "ABA6F1", 1),
                                  (1, "E4FCFF", 1))
            radius = 25
            d.dot(x, y+1, radius+1, BLACK, .16)
            d.dot(x, y, radius, lens)
            d.dot(x, y, radius-.5, WHITE, .47, 1)
            if selected:
                d.dot(x, y, 30.5, self.fg, .89, 1.7)
                self.icon("check", x, y, 21, "12234A" if key == "pearl" else WHITE)
            self.label(x, 229, name, 13 if key == "estrellist" else 14, 600 if selected else 500, not selected, "center")
        self.rule(259)
        fallback = s["ui_glass"] and not self.glass
        self.toggle(302, "Стеклянный эффект", "ui_glass", s["ui_glass"],
                    "Прозрачность недоступна в Windows" if fallback else None)
        self.slider(361, "Прозрачность окна", "ui_transparency", s["ui_transparency"], not self.glass)
        self.toggle(421, "Плавные анимации", "ui_animations", s["ui_animations"])
        self.rule(462)
        self.label(252, 503, "Язык интерфейса", 16, 500)
        self.segments(753, 484, 245, [("en", "EN"), ("ru", "RU")], "language", s["language"])
        self.toggle(561, "Запуск с Windows", "toggle_autostart", s["autostart"])
        self.rule(599)
        self.button(252, 618, 188, "Скрыть в трей", "hide", icon="down")
        self.button(844, 618, 154, "Выход", "quit", icon="power", danger=True)
