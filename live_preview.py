"""Small off-screen renderer, owned only by the settings window."""
import time
import d3d11_core as d
from d3d11_scenes import D3D11SceneManager
from scene_catalog import THUMBNAILS

# Exactly 2:1, so a linear sample averages all four pixels of an ASCII stroke.
HALF_SIZE = """
Texture2D source : register(t0);
SamplerState linearClamp : register(s1);
float4 main(float4 screen : SV_Position, float2 uv : TEXCOORD0) : SV_Target {
    return source.SampleLevel(linearClamp, uv, 0);
}
"""


class LivePreview:
    width, height = 528, 300

    def __init__(self, dev):
        self.dev = dev
        self.mgr = None
        self.target = ()
        self.cards = {}
        self.card_source = ()
        self.downsample = None
        self.last, self.t = time.monotonic(), 1.8
        try:
            self.mgr = D3D11SceneManager(dev)
            self.target = dev.create_render_target(self.width, self.height)
            self.mgr.target_rtv = self.target[1]
        except Exception:
            self.close()
            raise

    def frame(self, key, idx, look, pupil, paused=False):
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
        self.dev.unbind_targets()

    def card(self, key, look, pupil):
        """A still for the gallery, independent of the sidebar's animation."""
        signature = (look, pupil if key == "abyssal" else None)
        w, h = 624, 352
        if not self.card_source:
            self.downsample = self.dev.create_pixel_shader(HALF_SIZE)
            self.card_source = self.dev.create_render_target(w, h)
        if key not in self.cards:
            self.cards[key] = self.dev.create_render_target(w//2, h//2, 87), None
        target, previous = self.cards[key]
        if signature != previous:
            sc = self.mgr.get(key, slot=2)
            sc.look = look
            if key == "abyssal":
                sc.pupil_mode = pupil
            x, y, t = THUMBNAILS[key]
            self.mgr.target_rtv = self.card_source[1]
            try:
                sc.draw(.25 if previous is None else 0, t, w, h, round(x*w), round(y*h), .65)
                self.dev.draw_pass(target[1], 0, 0, w//2, h//2, self.downsample,
                                   None, self.card_source[2])
            finally:
                self.dev.unbind_targets()
                self.mgr.target_rtv = self.target[1]
            self.cards[key] = target, signature
        return target[0], w//2, h//2

    def close(self):
        self.dev.unbind_targets()
        if self.mgr:
            self.mgr.destroy()
        for target, _ in self.cards.values():
            for obj in target:
                d._release(obj)
        self.cards.clear()
        for obj in (*self.target, *self.card_source, self.downsample):
            d._release(obj)
