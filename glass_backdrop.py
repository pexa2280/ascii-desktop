"""Windows 11 host backdrop, below the DirectComposition foreground.

DWM tracks the z-order and movement. The application never captures the
desktop or needs a new frame to move the window over other applications.
"""
import ctypes as c
from ctypes import wintypes as w
from contextlib import ExitStack
import time

from glass_canvas import F, HR, P, U, Point, check, method, query, ref, release


class QueueOptions(c.Structure):
    _fields_ = [("size", U), ("thread", U), ("apartment", U)]


def create_compositor():
    core = c.windll.combase
    name = "Windows.UI.Composition.Compositor"
    string, instance = P(), P()
    check(core.WindowsCreateString(name, len(name), ref(string)))
    try:
        check(core.RoActivateInstance(string, ref(instance)))
    finally:
        core.WindowsDeleteString(string)
    return instance


def shutdown_queue(queue):
    # ShutdownQueueAsync posts the final cleanup to the same thread.
    user = c.WinDLL("user32")
    action, info, status = P(), P(), U()
    try:
        if method(queue, 7, HR, P)(queue, ref(action)) < 0:
            return
        info = query(action, "00000036-0000-0000-c000-000000000046")
        get_status = method(info, 7, HR, P)
        msg = w.MSG()
        deadline = time.monotonic() + .5
        while time.monotonic() < deadline and get_status(info, ref(status)) == 0 and not status.value:
            if user.PeekMessageW(ref(msg), None, 0, 0, 1):
                user.DispatchMessageW(ref(msg))
            else:
                user.MsgWaitForMultipleObjectsEx(0, None, 5, 0x4ff, 4)
    finally:
        release(info)
        release(action)
        release(queue)


class Backdrop:
    def __init__(self, hwnd):
        self.target, self.visual = P(), P()
        self.queue, self.compositor = P(), P()
        self.initialized = False
        self.size = None
        try:
            # DWMWA_USE_HOSTBACKDROPBRUSH. Earlier systems keep ordinary
            # per-pixel transparency through the same premultiplied surface.
            check(c.windll.dwmapi.DwmSetWindowAttribute(hwnd, 17, ref(U(1)), 4))
            check(c.windll.combase.RoInitialize(0))
            self.initialized = True
            # DQTYPE_THREAD_CURRENT, served by Window.pump.
            opts = QueueOptions(c.sizeof(QueueOptions), 2, 0)
            check(c.windll.CoreMessaging.CreateDispatcherQueueController(opts, ref(self.queue)))
            self.compositor = create_compositor()
            with ExitStack() as stack:
                def hold(obj):
                    stack.callback(release, obj)
                    return obj

                desktop = hold(query(self.compositor, "29e691fa-4567-4dca-b319-d0f207eb6807"))
                target = hold(P())
                # ICompositorDesktopInterop::CreateDesktopWindowTarget (bottom layer)
                check(method(desktop, 3, HR, P, U, P)(desktop, hwnd, 0, ref(target)))
                self.target = query(target, "a1bea8ba-d726-4663-8129-6b5e7927ffa6")
                factory = hold(query(self.compositor, "b403ca50-7f8c-4e83-985f-cc45060036d8"))
                sprite = hold(P())
                check(method(factory, 22, HR, P)(factory, ref(sprite)))  # CreateSpriteVisual
                self.visual = query(sprite, "117e202d-a859-4c89-873b-c2aa566788e3")
                factory3 = hold(query(self.compositor, "c9dd8ef0-6eb1-4e3c-a658-675d9c64d4ab"))
                backdrop = hold(P())
                check(method(factory3, 6, HR, P)(factory3, ref(backdrop)))  # CreateHostBackdropBrush
                brush = hold(query(backdrop, "ab0d7608-30c0-40e9-b568-b60a6bd1fb46"))
                check(method(sprite, 7, HR, P)(sprite, brush))  # ISpriteVisual::put_Brush
        except BaseException:
            self.close()
            raise

    def update(self, width, height, scale, visible):
        if visible and self.size != (width, height, scale):
            factory = query(self.compositor, "d3483fad-9a12-53ba-bfc8-88b7ff7977c6")
            rect, clip = P(), P()
            try:
                # ICompositor7::CreateRectangleClipWithSidesAndRadius
                create = method(factory, 10, HR, F, F, F, F, Point, Point, Point, Point, P)
                radius = Point(22*scale, 22*scale)
                check(create(factory, 0, 0, width, height, radius, radius, radius, radius, ref(rect)))
                clip = query(rect, "1ccd2a52-cfc7-4ace-9983-146bb8eb6a3c")
                check(method(self.visual, 15, HR, P)(self.visual, clip))  # IVisual::put_Clip
                check(method(self.visual, 36, HR, Point)(self.visual, Point(width, height)))
                self.size = width, height, scale
            finally:
                for obj in (factory, rect, clip):
                    release(obj)
        check(method(self.target, 7, HR, P)(self.target, self.visual if visible else None))

    def close(self):
        if self.target:
            method(self.target, 7, HR, P)(self.target, None)
        for obj in (self.visual, self.target, self.compositor):
            release(obj)
        try:
            if self.queue:
                shutdown_queue(self.queue)
        finally:
            if self.initialized:
                c.windll.combase.RoUninitialize()
                self.initialized = False
