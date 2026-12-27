"""Frameless, per-monitor Win32 input host for the settings compositor."""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import os
import sys
import time
import winreg

from glass_canvas import Canvas
from glass_backdrop import Backdrop
from glass_composer import Composer
import hotkeys
from settings_gui import WIDTH, HEIGHT, fit_scale
from win_desktop import enable_dpi_awareness

P, L, U, ptr = c.c_void_p, c.c_ssize_t, c.c_uint, c.byref
user = c.WinDLL("user32", use_last_error=True)
kernel, dwm = c.windll.kernel32, c.windll.dwmapi
callback = c.WINFUNCTYPE(L, P, U, w.WPARAM, w.LPARAM)


class WindowClass(c.Structure):
    _fields_ = [("style", U), ("proc", callback), ("cls", c.c_int), ("wnd", c.c_int),
                ("module", P), ("icon", P), ("cursor", P), ("brush", P),
                ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]


class Monitor(c.Structure):
    _fields_ = [("cb", U), ("rect", w.RECT), ("work", w.RECT), ("flags", U)]


def signature(fn, result, *args):
    fn.restype, fn.argtypes = result, args
    return fn


signature(user.DefWindowProcW, L, P, U, w.WPARAM, w.LPARAM)
signature(user.CreateWindowExW, P, U, w.LPCWSTR, w.LPCWSTR, U, c.c_int, c.c_int,
          c.c_int, c.c_int, P, P, P, P)
signature(user.LoadCursorW, P, P, P)
signature(user.LoadImageW, P, P, w.LPCWSTR, U, c.c_int, c.c_int, U)
signature(user.MonitorFromWindow, P, P, U)
signature(user.MonitorFromPoint, P, w.POINT, U)
signature(user.DispatchMessageW, L, P)
signature(user.SetCapture, P, P)
signature(user.SetCursor, P, P)
signature(user.GetClipboardData, P, U)
signature(kernel.GlobalLock, P, P)
signature(kernel.GlobalSize, c.c_size_t, P)
signature(kernel.GetModuleHandleW, P, w.LPCWSTR)
signature(user.SetWindowPos, w.BOOL, P, P, c.c_int, c.c_int, c.c_int, c.c_int, U)


def transparency_allowed():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            enabled = winreg.QueryValueEx(key, "EnableTransparency")[0]
    except OSError:
        enabled = True
    contrast = (U*4)(16)
    user.SystemParametersInfoW(0x42, 16, ptr(contrast), 0)
    composition = c.c_int()
    dwm.DwmIsCompositionEnabled(ptr(composition))
    return bool(enabled and composition.value and not contrast[1] & 1 and not user.GetSystemMetrics(0x1000))


