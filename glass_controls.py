"""Direct2D glass surfaces, vector symbols and keyboard-addressable controls."""
import colorsys
import math

from scene_catalog import LIMITS
from settings_gui import MAX_TRANSPARENCY

RANGES = dict(LIMITS, density=(.65, 1.35), ui_transparency=(0, MAX_TRANSPARENCY))

# Display label, base glass, reflected light, accent, sample highlight.
COLORS = {
    "smoke": ("Дымка", "151619", "585C64", "DFE6EF", "D6D9E1"),
    "polychrome": ("Полихром", "291542", "AF5193", "FFD6E9", "8DF0FA"),
    "estrellist": ("Звёздная пыль", "201549", "7247B3", "B7D9FF", "52DCCE"),
    "endothermic": ("Эндотерм", "0F2148", "2174CB", "97E4FF", "78EDF8"),
    "solaris": ("Солярис", "311335", "C65938", "FFD9A3", "FFD18D"),
    "pearl": ("Перламутр", "F6FAFF", "C0E7FF", "2456B5", "FFFAF1"),
}
WHITE, BLACK = "FFFFFF", "000000"


def hex_color(hsv):
    return "".join(f"{round(255*v):02X}" for v in colorsys.hsv_to_rgb(*hsv))


class Controls:
    def label(self, x, y, message, size=15, weight=400, muted=False, align="left",
              color=None, mono=False, alpha=1):
        return self.d.text(x, y, self.tr(message), color or self.fg, size, weight,
                           align, alpha*((.83 if self.light else .74) if muted else 1), mono)

    def rule(self, y, left=252, right=998):
        self.d.line(left, y, right, y, self.fg, .14)

    def region(self, x, y, w, h, action, value=None):
        ident = (action, value)
        self.regions.append(((x, y, w, h), ident))


    def pane(self, x, y, w, h, r, strength=1, active=False):
        """A subtle vertical reflection bounded by a stronger upper lip."""
        d = self.d
        if self.light:
            fill, edge, top = (.46 if active else .28), .98, .7
            d.box(x, y+2.8, w, h, r, "243C68", .055*strength, 3)
            d.box(x+2, y+2, w-4, h-4, r-2, WHITE, .35*strength, 1)
            d.box(x, y+1.3, w, h, r, "233455", .1*strength, 1.3)
        else:
            fill, edge, top = (.142 if active else .054), (.32 if active else .20), .04
        d.box(x, y, w, h, r, WHITE, fill*strength)
        if active or self.light:
            shine = d.local_gradient(y, h, (0, WHITE, top), (.36, WHITE, .08),
                                     (.68, WHITE, .015), (1, WHITE, .42 if self.light else .09))
            d.box(x+1, y+1, w-2, h-2, r-1, shine, strength)
        rim = d.local_gradient(y, h, (0, WHITE, edge), (.58, WHITE, edge*.27), (1, WHITE, edge*.65))
        d.box(x+.5, y+.5, w-1, h-1, r, rim, strength, 1.5 if self.light else 1)

    def icon(self, name, x, y, size=20, ink=None, alpha=1):
        d, color, s = self.d, ink or self.fg, size/20
        def path(*pairs, weight=1.6):
            for (u, v), (p, q) in zip(pairs, pairs[1:]):
                d.line(x+u*s, y+v*s, x+p*s, y+q*s, color, alpha, weight*s)
        def rect(u, v, w, h, radius, pen=0):
            d.box(x+u*s, y+v*s, w*s, h*s, radius*s, color, alpha, pen*s)
        if name == "scenes":
            for u in (-8, 1.35):
                for v in (-8, 1.35):
                    rect(u, v, 6.6, 6.6, 1.65, 1.45)
        elif name == "look":
            for v, u in ((-5, -2.8), (5, 3)):
                path((-9, v), (u-2.6, v))
                path((u+2.6, v), (9, v))
                rect(u-2.6, v-2.6, 5.2, 5.2, 2.6, 1.55)
        elif name == "screens":
            rect(-9, -7.3, 18, 12.7, 2, 1.55)
            path((0, 5), (0, 8))
            path((-4.5, 8.4), (4.5, 8.4))
        elif name == "keys":
            rect(-9.5, -6.8, 19, 13.6, 2.5, 1.5)
            for v in (-3.3, -.35):
                for u in (-6, -2, 2, 6):
                    rect(u-1, v, 2, 1.5, .35)
            path((-4, 3.9), (4, 3.9))
        elif name == "settings":
            d.dot(x, y, 6.65*s, color, alpha, 1.6*s)
            d.dot(x, y, 2.45*s, color, alpha, 1.6*s)
            for i in range(8):
                a = math.pi*i/4
                u, v = math.cos(a), math.sin(a)
                path((7*u, 7*v), (9.3*u, 9.3*v), weight=2.8)
        elif name == "close":
            path((-6,-6), (6,6))
            path((6,-6), (-6,6))
        elif name == "minimize":
            path((-6.5,0), (6.5,0))
        elif name == "check":
            path((-6.2,0), (-1.5,4.4), (6.7,-4.5), weight=2.3)
        elif name == "pause":
            rect(-6.3,-7.5,4.3,15,1.3)
            rect(2,-7.5,4.3,15,1.3)
        elif name == "play":
            path((-5,-7), (7,0), (-5,7), (-5,-7), weight=2)
        elif name == "chevron":
            path((-2.5,-5), (2.5,0), (-2.5,5))
        elif name == "back":
            path((2.5,-5), (-2.5,0), (2.5,5))
        elif name == "plus":
            path((-6,0), (6,0))
            path((0,-6), (0,6))
        elif name == "trash":
            path((-7,-5), (7,-5))
            path((-5,-3), (-4,7), (4,7), (5,-3))
            path((-2,-7), (2,-7))
            path((-1.5,-1), (-1.5,4))
            path((1.5,-1), (1.5,4))
        elif name == "edit":
            path((-7,3), (4,-8), (8,-4), (-3,7), (-8,8), (-7,3))
            path((2,-6), (6,-2))
        elif name == "reset":
            arc = [(7*math.cos(i*.22), 7*math.sin(i*.22)) for i in range(-11, 12)]
            path(*arc)
            path((-5,-9), (-5,-4), (0,-4))
        elif name == "power":
            arc = [(7.6*math.sin(i*.22), 7.6*math.cos(i*.22)) for i in range(-11, 12)]
            path(*arc)
            path((0,-9), (0,1), weight=2)
        elif name == "down":
            path((-7,6), (7,6))
            path((-5,-3), (0,2), (5,-3))
            path((0,-9), (0,2))

    def button(self, x, y, w, label, action, val=None, icon=None, danger=False, active=False):
        self.region(x, y, w, 40, action, val)
        self.pane(x, y, w, 40, 14, 1, active)
        ink = ("A8253F" if self.light else "FFB4B6") if danger else self.fg
        if icon:
            self.icon(icon, x+22, y+20, 16, ink)
        self.label(x+w/2+(10 if icon else 0), y+19, label, 14, 600, align="center", color=ink)

    def segments(self, x, y, w, choices, action, current):
        width = (w-6)/len(choices)
        for i, (key, name) in enumerate(choices):
            chosen = key == current
            left = x+3+i*width
            self.region(left, y+2, width, 36, action, key)
            if chosen:
                self.tracks.append((action, x, y, w, len(choices), i))
            self.label(left+width/2, y+19, name, 14, 600 if chosen else 500, not chosen, "center")

    def selection(self, key, target):
        pos = self.spring(key, target, 18.5, .76)
        return pos, min(1, abs(self.velocities[key])*.055)

    def draw_tracks(self):
        # Move the glass under the cached labels. Hit regions never move.
        d = self.d
        for action, x, y, w, count, target in self.tracks:
            d.box(x, y, w, 40, 15, "243D5B" if self.light else BLACK, .11 if self.light else .22)
            d.box(x+.5, y+.5, w-1, 39, 15, self.fg, .09, 1)
            pos, speed = self.selection(("segment", action), target)
            width = (w-6)/count
            left = x+3+min(count-1, max(0, pos))*width
            spread = 1.6*speed
            self.pane(left-spread, y+3, width+2*spread, 34, 12, 1, True)

    def slider(self, y, label, name, value, disabled=False):
        d = self.d
        x, w = 494, 406
        low, high = RANGES[name]
        pos = x+w*(value-low)/(high-low)
        if not disabled:
            self.region(x, y-18, w, 36, name)
            self.knobs[name] = pos, y
        alpha = .46 if disabled else 1
        self.label(252, y-1, label, 16, 500, alpha=alpha)
        d.box(x, y-2.5, w, 5, 2.5, self.fg, .19*alpha)
        if pos > x:
            d.box(x, y-2.5, pos-x, 5, 2.5, self.accent, alpha*.92)
        if disabled:
            d.dot(pos, y, 9, WHITE, alpha)
        text = f"{value:.0%}" if name in ("brightness", "ui_transparency") else f"{value:.2f}×"
        self.label(998, y, text, 16, 500, align="right", mono=True, alpha=alpha)

    def toggle(self, y, label, action, enabled, hint=None):
        self.region(248, y-23, 754, 46, action)
        self.switches.append((y, action, enabled))
        self.label(252, y-10 if hint else y-1, label, 16, 500)
        if hint:
            self.label(252, y+13, hint, 13, muted=True)

    def switch(self, y, action, enabled):
        d = self.d
        t = self.tween(("hover", action), float(self.hover == (action, None)))
        v = self.spring(("toggle", action), float(enabled), 23, .69)
        swelling = self.spring(("swell", action), float(self.pressed == (action, None) or
                               .05 < v < .95), 26, .63)
        radius = 10+3.4*swelling
        x = 950
        d.box(x, y-13, 48, 26, 13, self.fg, .18+t*.09)
        d.box(x, y-13, 48, 26, 13, self.accent, v*.95)
        d.box(x+.5, y-12.5, 47, 25, 12.5, WHITE, .33, 1)
        cx = x+13+22*v
        if swelling > .01:
            self.switch_lens = (cx, y, radius, swelling)
        d.dot(cx, y+1, radius+.5, BLACK, .15)
        d.dot(cx, y, radius, WHITE, 1-.34*swelling)
        d.dot(cx, y, radius, WHITE, .72, 1)
        if not self.light:
            d.dot(cx, y, radius, self.base, v*(.95-.4*swelling))
