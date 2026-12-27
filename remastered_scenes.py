"""Anatomical eyes and full-frame liquid surfaces from the original desktop scenes."""
from __future__ import annotations

import ctypes
import math
import random

from scene_catalog import DEFAULT_LOOK, LIGHTS, PAIRS, rgb


EYES_SWARM_PS_HLSL = """
Texture2D u_iris : register(t0);
SamplerState s_point  : register(s0);
SamplerState s_linear : register(s1);

cbuffer EyesCB : register(b0) {
    float  u_aspect;
    float  u_time;
    float  u_mist;
    float  u_inv_zoom;

    float2 u_cursor;
    float  u_eye_count;
    float  _pad0;

    float3 u_accent;
    float  _pad1;

    float3 u_fill;
    float _pad3;

    float2 u_parallax; float2 padView;
    float4 u_eye_geom[17];   // (cx, cy, radius, tilt)
    float4 u_eye_state[17];  // (yaw, pitch, lidOpen, pupilScale)
    float4 u_eye_extra[17];  // (slitAmt, threat, mirrorX, seed)
};

struct PSIn {
    float4 pos : SV_Position;
    float2 uv  : TEXCOORD0;
};

static const float PI = 3.14159265359;

float2 rot2(float2 v, float a) {
    float c = cos(a), s = sin(a);
    return float2(v.x * c - v.y * s, v.x * s + v.y * c);
}

float hash12(float2 p) {
    float3 p3 = frac(float3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return frac((p3.x + p3.y) * p3.z);
}

float vnoise(float2 p) {
    float2 i = floor(p);
    float2 f = frac(p);
    f = f * f * (3.0 - 2.0 * f);
    return lerp(
        lerp(hash12(i), hash12(i + float2(1.0, 0.0)), f.x),
        lerp(hash12(i + float2(0.0, 1.0)), hash12(i + float2(1.0, 1.0)), f.x),
        f.y
    );
}

float shine(float x) {
    return rcp(1.0 + x*x);
}

float3 evalShadowMist(float2 p) {
    if (u_mist < 0.01) return 0;
    // Two extinction layers at different depths drift across each other.
    float time = u_time*0.10;
    float2 farP = p - u_parallax*0.18;
    float2 nearP = p + u_parallax*0.12;
    float2 warp = float2(vnoise(farP*1.4+float2(time,-time)),
                          vnoise(farP*1.85+float2(-time,time)+7.6))-0.5;
    float deep = vnoise(farP*float2(1.15,2.0) + 1.5*warp - float2(0,time));
    float curls = vnoise(nearP*float2(1.85,3.4) - 1.87*warp + float2(1.21*time,0));
    float detail = vnoise(nearP*6.2 + 3.2*warp - time);
    float wisps = 0.50*deep+0.36*curls+0.14*detail;
    float smoke = smoothstep(0.34,0.89,wisps) * (0.65+0.6*detail);
    float shaft = shine((p.y-0.5*warp.x + 0.30*sin(1.8*p.x-time))*2.5);
    float m = (0.47+0.27*shaft+0.15*exp(-length(p-u_cursor)*1.47))*smoke;
    m += 0.096*shine((wisps-0.63)*14.0)*shaft;
    return u_mist*lerp(u_accent,u_fill,0.22+0.35*curls)*m;
}

float4 renderSingleEye(float2 lp, float4 st, float4 ex) {
    float u = lp.x * ex.z;
    float v = -lp.y;

    float yaw      = st.x * ex.z;
    float pitch    = st.y;
    float lidOpen  = st.z;
    float pupScale = st.w;
    float slitAmt  = ex.x;
    float threat   = ex.y;
    float seed     = ex.w;

    static const float L_U = -1.36;
    static const float R_U =  1.38;
    float tEye = (u - L_U) / (R_U - L_U);
    float tc = saturate(tEye);
    bool inH = (tEye >= 0.0 && tEye <= 1.0);
    float sinTc = max(0.0, sin(PI * tc));

    float yMid = 0.055 * (1.0 - tc) - 0.065 * tc;
    float hUp  = 0.72 * pow(max(0.0, sin(PI * pow(tc, 0.78))), 1.06);
    float hLo  = 0.56 * pow(max(0.0, sin(PI * pow(tc, 0.90))), 1.18);
    float yClose = yMid + 0.14 * hLo;

    float pShift = 0.16 * pitch;
    float yTop = yClose - lidOpen * (yClose - (yMid - hUp + pShift));
    float yBot = yClose + lidOpen * ((yMid + hLo + 0.40 * pShift) - yClose);

    float dFromTop = v - yTop;
    float dFromBot = yBot - v;
    bool inside = inH && (dFromTop > 0.0) && (dFromBot > 0.0);

    float dAboveTop = yTop - v;
    float dBelowBot = v - yBot;
    float2 cornerV = float2((u < L_U) ? (u - L_U) : (u - R_U), v - yMid);
    float distEdge = inH ? max(max(dAboveTop, dBelowBot), 0.0) : length(cornerV);

    [branch] if (!inside) {
        float socketMask = exp(-pow(distEdge * 2.75, 1.65));
        if (socketMask < 0.015) return float4(0.0, 0.0, 0.0, 0.0);

        float curve = sqrt(sinTc);
        float belly = dAboveTop - (0.132+0.058*sinTc);
        float ridge = dAboveTop - (0.21+0.087*sinTc+0.021*cos(5.0*u));
        float hood = exp2(-50.0*belly*belly)*curve;
        float groove = shine(ridge*27.0)*curve;
        float fold = shine((ridge-0.11)*9.5)*sinTc;
        float under = shine((dBelowBot-0.089)*11.8)*curve;
        float skin = vnoise(lp*float2(14,23)+seed);
        float detail = 0.80+0.25*skin+0.16*hash12(floor(lp*57.0)+seed);
        float light = 0.58+0.54*shine((u+0.28)*1.86);
        float wakeGlow = 0.41+0.59*smoothstep(0.05,0.55,lidOpen);
        float3 skinCol = u_accent*(0.27*socketMask+0.65*hood + 0.55*fold + 0.49*under);
        // Soft, directional glints model the two thick rolls of the lid.
        float silk = shine((belly-0.018)*17.0)*curve;
        skinCol += (u_fill+0.28)*(0.66*silk+0.28*under+0.10*fold);
        skinCol *= (1.0-0.86*groove)*detail*light*wakeGlow;
        skinCol += u_fill*0.32*shine((dBelowBot-0.23+0.025*sin(7.0*u))*28.0)*sinTc*light;

        float lashEnv = pow(sinTc, 0.50) * (0.55 + 0.75 * tc);
        // The lash roots move with the lid. Tips fan outward and taper.
        float slT = tc - (0.16*tc + 0.02)*max(dAboveTop,0.0)
                  + 0.009*sin(tc*23.0+seed) + 0.14*max(dBelowBot,0.0);
        float life = 0.70 + 0.22*sin(tc*44.0+seed) + 0.08*sin(tc*103.0);
        float sp1 = pow(saturate(sin(slT * 139.0 + seed)), 6.0);
        float sp2 = pow(saturate(sin(slT * 203.0 - seed)), 8.0);
        float upLash = lashEnv * (0.041 + life*(0.105*sp1 + 0.072*sp2));
        float loLash = pow(sinTc, 0.78) * (0.018 + 0.045 * pow(saturate(sin(slT * 113.0)), 5.0));

        if (inH && ((dAboveTop >= -0.02 && dAboveTop <= upLash) || (dBelowBot >= -0.01 && dBelowBot <= loLash))) {
            skinCol *= 0.04;
        }
        float edge = shine(77.0 * (dAboveTop - upLash - 0.01));
        skinCol += u_fill * (edge * lashEnv * 0.28 * wakeGlow);
        float slitSeam = exp(-pow((v - yClose) * 28.0, 2.0)) * sinTc * (1.0 - smoothstep(0.03, 0.25, lidOpen)) * (0.35 + 0.45 * threat);
        skinCol += u_accent * slitSeam;
        return float4(skinCol, saturate(socketMask * 1.15));
    }

    static const float R_EYE = 1.48;
    float r2 = u * u + v * v;
    float sz = sqrt(max(0.0, R_EYE * R_EYE - r2));
    float3 N = float3(u, v, sz) / R_EYE;

    float cy = cos(yaw), sy_a = sin(yaw);
    float cp = cos(pitch), sp = sin(pitch);
    float lx  = N.x * cy - N.z * sy_a;
    float lz1 = N.x * sy_a + N.z * cy;
    float ly  = N.y * cp - lz1 * sp;
    float lz  = N.y * sp + lz1 * cp;

    // Rotate the eye into its own frame, then intersect the viewing ray
    // with the spherical corneal cap in front of the recessed iris.
    float3 local = float3(lx,ly,lz);
    float3 toCam = float3(-sy_a,-cy*sp,cy*cp);
    const float capZ = 0.39;
    const float radius = 0.665;
    float3 offset = local-float3(0,0,capZ);
    float b = dot(offset,toCam);
    float det = b*b-dot(offset,offset)+radius*radius;
    float3 cap = local + toCam*(sqrt(max(0,det))-b);
    float3 surface = (cap-float3(0,0,capZ))/radius;
    float3 T = refract(-toCam,surface,1.0/1.376);
    float2 iris = (cap.xy+T.xy*max(0,cap.z-0.858)/max(0.18,-T.z))/0.428;
    float r = length(iris);
    float mask = smoothstep(0.86,0.90,cap.z)*smoothstep(0.76,0.88,lz);
    float irisMask = (1.0-smoothstep(0.968,1.028,r))*mask;
    float3 L = normalize(float3(-0.48,-0.57,0.81));
    float nL = saturate(dot(N,L)*0.78+0.34);
    float eyeDepth = saturate(1.25*N.z-0.22);
    float3 linen = lerp(u_accent,1.0,0.70+0.24*eyeDepth);
    float sclLight = (0.37+0.82*nL)*(0.37+0.83*eyeDepth);
    // Fine branching vessels run under the wet sclera from each corner.
    float a = atan2(ly,lx+0.000001);
    float ridge = length(local.xy);
    float va = a + 0.068*sin(17.0*ridge+5.0*a+seed) + 0.017*cos(54.0*ridge-7.0*a);
    float vessels = shine(sin(va*8.0+seed)*6.7)+0.57*shine(sin(va*17.0-ridge*11.0+seed)*12.0);
    float veins = smoothstep(0.38,0.85,ridge)*saturate(vessels)*(0.69+0.30*threat);
    float3 eyeCol = lerp(linen,u_accent*0.69,veins) * sclLight;
    eyeCol *= 1.0-0.88*shine((ridge-0.45)*15.0);

    [branch] if (mask>0.0 && r<1.06) {
        float2 dir = iris/max(0.0001,r);
        float angle = atan2(iris.y,iris.x+0.000001);
        // The iris flexes radially as the pupil changes diameter. A separate
        // slit envelope retains the three user-selectable pupil shapes.
        float pupilR = 0.41*pupScale;
        float slitHeight = 0.61+0.10*pupScale;
        float sy = abs(iris.y)/slitHeight;
        float width = (0.064 + 0.106*pupScale)*max(0.0,1.0-sy*sy);
        float slit = max(abs(iris.x)-width,(sy-1.0)*0.33);
        float aperture = lerp(r-pupilR,slit,slitAmt);
        float q = saturate((r-pupilR*(1.0-0.54*slitAmt)) /
                           (1.0-pupilR*(1.0-0.54*slitAmt)));
        float drive = 0.041*sin(u_time*1.21+seed) + 0.054*(1.0-pupScale);
        float twist = (1.0-q)*(drive+0.034*sin(7.0*angle+4.3*q+seed));
        float2 radial = rot2(dir,twist);
        float3 silk = u_iris.SampleLevel(s_linear,0.5+radial*(0.101+q*0.391),0).rgb;
        float3 root = u_iris.SampleLevel(s_linear,0.5+rot2(radial,0.21-0.12*q)*(0.42-0.26*q),0).rgb;
        float spokes = sin(32.0*angle+4.1*silk.x+twist*34.0+seed);
        float grain = saturate(0.61*silk.x+0.39*root.x + 0.20*spokes);
        float filaments = smoothstep(0.20,0.97,grain);
        float collar = shine(24.0*(q-0.22-0.13*(root.r-0.48)-0.046*spokes));
        float bloom = smoothstep(-0.55,0.87,dir.y-0.28*dir.x);
        float ring = 1.0-smoothstep(0.79,1.01,r);
        float3 pigment = lerp(u_accent,u_fill,0.33*(1.0-q)+0.13*bloom);
        float furrow = 0.5+0.5*sin(17.0*angle + 2.8*root.x + 8.0*twist + seed);
        float3 strands = pigment*(0.102+1.04*filaments+0.24*silk.g)*(0.58+0.42*bloom+0.16*threat);
        strands *= 0.62+0.53*furrow;
        strands += (u_fill+0.24)*(collar*(0.14+0.72*root.r)+0.16*root.g*filaments);
        strands += (0.50+u_accent)*silk.g*silk.g*0.36;
        float3 irisLight = strands*(0.075+0.925*ring) + u_accent*0.27*shine((r-0.89)*38.0);
        irisLight *= 0.22+0.78*smoothstep(0.01,0.22,q);
        float pupilEdge = shine((aperture-0.029)*52.0);
        irisLight += (u_fill+0.22)*pupilEdge*(0.46+0.57*filaments);
        irisLight *= smoothstep(-0.008,0.023,aperture);
        eyeCol = lerp(eyeCol,irisLight,irisMask);
    }

    // Soft light leaking beneath the overhang. The shadow tightens at
    // the tear ducts and follows the eyelid throughout a blink.
    float reach = 0.21 + 0.33*sinTc + 0.11*N.x;
    float upper = smoothstep(0.024,reach,dFromTop);
    float lower = smoothstep(0.0,0.23,dFromBot);
    float cavity = (0.12+0.88*upper)*(0.36+0.64*lower)*smoothstep(0.01,0.68,sinTc);
    eyeCol *= 0.055 + 0.105*u_accent + cavity*(0.88+0.10*irisMask);
    float wet = shine(63.0*(dFromBot-0.027))*sinTc;
    wet *= 0.20 + 0.88*shine((u+0.39*yaw-0.30)*3.7) + 0.62*shine((u+0.43)*7.1);
    eyeCol += (u_fill*0.69+0.56) * wet * lidOpen;

    // Evaluate studio reflections on the wet cap itself, independently
    // of the refracted iris and of the angle of the underlying sclera.
    float yRot = surface.z*cp-surface.y*sp;
    float3 world = float3(surface.x*cy+yRot*sy_a,surface.y*cp+surface.z*sp,yRot*cy-surface.x*sy_a);
    float3 front = normalize(lerp(N,world,mask));
    float3 R = reflect(float3(0,0,-1),front);
    float2 pane = R.xy+float2(0.31,0.31);
    pane.y += 0.40*pane.x*pane.x - 0.17*pane.x;
    float lamp = exp2(-dot(pane*pane,float2(13,51)));
    float2 spot = pane+float2(0.041,0.008);
    float key = exp2(-dot(spot*spot,float2(48,146)));
    float cut = 0.68+0.32*smoothstep(0.0,0.027,abs(pane.x+0.014));
    float2 pin = R.xy+float2(0.06,0.43);
    float bead = exp2(-dot(pin,pin)*340.0);
    float shineBand = shine((R.y+0.23+0.21*R.x*R.x)*26.0)*smoothstep(0.24,0.88,R.z);
    float lowerArc = shine((R.y-0.72+0.39*R.x*R.x)*19.0)*smoothstep(0.17,0.68,R.z);
    float3 reflection = ((0.26*lamp+1.42*key)*cut+1.58*bead)*smoothstep(0.11,0.46,R.z);
    reflection += (0.62+u_fill*0.34)*(0.54*shineBand+0.61*lowerArc)*mask;
    eyeCol += reflection * smoothstep(0.04,0.32,dFromTop)*smoothstep(0.0,0.088,dFromBot);
    return float4(saturate(eyeCol), 1.0);
}

float4 main(PSIn inp) : SV_Target {
    float2 uv_n = float2(inp.uv.x * 2.0 - 1.0, 1.0 - inp.uv.y * 2.0);
    float2 p2d = float2(uv_n.x * u_aspect, uv_n.y) * u_inv_zoom;
    float3 col = evalShadowMist(p2d);

    int count = int(u_eye_count + 0.5);
    [loop]
    for (int i = count-1; i >= 0; --i) {
        float4 g = u_eye_geom[i];
        float2 d = p2d - g.xy;
        float r = g.z;
        [branch] if (dot(d, d) > r * r * 3.20) continue;
        float2 lp = rot2(d, -g.w) / r;
        [branch] if (abs(lp.y)>1.62) continue;
        float4 res = renderSingleEye(lp, u_eye_state[i], u_eye_extra[i]);
        float depth = saturate((0.38-r)*3.25)*u_mist;
        float3 lit = res.rgb*(1.0-depth*0.29) + col*depth*0.36;
        col = lerp(col, lit, res.a * (1.0-smoothstep(2.53,3.2,dot(lp,lp))));
    }

    float vig = 1.0 - clamp(dot(uv_n * 0.88, uv_n * 0.88) - 0.62, 0.0, 0.65);
    col = saturate(col) * vig;
    float lum = dot(col, float3(0.30, 0.59, 0.11));
    float maxCh = max(col.r, max(col.g, col.b));
    return float4(col, saturate(0.54 * lum + 0.50 * maxCh));
}
"""

