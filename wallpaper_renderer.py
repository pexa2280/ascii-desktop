"""D3D11 output lifetime, scheduling and desktop integration on the render thread."""

from dataclasses import dataclass
import time

from d3d11_core import D3D11Device, DXGI_STATUS_OCCLUDED, NativeWin32Window
from d3d11_scenes import D3D11SceneManager
from win_desktop import (
    attach_window_to_desktop, desktop_host, get_virtual_desktop_rect,
    maintain_desktop_layer, user32,
)


@dataclass(frozen=True)
class View:
    slot: int
    x: int
    y: int
    w: int
    h: int
    hz: int
    primary: bool
    scene_index: int = 0


def layout(monitors, mode, windowed):
    if windowed:
        return [View(0, 0, 0, 1280, 720, max(m.hz for m in monitors), True)]
    if mode == "span":
        return [View(0, *get_virtual_desktop_rect(), max(m.hz for m in monitors), True)]
    if mode == "primary_only":
        monitors = [next((m for m in monitors if m.primary), monitors[0])]
    secondary = iter(range(1, len(monitors) + 1))
    return [View(i, m.x, m.y, m.w, m.h, m.hz, m.primary,
                 0 if m.primary else min(2, next(secondary))) for i, m in enumerate(monitors)]


class Screen:
    def __init__(self, dev, view, host, origin, windowed, hidden=False):
        self.view = view
        self.win = NativeWin32Window(view.w, view.h, windowed=windowed, hidden=True)
        try:
            if not windowed and not hidden:
                attach_window_to_desktop(self.win.hwnd, host, view.x - origin[0], view.y - origin[1],
                                         view.w, view.h)
            self.output = dev.create_output(self.win.hwnd, view.w, view.h)
        except Exception:
            self.win.destroy()
            raise
        self.due = self.last = self.period = 0.0
        self.frames = 0

    def destroy(self):
        self.output.destroy()
        self.win.destroy()

    def schedule(self, now, period):
        # Absolute deadlines avoid 60 Hz drifting to 50 Hz on a 200 Hz desktop.
        if self.period != period or now - self.due >= period or self.due > now + 0.00025:
            self.due = now
        self.period = period
        self.due += period
        self.last = now
        self.frames += 1


class Renderer:
    def __init__(self):
        self.dev = D3D11Device()
        try:
            self.mgr = D3D11SceneManager(self.dev)
        except Exception:
            self.dev.destroy()
            raise
        self.clocks = {}
        self.screens = []
        self.presentation_order = []
        self.pending = []
        self.host = (0, 0, "init")
        self.next_layer_check = 0
        self.invalid = True

    def destroy(self):
        self.dev.unbind_targets()
        self.mgr.destroy()
        for screen in self.screens:
            screen.destroy()
        self.screens.clear()
        self.presentation_order.clear()
        self.pending.clear()
        self.dev.destroy()

    def check_layer(self, now):
        if self.host[2] == "windowed":
            return bool(self.screens and self.screens[0].win.closed)
        if any(s.win.closed for s in self.screens):
            self.invalid = True
        if now >= self.next_layer_check and not self.invalid:
            self.next_layer_check = now + 0.25
            handles = [s.win.hwnd for s in self.screens]
            current = desktop_host()
            # Ignore a momentary enumeration failure during display transitions.
            if (current[0] and current != self.host) or not maintain_desktop_layer(handles, self.host):
                self.invalid = True
        return False

    def configure(self, app, elapsed, cursor, hidden=False):
        """Replace an entire layout only after its first successful frame."""
        mode = app._effective_mode()
        views = layout(app.monitors, mode, app.windowed)
        if not self.invalid and views == [s.view for s in self.screens]:
            return
        host = (0, 0, "windowed") if hidden or app.windowed else desktop_host(create=True)
        origin = get_virtual_desktop_rect()[:2]
        pending = []
        try:
            for view in views:
                screen = Screen(self.dev, view, host, origin, app.windowed, hidden)
                pending.append(screen)
                self.draw(app, screen, 0.0001, elapsed, cursor)
            for screen in pending:
                if not screen.win.hwnd:
                    raise OSError("Wallpaper window lost during attachment")
                screen.output.present()
            for screen in pending:
                if not hidden:
                    user32.ShowWindow(screen.win.hwnd, 5 if app.windowed else 4)
        except Exception:
            self.dev.unbind_targets()
            for screen in pending:
                screen.destroy()
            raise
        self.dev.unbind_targets()
        for screen in self.screens:
            screen.destroy()
        self.screens, self.host = pending, host
        self.presentation_order = sorted(pending, key=lambda screen: -screen.view.hz)
        self.invalid = False

    def scene_time(self, key, elapsed, speed):
        # A shared affine clock keeps both monitors in phase across speed edits.
        rate, offset = self.clocks.get(key, (speed, 0.0))
        if rate != speed or key not in self.clocks:
            offset += (rate - speed) * elapsed
            self.clocks[key] = speed, offset
        return elapsed * speed + offset

    def draw(self, app, screen, dt, elapsed, cursor):
        v = screen.view
        idx = v.scene_index if app._effective_mode() == "independent" else 0
        key = app.scene_key if idx == 0 else app.scene2_key if idx == 1 else app.scene3_key
        x, y = cursor
        if app.windowed:
            import ctypes
            from ctypes import wintypes
            pt = wintypes.POINT(x, y)
            user32.ScreenToClient(screen.win.hwnd, ctypes.byref(pt))
            x, y = pt.x, pt.y
        self.mgr.target_rtv = screen.output.bb_rtv
        if app.transition:
            start = app.transition[0]
            self._draw_scene(app, app.transition[1 + idx], v, dt, elapsed, x, y)
            u = min(1.0, max(0.0, (elapsed - start) / 1.4))
            self.mgr.mix = u*u*(3 - 2*u)
        try:
            self._draw_scene(app, key, v, dt, elapsed, x, y)
        finally:
            self.mgr.mix = 1.0

    def _draw_scene(self, app, key, v, dt, elapsed, x, y):
        scene = self.mgr.get(key, slot=v.slot)
        app.apply_preset(scene, key)
        t = self.scene_time(key, elapsed, scene.look["speed"])
        scene.draw(dt, t, v.w, v.h, x - v.x, y - v.y, app.density)

    def frame(self, app, now, elapsed, fps, covered, cursor):
        wake = now + 0.1
        # Submit all due draws together before the first Present flushes the
        # immediate context. Present the highest-refresh screen first.
        self.pending.clear()
        for screen in self.presentation_order:
            v = screen.view
            if app._effective_mode() != "span" and covered[v.slot]:
                # This chain retains its last complete frame until the next Present.
                screen.due = screen.last = 0.0
                continue
            # Each physical output has its own deadline, including fixed rates.
            rate = min(fps, v.hz)
            period = 1.0 / rate
            if now + 0.00025 >= screen.due or period < screen.period:
                dt = min(0.05, max(0.0001, now - screen.last)) if screen.last else period
                self.draw(app, screen, dt, elapsed, cursor)
                screen.schedule(now, period)
                self.pending.append(screen)
            else:
                wake = min(wake, screen.due)
        for screen in self.pending:
            if screen.output.present() == DXGI_STATUS_OCCLUDED:
                screen.due = now + 0.1
            wake = min(wake, screen.due)
        return max(0.0, wake - time.perf_counter())
