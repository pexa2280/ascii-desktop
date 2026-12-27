"""Interactive ASCII scenes using Shader Model 5.0 and a shared glyph atlas."""

from __future__ import annotations

from collections import OrderedDict
import ctypes
import math
from typing import Dict, List, Tuple

from d3d11_core import (
    ASCII_RAMP,
    DXGI_FORMAT_R32_FLOAT,
    DXGI_FORMAT_R16G16B16A16_FLOAT,
    DXGI_FORMAT_R32G32B32A32_FLOAT,
    D3D11Device,
    _release,
    style_atlas,
    load_iris,
)

from scene_catalog import SCENE_LIST, STYLES, DEFAULT_LOOK, rgb
from new_scenes import MotionScene, PRESETS as MOTION_PRESETS
from remastered_scenes import AbyssalD3DScene, FerroD3DScene, RestoredScene, WavesD3DScene


# =============================================================================
# SHARED PASS 2: Ultra-Fast Fullscreen Crisp ASCII Atlas Composite
# =============================================================================

# Keep RGBA8 quantization and the Bayer threshold when sampling glyphs.
COMPOSITE_INPUTS = """
Texture2D u_scene : register(t0);
Texture2D u_atlas : register(t1);
SamplerState s_point  : register(s0);
SamplerState s_linear : register(s1);

cbuffer CompCB : register(b0) {
    float2 u_grid;
    float  u_num_chars;
    float  brightness;
};

struct PSIn {
    float4 pos : SV_Position;
    float2 uv  : TEXCOORD0;
};
"""

BAYER_HLSL = """
float bayer4(float2 cell) {
    // Branchless zero-array 4x4 Bayer matrix (zero register spill in FXC ps_5_0!)
    uint x = uint(cell.x) & 3u;
    uint y = uint(cell.y) & 3u;
    uint b = ((x & 1u) << 3) | (((x ^ y) & 1u) << 2) | ((x & 2u) << 0) | (((x ^ y) & 2u) >> 1);
    return (float(b) * (1.0 / 16.0)) - 0.5;
}

"""

COMPOSITE_PS_HLSL = COMPOSITE_INPUTS + BAYER_HLSL + """
float4 main(PSIn inp) : SV_Target {
    float2 cell = inp.uv * u_grid;
    float4 c = u_scene.Load(int3(cell, 0));
    [branch] if (c.a < 0.038) return float4(0.0, 0.0, 0.0, 1.0);
    float d = saturate(c.a + bayer4(cell) * 0.075);
    float index = floor(d * (u_num_chars - 1.0) + 0.5);
    float2 uv = frac(cell);
    uv.x = (index + uv.x) / u_num_chars;
    float alpha = u_atlas.SampleLevel(s_linear, uv, 0).r;
    return float4(c.rgb * (1.20 - 0.20 * c.rgb) * alpha * brightness, 1.0);
}
"""

# =============================================================================
# GARGANTUA BLACK HOLE (Relativistic Geodesic Lensing)
# =============================================================================

# The four plasma noise domains only access integer corners in [-14, 47].
# Cache the original hash in full precision on this GPU, once per device.
NOISE_GRID_PS_HLSL = """
float hash12(float2 p) {
    float3 p3 = frac(float3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return frac((p3.x + p3.y) * p3.z);
}

float main(float4 pos : SV_Position) : SV_Target {
    return hash12(floor(pos.xy) - 64.0);
}
"""