def read_hex(hwnd):
    if user.OpenClipboard(hwnd):
        try:
            data = user.GetClipboardData(13)
            value = kernel.GlobalLock(data) if data else None
            if value:
                try:
                    # A clipboard allocation can contain padding. Bound the
                    # read even if another app omitted the NUL terminator.
                    count = min(64, kernel.GlobalSize(P(data)) // c.sizeof(c.c_wchar))
                    text = c.wstring_at(value, count).split("\0", 1)[0].strip()
                    return text.removeprefix("#")
                finally:
                    kernel.GlobalUnlock(P(data))
        finally:
            user.CloseClipboard()
    return ""


class Window:
    def __init__(self, view, icon_path, hidden=False):
        enable_dpi_awareness()
        self.view = view
        self.canvas = self.hwnd = self.error = None
        self.pending_resize = self.system_change = False
        self.tracking = self.minimized = False
        self.appearance = None
        self.composer = None
        self.backdrop = None
        self.blur_available = sys.getwindowsversion().platform_version[2] >= 22000
        self.moving = None
        self.pending_point = False
        self.redirection = False
        self.last_title = ""
        self.proc = callback(self._proc)
        self.module = kernel.GetModuleHandleW(None)
        self.name = "ASCIIGlassSettings" + str(id(self))
        self.icon = user.LoadImageW(None, icon_path, 1, 32, 32, 0x10) if os.path.isfile(icon_path) else None
        self.arrow, self.hand = (user.LoadCursorW(None, n) for n in (32512, 32649))
        wc = WindowClass(8, self.proc, 0, 0, self.module, self.icon, None, None, None, self.name)
        if not user.RegisterClassW(ptr(wc)):
            raise c.WinError(c.get_last_error())
        try:
            point = w.POINT()
            user.GetCursorPos(ptr(point))
            self.place(user.MonitorFromPoint(point, 2))
            hwnd = user.CreateWindowExW(0x240000, self.name, view.title, 0x800a0000,
                                        self.x, self.y, self.width, self.height, None, None, self.module, None)
            if not hwnd:
                raise c.WinError(c.get_last_error())
            self.hwnd = P(hwnd)
            self.resize()
            self.draw()
            if not hidden:
                self.focus()
        except Exception:
            self.close()
            raise

    def place(self, monitor, suggested=None):
        mi = Monitor(c.sizeof(Monitor))
        user.GetMonitorInfoW(P(monitor), ptr(mi))
        r = mi.work
        dpi = U(96)
        c.windll.shcore.GetDpiForMonitor(P(monitor), 0, ptr(dpi), ptr(U()))
        self.scale = fit_scale(dpi.value, r.right-r.left, r.bottom-r.top)
        self.width, self.height = round(WIDTH*self.scale), round(HEIGHT*self.scale)
        self.x = (r.left+r.right-self.width)//2
        self.y = (r.top+r.bottom-self.height)//2
        if suggested:
            self.x = min(r.right-self.width, max(r.left, suggested.left))
            self.y = min(r.bottom-self.height, max(r.top, suggested.top))

    def resize(self):
        if self.composer:
            self.composer.close()
            self.composer = None
        elif self.canvas:
            self.canvas.close()
        if not self.redirection:
            try:
                self.composer = Composer(self.hwnd, self.width, self.height, self.scale)
            except (OSError, RuntimeError, AttributeError) as error:
                # A remote/limited adapter can still use the opaque Direct2D UI.
                self.redirection = True
                self.view.pipe.send(("ui_error", f"DirectComposition: {error}"))
                user.SetWindowLongW(self.hwnd, -20, 0x40000)
                user.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x37)
                dwm.DwmSetWindowAttribute(self.hwnd, 33, ptr(U(2)), 4)
        self.canvas = (self.composer.canvas if self.composer else
                       Canvas(self.hwnd.value, self.width, self.height, self.scale))
        self.view.gpu = self.composer is not None
        self.pending_resize = False
        self.appearance = None
        self.view.dirty = True

    def begin_move(self, x, y):
        # Capture in client coordinates. The anchor never depends on the last
        # compositor frame or on how many WM_MOUSEMOVEs were coalesced.
        self.moving = x/self.scale, y/self.scale
        self.view.moving = True
        self.view.leave()
        user.SetCapture(self.hwnd)

    def move_to(self, sx, sy):
        if self.moving is None:
            return
        x = sx-round(self.moving[0]*self.scale)
        y = sy-round(self.moving[1]*self.scale)
        if (x, y) != (self.x, self.y):
            # DWM moves the cached visual and its backdrop together.
            # NOSIZE | NOZORDER | NOACTIVATE | NOCOPYBITS | NOSENDCHANGING
            user.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x515)
            self.x, self.y = x, y

    def stop_move(self):
        self.moving = None
        self.pending_point = False
        self.view.moving = False
        self.view.dirty = True

    def focus(self):
        user.ShowWindow(self.hwnd, 9 if user.IsIconic(self.hwnd) else 5)
        if not user.SetForegroundWindow(self.hwnd):
            # A polled shortcut can start the child without foreground rights.
            # Raise this window once without taking keyboard focus from another app.
            user.SetWindowPos(self.hwnd, P(-1), 0, 0, 0, 0, 0x13)
            user.SetWindowPos(self.hwnd, P(-2), 0, 0, 0, 0, 0x13)
        self.view.dirty = True

    def draw(self, material_only=False):
        v = self.view
        v.advance_material(time.perf_counter())
        if material_only and self.composer and not self.system_change:
            self.composer.draw(v)
            return
        style = (v.state["ui_glass"], v.state["ui_transparency"] > 0)
        if self.appearance != style or self.system_change:
            v.glass = bool(self.composer and style[0] and transparency_allowed())
            visible = v.glass and style[1]
            if self.blur_available:
                try:
                    if visible and not self.backdrop:
                        self.backdrop = Backdrop(self.hwnd)
                    if self.backdrop:
                        self.backdrop.update(self.width, self.height, self.scale, visible)
                except (OSError, RuntimeError, AttributeError) as error:
                    if self.backdrop:
                        self.backdrop.close()
                        self.backdrop = None
                    self.blur_available = False
                    self.view.pipe.send(("ui_error", f"Backdrop: {error}"))
            self.appearance, self.system_change = style, False
        if self.last_title != v.title:
            user.SetWindowTextW(self.hwnd, v.title)
            self.last_title = v.title
        if not material_only:
            if self.composer:
                self.composer.paint(v)
            else:
                v.paint(self.canvas)
        if self.composer is not None and self.canvas == self.composer.canvas:
            self.composer.draw(v)

    def _proc(self, hwnd, msg, wp, lp):
        try:
            return self.event(P(hwnd), msg, wp, lp)
        except BaseException as error:
            # A Python exception must never escape a native window callback.
            self.error = error
            self.view.closed = True
            return 0

    def event(self, h, msg, wp, lp):
        v = self.view
        if msg == 0x14:  # WM_ERASEBKGND
            return 1
        if msg == 0xf:
            user.ValidateRect(h, None)
            # DWM retains the visual across exposure and moves. Resize, UI
            # input and system changes already invalidate it independently.
            if not self.composer:
                v.dirty = True
            return 0
        if msg == 3 and self.hwnd and not self.minimized:
            pos = w.POINT()
            if user.ClientToScreen(h, ptr(pos)):
                self.x, self.y = pos.x, pos.y
        if msg == 0x10:
            v.finish_color()
            v.closed = True
            return 0
        if msg == 8 and v.recording:  # WM_KILLFOCUS
            v.capture(None)
        if v.recording and msg in (0x100, 0x104):  # WM_KEYDOWN / WM_SYSKEYDOWN
            if not lp & (1 << 30):
                v.capture_key(wp, hotkeys.modifiers(user.GetKeyState))
            return 0
        if msg == 5:
            self.minimized = wp == 1
            v.dirty = True
        if msg in (0x1a, 0x31e, 0x31a):
            self.system_change = v.dirty = True
        if msg in (0x2e0, 0x7e) and self.hwnd:
            suggested = c.cast(lp, c.POINTER(w.RECT)).contents if msg == 0x2e0 else None
            mon = user.MonitorFromWindow(h, 2)
            if suggested:
                mon = user.MonitorFromPoint(w.POINT((suggested.left+suggested.right)//2,
                                                    (suggested.top+suggested.bottom)//2), 2)
            self.place(mon, suggested)
            user.SetWindowPos(h, None, self.x, self.y, self.width, self.height, 0x14)
            self.pending_resize = True
            return 0
        if msg in (0x84, 0x200, 0x201, 0x202):
            pt = w.POINT(c.c_short(lp).value, c.c_short(lp >> 16).value)
            if msg == 0x84:
                user.ScreenToClient(h, ptr(pt))
            x, y = pt.x/self.scale, pt.y/self.scale
            if msg == 0x84:
                # Transparent pixels in a no-redirection HWND are still hit-testable.
                dx, dy = max(0, 22-min(x, WIDTH-x)), max(0, 22-min(y, HEIGHT-y))
                return -1 if dx*dx+dy*dy > 22*22 else 1
            if self.moving is not None:
                if msg == 0x200:
                    self.pending_point = True
                elif msg == 0x202:
                    # Finish at the release point and forget every queued move.
                    if user.ClientToScreen(h, ptr(pt)):
                        self.move_to(pt.x, pt.y)
                    self.stop_move()
                    user.ReleaseCapture()
                return 0
            target = v.hit(x, y) if msg == 0x201 else None
            if msg == 0x201 and not target and (y < 87 or x < 218):
                self.begin_move(pt.x, pt.y)
                return 0
            if msg == 0x200:
                if not self.tracking:
                    track = (c.c_uint64*3)(24 | (2 << 32), h.value, 0)
                    self.tracking = bool(user.TrackMouseEvent(ptr(track)))
                v.pointer(x, y)
            elif msg == 0x201:
                if target and target[0] == "minimize":
                    user.ShowWindow(h, 6)
                else:
                    v.press(x, y)
                    if v.dragging or v.pressed:
                        user.SetCapture(h)
            else:
                if v.dragging or v.pressed:
                    v.pointer(x, y)
                    v.release()
                    user.ReleaseCapture()
            return 0
        if msg == 0x20 and (lp & 0xffff) == 1:
            user.SetCursor(self.hand if v.hover else self.arrow)
            return 1
        if msg in (0x215, 0x1f):
            if self.moving is not None:
                self.stop_move()
            if v.dragging or v.pressed:
                v.release()
        if msg == 0x2a3:
            self.tracking = False
            v.leave()
        if msg == 0x100:
            if wp in (13, 27, 32, 112) and lp & (1 << 30):
                # Holding Enter must not confirm deletion or activate the
                # control that replaced the one just pressed.
                return 0
            if v.state["hotkeys_enabled"] and wp in hotkeys.KEYS:
                combo = hotkeys.combination(wp, hotkeys.modifiers(user.GetKeyState))
                if combo and combo in v.state["hotkeys"].values():
                    # The parent handles this chord. Do not also edit a HEX
                    # field, invoke the focused control or change a slider.
                    return 0
            if wp == 86 and user.GetKeyState(17) & 0x8000 and v.editing:
                v.paste(read_hex(h))
            elif wp == 0x70 or wp in (8, 9, 13, 27, 32, 37, 38, 39, 40) or v.editing:
                v.key(wp, bool(user.GetKeyState(16) & 0x8000))
                return 0
        return user.DefWindowProcW(h, msg, wp, lp)

    def pump(self):
        msg = w.MSG()
        # Do not let a burst from a high-polling-rate mouse starve the draw loop.
        for _ in range(64):
            if not user.PeekMessageW(ptr(msg), None, 0, 0, 1):
                break
            if msg.message == 0x12:
                self.view.closed = True
                break
            user.TranslateMessage(ptr(msg))
            user.DispatchMessageW(ptr(msg))
        if self.moving is not None and self.pending_point:
            self.pending_point = False
            point = w.POINT()
            if user.GetCursorPos(ptr(point)):
                self.move_to(point.x, point.y)
        if self.error:
            raise self.error

    def run(self):
        v = self.view
        timer = c.windll.winmm
        fast, next_draw, retry = False, 0, 0
        try:
            while not v.closed:
                self.pump()
                now = time.perf_counter()
                v.poll()
                if v.minimize_requested:
                    v.minimize_requested = False
                    user.ShowWindow(self.hwnd, 6)
                if v.focus_requested:
                    v.focus_requested = False
                    self.focus()
                if v.closed:
                    break
                if self.pending_resize:
                    self.resize()
                if not self.minimized and now >= next_draw:
                    v.tick(now)
                    update_material = self.composer and now >= self.composer.next_frame(v)
                    if v.dirty or update_material:
                        try:
                            self.draw(material_only=not v.dirty)
                            retry = 0
                        except (OSError, RuntimeError):
                            if retry >= 2:
                                raise
                            retry += 1
                            self.resize()
                        # Carry timer jitter forward instead of losing a fraction
                        # of a millisecond on every frame. Never replay missed frames.
                        next_draw = (next_draw if now - next_draw < .005 else now) + .005
                fast_frame = not self.minimized and (v.moving or v.animating or v.dragging is not None)
                if fast_frame != fast:
                    (timer.timeBeginPeriod if fast_frame else timer.timeEndPeriod)(1)
                    fast = fast_frame
                wait = 50 if self.minimized else (5 if v.moving else 16)
                if not self.minimized:
                    deadline = next_draw
                    if not (v.animating or v.dirty):
                        deadline = max(deadline, self.composer.next_frame(v) if self.composer else float("inf"))
                    remaining = deadline-time.perf_counter()
                    if remaining*1000 < wait:
                        wait = max(1, round(remaining*1000)) if remaining > 0 else 0
                user.MsgWaitForMultipleObjectsEx(0, None, wait, 0x4ff, 4)
            if self.error:
                raise self.error
        finally:
            if fast:
                timer.timeEndPeriod(1)

    def close(self):
        if self.backdrop:
            self.backdrop.close()
            self.backdrop = None
        if self.composer:
            self.composer.close()
            self.composer = self.canvas = None
        elif self.canvas:
            self.canvas.close()
            self.canvas = None
        if self.hwnd:
            user.DestroyWindow(self.hwnd)
            self.hwnd = None
        user.UnregisterClassW(self.name, P(self.module))
        if self.icon:
            user.DestroyIcon(P(self.icon))
            self.icon = None
