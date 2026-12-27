"""Native UI regression checks. No user profile, registry or global input changes."""
import ctypes as c
from itertools import combinations
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop_wallpaper as host
import glass_window as win
from scene_catalog import DEFAULT_LOOK, LIGHTS, normalize_look, SWATCHES
from settings_gui import HEIGHT, MAX_TRANSPARENCY, THEMES, UI_DEFAULTS, WIDTH, normalize_ui
from settings_paint import GALLERY, PAGES
from settings_view import SettingsView
from render_check import Readback, _release


def preferences():
    for value in (None, {}, [], False, "dark", 12, float("nan")):
        assert normalize_ui({"ui_transparency": value, "ui_theme": value}) == UI_DEFAULTS
    assert THEMES == ("smoke", "polychrome", "estrellist", "endothermic", "solaris", "pearl")
    for old in ("jade", "rose", "nebula", "amber"):
        assert normalize_ui({"ui_theme": old})["ui_theme"] in THEMES[1:-1]
    assert normalize_ui({"ui_theme": "liquid"})["ui_theme"] == "pearl"
    assert normalize_ui({"ui_opacity": .4})["ui_transparency"] == MAX_TRANSPARENCY
    assert normalize_ui({"ui_opacity": 1})["ui_transparency"] == 0
    assert normalize_look({"custom": True, "colors": ["000000"]*2})["custom"]
    assert normalize_look({"custom": True, "colors": ["000000", "ABCDEF"]})["custom"]


def clipboard():
    # Exercise CF_UNICODETEXT padding and bounds without touching the actual clipboard.
    data = c.create_unicode_buffer("#10A2FF", 256)
    with patch.object(win, "user") as user, patch.object(win, "kernel") as kernel:
        user.GetClipboardData.return_value = 10
        kernel.GlobalLock.return_value = c.addressof(data)
        kernel.GlobalSize.return_value = c.sizeof(data)
        assert win.read_hex(None) == "10A2FF"
        # A malformed clipboard item ends before the terminator.
        kernel.GlobalSize.return_value = 4 * c.sizeof(c.c_wchar)
        assert win.read_hex(None) == "10A"
        assert user.CloseClipboard.call_count == kernel.GlobalUnlock.call_count == 2
    print("Padded and truncated HEX clipboard data OK")


def picker(app):
    class Pipe:
        pending = None

        def send(self, command):
            if command[0] != "ready":
                app._post(*command)
                app._handle_commands()

        def poll(self):
            return self.pending is not None

        def recv(self):
            state, self.pending = self.pending, None
            return "state", state

    pipe = Pipe()
    view = SettingsView(pipe, app.gui.icon_path, app.gui.snapshot())
    view.activate("page", "look")
    for key, presets in host.SCENE_PRESETS.items():
        app._post("scene", key)
        app._post("look", (key, dict(DEFAULT_LOOK, custom=True, colors=["000000"]*2), view.revision))
        app._handle_commands()
        view.state = app.gui.snapshot()
        for i, primary in enumerate(presets):
            pipe.pending = app.gui.snapshot()  # delayed echo of the previous look
            view.activate("preset", i)
            view.activate("color", 0)
            view.poll()
            fill = (1, .98, .94) if key == "blackhole" else LIGHTS[key][i][1]
            pair = ["".join(f"{round(c*255):02X}" for c in color) for color in (primary, fill)]
            assert view.editing == key and view.pair() == pair, (key, i, view.pair())
            view.activate("done_color")
            assert not app.cfg["looks"][key]["custom"]
            view.activate("color", 1)
            view.paste("1055AA")
            pipe.pending = app.gui.snapshot()
            view.activate("color", 0)
            view.paste("AABBCC")
            view.poll()
            assert view.pair() == ["AABBCC", "1055AA"]
            view.activate("done_color")
            view.activate("color", 1)
            assert view.pair() == ["AABBCC", "1055AA"]
            view.paste("000000")
            view.activate("cancel_color")
            assert app.cfg["looks"][key]["colors"] == ["AABBCC", "1055AA"]
    view.activate("color", 1)
    app._post("next_color")
    app._handle_commands()
    pipe.pending = app.gui.snapshot()
    view.poll()
    assert not view.editing and not view.look()["custom"]
    print("Picker mirrors all presets, ignores stale replies and preserves the other channel")


def verify_text(boxes):
    for text, x, y, w, h in boxes:
        assert x >= 0 and y >= 0 and x+w < WIDTH and y+h < HEIGHT, (text, x, y, w, h)
    for a, b in combinations(boxes, 2):
        _, x, y, w, h = a
        _, u, v, p, q = b
        # Ignore adjacent font leading. Distinct strings should not overlap.
        if min(y+h, v+q)-max(y, v) > 4:
            assert min(x+w, u+p) <= max(x, u), (a, b)