BLACKHOLE_PS_HLSL = """
cbuffer BlackHoleCB : register(b0) {
    float u_aspect;
    float u_time;
    float u_spin;
    float u_cam_yaw;

    float u_cam_pitch;
    float u_zoom;
    float2 _pad0;

    float3 u_accent;
    float  _pad1;
    float3 u_hot;
    float customLight;

};

struct PSIn {
    float4 pos : SV_Position;
    float2 uv  : TEXCOORD0;
};

float2 rot2(float2 v, float a) {
    float c = cos(a), s = sin(a);
    return float2(v.x * c - v.y * s, v.x * s + v.y * c);
}

Texture2D<float> noiseGrid : register(t0);
SamplerState s_point : register(s0);

float hash13(float3 p3) {
    p3 = frac(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return frac((p3.x + p3.y) * p3.z);
}

float vnoise(float2 p) {
    float2 i = floor(p), f = frac(p);
    f = f * f * (3.0 - 2.0 * f);
    float4 corners = noiseGrid.GatherRed(s_point, (i + 65.0) * (1.0 / 128.0));
    return lerp(lerp(corners.w, corners.z, f.x), lerp(corners.x, corners.y, f.x), f.y);
}

float fbm(float2 p) {
    // 2-octave fast turbulence (saves 33% ALU per geodesic step!)
    float v = 0.62 * vnoise(p);
    v += 0.38 * vnoise(p * 2.09 + float2(13.1, 7.7));
    return v;
}

float3 bbAccent(float T) {
    float3 c = lerp(u_accent * 0.55, u_accent * 1.30, smoothstep(0.04, 0.48, T));
    c = lerp(c, lerp(u_accent, u_hot, 0.72), smoothstep(0.46, 0.95, T));
    return lerp(c, float3(1.0, 1.0, 1.0), smoothstep(0.95, 1.38, T));
}

float3 evalPlasma(float3 p, float3 rDir, float vFall, out float dOut) {
    float r = length(p.xz);
    [branch] if (r < 2.05 || r > 9.40) { dOut = 0.0; return float3(0.0, 0.0, 0.0); }
    float rn = (r - 2.05) / 7.35;
    float ang = atan2(p.z, p.x);
    float kep = 3.4 / pow(max(r * 0.42, 0.55), 1.32);
    float sA = ang - u_spin * kep * 0.45 + log(r) * 4.2;
    float sB = ang - u_spin * kep * 0.28 - log(r) * 2.4;
    float2 sp1 = float2(cos(sA), sin(sA)) * (1.8 + rn * 3.2);
    float2 sp2 = float2(cos(sB), sin(sB)) * (2.6 + rn * 3.8);
    float rings = 0.52 + 0.48 * sin(r * 4.6 - u_spin * 1.1 + vnoise(sp1) * 3.2);
    float turb = fbm(sp1 * 1.15 + float2(r * 1.1, 0.0)) * 0.65 + vnoise(sp2 * 2.1) * 0.35;
    float radP = smoothstep(0.0, 0.045, rn) * pow(max(0.0, 1.0 - rn), 1.45);
    float rim = exp(-pow((r - 2.32) * 2.8, 2.0)) * 1.25;
    float beam = clamp(1.0 + 0.55 * dot(normalize(float3(-p.z, 0.0, p.x)), -rDir), 0.48, 1.78);
    float dens = (radP * (0.48 + 1.45 * turb * rings) + rim * 0.95) * vFall;
    float T = clamp((1.32 * (1.0 - rn * 0.68) * (0.65 + 0.62 * turb) + rim * 0.65) * beam * 1.05, 0.0, 1.60);
    dOut = clamp(dens, 0.0, 2.0);
    return bbAccent(T) * dens * (1.15 + 0.45 * beam);
}

float3 evalStars(float3 rd) {
    float3 p = rd * 74.0;
    float3 cell = floor(p);
    float3 f = frac(p) - 0.5;
    float h = hash13(cell);
    [branch] if (h < 0.985) return float3(0.0, 0.0, 0.0);
    float3 jit = float3(frac(h * 17.3), frac(h * 43.1), frac(h * 89.7)) - 0.5;
    float star = smoothstep(0.22, 0.04, length(f - jit * 0.55));
    return lerp(float3(0.88, 0.94, 1.0), u_accent * 0.45 + 0.68, frac(h * 137.0)) * star * 0.9;
}

float4 main(PSIn inp) : SV_Target {
    float2 uv_n = float2(inp.uv.x * 2.0 - 1.0, 1.0 - inp.uv.y * 2.0);
    float2 p2d = rot2(float2(uv_n.x * u_aspect, uv_n.y), -0.155);

    float3 ro = float3(0.0, 0.0, 14.2);
    float3 rd = normalize(float3(p2d, -2.05*u_zoom));
    float pitch = clamp(0.14 + u_cam_pitch, -0.78, 0.78);
    ro.yz = rot2(ro.yz, pitch); rd.yz = rot2(rd.yz, pitch);
    ro.xz = rot2(ro.xz, u_cam_yaw); rd.xz = rot2(rd.xz, u_cam_yaw);

    float3 pos = ro, dir = normalize(rd);
    float3 Lv = cross(pos, dir);
    float h2 = dot(Lv, Lv);
    float3 acc = float3(0.0, 0.0, 0.0);
    float trans = 1.0, minR = 100.0;
    bool hitH = false;

    [loop]
    for (int i = 0; i < 46; i++) {
        float r2 = dot(pos, pos);
        float r = sqrt(r2);
        minR = min(minR, r);
        if (r < 1.05) { hitH = true; break; }
        if (r > 24.0 && dot(pos, dir) > 0.0) break;
        float dt = clamp(r * 0.165, 0.085, 0.88);
        float3 prev = pos;
        dir = normalize(dir + (-1.5 * h2 * pos / (r2 * r2 * r)) * dt);
        pos += dir * dt;

        // A step moves <= 0.88. Above 10.4 neither its endpoint nor a
        // mid-plane intersection can be inside the disk (9.4) or jets.
        if (r > 10.4) continue;
        float dh = 0.22 + 0.032 * r;
        [branch] if (abs(pos.y) < dh * 2.2 && r > 2.02 && r < 9.5) {
            float dVal = 0.0;
            float3 pc = evalPlasma(pos, dir, exp(-pow(pos.y / dh, 2.0)), dVal);
            if (dVal > 0.002) { acc += pc * dt * 0.78 * trans; trans *= exp(-dVal * dt * 0.42); }
        }
        [branch] if ((prev.y > 0.0 && pos.y <= 0.0) || (prev.y < 0.0 && pos.y >= 0.0)) {
            float fr = abs(prev.y) / max(1e-5, abs(prev.y - pos.y));
            float dVal = 0.0;
            float3 dc = evalPlasma(lerp(prev, pos, fr), dir, 1.0, dVal);
            if (dVal > 0.002) { acc += dc * 0.55 * trans; trans *= exp(-dVal * 0.35); }
        }
        if (trans < 0.025) break;
    }

    float pr = exp(-pow((minR - 1.54) * 7.8, 2.0)) * 1.25;
    if (!hitH) {
        acc += evalStars(dir) * trans + lerp(u_accent, lerp(1.0, u_hot, customLight), 0.78) * pr * 1.15 * trans;
    } else {
        acc += lerp(u_accent, lerp(1.0, u_hot, customLight), 0.70) * pr * 0.45 * trans;
    }
    float vig = 1.0 - clamp(dot(uv_n * 0.86, uv_n * 0.86) - 0.62, 0.0, 0.65);
    float3 col = (1.0 - exp(-acc * 1.42)) * vig;
    float lum = dot(col, float3(0.30, 0.59, 0.11));
    return float4(col, saturate(0.55 * lum + 0.48 * max(col.r, max(col.g, col.b))));
}
"""