LIQUID = """
cbuffer FerroCB : register(b0) {
    float  u_aspect;
    float  u_time;
    float  u_flow;
    float  u_count;

    float3 u_accent;
    float  u_iridescent;

    float3 u_fill;
    float u_inv_zoom;

    float4 u_bounds;  // origin and extent on the original liquid plane
    float4 u_trail[6];    // xy used per node
    float4 u_ripples[12]; // origin.xy, propagation distance, damped amplitude
    float4 u_directions[12]; // unit velocity.xy
};

struct PSIn {
    float4 pos : SV_Position;
    float2 uv  : TEXCOORD0;
};

Texture2D<float4> field : register(t0);
SamplerState linearSampler : register(s1);

float4 readField(float2 xz) {
    return field.SampleLevel(linearSampler,(xz-u_bounds.xy)/u_bounds.zw,0);
}

float2 hash22(float2 p) {
    p = float2(dot(p, float2(127.1, 311.7)), dot(p, float2(269.5, 183.3)));
    return frac(sin(p) * 43758.5453);
}

float vnoise(float2 p) {
    float2 i = floor(p);
    float2 f = frac(p);
    float2 u = f * f * (3.0 - 2.0 * f);
    float a = hash22(i).x;
    float b = hash22(i + float2(1.0, 0.0)).x;
    float c = hash22(i + float2(0.0, 1.0)).x;
    float d = hash22(i + float2(1.0, 1.0)).x;
    return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
}

"""

