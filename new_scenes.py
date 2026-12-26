"""Interactive procedural scenes. Each shader runs once per ASCII cell."""
from __future__ import annotations

import ctypes
import math

from scene_catalog import LIGHTS, DEFAULT_LOOK, rgb
from orbital_scenes import KRONOS, RIFT
from kinetic_scenes import SKYLINE, GENESIS, LINK_POSITIONS


COMMON = """
cbuffer Motion : register(b0) {
    float aspect, seconds;
    float2 mouse;
    float2 lag; float inverseZoom; float pupilMode;
    float3 keyLight; float pixel;
    float3 fillLight; float flightRate;
};
struct PSIn { float4 pos : SV_Position; float2 uv : TEXCOORD0; };

static const float TAU = 6.28318530718;

float2 screen(float2 uv) {
    return (uv - 0.5) * float2(aspect * 2.0, -2.0) * inverseZoom;
}
float2 turn(float2 p, float a) {
    float s, c;
    sincos(a, s, c);
    return float2(p.x*c - p.y*s, p.x*s + p.y*c);
}
float sq(float x) { return x*x; }
float glow(float d, float invWidth) { return rcp(1.0 + sq(d * invWidth)); }
float hash(float2 p) {
    float3 q = frac(p.xyx * float3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return frac((q.x + q.y) * q.z);
}
float4 expose(float3 illumination, float2 uv) {
    float2 v = uv * 2.0 - 1.0;
    float edge = 1.0 - 0.29 * smoothstep(0.80, 1.95, dot(v,v));
    float3 c = (1.0 - exp2(-1.9 * max(illumination, 0.0))) * edge;
    float peak = max(c.r, max(c.g, c.b));
    float density = dot(c, float3(0.12,0.22,0.06)) + peak * 0.72;
    return float4(c, saturate(density));
}
"""

HYPERDRIVE = """
// Project the viewing ray onto the nearest face of an octagonal flight tube.
// The repeating section, flanges and windows are evaluated analytically.
float3 hull(float2 p, float t) {
    float a = atan2(p.y,p.x + 1e-6);
    float sector = floor(a * (8.0/TAU) + 0.5);
    float2 wall = turn(p, -sector * (TAU/8.0));
    float r = max(wall.x, 0.036);
    float u = wall.y/r;
    float z = 1.12/r;
    float v = z + t;
    float cell = floor(v);
    float s = frac(v);
    float k = abs(u);
    float rnd = hash(float2(cell,abs(sector)));
    float attenuation = smoothstep(0.07,0.37,r);
    float inv = min(200.0, 1.3*r / pixel);
    float slit = abs(s-0.50);
    float seam = 1.0 - smoothstep(0.38,0.488,slit);
    float3 metal = lerp(fillLight,keyLight,0.76);
    float3 col = metal*(0.035 + 0.085*rnd)*seam;
    // Raised plate seams, alternating diagonal braces, inset service panels.
    float rail = 0.41-k;
    float diag = abs(k - 0.34*slit - 0.14);
    float panel = max(k-0.123,slit-0.32);
    col *= lerp(1.0,0.13,step(panel,0.0));
    col += keyLight*glow(panel,inv)*0.50;
    col += metal*glow(diag,inv*0.69)*0.44*seam;
    col += keyLight*glow(rail,inv)*1.38 + fillLight*glow(rail-0.054,inv)*0.42;
    float dash = smoothstep(0.11,0.25,frac(5.0*v));
    float bank = step(0.39,rnd) * (1.0 - smoothstep(0.16,0.20,slit));
    col += (fillLight+0.19)*glow(k-0.064, 59.0)*(0.29 + 1.3*dash)*bank;
    col += keyLight*glow(k-0.30, 41.0)*seam*(0.78 + 0.62*cos(cell*1.94 + t));
    // Passing octagonal gates with travelling signal lights.
    float frame = min(s,1.0-s);
    float band = glow(frame,clamp(r*r/(pixel*0.92),6.0,53.0));
    float runner = glow(frac(a/TAU*4.0 - t*0.098)-0.5,8.0);
    float3 tube = lerp(keyLight,fillLight,0.5+0.5*sin(t*1.16 + floor(v+0.50)*2.0944));
    col += (tube+0.15) * band * (0.92 + 1.1*runner);
    col += tube * glow(frame,9.0)*0.37;
    float rivet = glow(length(float2(rail-0.072,frame*0.65)),41.0);
    col += (tube+0.62)*rivet*1.75;
    return col * attenuation * (0.73 + 0.24*runner);
}

float4 main(PSIn inp) : SV_Target {
    float2 p = screen(inp.uv);
    float t = seconds*flightRate;
    float2 focus = float2(0.31*aspect,0.40)*mouse
                 + float2(0.125*cos(0.42*seconds),0.09*sin(0.55*seconds));
    float2 q = p - focus;
    float r = max(0.005,length(q));
    float a = atan2(q.y,q.x+1e-6);
    float bank = 0.19*seconds + 0.34*sin(0.47*seconds) + 0.46*mouse.x;
    // More parallax for the nearest frames, with a gentler twist at infinity.
    float2 tunnel = turn(q + (mouse-lag)*min(r,1.5)*0.22, bank + 0.46*log2(1.0+r));
    float3 col = hull(tunnel,t);
    float rad = length(tunnel);
    // Rotating, slotted irises cross the view at a slower rate than the hull.
    float cycle = log2(max(0.03,rad))*0.48 - 0.43*t;
    float aperture = frac(cycle+0.5)-0.5;
    float ringID = floor(cycle+0.5);
    float spinDir = 2.0*step(0.5,frac(ringID*0.5))-1.0;
    float blade = abs(frac(a*(12.0/TAU) + spinDir*t*0.51)-0.5);
    float openings = 1.0-smoothstep(0.32,0.37,blade);
    float aa = max(0.013,pixel*0.64/r);
    float iris = (1.0-smoothstep(0.035,0.035+aa,abs(aperture)))*openings*smoothstep(0.19,0.39,r);
    float3 trim = lerp(keyLight,fillLight,0.5+0.5*spinDir);
    float highlight = glow(aperture-0.016, rcp(aa)) + 0.58*glow(blade-0.26,30.0);
    col = lerp(col, trim*0.12+(trim+0.22)*highlight*1.94, iris);
    float spin = a*3.0 + t*0.92;
    float flare = (0.4 + 0.6*sq(cos(spin))) * glow(rad-0.112,38.0);
    col += keyLight * (0.26*glow(rad,4.0) + flare*1.4);
    col += (fillLight+0.37)*glow(rad-0.064,102.0)*1.85;
    col += (keyLight+0.55)*glow(q.y,115.0)*glow(q.x,1.84)*0.35;
    // Radial particles follow stable angular lanes, stretching on acceleration.
    float lane = a*(176.0/TAU) + 0.34*sin(t*0.37);
    float laneID = floor(lane);
    float seed = hash(float2(laneID,14.0));
    float speed = 0.46+0.59*seed;
    float life = frac(t*speed*0.38+seed*9.3);
    float pos = 0.12 + 3.95*life*life*life;
    float beam = glow(frac(lane)-0.5, 7.0+7.0*r) * smoothstep(0.0,0.35,life);
    beam *= glow((r-pos)/max(0.20,pos),10.0);
    col += (lerp(keyLight,fillLight,seed) + 0.63)*beam*2.30;
    return expose(col,inp.uv);
}
"""