# =============================================================================
# Packed C Constant Buffer Structures (16-byte HLSL aligned, zero allocation!)
# =============================================================================

class CompCB(ctypes.Structure):
    _fields_ = [
        ("grid_x", ctypes.c_float), ("grid_y", ctypes.c_float),
        ("num_chars", ctypes.c_float), ("brightness", ctypes.c_float),
    ]


class BlackHoleCB(ctypes.Structure):
    _fields_ = [
        ("aspect", ctypes.c_float), ("time", ctypes.c_float),
        ("spin", ctypes.c_float), ("cam_yaw", ctypes.c_float),
        ("cam_pitch", ctypes.c_float), ("zoom", ctypes.c_float),
        ("p0", ctypes.c_float), ("p1", ctypes.c_float),
        ("acc_r", ctypes.c_float), ("acc_g", ctypes.c_float),
        ("acc_b", ctypes.c_float), ("p2", ctypes.c_float),
        ("hot", ctypes.c_float * 3), ("custom", ctypes.c_float),
    ]


# =============================================================================
# Scene Implementations
# =============================================================================

class BaseD3DScene:
    base_grid_h = 140
    presets: List[Tuple[float, float, float]] = [(1.0, 0.1, 0.18)]

    def __init__(self, mgr: "D3D11SceneManager") -> None:
        self.mgr = mgr
        self.preset_idx = 0
        self.look = DEFAULT_LOOK
        self._pair = self._colors = None

    def next_preset(self) -> int:
        self.preset_idx = (self.preset_idx + 1) % len(self.presets)
        return self.preset_idx

    def accent(self) -> Tuple[float, float, float]:
        return self.presets[self.preset_idx % len(self.presets)]

    def draw(self, dt, t, w, h, mx, my, density, vp_x: float = 0.0, vp_y: float = 0.0) -> None:
        raise NotImplementedError