# Classic ferrofluid evaluates height and normals directly at each ray sample.
# The waves field above is deliberately not involved in this shader.
FERRO_PS_HLSL = """
cbuffer FerroCB : register(b0) {
    float  u_aspect;
    float  u_time;
    float  u_flow;
    float  u_cursor_gain;

    float3 u_accent;
    float  u_iridescent;

    float4 u_trail[6];    // xy used per node

    float3 u_fill;
    float  u_inv_zoom;
};

struct PSIn {
    float4 pos : SV_Position;
    float2 uv  : TEXCOORD0;
};

float2 hash22(float2 p) {
    p = float2(dot(p, float2(127.1, 311.7)), dot(p, float2(269.5, 183.3)));
    return frac(sin(p) * 43758.5453);
}

float vnoise(float2 p) {
    float2 i = floor(p);
    float2 f = frac(p);
    float2 u = f * f * (3.0 - 2.0 * f);
    float a = hash22(i).x;
    float b = hash22(i + float2(1.0, 0.0)).x;
    float c = hash22(i + float2(0.0, 1.0)).x;
    float d = hash22(i + float2(1.0, 1.0)).x;
    return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
}

// Ultra-light GPU analytical spike lattice (~0.28ms Pass 1 — 4x faster than Voronoi!)
float spikeLattice(float2 p) {
    float2 s1 = sin(p * 3.14159 + float2(u_flow * 1.15, -u_flow * 0.85));
    float2 s2 = cos(float2(p.x * 2.72 + p.y * 1.57, -p.x * 1.57 + p.y * 2.72) + u_flow * 0.9);
    float v1 = max(0.0, s1.x * s1.y);
    float v2 = max(0.0, s2.x * s2.y);
    float peak = saturate((v1 * 0.65 + v2 * 0.55) * 1.18);
    return peak * peak * peak;
}

float2 evalFerroHeight(float2 xz, float rayY) {
    float magField = 0.0;
    float2 pullVec = float2(0.0, 0.0);
    [unroll]
    for (int i = 0; i < 6; i++) {
        float2 diff = u_trail[i].xy - xz;
        float d2 = dot(diff, diff);
        float w = (i == 0) ? u_cursor_gain : (0.58 * pow(0.76, float(i)));
        float fall = exp(-d2 * (0.48 + 0.14 * float(i)));
        magField += fall * w;
        pullVec += diff * fall * w * 0.35;
    }

    float centerPulse = exp(-dot(xz, xz) * 0.18) * (0.42 + 0.18 * sin(u_flow * 1.1));
    float2 orb1 = float2(cos(u_flow * 0.38) * 2.1, sin(u_flow * 0.51) * 1.1);
    float2 orb2 = float2(cos(u_flow * 0.31 + 2.8) * 2.3, sin(u_flow * 0.43 + 1.5) * 1.2);
    float ambMag = exp(-dot(xz - orb1, xz - orb1) * 0.36) * 0.42
                 + exp(-dot(xz - orb2, xz - orb2) * 0.36) * 0.38;

    float totalMag = clamp(magField + centerPulse + ambMag, 0.0, 2.2);
    // Each spike peaks at one and the two noise octaves sum to +/-0.23.
    float moundH = clamp(totalMag, 0.0, 1.5) * 0.42;
    float spikeMax = smoothstep(0.14, 0.95, totalMag) * (0.72 + 0.58 * totalMag);
    [branch] if (rayY > 0.231 + moundH + spikeMax)
        return float2(-10.0, 0.0);
    float2 warp = float2(
        vnoise(xz * 0.55 + float2(u_flow * 0.28, -u_flow * 0.19)),
        vnoise(xz * 0.55 + float2(-u_flow * 0.22, u_flow * 0.31) + 7.3)
    ) - 0.5;
    float2 p = xz + warp * 0.72;
    float baseWave = (vnoise(p * 0.85 + float2(u_flow * 0.24, u_flow * 0.14)) - 0.5) * 0.32
                   + (vnoise(p * 1.75 - float2(u_flow * 0.35, -u_flow * 0.22)) - 0.5) * 0.14;

    float spH = 0.0;
    if (totalMag > 0.14) {
        float2 sc = (xz - pullVec * 0.45) * 2.20;
        spH = (spikeLattice(sc) * 0.74 + spikeLattice(sc * 1.78 + float2(3.7, -2.1)) * 0.26)
            * smoothstep(0.14, 0.95, totalMag) * (0.72 + 0.58 * totalMag);
    }
    return float2(baseWave + moundH + spH, clamp(totalMag * 0.52 + spH * 0.55, 0.0, 1.6));
}

float3 calcNormal(float2 xz, float hC) {
    static const float e = 0.022;
    float hR = evalFerroHeight(xz + float2(e, 0.0), -10.0).x;
    float hU = evalFerroHeight(xz + float2(0.0, e), -10.0).x;
    return normalize(float3(hC - hR, e, hC - hU));
}

float3 oilIrid(float fres, float h) {
    return 0.5 + 0.5 * cos(6.28318 * (fres * 1.45 + h * 0.65 + u_flow * 0.06 + float3(0.05, 0.35, 0.68)));
}

float4 main(PSIn inp) : SV_Target {
    float2 uv_n = float2(inp.uv.x * 2.0 - 1.0, 1.0 - inp.uv.y * 2.0);
    float2 p2d = float2(uv_n.x * u_aspect, uv_n.y) * u_inv_zoom;

    float3 ro = float3(0.0, 4.2, 2.25);
    float3 fwd = normalize(float3(0.0, 0.0, -0.15) - ro);
    float3 right = normalize(cross(fwd, float3(0.0, 1.0, 0.0)));
    float3 up = cross(right, fwd);
    float3 rd = normalize(fwd * 1.65 + right * p2d.x + up * p2d.y);

    float tStart = max(0.0, (1.85 - ro.y) / min(-0.05, rd.y));
    float tEnd   = (-0.55 - ro.y) / min(-0.05, rd.y);
    float t = tStart, prevT = tStart;
    float2 hitInfo = float2(0.0, 0.0);
    float dt = (tEnd - tStart) / 16.0;

    [loop]
    for (int i = 0; i < 16; i++) {
        float3 pos = ro + rd * t;
        float2 he = evalFerroHeight(pos.xz, i == 15 ? -10.0 : pos.y);
        hitInfo = he;
        if (pos.y - he.x <= 0.0) {
            float lo = prevT, hi = t;
            [unroll]
            for (int k = 0; k < 2; k++) {
                float mid = 0.5 * (lo + hi);
                float3 mp = ro + rd * mid;
                float2 mhe = evalFerroHeight(mp.xz, mp.y);
                if (mp.y - mhe.x <= 0.0) { hi = mid; hitInfo = mhe; }
                else { lo = mid; }
            }
            t = hi;
            break;
        }
        prevT = t;
        t += dt;
    }

    float3 pos = ro + rd * t;
    float3 N = calcNormal(pos.xz, hitInfo.x);
    float3 V = -rd;
    float3 L1 = normalize(float3(-0.45, 0.78, 0.42));
    float3 toC = float3(u_trail[0].x, 1.85, u_trail[0].y) - pos;
    float cDist = length(toC);
    float3 L2 = toC / max(0.001, cDist);
    float cAtt = 2.6 / (0.65 + cDist * cDist * 0.45);
    float3 L3 = normalize(float3(0.60, 0.42, -0.68));

    float fres = pow(1.0 - max(0.0, dot(N, V)), 3.0);
    float spec1 = pow(max(0.0, dot(N, normalize(L1 + V))), 54.0) * 1.15;
    float spec2 = pow(max(0.0, dot(N, normalize(L2 + V))), 38.0) * cAtt * 0.95;
    float spec3 = pow(max(0.0, dot(N, normalize(L3 + V))), 28.0) * 0.75;

    float3 R = reflect(-V, N);
    float envB = pow(sin(R.x * 3.8 + R.z * 2.2) * 0.5 + 0.5, 4.0) * 0.28 + pow(smoothstep(0.15, 0.88, R.y), 2.5) * 0.22;
    float3 acc = (u_iridescent > 0.5) ? oilIrid(fres, hitInfo.x) : u_accent;

    float peakLift = smoothstep(0.15, 1.05, hitInfo.x);
    float3 baseCol = acc * (0.12 + 0.44 * max(0.0, dot(N, L1)) + 0.52 * max(0.0, dot(N, L2)) * cAtt) * (0.50 + 1.05 * hitInfo.y);
    float3 rimCol  = lerp(acc * 1.45, u_fill, 0.36) * (fres * (0.85 + 0.65 * hitInfo.y) + envB * (0.55 + 0.75 * peakLift));
    float3 specCol = lerp(acc, u_fill, 0.88) * (spec1 * 1.35 + spec2 * 1.35 + spec3 * 0.95);

    float vig = 1.0 - clamp(dot(uv_n * 0.84, uv_n * 0.84) - 0.54, 0.0, 0.70);
    float3 col = (1.0 - exp(-(baseCol + rimCol + specCol) * 1.48)) * vig;
    float lum = dot(col, float3(0.30, 0.59, 0.11));
    float maxCh = max(col.r, max(col.g, col.b));
    return float4(col, saturate(0.55 * lum + 0.48 * maxCh));
}
"""