def gallery(app):
    """Verify displayed pixels, including nonselected cards and the cached brush."""
    state = app.gui.snapshot()
    state.update(ui_animations=False, paused=True, looks={})
    view = SettingsView(None, app.gui.icon_path, state)
    window = win.Window(view, app.gui.icon_path, hidden=True)
    composer = window.composer
    reader = Readback(composer.d3d, None, window.width, window.height, fmt=87)
    try:
        def capture():
            window.draw()
            return reader.capture(composer.overlay[0])

        preset = capture()
        for color, channel in (("FF2040", 2), ("20E0FF", 0)):  # BGRA
            state["looks"] = {key: dict(DEFAULT_LOOK, custom=True, colors=[color, color])
                              for key in GALLERY}
            frame = capture()
            for key in GALLERY:
                x, y, w, h = view.bounds(("select", key))
                left, top, right, bottom = (round(n*window.scale) for n in
                                            (x+8, y+8, x+w-36, y+h-44))
                tile = frame[top:bottom, left:right]
                assert tile[:, :, channel].sum() > tile[:, :, 2-channel].sum(), key
            with patch.object(composer.preview.mgr, "get", side_effect=AssertionError("cache miss")):
                assert (capture() == frame).all()
        state["looks"] = {}
        assert (capture() == preset).all()
        print("Custom gallery colors, GPU cache reuse and preset restoration OK")
    finally:
        _release(reader.tex)
        window.close()
        view.close()


def motion(app):
    state = app.gui.snapshot()
    state.update(monitors=[(True, 200), (False, 60)], ui_theme="polychrome",
                 scene="abyssal", monitor_mode="dual_sync", language="ru")
    view = SettingsView(Mock(), app.gui.icon_path, state)
    window = win.Window(view, app.gui.icon_path, hidden=True)
    composer = window.composer
    reader = Readback(composer.d3d, None, window.width, window.height, fmt=87)
    try:
        for page, action, first, last in (
                ("scenes", "slot", 0, 1), ("look", "slot", 0, 1),
                ("look", "style", "ascii", "code"), ("look", "pupil_mode", 0, 2),
                ("screens", "monitor_mode", "dual_sync", "primary_only"),
                ("screens", "fps_mode", "auto", "30"), ("screens", "interval", 0, 60),
                ("settings", "language", "en", "ru")):
            view.page = page
            key = "segment", action
            state["ui_animations"] = False
            view.activate(action, first)
            window.draw()
            assert view.tweens[key] == 0 and view.velocities[key] == 0
            state["ui_animations"] = True
            left, top, width, height = view.bounds((action, last))
            view.press(left+width/2, top+height/2)
            assert view.pressed is None
            view.release()
            window.draw()
            target = next(row[-1] for row in view.tracks if row[0] == action)
            assert 0 < view.tweens[key] < target and view.animating
            with patch.object(view, "sidebar", side_effect=AssertionError("layout rebuilt")):
                for _ in range(5):
                    view.last_paint = time.perf_counter()-.016
                    window.draw()
            view.activate(action, first)
            window.draw()
            assert 0 < view.tweens[key] < target
            state["ui_animations"] = False
            window.draw()
            assert view.tweens[key] == 0 and view.velocities[key] == 0
        print("Segment slides, interruption, cached text and instant mode OK")

        # Exercise the actual message/render loop, including a stationary hold.
        state["ui_animations"] = True
        # Start from rest, without the previous test's toggle animation.
        view.tweens.clear()
        view.velocities.clear()
        window.draw()
        assert not view.animating
        anchor = round(625*window.scale) | (round(44*window.scale) << 16)
        win.user.SendMessageW(window.hwnd, 0x201, 1, anchor)
        start = time.perf_counter()
        samples = []
        x0, y0 = window.x, window.y
        def held():
            assert view.moving
            elapsed = time.perf_counter()-start
            if elapsed > .4:
                dx = int((elapsed-.4)*1600) % 310
                window.move_to(x0+(anchor & 65535)+dx, y0+(anchor >> 16))
                assert window.x == x0+dx
            if elapsed > .09 + .2*len(samples):
                samples.append(reader.capture(composer.buffer))
                view.closed = len(samples) == 4

        with patch.object(view, "poll", held), patch.object(composer, "paint", wraps=composer.paint) as paint:
            window.run()
            assert paint.call_count < 4, paint.call_count
        win.user.SendMessageW(window.hwnd, 0x202, 0, anchor)
        px = lambda n: round(n*window.scale)
        for a, b in ((samples[0], samples[1]), (samples[2], samples[3])):
            changed = (a != b).any(axis=2)
            assert changed[px(510):px(606), px(24):px(195)].any(), "preview frozen"
            assert changed[px(8):px(76), px(540):px(810)].any(), "glass frozen"
        print("Moving and stationary caption hold: material and live preview pixels changed")
    finally:
        _release(reader.tex)
        window.close()


