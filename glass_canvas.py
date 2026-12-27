"""Small Direct2D/DirectWrite backend for the settings process (Windows x64)."""
from __future__ import annotations

import ctypes as c
from functools import lru_cache
import os
from uuid import UUID

P, F, U, HR = c.c_void_p, c.c_float, c.c_uint, c.c_long
ref = c.byref


class Point(c.Structure):
    _fields_ = [("x", F), ("y", F)]


class Size(c.Structure):
    _fields_ = [("width", U), ("height", U)]


def _iid(value):
    return (c.c_ubyte * 16).from_buffer_copy(UUID(value).bytes_le)


def check(hr):
    if hr < 0:
        raise OSError(f"Windows graphics: {hr & 0xffffffff:#010x}")


@lru_cache(maxsize=256)
def _function(address, result, types):
    return c.WINFUNCTYPE(result, P, *types)(address)


def method(obj, index, result, *args):
    address = c.cast(obj, c.POINTER(c.POINTER(P)))[0][index]
    return _function(address, result, args)


def query(obj, iid):
    result = P()
    check(method(obj, 0, HR, P, P)(obj, _iid(iid), ref(result)))
    return result


def release(obj):
    if obj:
        method(obj, 2, U)(obj)
        obj.value = None


@lru_cache(maxsize=2048)
def rgba(color, alpha=1.0):
    v = int(color, 16)
    return (F*4)((v >> 16)/255, ((v >> 8) & 255)/255, (v & 255)/255, alpha)