WAVES_FIELD = LIQUID + """
// Propagating waves with an asymmetric crest profile. Carry the two
// analytic height derivatives alongside elevation, including the phase warp.
float3 swell(float2 p, float2 k, float phase, float amplitude, float crest,
             float3 bend) {
    float s, c;
    sincos(dot(k,p)+phase+bend.x,s,c);
    float h = s + crest*(s*s-0.5);
    float slope = c*(1.0+2.0*crest*s);
    return amplitude*float3(h,(k+bend.yz)*slope);
}

float4 main(PSIn inp) : SV_Target {
    float2 p = u_bounds.xy + inp.uv*u_bounds.zw;
    float t = u_flow;
    float3 bend = swell(p,float2(0.72,-0.61),-0.57*t,0.76,0.1,0);
    float3 wind = swell(p,float2(-0.44,1.15),0.62*t,0.46,0.0,0);
    float3 wave = swell(p,float2(0.71,1.55),-1.41*t,0.32,0.35,bend);
    wave += swell(p,float2(-1.37,1.21),-1.23*t+1.73,0.216,0.25,wind);
    wave += swell(p,float2(1.83,-2.57),1.96*t+0.45,0.105,0.26,1.21*bend);
    wave += swell(p,float2(2.46,3.72),-2.34*t,0.063,0.26,1.64*wind);
    wave += swell(p,float2(-2.68,5.68),-2.93*t+0.84,0.026,0.18,2.4*bend);
    // Gentle tangential current below the pointer. A directional gradient
    // instead of a round depression prevents a specular ring at rest.
    float2 delta = p-u_trail[0].xy;
    float2 windDir = float2(0.81,-0.59);
    float tilt = dot(delta,windDir);
    float drift = 0.082*exp(-0.79*dot(delta,delta));
    wave += drift*float3(tilt,windDir-1.58*delta*tilt);
    float3 wake = 0;
    [loop] for (int i=0; i<int(u_count); ++i) {
        float4 packet = u_ripples[i];
        float2 d = p-packet.xy;
        float2 forward = u_directions[i].xy;
        float along = dot(forward,d);
        float2 stretched = d-0.36*along*forward;
        float r = sqrt(dot(d,stretched)+0.12);
        float z = r-packet.z;
        // Taper towards the advancing edge. The two sides of the wake
        // keep moving outwards as the pointer changes direction.
        float falloff = saturate(0.55-0.74*along/r);
        float lobe = falloff*falloff*(3.0-2.0*falloff);
        float2 dr = stretched/r;
        float2 gradLobe = -4.44*falloff*(1.0-falloff)*(forward-dr*along/r)/r;
        float s,c;
        sincos(6.8*z,s,c);
        float envelope = packet.w*exp(-2.4*z*z);
        wake += envelope*float3(s*lobe,(6.8*c-4.8*z*s)*lobe*dr+s*gradLobe);
    }
    // Limit interference peaks smoothly while keeping the gradient exact.
    float scale = rsqrt(1.0+44.0*wake.x*wake.x);
    wave += float3(wake.x*scale, wake.yz*scale*scale*scale);
    return float4(wave.x, wake.x, wave.yz);
}
"""

