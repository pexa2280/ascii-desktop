"""SM5 material and premultiplied foreground for the settings window.

The circular bezel and opposing glints are inspired by bilalgursen/liquid-glass
(MIT) and its Glisse references. Only the small live preview samples a scene.
"""

MATERIAL = r"""
Texture2D overlay : register(t0);
Texture2D mini : register(t1);
SamplerState linearClamp : register(s1);
cbuffer Material : register(b0) {
    float2 size; float scale, clockTime;
    float theme, transparency, glass, lightTheme;
    float2 pointer; float hover, press;
    float4 knob;
    float4 button;
    float4 toggle;
    float navY, velocity;
};

float hash(float2 p) {
    float3 q = frac(p.xyx * float3(.1031,.1030,.0973));
    q += dot(q,q.yzx+33.33);
    return frac((q.x+q.y)*q.z);
}

// Signed distance and analytic outward normal, continuous along each corner.
float3 bezel(float2 p, float2 halfExtent, float radius) {
    float2 d = abs(p)-halfExtent+radius;
    float2 n = max(d,0);
    float r = length(n);
    n = r > .0001 ? n/r : (d.x>d.y ? float2(1,0) : float2(0,1));
    return float3(n*sign(p), r+min(0,max(d.x,d.y))-radius);
}
float roundBend(float depth, float band) {
    float x = saturate(depth/band);
    return 1.0-sqrt(saturate(x*(2.0-x)));
}
float stripe(float v) { return rcp(1.0+v*v); }
float peak(float3 c) { return max(c.r,max(c.g,c.b)); }
float3 spectrum(float phase) {
    return .52+.48*cos(phase+float3(0,4.18879,2.0944));
}

// These conditions are uniform across the entire draw. Without explicit
// branches FXC can evaluate the other themes, lens math and preview taps too.
float3 atmosphere(float2 uv, float t) {
    float x = uv.x, y = uv.y;
    float q = sin(x*4.3+t*.71+sin(y*4.-t*.52));
    float sweep = .5+.5*cos(3.4*x+2.6*y+.86*t+.62*q);
    [branch] if(theme < .5) {
        return float3(.071,.077,.089)+float3(.058,.059,.063)*sweep
               +.024*stripe(3.0*(y-.24*q-.26));
    }
    [branch] if(theme < 1.5) {
        // Iridescent film with slowly crossing lobes and a quiet centre.
        float phase = 4.7*x + 3.6*y + 1.3*q - t*.54 + .64*cos(y*6.2+t);
        float3 oil = spectrum(phase);
        float3 edge = spectrum(phase+1.6+.7*sweep);
        float ribbon = stripe(4.5*(y+.21*q+.09*sin(8*x+t)-.62));
        return float3(.064,.069,.112)+oil*oil*(.085+.123*sweep)
               +edge*edge*(.047+.135*ribbon);
    }
    [branch] if(theme < 2.5) {
        float curtains = sin(6*x+t*.49+.63*q);
        float wave = y-.34-.17*curtains-.105*cos(9*x-t*.73);
        float mist = .54+.46*sin(x*11+t+.52*sin(34*x-t));
        float veil = (stripe(wave*5.5)*.8+stripe(wave*18)*.2)*(.51+.49*mist);
        float3 c = float3(.047,.048,.132)+float3(.185,.062,.30)*(1-sweep)
                  +float3(.028,.343,.383)*veil;
        float2 star = uv*float2(35,24)+float2(.33,-.105)*t;
        float rnd = hash(floor(star));
        float2 p = (frac(star)-.21-.56*frac(rnd*float2(47.7,87.6)))*29;
        float flicker = .57+.43*sin(2.1*t+56*rnd);
        float glint = rcp(1+dot(p,p)*2.5);
        c += float3(.67,.89,1)*glint*flicker*smoothstep(.71,.99,rnd);
        return c;
    }
    [branch] if(theme < 3.5) {
        float wave = y-.55-.24*sin(4.1*x+t*.70)-.12*q;
        float fold = y-.46+.22*cos(x*4.8-t*.8)+.06*sin(x*8.2+t);
        float ribbon = .66*stripe(6.5*wave)+.25*stripe(16.0*wave)+.09*stripe(36*wave);
        return float3(.02,.092,.172)+float3(.018,.105,.27)*sweep
               +float3(.028,.25,.31)*ribbon+float3(.058,.085,.195)*stripe(9*fold);
    }
    float fold = y-.48-.21*q-.20*cos(3.1*x-t*.52);
    float amber = stripe(fold*4.0);
    return float3(.116,.046,.069)+float3(.145,.05,.222)*sweep
           +float3(.31,.144,.012)*amber+float3(.112,.044,.014)*stripe(fold*13.);
}

// Broad, slow nacre bands with a narrow white crest. Tint by subtracting
// complementary channels from milk white, keeping the centre luminous.
float3 pearl(float2 uv, float t) {
    float x = uv.x, y = uv.y;
    float wave = y + .42*x + .18*sin(4.5*x + .55*t) + .09*cos(5.3*y - .39*t);
    float crest = wave - .77 - .14*cos(t*.46);
    float phase = 7.6*wave + .8*sin(x*6.-t*.62) - .55*t;
    float3 sheen = spectrum(phase);
    float3 tint = float3(.986,.992,1.) - (.045+.105*stripe(4.*crest))*sheen*sheen;
    tint -= float3(.095,.012,.008)*stripe(4.8*(x-.13+.20*y-.18*sin(t*.53)));
    tint -= float3(.0,.072,.036)*stripe(5.2*(x-.86+.14*cos(y*4.+t*.41)));
    return lerp(tint,1.,.73*stripe(14.*crest)+.22*stripe(33.*(crest+.06)));
}

float4 main(float4 screen : SV_Position, float2 uv : TEXCOORD0) : SV_Target {
    float2 p = uv*size;
    float3 edge = bezel(p-size*.5,size*.5,22);
    float coverage = saturate(.5-edge.z*scale);
    [branch] if(coverage<=0) return 0;
    float2 fromPointer = pointer-p;
    float near = glass*hover*stripe(length(fromPointer)*.0052);
    float2 light = normalize(float2(-.76,-.85)+near*1.72*fromPointer*rsqrt(100+dot(fromPointer,fromPointer)));
    float3 cap = bezel(p-float2(109,navY),float2(94,22.5)+velocity*2.7,17+velocity*2.7);
    float bend = roundBend(-edge.z,10);
    float2 local = p;
    float lensLight = 0;
    float lensShade = 0;
    [branch] if(button.z>0 && press>0) {
        float2 delta = p-button.xy;
        float3 lip = bezel(delta,button.zw, min(14,button.w));
        float mask = 1-smoothstep(-1.5,2.5,lip.z);
        local += delta*mask*press*.042;
        lensLight = stripe((lip.z+1)*1.3)*press*.28;
        lensShade = .075*press*mask;
    }
    float4 lens = knob.w>0 ? knob : toggle;
    [branch] if(glass && lens.w>0) {
        float2 d = p-lens.xy;
        float r = length(d)/max(1,lens.z);
        float m = lens.w*(1-smoothstep(.95,1.04,r));
        local -= d*(.25+.18*r*r)*m;
        lensLight += m*(.10+.56*stripe((r-.91)*19)*(.62+.38*dot(light,d/(length(d)+.01))));
    }
    float3 material;
    [branch] if(lightTheme) {
        material = pearl(uv,clockTime) + .035*near;
        material += .006*(hash(screen.xy)-.5);
    } else {
        material = atmosphere(uv,clockTime) + .038*near;
        material = material/(1+max(0,peak(material)-.36)*1.58);
    }
    float incidence = dot(edge.xy,light);
    float glint = pow(abs(incidence),5)*(.67+.33*incidence);
    float rim = stripe((edge.z+1.04)*1.78)*(.26+glint+near*.43);
    float caustic = stripe((edge.z+4.0+1.45*incidence)*.81)*(.14+.34*glint);
    float3 reflection = lerp(float3(.75,.89,1),float3(1,.93,.79),.5+.5*incidence);
    [branch] if(theme==1) reflection = .36+.85*spectrum(5*uv.x-4*uv.y+1.42*clockTime);
    [branch] if(!glass) {
        material += reflection*rim*.22;
    } else [branch] if(lightTheme) {
        float3 edgeTint = spectrum(4.*uv.x+3.*uv.y+.48*clockTime);
        material -= (.09+.12*edgeTint)*stripe((edge.z+2.6)*1.45);
        material += reflection*(rim+.26*caustic);
        material += stripe((cap.z+1.4)*1.7)*.14;
    } else {
        material += reflection*(rim+caustic)*.72;
        material += bend*.036-.105*stripe((edge.z+2.39)*2.1);
    }
    float4 ink;
    [branch] if (press == 0 && lens.w == 0)
        ink = overlay.Load(int3(screen.xy,0));
    else
        ink = overlay.SampleLevel(linearClamp,local/size,0);
    float2 m = p-float2(21,508);
    [branch] if(all(m>=0) && all(m<float2(176,100))) {
        float mask = saturate(.5-(bezel(m-float2(88,50),float2(88,50),13).z+1)*scale);
        // Four bilinear taps integrate the 3x3 footprint at 96 DPI. Picking
        // only its centre would discard most of the thin ASCII strokes.
        float2 at = m/float2(176,100);
        float2 tap = (.666667/scale)/float2(528,300);
        float3 live = .25*(mini.SampleLevel(linearClamp,at+tap,0).rgb
                          +mini.SampleLevel(linearClamp,at-tap,0).rgb
                          +mini.SampleLevel(linearClamp,at+float2(-tap.x,tap.y),0).rgb
                          +mini.SampleLevel(linearClamp,at+float2(tap.x,-tap.y),0).rgb);
        ink = lerp(ink,float4(live,1),mask);
    }
    // D2D already premultiplied the ink. Only the background transmits
    // light. Preserve antialiased glyph coverage and fully opaque controls.
    float alpha = 1.-glass*transparency*(1.-saturate(rim+caustic));
    float body = (1.-ink.a)*alpha;
    float outA = ink.a+body;
    float3 color = ink.rgb+body*saturate(material);
    color = color*(1-lensShade)+lensLight*outA;
    return float4(clamp(color,0.,outA),outA)*coverage;
}
"""