class BlackHoleD3DScene(BaseD3DScene):
    base_grid_h = 122
    presets = [
        (1.00, 0.54, 0.14), (1.00, 0.12, 0.18), (0.16, 0.78, 1.00), (0.92, 0.94, 0.98),
    ]

    def __init__(self, mgr: "D3D11SceneManager") -> None:
        super().__init__(mgr)
        self.ps = mgr.get_ps("blackhole", BLACKHOLE_PS_HLSL)
        self.cb_gpu = mgr.dev.create_constant_buffer(ctypes.sizeof(BlackHoleCB))
        self.cb = BlackHoleCB()
        self.cy = self.cp = self.spin = 0.0

    def draw(self, dt, t, w, h, mx, my, density, vp_x: float = 0.0, vp_y: float = 0.0):
        raw_nx = (mx / float(max(1, w))) * 2.0 - 1.0
        raw_ny = (my / float(max(1, h))) * 2.0 - 1.0
        nx = math.tanh(raw_nx * 0.85) * 1.15
        ny = max(-1.1, min(1.1, raw_ny))
        a = 1.0 - math.exp(-4.8 * dt)
        self.cy += (nx * 0.65 + math.sin(t * 0.16) * 0.06 - self.cy) * a
        self.cp += (-ny * 0.42 + math.cos(t * 0.13) * 0.03 - self.cp) * a
        self.spin += dt*self.look["speed"]

        cb = self.cb
        cb.aspect = w / float(max(1, h)); cb.time = t; cb.spin = self.spin
        cb.cam_yaw = self.cy; cb.cam_pitch = self.cp
        pair = self.look["colors"] if self.look["custom"] else None
        if pair != self._pair:
            self._pair = pair
            self._colors = tuple(map(rgb, pair)) if pair else None
        cb.zoom = self.look["zoom"]
        cb.acc_r, cb.acc_g, cb.acc_b = self._colors[0] if pair else self.accent()
        cb.hot[:] = self._colors[1] if pair else (1.0, 0.98, 0.94)
        cb.custom = float(bool(pair))
        self.mgr.dev.update_cbuffer(self.cb_gpu, ctypes.byref(cb), ctypes.sizeof(cb))
        self.mgr.render_two_pass(w, h, self.base_grid_h, density, self.ps, self.cb_gpu, look=self.look, srv0=self.mgr._noise[2], vp_x=vp_x, vp_y=vp_y)


# =============================================================================
# Direct3D 11 Scene Manager (Multi-Monitor Shared Shaders + Per-Slot State!)
# =============================================================================

SCENE_PRESETS = {
    "blackhole": BlackHoleD3DScene.presets,
    **MOTION_PRESETS,
}