WAVES_PS_HLSL = LIQUID + """
float band(float x, float width) {
    x *= width;
    return 1.0/(1.0+x*x);
}

float4 waveSample(float2 uv) {
    float2 p2d = float2(uv.x*u_aspect,uv.y) * u_inv_zoom;
    float3 ro = float3(0.0,4.15,2.35);
    float3 fwd = normalize(float3(0.0,-4.15,-2.50));
    float3 rd = normalize(fwd*1.65+float3(p2d.x,-fwd.z*p2d.y,fwd.y*p2d.y));
    // Cast from above the highest possible crest to the deepest trough.
    float3 down = rd / (-rd.y);
    float3 pos = ro+down*(ro.y-1.06);
    float gap = 2;
    float4 hit;
    int n = (int)clamp(12+10*length(down.xz),16,36);
    float stepY = 2.12/n;
    [loop] for (int i=0;i<=n;++i) {
        hit = readField(pos.xz);
        float d = pos.y-hit.x;
        if (d <= 0.0) {
            float a = stepY*d/(gap-d);
            float3 mid = pos+down*a;
            hit = readField(mid.xz);
            float slope = 1.0+dot(down.xz,hit.zw);
            float b = clamp(a+(mid.y-hit.x)/max(0.15,slope),-stepY,0.0);
            pos += down*b;
            hit = readField(pos.xz);
            break;
        }
        gap = d;
        pos += down*stepY;
    }
    float3 N = normalize(float3(-hit.z,1,-hit.w));
    float3 R = reflect(rd,N);
    float fresnel = pow(1.0-saturate(dot(N,-rd)),2.6);
    float3 lamp = normalize(float3(-0.59+0.23*sin(u_flow*0.27),0.65,-0.52));
    float key = saturate(dot(N,lamp));
    float crest = smoothstep(-0.29,0.59,hit.x);
    float3 accent = u_accent, fill = u_fill;
    if (u_iridescent>0.5) {
        float phase = 0.38*hit.x+0.16*R.z+0.29*fresnel+0.049*u_flow+0.031*pos.x;
        accent = 0.54+0.43*cos(6.28318*(phase+float3(0.03,0.30,0.64)));
        fill = accent.gbr;
    }
    float depth = smoothstep(-0.61,0.25,hit.x);
    float3 body = lerp(fill,accent,0.33+0.62*depth);
    float shade = 0.25+0.75*depth;
    float3 color = body*(0.13+0.66*key*key+0.32*crest)*shade;
    // Broad metallic reflections, a narrower reflected strip, and a shadow
    // from the next crest along the light direction.
    float horizon = R.y+0.31*R.x-0.24*R.z;
    float soft = band(horizon-0.38,4.8);
    float strip = band(horizon-0.43,22.0);
    float glint = band(R.z+0.31*R.x+0.23,23.0);
    float ridge = band(R.z+0.63*R.x-0.81,8.0);
    float occlusion = readField(pos.xz+lamp.xz*0.89).x-hit.x;
    float shadow = 1.0-0.80*smoothstep(0.13,0.53,occlusion);
    float3 silver = 0.78+0.22*fill;
    color += (fill+0.18)*soft*(0.26+0.46*depth);
    color += silver*(strip*1.28+glint*0.86+0.54*ridge)*(.24+.97*crest);
    color += (0.32+accent)*fresnel*(1.14+0.27*depth);
    color += (silver+accent*0.43)*(3.2*pow(saturate(dot(R,lamp)),37.0)+0.39*pow(crest,4.0));
    color *= 0.32+0.68*shadow;
    color += (fill+0.24)*max(0,hit.y)*0.45;
    float vig = 1.0-0.42*smoothstep(0.72,1.49,dot(uv,uv)*0.71);
    color = (1.0-exp(-color*1.37))*vig;
    return float4(color,pos.y);
}

float4 main(PSIn inp) : SV_Target {
    float2 uv = float2(2*inp.uv.x-1,1-2*inp.uv.y);
    float4 center = waveSample(uv);
    float2 pixel = float2(ddx(uv.x),ddy(uv.y));
    float edge = max(fwidth(center.w)*3.6,fwidth(dot(center.rgb,float3(.3,.59,.11))));
    float3 color = center.rgb;
    // Filter steep silhouettes and thin highlights before selecting the
    // ASCII glyph. Flat regions and the final glyph pass remain untouched.
    [branch] if (edge>0.34) {
        float3 average = waveSample(uv+pixel*float2(-0.33,0.18)).rgb
                       + waveSample(uv+pixel*float2(0.31,0.22)).rgb
                       + waveSample(uv+pixel*float2(0.03,-0.39)).rgb;
        color = lerp(color,average/3.0,0.76*smoothstep(0.34,0.96,edge));
    }
    float lum = dot(color,float3(0.30,0.59,0.11));
    return float4(color,saturate(0.55*lum+0.48*max(color.r,max(color.g,color.b))));

}
"""