# Each slot owns only a small motion state and one 64-byte constant buffer.
# Shader bytecode and the two-pass compositor are shared by all outputs.
SHADERS = {
    "skyline": (148, SKYLINE),
    "genesis": (144, GENESIS),
    "kronos": (158, KRONOS),
    "rift": (152, RIFT),
    "hyperdrive": (146, HYPERDRIVE),
}
PRESETS = {key: [pair[0] for pair in choices] for key, choices in LIGHTS.items()}


class MotionCB(ctypes.Structure):
    _fields_ = [
        ("aspect", ctypes.c_float), ("seconds", ctypes.c_float),
        ("mx", ctypes.c_float), ("my", ctypes.c_float),
        ("lx", ctypes.c_float), ("ly", ctypes.c_float),
        ("inverse_zoom", ctypes.c_float), ("pupil", ctypes.c_float),
        ("key", ctypes.c_float * 3), ("pixel", ctypes.c_float),
        ("fill", ctypes.c_float * 3), ("flight_rate", ctypes.c_float),
    ]


class MotionScene:
    def __init__(self, mgr, key):
        self.mgr = mgr
        self.base_grid_h, source = SHADERS[key]
        self.lights = LIGHTS[key]
        self.look = DEFAULT_LOOK
        self.presets = PRESETS[key]
        self.preset_idx = 0
        self._loaded_palette = None
        self.ps = mgr.get_ps(key, COMMON + source)
        self.links_ps = mgr.get_ps("links", COMMON + LINK_POSITIONS) if key == "genesis" else None
        self.cb = MotionCB()
        self.cb.flight_rate = 1.29
        self.cb_gpu = mgr.dev.create_constant_buffer(ctypes.sizeof(self.cb))

    def next_preset(self):
        self.preset_idx = (self.preset_idx + 1) % len(self.lights)
        return self.preset_idx

    def draw(self, dt, t, w, h, mx, my, density, vp_x=0.0, vp_y=0.0):
        cb = self.cb
        cb.aspect = w / max(1, h)
        cb.seconds = t
        cb.inverse_zoom = 1.0 / self.look["zoom"]
        cb.pixel = 2.0 / max(60, round(self.base_grid_h*density))
        # Keep cross-bezel reactions bounded even on vertically offset monitors.
        x, y = 2.0*mx / max(1, w) - 1.0, 1.0 - 2.0*my / max(1, h)
        follow = 1.0 - math.exp(-9.0*dt)
        drift = 1.0 - math.exp(-3.7*dt)
        cb.mx += (math.tanh(x*1.25) - cb.mx)*follow
        cb.my += (math.tanh(y*1.25) - cb.my)*follow
        cb.lx += (cb.mx - cb.lx)*drift
        cb.ly += (cb.my - cb.ly)*drift
        palette = self.look["colors"] if self.look["custom"] else self.preset_idx
        if palette != self._loaded_palette:
            if isinstance(palette, int):
                cb.key[:], cb.fill[:] = self.lights[palette % len(self.lights)]
            else:
                cb.key[:], cb.fill[:] = map(rgb, palette)
            self._loaded_palette = palette
        self.mgr.dev.update_cbuffer(self.cb_gpu, ctypes.byref(cb), ctypes.sizeof(cb))
        links = None
        if self.links_ps:
            links = self.mgr.genesis_links(t, self.links_ps, self.cb_gpu)
        self.mgr.render_two_pass(w, h, self.base_grid_h, density, self.ps, self.cb_gpu,
                                 srv0=links, look=self.look,
                                 vp_x=vp_x, vp_y=vp_y)