class D3D11SceneManager:
    def __init__(self, dev: D3D11Device) -> None:
        self.dev = dev
        self.target_rtv = None
        self._targets = OrderedDict()
        self._ps_cache: Dict[str, ctypes.c_void_p] = {}
        self._scenes: Dict[Tuple[str, int], BaseD3DScene | MotionScene | RestoredScene] = {}
        self._noise = None
        self._fields = {}
        self._links = self._link_time = None
        self._iris_tex = self.iris_srv = None
        self.atlases = {}
        self.mix = 1.0
        self.comp_ps = self.comp_cb_gpu = None
        try:
            for style, _ in STYLES:
                self.atlases[style] = dev.create_texture(style_atlas(style))
            self.comp_ps = dev.create_pixel_shader(COMPOSITE_PS_HLSL)
            self.comp_cb_gpu = dev.create_constant_buffer(ctypes.sizeof(CompCB))
            self.comp_cb = CompCB()
        except Exception:
            self.destroy()
            raise

    def destroy(self):
        for scene in self._scenes.values():
            _release(scene.cb_gpu)
        self._scenes.clear()
        for target in self._targets.values():
            for obj in target:
                _release(obj)
        self._targets.clear()
        for field in self._fields.values():
            for obj in field:
                _release(obj)
        self._fields.clear()
        for obj in self._noise or ():
            _release(obj)
        for obj in self._links or ():
            _release(obj)
        for atlas in self.atlases.values():
            for obj in atlas:
                _release(obj)
        for obj in (*self._ps_cache.values(), self.comp_cb_gpu, self.comp_ps,
                    self.iris_srv, self._iris_tex):
            _release(obj)
        self._ps_cache.clear()

    def get_ps(self, key: str, hlsl: str) -> ctypes.c_void_p:
        if key == "blackhole" and self._noise is None:
            init = self.get_ps("noise", NOISE_GRID_PS_HLSL)
            self._noise = self.dev.create_render_target(128, 128, DXGI_FORMAT_R32_FLOAT)
            self.dev.draw_pass(self._noise[1], 0, 0, 128, 128, init, self.comp_cb_gpu)
        if key == "eyes" and self.iris_srv is None:
            self._iris_tex, self.iris_srv = self.dev.create_texture(load_iris())
        if key not in self._ps_cache:
            self._ps_cache[key] = self.dev.create_pixel_shader(hlsl)
        return self._ps_cache[key]

    def liquid_field(self, aspect, ps, cb):
        # One transient target per aspect class, reused by all waves slots.
        width = 448 if aspect > 2.2 else 256
        if width not in self._fields:
            self._fields[width] = self.dev.create_render_target(width, 160, DXGI_FORMAT_R16G16B16A16_FLOAT)
        _, rtv, srv = self._fields[width]
        self.dev.draw_pass(rtv, 0, 0, width, 160, ps, cb)
        return srv

    def genesis_links(self, t, ps, cb):
        """The geometry is independent of the cursor, palette and display."""
        if self._links is None:
            self._links = self.dev.create_render_target(32, 2, DXGI_FORMAT_R32G32B32A32_FLOAT)
        if t != self._link_time:
            self.dev.draw_pass(self._links[1], 0, 0, 32, 2, ps, cb)
            self._link_time = t
        return self._links[2]

    def _grid_target(self, w, h, base_grid_h, density):
        aspect = max(0.5, w / float(max(1, h)))
        gh = max(60, int(round(base_grid_h * density)))
        gw = max(110, min(860, int(round(gh * aspect * 1.20))))
        size = gw, gh
        # Different scenes / aspect ratios must not rebuild textures every frame.
        if size not in self._targets:
            self._targets[size] = self.dev.create_render_target(gw, gh)
            if len(self._targets) > 6:  # Up to two scenes per display during a transition.
                for obj in self._targets.popitem(last=False)[1]:
                    _release(obj)
        else:
            self._targets.move_to_end(size)
        return size, self._targets[size]

    def render_two_pass(
        self, w, h, base_grid_h, density, ps1, cb1, srv0=None, srv1=None, vp_x=0.0, vp_y=0.0, look=DEFAULT_LOOK
    ) -> None:
        (gw, gh), (_, rtv, srv) = self._grid_target(w, h, base_grid_h, density)
        cb = self.comp_cb
        cb.brightness = look["brightness"]
        cb.grid_x, cb.grid_y, cb.num_chars = gw, gh, len(ASCII_RAMP)
        self.dev.update_cbuffer(self.comp_cb_gpu, ctypes.byref(cb), ctypes.sizeof(cb))
        self.dev.draw_pass(rtv, 0.0, 0.0, gw, gh, ps1, cb1, srv0=srv0, srv1=srv1)
        if self.mix < 1.0:
            self.dev.crossfade(self.mix)
        try:
            self.dev.draw_pass(self.target_rtv, vp_x, vp_y, w, h, self.comp_ps,
                               self.comp_cb_gpu, srv, self.atlases[look["style"]][1])
        finally:
            if self.mix < 1.0:
                self.dev.crossfade(1.0)

    def get(self, key: str, slot: int = 0) -> BaseD3DScene | MotionScene | RestoredScene:
        skey = (key, slot)
        if skey not in self._scenes:
            if key in ("abyssal", "crimson"):
                self._scenes[skey] = AbyssalD3DScene(self, single_eye=key == "crimson",
                                                     eye_mirror=-1.0 if slot % 2 else 1.0)
            elif key == "ferro":
                self._scenes[skey] = FerroD3DScene(self)
            elif key == "waves":
                self._scenes[skey] = WavesD3DScene(self)
            elif key == "blackhole":
                self._scenes[skey] = BlackHoleD3DScene(self)
            else:
                self._scenes[skey] = MotionScene(self, key)
        return self._scenes[skey]