class EyesCB(ctypes.Structure):
    _fields_ = [
        ("aspect", ctypes.c_float), ("time", ctypes.c_float),
        ("mist", ctypes.c_float), ("inv_zoom", ctypes.c_float),
        ("cur_x", ctypes.c_float), ("cur_y", ctypes.c_float),
        ("eye_count", ctypes.c_float), ("p0", ctypes.c_float),
        ("acc_r", ctypes.c_float), ("acc_g", ctypes.c_float),
        ("acc_b", ctypes.c_float), ("p1", ctypes.c_float),
        ("fill", ctypes.c_float * 3), ("p3", ctypes.c_float),
        ("view", ctypes.c_float * 4),
        ("geom", ctypes.c_float * (17 * 4)),
        ("state", ctypes.c_float * (17 * 4)),
        ("extra", ctypes.c_float * (17 * 4)),
    ]


class FerroCB(ctypes.Structure):
    _fields_ = [
        ("aspect", ctypes.c_float), ("time", ctypes.c_float),
        ("flow", ctypes.c_float), ("cursor_gain", ctypes.c_float),
        ("acc_r", ctypes.c_float), ("acc_g", ctypes.c_float),
        ("acc_b", ctypes.c_float), ("iridescent", ctypes.c_float),
        ("trail", ctypes.c_float * (6 * 4)),
        ("fill", ctypes.c_float * 3), ("inv_zoom", ctypes.c_float),
    ]


class WavesCB(ctypes.Structure):
    _fields_ = [
        ("aspect", ctypes.c_float), ("time", ctypes.c_float),
        ("flow", ctypes.c_float), ("count", ctypes.c_float),
        ("acc_r", ctypes.c_float), ("acc_g", ctypes.c_float),
        ("acc_b", ctypes.c_float), ("iridescent", ctypes.c_float),
        ("fill", ctypes.c_float * 3), ("inv_zoom", ctypes.c_float),
        ("bounds", ctypes.c_float * 4),
        ("trail", ctypes.c_float * (6 * 4)),
        ("ripples", ctypes.c_float * (12 * 4)),
        ("directions", ctypes.c_float * (12 * 4)),
    ]


class RestoredScene:
    def __init__(self, mgr, key, shader, source, layout):
        self.mgr = mgr
        self.preset_idx = 0
        self.look = DEFAULT_LOOK
        self.lights = LIGHTS[key]
        self.presets = [primary for primary, _ in self.lights]
        self.palette = None
        self.ps = mgr.get_ps(shader, source)
        self.cb_gpu = mgr.dev.create_constant_buffer(ctypes.sizeof(layout))
        self.cb = layout()

    def update_look(self):
        cb = self.cb
        cb.inv_zoom = 1.0 / self.look["zoom"]
        choice = self.look["colors"] if self.look["custom"] else self.preset_idx
        if choice != self.palette:
            key, fill = self.lights[choice] if isinstance(choice, int) else map(rgb, choice)
            cb.acc_r, cb.acc_g, cb.acc_b = key
            cb.fill[:] = fill
            self.palette = choice