class Canvas:
    """All device-dependent resources have the same lifetime as the HWND target."""

    def __init__(self, hwnd, width, height, scale, parent=None, surface=None):
        self.scale, self.opacity = scale, 1.0
        self.layer, self.texture, self.signature = None, P(), None
        self.factory, self.write, self.rt = P(), P(), P()
        self.brushes, self.layouts, self.formats, self.images = {}, {}, {}, {}
        self.bounds = None  # Set to a list by the UI layout tests.
        fonts = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
        self.variable = os.path.isfile(os.path.join(fonts, "SegUIVar.ttf"))
        try:
            check(c.windll.d2d1.D2D1CreateFactory(
                0, _iid("06152247-6f50-465a-9245-118bfd3b6007"), None, ref(self.factory)))
            check(c.windll.dwrite.DWriteCreateFactory(
                0, _iid("b859ee5a-d838-4b5b-a2e8-1adc7d93db48"), ref(self.write)))
            if surface:
                props = (U*7)(0, 87, 1, 0, 0, 0, 0)
                create = method(self.factory, 15, HR, P, P, P)
                check(create(self.factory, surface, props, ref(self.rt)))
            elif parent is None:
                # DEFAULT (hardware or software), BGRA premultiplied alpha, 96 logical DPI.
                props = (U*7)(0, 87, 1, 0, 0, 0, 0)
                target = (c.c_uint64*3)(hwnd, width | (height << 32), 2)
                create = method(self.factory, 14, HR, P, P, P)
                check(create(self.factory, props, target, ref(self.rt)))
            else:
                # A single offscreen layer in native pixels. D2D owns the backing texture.
                check(method(parent.rt, 12, HR, P, P, P, U, P)(
                    parent.rt, None, None, None, 0, ref(self.rt)))
                check(method(self.rt, 57, HR, P)(self.rt, ref(self.texture)))
            rt = self.rt
            method(rt, 51, None, F, F)(rt, 96*scale, 96*scale)
            method(rt, 34, None, U)(rt, 2)  # grayscale AA on translucent surfaces
            self._round = method(rt, 19, None, P, P)
            self._outline = method(rt, 18, None, P, P, F, P)
            self._line = method(rt, 15, None, Point, Point, P, F, P)
            self._text = method(rt, 28, None, Point, P, P, U)
            self._transform = method(rt, 30, None, P)
            self._bitmap = method(rt, 4, HR, Size, P, U, P, P)
            self._bitmap_brush = method(rt, 7, HR, P, P, P, P)
        except Exception:
            self.close()
            raise

    def content(self):
        if self.layer is None:
            self.layer = Canvas(None, 0, 0, self.scale, parent=self)
        return self.layer

    def composite(self, x, y, right, bottom, dy=0, alpha=1):
        rect = (F*4)(x, y, right, bottom)
        dest = (F*4)(x, y+dy, right, bottom+dy)
        method(self.rt, 26, None, P, P, F, U, P)(
            self.rt, self.layer.texture, dest, alpha, 1, rect)

    def close(self):
        if self.layer:
            self.layer.close()
            self.layer = None
        release(self.texture)
        for cache in (self.images, self.layouts, self.formats, self.brushes):
            for value in cache.values():
                for obj in (value if isinstance(value, tuple) else (value,)):
                    if isinstance(obj, P):
                        release(obj)
            cache.clear()
        for obj in (self.rt, self.write, self.factory):
            release(obj)

    def begin(self):
        method(self.rt, 48, None)(self.rt)
        method(self.rt, 47, None, P)(self.rt, None)
        self.shift()

    def shift(self, dy=0, opacity=1):
        self._transform(self.rt, (F*6)(1, 0, 0, 1, 0, dy))
        self.opacity = opacity

    def end(self):
        check(method(self.rt, 49, HR, P, P)(self.rt, None, None))
        # HSV drags can visit thousands of unique colours.
        while len(self.brushes) > 256:
            release(self.brushes.pop(next(iter(self.brushes))))

    def brush(self, color, a):
        if isinstance(color, P):
            brush = color
        else:
            brush = self.brushes.get(color)
            if brush is None:
                brush = P()
                check(method(self.rt, 8, HR, P, P, P)(self.rt, rgba(color), None, ref(brush)))
                self.brushes[color] = brush
        self.set_alpha(brush, a)
        return brush

    def set_alpha(self, brush, alpha):
        value = min(1, max(0, alpha*self.opacity))
        if getattr(brush, "opacity", 1.) != value:
            if not hasattr(brush, "set_opacity"):
                brush.set_opacity = method(brush, 4, None, F)
            brush.set_opacity(brush, value)
            brush.opacity = value

    def gradient(self, x, y, dx, dy, *stops):
        """Cache the gradient, including its endpoints. Positions are in DIPs."""
        key = (x, y, dx, dy, stops)
        if key not in self.brushes:
            data = (F*(len(stops)*5))()
            for i, (at, color, alpha) in enumerate(stops):
                data[i*5:i*5+5] = [at, *rgba(color, alpha)]
            collection, brush = P(), P()
            check(method(self.rt, 9, HR, P, U, U, U, P)(
                self.rt, data, len(stops), 0, 0, ref(collection)))
            try:
                check(method(self.rt, 10, HR, P, P, P, P)(
                    self.rt, (F*4)(x, y, x+dx, y+dy), None, collection, ref(brush)))
            finally:
                release(collection)
            self.brushes[key] = brush
        return self.brushes[key]

    def local_gradient(self, y, h, *stops):
        brush = self.gradient(0, 0, 0, 1, *stops)
        method(brush, 5, None, P)(brush, (F*6)(1, 0, 0, h, 0, y))
        return brush

    def box(self, x, y, w, h, r, color, a=1, stroke=0):
        rect = (F*6)(x, y, x+w, y+h, r, r)
        ink = self.brush(color, a)
        if stroke:
            self._outline(self.rt, rect, ink, stroke, None)
        else:
            self._round(self.rt, rect, ink)

    def clip(self, x, y, w, h):
        method(self.rt, 45, None, P, U)(self.rt, (F*4)(x, y, x+w, y+h), 1)

    def unclip(self):
        method(self.rt, 46, None)(self.rt)

    def line(self, x, y, x2, y2, color, a=1, width=1):
        self._line(self.rt, Point(x, y), Point(x2, y2), self.brush(color, a), width, None)

    def dot(self, x, y, radius, color, a=1, stroke=0):
        self.box(x-radius, y-radius, radius*2, radius*2, radius, color, a, stroke)

    def _layout(self, label, size, weight, mono):
        key = (size, weight, mono)
        if key not in self.formats:
            fmt = P()
            families = ("Consolas", "Courier New") if mono else ("Segoe UI Variable Text", "Segoe UI")
            if not mono and not self.variable:
                families = ("Segoe UI",)
            for family in families:
                hr = method(self.write, 15, HR, c.c_wchar_p, P, U, U, U, F, c.c_wchar_p, P)(
                    self.write, family, None, weight, 0, 5, size, "", ref(fmt))
                if hr >= 0:
                    break
            check(hr)
            self.formats[key] = fmt
        layout = P()
        check(method(self.write, 18, HR, c.c_wchar_p, U, P, F, F, P)(
            self.write, label, len(label), self.formats[key], 3000, 120, ref(layout)))
        metrics = (F*9)()
        check(method(layout, 60, HR, P)(layout, metrics))
        return layout, metrics[2], metrics[4]

    def text(self, x, y, label, color, size=15, weight=400, align="left", a=1, mono=False):
        key = (label, size, weight, mono)
        item = self.layouts.get(key)
        if item is None:
            if len(self.layouts) >= 512:
                release(self.layouts.pop(next(iter(self.layouts)))[0])
            item = self.layouts[key] = self._layout(*key)
        layout, w, h = item
        if align == "right":
            x -= w
        elif align == "center":
            x -= w/2
        y -= h/2
        if self.bounds is not None:
            self.bounds.append((label, x, y, w, h))
        self._text(self.rt, Point(x, y), layout, self.brush(color, a), 0)
        return w

    def share_image(self, key, texture, width, height):
        """Keep a D2D brush on the same BGRA surface that D3D renders into."""
        if key in self.images:
            return
        iid = "cafcb56c-6ac3-4889-bf47-9e23bbd260ec"
        surface = query(texture, iid)
        bitmap, brush = P(), P()
        try:
            check(method(self.rt, 6, HR, P, P, P, P)(
                self.rt, _iid(iid), surface, (U*4)(87, 3, 0, 0), ref(bitmap)))
            check(self._bitmap_brush(self.rt, bitmap, None, None, ref(brush)))
            self.images[key] = brush, bitmap, width, height
        except BaseException:
            release(brush)
            release(bitmap)
            raise
        finally:
            release(surface)

    def image(self, key, image, x, y, w, h, radius, a=1, update=False):
        """Bitmap brush clips the preview to a rounded rectangle on the GPU."""
        if key not in self.images or update:
            iw, ih = image.size
            pixels = image.convert("RGBA").tobytes("raw", "BGRA")
            if key not in self.images:
                bitmap, brush = P(), P()
                check(self._bitmap(self.rt, Size(iw, ih), pixels, iw*4,
                                   (U*4)(87, 3, 0, 0), ref(bitmap)))
                check(self._bitmap_brush(self.rt, bitmap, None, None, ref(brush)))
                self.images[key] = (brush, bitmap, iw, ih)
            else:
                bitmap = self.images[key][1]
                check(method(bitmap, 10, HR, P, P, U)(bitmap, None, pixels, iw*4))
        self.draw_image(key, x, y, w, h, radius, a)

    def draw_image(self, key, x, y, w, h, radius, a=1):
        brush, _, iw, ih = self.images[key]
        scale = max(w/iw, h/ih)
        method(brush, 5, None, P)(brush, (F*6)(
            scale, 0, 0, scale, x+(w-iw*scale)*.5, y+(h-ih*scale)*.5))
        self.box(x, y, w, h, radius, brush, a)
