"""DirectComposition presentation for the settings child.

Direct2D draws text and controls into a native-resolution, transparent texture.
A single Shader Model 5 pass composites the glass and that texture. The HWND
has no GDI redirection bitmap. DWM composites the actual windows underneath.
"""
from __future__ import annotations

import ctypes as c
import time

from d3d11_core import D3D11Device, _check
from glass_canvas import Canvas, query, P, HR, U, method, _iid, release, ref
from glass_shader import MATERIAL
from live_preview import LivePreview
from settings_gui import THEMES, WIDTH, HEIGHT


class Composer:
    def __init__(self, hwnd, width, height, scale):
        self.hwnd, self.width, self.height, self.scale = hwnd, width, height, scale
        self.d3d = self.canvas = None
        self.swap, self.composition, self.target, self.visual = P(), P(), P(), P()
        self.buffer, self.rtv, self.ps, self.cb = P(), P(), P(), P()
        self.overlay = ()
        self.uniforms = (c.c_float*28)()
        self.dropped = 0
        self.retry_present = False
        self.preview = self.preview_sig = None
        self.next_preview = 0
        self.pipeline_dirty = True
        try:
            self._create()
        except BaseException:
            self.close()
            raise

    def _create(self):
        self.d3d = dev = D3D11Device(bgra=True)
        self.flush = method(dev.ctx, 111, None)
        self.ps = dev.create_pixel_shader(MATERIAL)
        self.cb = dev.create_constant_buffer(c.sizeof(self.uniforms))
        factory = dxgi = surface = None
        try:
            factory = query(dev.factory, "50c83a1c-e072-4c48-87b0-3630fa36a6d0")
            dxgi = query(dev.dev, "77db970f-6276-48ba-ba28-070143b4392c")
            # IDXGIDevice1::SetMaximumFrameLatency. Do not accumulate animations.
            method(dxgi, 12, HR, U)(dxgi, 1)
            # DWM can still own the scanned-out surface when the next frame
            # is due. Keep a spare surface, retaining the one-frame queue limit.
            desc = (U*12)(self.width, self.height, 87, 0, 1, 0, 0x20, 3, 0, 3, 1, 0)
            create = method(factory, 24, HR, P, P, P, P)
            _check(create(factory, dev.dev, desc, None, ref(self.swap)), "Composition swap chain")
            _check(method(self.swap, 9, HR, U, P, P)(
                self.swap, 0, _iid("6f15aaf2-d208-4e89-9ab4-489535d34f9c"), ref(self.buffer)), "Glass buffer")
            _check(dev._create_rtv(dev.dev, self.buffer, None, ref(self.rtv)), "Glass RTV")
            self.present = method(self.swap, 8, HR, U, U)

            _check(c.windll.dcomp.DCompositionCreateDevice(
                dxgi, _iid("c37ea93a-e7aa-450d-b16f-9746cb0407f3"), ref(self.composition)), "DComposition")
            dc = self.composition
            _check(method(dc, 6, HR, P, U, P)(dc, self.hwnd, 1, ref(self.target)), "CreateTargetForHwnd")
            _check(method(dc, 7, HR, P)(dc, ref(self.visual)), "CreateVisual")
            _check(method(self.visual, 15, HR, P)(self.visual, self.swap), "Visual content")
            _check(method(self.target, 3, HR, P)(self.target, self.visual), "Composition root")
            _check(method(dc, 3, HR)(dc), "Composition commit")
            self.overlay = dev.create_render_target(self.width, self.height, 87)
            surface = query(self.overlay[0], "cafcb56c-6ac3-4889-bf47-9e23bbd260ec")
            self.canvas = Canvas(None, self.width, self.height, self.scale, surface=surface)
            self.preview = LivePreview(dev)
        finally:
            for obj in (factory, dxgi, surface):
                release(obj)

    def paint(self, view):
        # Custom palettes have no entry in the bundled atlas. Only update their
        # cached GPU surfaces on the gallery page, never during a picker drag.
        if view.page == "scenes":
            for key, look in view.state["looks"].items():
                if look["custom"]:
                    card = self.preview.card(key, look, view.state["pupil_mode"])
                    self.canvas.content().share_image(("custom", key), *card)
        # End the D3D batch on both sides of D2D interop. Without these
        # boundaries a driver can reuse the material pass on the UI texture.
        # Flush submits commands without waiting for the GPU or mapping pixels.
        self.flush(self.d3d.ctx)
        view.paint(self.canvas)
        self.flush(self.d3d.ctx)
        self.pipeline_dirty = True

    def next_frame(self, v):
        if self.retry_present:
            return 0
        material = v.next_material if v.theme_speed else float("inf")
        return material if v.state["paused"] else min(material, self.next_preview)

    def draw(self, v):
        dev, data = self.d3d, self.uniforms
        now = time.perf_counter()
        data[0:4] = WIDTH, HEIGHT, self.scale, v.theme_time
        data[4:8] = THEMES.index(v.state["ui_theme"]), v.state["ui_transparency"], v.glass, v.light
        data[8:12] = *v.cursor, v.specular, v.press_amount
        data[12:16] = v.lens
        data[16:20] = v.pressed_rect
        data[20:24] = v.switch_lens
        data[24:26] = v.nav_y, v.nav_speed
        dev.update_cbuffer(self.cb, ref(data), c.sizeof(data))
        # Only D2D touches the shared vertex and sampler bindings.
        if self.pipeline_dirty:
            dev._ia_set_topo(dev.ctx, 4)
            dev._vs_set(dev.ctx, dev.fullscreen_vs, None, 0)
            samplers = (P*2)(dev.samp_point, dev.samp_linear)
            dev._ps_set_samps(dev.ctx, 0, 2, samplers)
            self.pipeline_dirty = False
        # Both renders stay on the same GPU. No staging, Map or CPU resizing.
        sig = (v.scene(), v.index(v.scene()), v.look(), v.state["pupil_mode"])
        if sig != self.preview_sig or (not v.state["paused"] and now >= self.next_preview):
            self.preview.frame(*sig, paused=v.state["paused"])
            self.preview_sig = sig
            self.next_preview = now + 1/30
        dev.draw_pass(self.rtv, 0, 0, self.width, self.height, self.ps, self.cb,
                      self.overlay[2], self.preview.target[2])
        dev.unbind_targets()
        hr = self.present(self.swap, 0, 8)  # DXGI_PRESENT_DO_NOT_WAIT
        self.retry_present = hr & 0xffffffff == 0x887a000a
        if self.retry_present:
            self.dropped += 1
        else:
            _check(hr, "Present glass")

    def close(self):
        if self.canvas:
            self.canvas.close()
            self.canvas = None
        if self.preview:
            self.preview.close()
            self.preview = None
        if self.d3d:
            self.d3d.unbind_targets()
        if self.target and self.composition:
            method(self.target, 3, HR, P)(self.target, None)
            method(self.composition, 3, HR)(self.composition)
        for obj in (self.visual, self.target, self.composition, *self.overlay,
                    self.cb, self.ps, self.rtv, self.buffer, self.swap):
            release(obj)
        if self.d3d:
            self.d3d.destroy()
            self.d3d = None