class AbyssalD3DScene(RestoredScene):
    base_grid_h = 178
    LAYOUT = [
        ( 0.00,  0.02, 0.43, -0.05,  1.0,  0.0, 1.00),
        (-0.96,  0.14, 0.28,  0.19, -1.0,  1.3, 0.92),
        ( 0.98, -0.10, 0.27, -0.17,  1.0,  2.7, 0.92),
        (-0.44, -0.60, 0.24, -0.12,  1.0,  4.1, 0.85),
        ( 0.50,  0.60, 0.24,  0.14, -1.0,  5.5, 0.85),
        (-0.56,  0.66, 0.19,  0.22, -1.0,  6.8, 0.78),
        ( 0.56, -0.64, 0.20, -0.20,  1.0,  8.2, 0.78),
        (-1.44, -0.34, 0.19, -0.24,  1.0,  9.5, 0.72),
        ( 1.46,  0.38, 0.19,  0.25, -1.0, 10.9, 0.72),
        ( 0.02,  0.76, 0.16,  0.04,  1.0, 12.1, 0.70),
        (-0.04, -0.78, 0.16, -0.06, -1.0, 13.6, 0.70),
        (-1.40,  0.64, 0.14,  0.30, -1.0, 15.0, 0.58),
        ( 1.42, -0.62, 0.14, -0.28,  1.0, 16.4, 0.58),
        (-1.08, -0.74, 0.13, -0.16,  1.0, 17.8, 0.55),
        ( 1.10,  0.74, 0.13,  0.18, -1.0, 19.2, 0.55),
        (-1.58,  0.16, 0.12,  0.08,  1.0, 20.6, 0.50),
        ( 1.60, -0.14, 0.12, -0.10, -1.0, 22.0, 0.50),
    ]

    def __init__(self, mgr: "D3D11SceneManager", single_eye: bool = False, eye_mirror: float = 1.0) -> None:
        key = "crimson" if single_eye else "abyssal"
        super().__init__(mgr, key, "eyes", EYES_SWARM_PS_HLSL, EyesCB)
        self.single_eye = single_eye
        if single_eye:
            self.base_grid_h = 122
        # The two monitors share a timeline, with no process-global RNG state.
        self.rng = random.Random(23)
        self.age = 0.0
        self.pan_x = self.pan_y = 0.0
        self.pupil_mode = 1 if single_eye else 0
        layout = [(0.0, 0.0, 0.96, 0.0, eye_mirror, 0.0, 1.0)] if single_eye else self.LAYOUT
        self.eyes = [
            {
                "ct": math.cos(-s[3]), "st": math.sin(-s[3]),
                "bx": s[0], "by": s[1], "rad": s[2], "tilt": s[3], "mir": s[4], "seed": s[5], "bias": s[6],
                "yaw": 0.0, "pitch": 0.0, "pup": 1.0, "lid": 0.96 if s[6] > 0.7 else 0.45,
                "slit": 0.0, "threat": 0.0, "agil": 13.0 + (i % 5) * 2.0,
                "blink_start": -1.0, "nb": 1.5 + self.rng.random() * 4.5,
                "sx": 0.0, "sy": 0.0, "ns": 0.4 + self.rng.random() * 1.2,
            }
            for i, s in enumerate(layout)
        ]

    def draw(self, dt, t, w, h, mx, my, density, vp_x: float = 0.0, vp_y: float = 0.0):
        self.update_look()
        # Count only active frames for the swarm's independent blink timers.
        # A long absence must not make every eye blink on reactivation.
        self.age += dt * self.look["speed"]
        age = self.age
        aspect = w / float(max(1, h))
        cur_x = ((mx / float(max(1, w))) * 2.0 - 1.0) * aspect
        cur_y = 1.0 - (my / float(max(1, h))) * 2.0

        cur_x *= self.cb.inv_zoom
        cur_y *= self.cb.inv_zoom
        # Preserve the original ultrawide spacing in panorama mode.
        scale_x = (aspect / (16.0 / 9.0)) if (not self.single_eye and aspect > 2.1) else min(1.0, aspect / (16.0 / 9.0))
        cb = self.cb
        cb.aspect = aspect
        cb.time = t
        cb.mist = 0.0 if self.single_eye else 1.0
        ease = 1.0 - math.exp(-4.8*dt)
        self.pan_x += (math.tanh((mx*2/w-1)*1.25)-self.pan_x)*ease
        self.pan_y += (math.tanh((1-my*2/h)*1.25)-self.pan_y)*ease
        cb.view[0], cb.view[1] = self.pan_x, self.pan_y
        cb.cur_x = cur_x
        cb.cur_y = cur_y
        cb.eye_count = float(len(self.eyes))

        # Both giant eyes blink together even at different refresh rates.
        sync_bc = 0.0
        if self.single_eye:
            cycle = t % 4.3
            if cycle < 0.19:
                bp = cycle / 0.19
                sync_bc = math.sin(math.pi * (bp ** 0.72)) ** 1.35

        drift = 0.0 if self.single_eye else 1.0
        approaching = 1.0 - math.exp(-10.0 * dt)
        relaxing = 1.0 - math.exp(-3.5 * dt)
        slit_response = 1.0 - math.exp(-8.5 * dt)
        lid_response = 1.0 - math.exp(-24.0 * dt * self.look["speed"])
        geom, state, extra = cb.geom, cb.state, cb.extra
        for i, e in enumerate(self.eyes):
            cx = e["bx"] * scale_x + drift * math.sin(t * 0.45 + e["seed"]) * 0.022
            cy = e["by"] + drift * math.cos(t * 0.38 + e["seed"] * 1.3) * 0.018
            rad = e["rad"] * (1.0 if self.single_eye else (0.96 + 0.04 * math.sin(t * 0.9 + e["seed"])))

            # Near eyes move against the camera. Far eyes move with it.
            plane = (0.225 - e["rad"]) * drift
            cx += self.pan_x * plane * 1.04
            cy += self.pan_y * plane * 0.76
            dx, dy = cur_x - cx, cur_y - cy
            dist = math.hypot(dx, dy)
            ct, st = e["ct"], e["st"]
            ldx, ldy = dx * ct - dy * st, dx * st + dy * ct

            if age >= e["ns"]:
                e["sx"] = (self.rng.random() - 0.5) * 0.028
                e["sy"] = (self.rng.random() - 0.5) * 0.020
                e["ns"] = age + 0.45 + self.rng.random() * 1.4

            inv_r = 1.0 / max(0.25, rad * (1.3 if self.single_eye else 2.2))
            ga = 1.0 - math.exp(-e["agil"] * dt)
            e["yaw"] += (0.48 * math.tanh(ldx * inv_r * 0.95) + e["sx"] - e["yaw"]) * ga
            e["pitch"] += (0.34 * math.tanh(-ldy * inv_r * 1.05) + e["sy"] - e["pitch"]) * ga

            prox = max(0.0, 1.0 - dist / (rad * 2.8 + 0.48))
            proximity = max(0.0, 1.0 - dist / (rad*1.44 + 0.09))
            direct = proximity*proximity*(3.0-2.0*proximity)
            tt = direct * 0.92
            e["threat"] += (tt - e["threat"]) * (approaching if tt > e["threat"] else relaxing)

            ts = 1.0 if self.pupil_mode == 2 else (0.0 if self.pupil_mode == 1 else min(1.0, direct * 1.25))
            e["slit"] += (ts - e["slit"]) * slit_response
            pulse = 0.045*math.sin(t*2.15+e["seed"]) + 0.023*math.sin(t*4.54+e["seed"])
            target = 1.30 - 0.86*e["threat"] + pulse
            response = approaching if target < e["pup"] else relaxing
            e["pup"] += (target-e["pup"]) * response

            if self.single_eye:
                bc = sync_bc
            else:
                if age >= e["nb"]:
                    e["blink_start"] = age
                    e["nb"] = age + (self.rng.uniform(0.35, 0.60) if self.rng.random() < 0.14
                                     else self.rng.uniform(2.6, 7.4))
                bp = (age - e["blink_start"]) / 0.185
                bc = math.sin(math.pi * (bp ** 0.72)) ** 1.35 if 0 <= bp < 1 else 0.0

            drowsy = 0.5 + 0.5 * math.sin(t * 0.42 + e["seed"] * 1.7)
            ropen = 1.0 if self.single_eye else min(1.0, e["bias"] * (0.72 + 0.28 * drowsy) + prox * 0.75)
            e["lid"] += (max(0.02, min(1.0, ropen * (1.0 - bc))) - e["lid"]) * lid_response

            o = i * 4
            geom[o:o+4] = cx, cy, rad, e["tilt"]
            state[o:o+4] = e["yaw"], e["pitch"], e["lid"], e["pup"]
            extra[o:o+4] = e["slit"], e["threat"], e["mir"], e["seed"]

        self.mgr.dev.update_cbuffer(self.cb_gpu, ctypes.byref(cb), ctypes.sizeof(cb))
        self.mgr.render_two_pass(w, h, self.base_grid_h, density, self.ps, self.cb_gpu,
                                 srv0=self.mgr.iris_srv, look=self.look, vp_x=vp_x, vp_y=vp_y)


