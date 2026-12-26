"""Small off-screen renderer, owned only by the settings window."""
import ctypes as c
import time
from PIL import Image
import d3d11_core as d
from d3d11_scenes import D3D11SceneManager


class LivePreview:
    width, height = 624, 352

    def __init__(self):
        self.dev = dev = d.D3D11Device()
        self.mgr = None
        self.target = ()
        self.readback = c.c_void_p()
        self.last, self.t = time.monotonic(), 1.8
        try:
            self.mgr = D3D11SceneManager(dev)
            self.target = dev.create_render_target(self.width, self.height)
            self.mgr.target_rtv = self.target[1]
            desc = d.D3D11_TEXTURE2D_DESC(self.width, self.height, 1, 1, 28,
                                         d.DXGI_SAMPLE_DESC(1, 0), 3, 0, 0x20000, 0)
            d._check(dev._create_tex2d(dev.dev, c.byref(desc), None, c.byref(self.readback)),
                     "Preview staging texture")
            self.copy = d._vfn(dev.ctx, 47, None, c.c_void_p, c.c_void_p)
        except Exception:
            self.close()
            raise

    def frame(self, key, idx, look, pupil, size, paused=False):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 0.12), now
        if paused:
            dt = 0
        self.t += dt * look["speed"]
        sc = self.mgr.get(key)
        sc.look, sc.preset_idx = look, idx
        if key == "abyssal":
            sc.pupil_mode = pupil
        w, h = self.width, self.height
        sc.draw(dt, self.t, w, h, w//2, h//2, 0.65)
        dev = self.dev
        self.copy(dev.ctx, self.readback, self.target[0])
        mapped = d.D3D11_MAPPED_SUBRESOURCE()
        d._check(dev._map(dev.ctx, self.readback, 0, 1, 0, c.byref(mapped)), "Read preview")
        try:
            raw = c.string_at(mapped.pData, mapped.RowPitch * h)
        finally:
            dev._unmap(dev.ctx, self.readback, 0)
        image = Image.frombytes("RGBA", (w, h), raw, "raw", "RGBA", mapped.RowPitch, 1)
        return image.convert("RGB").resize(size, Image.Resampling.LANCZOS)

    def close(self):
        self.dev.unbind_targets()
        if self.mgr:
            self.mgr.destroy()
        for obj in (*self.target, self.readback):
            d._release(obj)
        self.dev.destroy()