def check_window(app):
    class LocalPipe:
        def send(self, msg):
            app._post(*msg)
            app._handle_commands()

    view = SettingsView(LocalPipe(), app.gui.icon_path, app.gui.snapshot())
    win32 = win.Window(view, app.gui.icon_path, hidden=True)

    def sync():
        view.state = app.gui.snapshot()
        win32.canvas.bounds = []
        win32.draw()
        verify_text(win32.canvas.bounds)

    def click(name, value=None, pos=.5):
        rect = view.bounds((name, value))
        assert rect, (name, value, view.page)
        x, y, width, height = rect
        pt = round((x+width*pos)*win32.scale) | (round((y+height/2)*win32.scale) << 16)
        for message in (0x200, 0x201, 0x202):
            win.user.SendMessageW(win32.hwnd, message, 0, pt)
        win32.pump()
        sync()

    try:
        # Rapid batches must use just the latest absolute cursor position.
        anchor = round(655*win32.scale), round(37*win32.scale)
        x0, y0 = win32.x, win32.y
        point = win.w.POINT()
        def cursor(dst):
            c.memmove(dst, c.byref(point), c.sizeof(point))
            return True

        with patch.object(win.user, "GetCursorPos", cursor):
            win32.begin_move(*anchor)
            for i in range(36):
                dx, dy = (i*37) % 191, -(i*19) % 73
                point.x, point.y = x0+anchor[0]+dx, y0+anchor[1]+dy
                for _ in range(8):
                    win.user.SendMessageW(win32.hwnd, 0x200, 1, 0)
                win32.pump()
                rect = win.w.RECT()
                win.user.GetWindowRect(win32.hwnd, c.byref(rect))
                assert (rect.left, rect.top) == (x0+dx, y0+dy)
            win.user.SendMessageW(win32.hwnd, 0x202, 0, anchor[0] | (anchor[1] << 16))
            assert win32.moving is None
            point.x = point.y = 0
            win32.pump()
            assert (win32.x, win32.y) == (x0+dx, y0+dy)
            # If another window takes capture between a mouse message and
            # the pump, a stale move or button-up must never reposition us.
            win32.begin_move(*anchor)
            win.user.SendMessageW(win32.hwnd, 0x200, 1, 0)
            win.user.ReleaseCapture()
            assert win32.moving is None and not win32.pending_point
            win.user.SendMessageW(win32.hwnd, 0x202, 0, 0)
            win32.pump()
            assert (win32.x, win32.y) == (x0+dx, y0+dy)
        click("page", "settings")
        assert view.page == "settings"
        # After switching pages the overlay must still have a transparent
        # centre (DWM backdrop visible) and a fully painted logo.
        compositor = win32.composer
        probe = Readback(compositor.d3d, None, win32.width, win32.height, fmt=87)
        try:
            for _ in range(3):
                sync()
            alpha = probe.capture(compositor.overlay[0])[:, :, 3]
            size = lambda x: round(x*win32.scale)
            assert alpha[size(33):size(58), size(23):size(53)].max() == 255
            assert not alpha[size(30):size(48), size(551):size(753)].any()
        finally:
            _release(probe.tex)
        click("ui_animations")
        assert not view.motion
        previous = view.theme_time
        view.advance_material(view.material_time+.05)
        assert 0 < view.theme_speed < 1 and view.theme_time > previous
        for _ in range(24):
            view.advance_material(view.material_time+.05)
        assert view.theme_speed == 0
        for theme in THEMES:
            click("ui_theme", theme)
            assert app.cfg["ui_theme"] == theme
        click("ui_glass")
        assert not view.glass and view.bounds(("ui_transparency", None)) is None
        with patch.object(win, "transparency_allowed", return_value=False):
            click("ui_glass")
            assert not view.glass
        win32.system_change = True
        sync()
        # Capture the actual premultiplied surface before Present rotates it.
        with patch.object(win, "transparency_allowed", return_value=True), \
                patch.object(compositor, "present", return_value=0):
            win32.system_change = True
            sync()
            probe = Readback(compositor.d3d, None, win32.width, win32.height, fmt=87)
            try:
                for theme in ("smoke", "pearl"):
                    click("ui_theme", theme)
                    for pos in (0, .5, 1):
                        click("ui_transparency", pos=pos)
                        fraction = app.cfg["ui_transparency"]
                        assert fraction == MAX_TRANSPARENCY*pos
                        pixels = probe.capture(compositor.buffer)
                        assert (pixels[:, :, :3] <= pixels[:, :, 3:]).all()
                        alpha = pixels[:, :, 3]
                        assert abs(int(alpha[size(40), size(640)]) - 255*(1-fraction)) <= 1
                        assert alpha[size(33):size(58), size(252):size(410)].max() == 255
                        assert alpha[0, 0] == 0
                click("ui_glass")
                assert probe.capture(compositor.buffer)[size(40), size(640), 3] == 255
                click("ui_glass")
            finally:
                _release(probe.tex)
        app._save()
        data = json.loads(Path(host.SETTINGS_PATH).read_text(encoding="utf-8"))
        assert normalize_ui(data) == normalize_ui(app.cfg)
        assert normalize_ui(host.load_settings(False, 2)) == normalize_ui(data)
        click("page", "scenes")
        click("select", "blackhole")
        click("page", "look")
        assert view.scene() == "blackhole"
        click("color", 0)
        assert view.pair() == list(SWATCHES["blackhole"][0])
        assert not view.look()["custom"]
        click("hex")
        for ch in "FA71B3":
            view.key(ord(ch))
        assert view.pair() == ["FA71B3", "FFFAF0"]
        click("color", 1)
        view.paste("000000")
        assert view.pair() == ["FA71B3", "000000"]
        click("color", 0)
        view.paste("000000")
        assert view.pair() == ["000000", "000000"]
        before = app.cfg["looks"].get("blackhole")
        app._save()
        assert host.load_settings(False, 2)["looks"].get("blackhole") == before
        assert app.gui.snapshot()["looks"]["blackhole"]["colors"] == view.pair()
        click("color", 1)
        view.paste("EE6500")
        assert view.pair() == ["000000", "EE6500"]
        click("cancel_color")
        assert not view.look()["custom"]
        view.key(112)
        sync()
        assert view.page == "keys"
        view.key(9)
        assert view.focus
        view.key(13)
        assert view.page == "scenes"
        sync()
        for lang in ("en", "ru"):
            view.state["language"] = lang
            for count in (1, 2, 3, 4, 8):
                view.state["monitors"] = [(i == 0, 240) for i in range(count)]
                view.slot = min(count, 3)-1
                view.activate("slot", count-1)
                assert view.slot == min(count, 3)-1
                for page in PAGES:
                    view.page = page
                    win32.canvas.bounds = []
                    win32.draw()
                    verify_text(win32.canvas.bounds)
                    if page == "scenes":
                        slots = [value for _, (action, value) in view.regions if action == "slot"]
                        assert slots == (list(range(min(count, 3))) if count > 1 else [])
        view.slot = 0
        view.page = "look"
        view.state["scene"] = "abyssal"
        view.activate("color", 0)
        win32.canvas.bounds = []
        win32.draw()
        verify_text(win32.canvas.bounds)
        view.activate("cancel_color")
        for dpi in (96, 120, 144, 168, 192):
            scale = dpi/96
            win32.scale = scale
            win32.width, win32.height = round(WIDTH*scale), round(HEIGHT*scale)
            win32.resize()
            assert win32.composer
            for page in PAGES:
                view.page = page
                win32.canvas.bounds = []
                win32.draw()
                verify_text(win32.canvas.bounds)
        view.state["ui_animations"] = True
        view.activate("page", "keys")
        win32.draw()
        assert view.animating
        for _ in range(8):
            view.last_paint = time.perf_counter()-.02
            win32.draw()
        assert 3 < view.tweens["page"] < 4
        print("Native pointer, persistence, opacity fallback, HEX and navigation OK")
        print("All six themes, five pages, RU/EN, 1–8 screens and 96–192 DPI text bounds OK")
    finally:
        win32.close()
        view.close()


if __name__ == "__main__":
    preferences()
    clipboard()
    with tempfile.TemporaryDirectory() as folder:
        host.HERE = folder
        host.SETTINGS_PATH = str(Path(folder) / "settings.json")
        app = host.WallpaperApp(windowed=True)
        gallery(app)
        motion(app)
        check_window(app)
        host.SETTINGS_PATH = str(Path(folder) / "picker.json")
        picker(host.WallpaperApp(windowed=True))