class FerroD3DScene(RestoredScene):
    base_grid_h = 150
    # Keep the original floating-point lights. Rounding them to hex changes
    # specular highlights and can move a cell across a glyph threshold.
    ACCENTS = (
        (1.00, 0.10, 0.18), (0.88, 0.92, 0.98), (0.40, 0.70, 1.00),
        (0.12, 0.88, 1.00), (1.00, 0.74, 0.22),
    )
    BY_COLOR = dict(zip((pair[0] for pair in PAIRS["ferro"]), ACCENTS))

    def __init__(self, mgr):
        super().__init__(mgr, "ferro", "ferro", FERRO_PS_HLSL, FerroCB)
        self.cb.cursor_gain = 1.0
        self.trail = [[0.0, 0.0] for _ in range(6)]
        self.flow = 0.0

    def update_look(self):
        cb = self.cb
        cb.inv_zoom = 1.0 / self.look["zoom"]
        choice = self.look["colors"] if self.look["custom"] else self.preset_idx
        if self.palette == choice:
            return
        if isinstance(choice, int):
            accent, fill = self.ACCENTS[choice], (1.0, 1.0, 1.0)
        else:
            # A custom pair must render identically regardless of prior preset
            # (the gallery has no prior preset). Preserve unedited body colors.
            accent = self.BY_COLOR.get(choice[0]) or rgb(choice[0])
            fill = rgb(choice[1])
        cb.acc_r, cb.acc_g, cb.acc_b = accent
        cb.fill[:] = fill
        cb.iridescent = float(choice == 2)
        self.palette = choice

    def draw(self, dt, t, w, h, mx, my, density, vp_x=0.0, vp_y=0.0):
        aspect = w / float(max(1, h))
        self.update_look()
        wide_mul = max(1.0, aspect / 1.78)
        ux = max(-1.25, min(1.25, (mx / float(max(1, w))) * 2.0 - 1.0))
        uy = max(-1.10, min(1.10, 1.0 - (my / float(max(1, h))) * 2.0))
        ux *= self.cb.inv_zoom
        uy *= self.cb.inv_zoom
        fy, fz = -4.2, -2.4
        fl = math.hypot(fy, fz)
        fy, fz = fy / fl, fz / fl
        rx = -fz / abs(fz)
        upy, upz = -rx * fz, rx * fy
        dx = rx * ux * aspect
        dy = fy * 1.65 + upy * uy
        dz = fz * 1.65 + upz * uy
        th = (0.25 - 4.2) / min(-0.05, dy)
        tx_lim = 6.5 * wide_mul
        tx = max(-tx_lim, min(tx_lim, dx * th))
        tz = max(-4.5, min(4.5, 2.25 + dz * th))

        ha = 1.0 - math.exp(-22.0 * dt)
        self.trail[0][0] += (tx - self.trail[0][0]) * ha
        self.trail[0][1] += (tz - self.trail[0][1]) * ha
        sa = 1.0 - math.exp(-15.0 * dt)
        for i in range(1, 6):
            self.trail[i][0] += (self.trail[i - 1][0] - self.trail[i][0]) * sa
            self.trail[i][1] += (self.trail[i - 1][1] - self.trail[i][1]) * sa

        self.flow += dt * self.look["speed"]
        cb = self.cb
        cb.aspect, cb.time, cb.flow = aspect, t, self.flow
        for i, node in enumerate(self.trail):
            cb.trail[i*4], cb.trail[i*4+1] = node

        self.mgr.dev.update_cbuffer(self.cb_gpu, ctypes.byref(cb), ctypes.sizeof(cb))
        self.mgr.render_two_pass(w, h, self.base_grid_h, density, self.ps, self.cb_gpu,
                                 look=self.look, vp_x=vp_x, vp_y=vp_y)


class WavesD3DScene(RestoredScene):
    base_grid_h = 150

    def __init__(self, mgr):
        self.field_ps = mgr.get_ps("waves_field", WAVES_FIELD)
        super().__init__(mgr, "waves", "waves", WAVES_PS_HLSL, WavesCB)
        self.trail = None
        self.packets = []
        self.last_drop = None
        self.shape = None
        self.last_time = 0.0

    def _wake(self, t, x, z):
        # Emit on both a time and distance threshold, independent of FPS.
        # Old packets keep travelling independently after the mouse stops.
        if self.last_drop is None:
            self.last_drop = t, x, z
        when, px, pz = self.last_drop
        distance = math.hypot(x-px, z-pz)
        if t - when >= 0.15 and distance > 0.12:
            strength = min(0.058, 0.017+0.032*distance)
            self.packets.append((t, x, z, strength, (x-px)/distance, (z-pz)/distance))
            self.last_drop = t, x, z
        out = self.cb.ripples
        while self.packets and t - self.packets[0][0] >= 1.78:
            self.packets.pop(0)
        self.cb.count = len(self.packets)
        directions = self.cb.directions
        for i, (start, cx, cz, strength, ux, uz) in enumerate(self.packets):
            directions[4*i:4*i+2] = ux, uz
            age = t-start
            fade = (1.0-math.exp(-23.0*age))*(1.0-age/1.78)**1.45
            out[4*i:4*i+4] = cx, cz, 0.25+1.83*age, strength*fade

    def draw(self, dt, t, w, h, mx, my, density, vp_x: float = 0.0, vp_y: float = 0.0):
        aspect = w / float(max(1, h))
        self.update_look()
        # Project into the same camera and zoom used by the pixel shader.
        ux = max(-1.25, min(1.25, mx / max(1, w) * 2.0 - 1.0)) * self.cb.inv_zoom
        uy = max(-1.10, min(1.10, 1.0 - my / max(1, h) * 2.0)) * self.cb.inv_zoom
        height, depth = 4.15, 2.35
        fy, fz = -height, -depth - 0.15
        length = math.hypot(fy, fz)
        fy, fz = fy / length, fz / length
        dy = fy * 1.65 - fz * uy
        dz = fz * 1.65 + fy * uy
        plane = 0.0
        th = (plane - height) / min(-0.05, dy)
        tx, tz = ux * aspect * th, depth + dz * th

        shape = (w, h, self.cb.inv_zoom)
        # Use the CPU clock here. The GPU float can round up even on a paused frame.
        if self.shape != shape or t < self.last_time or t - self.last_time > 1.78:
            self.shape = shape
            self.last_drop = None
            self.packets.clear()
            self.trail = None
        self.last_time = t
        if self.trail is None:
            self.trail = [[tx, tz] for _ in range(6)]
        ha = 1.0 - math.exp(-22.0 * dt)
        self.trail[0][0] += (tx - self.trail[0][0]) * ha
        self.trail[0][1] += (tz - self.trail[0][1]) * ha
        sa = 1.0 - math.exp(-15.0 * dt)
        for i in range(1, 6):
            self.trail[i][0] += (self.trail[i - 1][0] - self.trail[i][0]) * sa
            self.trail[i][1] += (self.trail[i - 1][1] - self.trail[i][1]) * sa

        cb = self.cb
        cb.aspect, cb.time, cb.flow = aspect, t, t
        self._wake(t, *self.trail[0])
        # Fit a uniform field to the visible frustum, including the low
        # troughs near the far edge and an extra texel around every side.
        extent = cb.inv_zoom
        bottom = -1.06
        far = (bottom-height)/(fy*1.65-fz*extent)
        half = far*aspect*extent + 0.25
        back = depth + far*(fz*1.65+fy*extent) - 0.25
        cb.bounds[:] = (-half, back, 2*half, 3.4-back)
        cb.iridescent = 1.0 if self.preset_idx == 1 and not self.look["custom"] else 0.0
        trail = cb.trail
        for i, node in enumerate(self.trail):
            trail[i*4], trail[i*4+1] = node

        self.mgr.dev.update_cbuffer(self.cb_gpu, ctypes.byref(cb), ctypes.sizeof(cb))
        srv = self.mgr.liquid_field(aspect, self.field_ps, self.cb_gpu)
        self.mgr.render_two_pass(w, h, self.base_grid_h, density, self.ps, self.cb_gpu,
                                 srv0=srv, look=self.look, vp_x=vp_x, vp_y=vp_y)
