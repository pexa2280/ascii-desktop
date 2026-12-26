"""World-space shaders for the two orbit-camera scenes.

The host prepends the Motion constant buffer and common ASCII helpers. Positions,
normals, shadows and optical paths below all use the same 3D coordinate system.
"""

ORBIT = """
// Cursor coordinates control azimuth/elevation on a sphere about the origin.
// Build a pinhole ray through each cell in the camera's own basis.
void camera(float2 uv, float yaw, float pitch, float roll, float distanceToTarget,
            float lens, out float3 ro, out float3 rd) {
    float sy, cy, sp, cp;
    sincos(yaw,sy,cy);
    sincos(pitch,sp,cp);
    float3 back = float3(sy*cp, sp, cy*cp);
    float3 right = float3(cy, 0, -sy);
    float3 up = cross(back,right);
    float2 q = turn(screen(uv),roll);
    ro = back*distanceToTarget;
    rd = normalize(right*q.x + up*q.y - lens*back);
}

float2 sphere(float3 origin, float3 direction, float radius) {
    float b = dot(origin,direction);
    float discr = b*b - dot(origin,origin) + radius*radius;
    if (discr < 0.0) return float2(1000.0,-1000.0);
    float h = sqrt(discr);
    return float2(-b-h,-b+h);
}

// Smooth 3D value noise using the eight corners of a lattice. Sampling an
// object-space position keeps cloud bands and fissures continuous at the poles.
float4 random4(float4 p) {
    p = frac(p*0.1031);
    p *= p+33.33;
    return frac(p*(p+p));
}
float noise3(float3 p) {
    float3 i = floor(p), f = frac(p);
    f = f*f*(3.0-2.0*f);
    float4 corners = dot(i,float3(1.0,57.0,113.0)) + float4(0,1,57,58);
    float4 xy = lerp(random4(corners),random4(corners+113.0),f.z);
    float2 rows = lerp(xy.xz,xy.yw,f.x);
    return lerp(rows.x,rows.y,f.y);
}

float4 film(float3 light) {
    float3 c = 1.0-exp2(-2.24*max(light,0.0));
    float peak = max(c.r,max(c.g,c.b));
    // Saturated emissive details need dense glyphs even at low luminance.
    return float4(c, saturate(dot(c,float3(0.15,0.30,0.05)) + 0.74*peak));
}
"""

KRONOS = ORBIT + """
static const float R = 2.02;
static const float3 sun = float3(-0.876,0.423,0.232);

float sunlight(float3 p, float3 center, float radius) {
    float3 v = center-p;
    float3 offset = v - sun*max(0.0,dot(v,sun));
    return smoothstep(radius-0.048,radius+0.048,length(offset));
}

// Radial optical density is shared by the visible rings and their shadows.
float ice(float r) {
    float inner = smoothstep(2.47,2.56,r)*(1.0-smoothstep(3.32,3.36,r));
    float outer = smoothstep(3.48,3.51,r)*(1.0-smoothstep(4.08,4.12,r));
    float strand = glow(r-4.25,74.0) + 0.68*glow(r-2.33,46.0);
    float grooves = 0.65 + 0.17*cos(r*71.0) + 0.12*sin(r*142.0) + 0.06*cos(314.0*r);
    float cassette = (1.0-0.81*glow(r-2.84,41.0))*(1.0-0.92*glow(r-3.89,33.0));
    return saturate((inner + 0.72*outer)*grooves*cassette + strand);
}

float3 clouds(float3 n, float time) {
    // Differential rotation, with a counter-rotating oval storm on one latitude.
    float3 p = n;
    p.xz = turn(p.xz,0.19*time - 0.44 + 0.13*sin(n.y*13.0 + 0.4*time));
    float2 q = (p.xy - float2(0.32,-0.19))*float2(1.0,2.05);
    float cyclone = saturate(1.0-dot(q,q)*5.2)*smoothstep(0.2,0.72,p.z);
    float2 swirl = turn(q,cyclone*cyclone*(3.2+0.58*sin(time)));
    p.xy += (swirl-q)*float2(1.0,0.488);
    float curl = noise3(p*4.6 + float3(0.0,0.0,0.06*time))-0.5;
    float filaments = noise3(p*float3(13,35,13) + curl*2.45);
    float grain = noise3(p*float3(35,91,35) + filaments*1.8);
    float h = p.y + 0.064*curl + 0.021*(filaments-0.5) + 0.005*grain;
    float belts = 0.52 + 0.26*sin(18.0*h+0.66*sin(h*44.0))
                + 0.13*cos(h*67.0) + 0.09*cos(152.0*h);
    float cloud = saturate(belts*0.74 + filaments*0.41 + grain*0.19 - 0.14);
    float3 gas = lerp(keyLight*0.25,keyLight*1.12,cloud);
    gas = lerp(gas,0.45*keyLight+0.71,smoothstep(0.53,0.91,cloud));
    float vortex = glow(length(q)-0.24,23.0)*cyclone;
    gas = lerp(gas,fillLight*1.15,saturate(0.78*cyclone + vortex));
    return gas * (0.64 + 0.35*grain + 0.60*vortex);
}

float3 surface(float3 p, float3 rd, float3 m1, float3 m2, float time) {
    float3 n = p/R;
    float angle = saturate(-dot(rd,n));
    float solar = dot(n,sun);
    float daylight = pow(saturate(solar+0.064),0.64);
    float lit = sunlight(p,m1,0.305)*sunlight(p,m2,0.17);
    if (p.y < 0.0) {
        float shadow = length(p.xz - sun.xz*(p.y/sun.y));
        lit *= exp2(-2.8*ice(shadow));
    }
    float3 band = clouds(n,time);
    float3 c = band*(0.055+1.45*daylight*lit);
    // Scattering on the day/night terminator and reflected light from the rings.
    float rim = pow(1.0-angle,3.25);
    c += (keyLight+0.34)*(0.44+1.8*max(0.0,solar))*rim;
    float bounce = saturate(dot(n,float3(0.82,-0.5,-0.27)));
    c += band*keyLight*0.55*bounce*bounce;
    c += fillLight*0.18*glow(n.y,5.5)*(1.0-daylight);
    c += keyLight*0.095*glow(solar,8.5);
    return c;
}

float3 moon(float3 n, float3 rd, float phase, float shadow) {
    float3 local = n;
    local.xz = turn(local.xz,phase);
    float relief = noise3(local*5.4)*0.73 + noise3(local*13.5)*0.27;
    float diffuse = pow(saturate(dot(n,sun)),0.72);
    float fresnel = sq(1.0-saturate(-dot(n,rd)));
    return lerp(fillLight*0.42, float3(0.92,0.87,0.78),relief)*diffuse*shadow*(0.45+relief)
         + keyLight*(0.46*fresnel + 0.18*saturate(-n.y));
}

float4 main(PSIn inp) : SV_Target {
    float t = seconds;
    float phase = 0.22*t + 0.59;
    float yaw = -0.185 + 1.06*mouse.x + 0.145*sin(seconds*0.21);
    float pitch = 0.31 + 0.56*mouse.y + 0.086*cos(seconds*0.29);
    float roll = -0.30 + 0.085*lag.x + 0.062*sin(0.15*seconds);
    float3 ro, rd;
    float lens = min(2.42,aspect*1.36) + 0.23*saturate(aspect-1.85);
    lens *= 1.0 - 0.19*smoothstep(0.48,0.96,abs(pitch));
    camera(inp.uv,yaw,pitch,roll,7.64,lens,ro,rd);

    float3 m1 = float3(4.69*cos(phase), 0.77*sin(phase*2.0+1.6), 4.69*sin(phase));
    float3 m2 = float3(5.38*cos(3.55-0.137*t),1.01*cos(t*0.19),5.38*sin(3.55-0.137*t));
    float2 globe = sphere(ro,rd,R);
    float2 moon1 = sphere(ro-m1,rd,0.305);
    float2 moon2 = sphere(ro-m2,rd,0.17);
    float nearest = min(globe.x,min(moon1.x,moon2.x));
    float3 lit = 0;
    [branch] if (nearest < 100.0) {
        float3 p = ro + rd*nearest;
        if (nearest == globe.x) lit = surface(p,rd,m1,m2,t);
        else {
            float3 center = nearest == moon1.x ? m1 : m2;
            lit = moon(normalize(p-center),rd,phase,sunlight(p,0.0,R));
        }
    }
    float3 tangent = ro - rd*dot(ro,rd);
    float altitude = length(tangent) - R;
    if (altitude > 0.0 && altitude < 0.32 && nearest > -dot(ro,rd)) {
        float scatter = saturate(dot(tangent,sun)*0.47+0.28);
        lit += (keyLight+0.16)*(0.23 + 0.88*scatter)*exp2(-altitude*21.0);
    }

    // Sort the ice sheet against the closest solid. Near the equator the
    // projected sheet is thinner than one cell, so sample its outer rim too.
    [branch] if (abs(rd.y) > 0.00001 || abs(ro.y) < 0.12) {
        float hit = abs(rd.y) > 0.00001 ? -ro.y/rd.y : -1.0;
        if (abs(ro.y) < 0.12) {
            float front = sphere(ro,rd,4.04).x;
            if (front < nearest && abs(ro.y+rd.y*front) < 0.035)
                hit = front;
        }
        float3 p = ro+rd*hit;
        float r = length(p.xz);
        [branch] if (hit > 0.0 && hit < nearest && r > 2.22 && r < 4.35) {
            float opacity = ice(r);
            float light = sunlight(p,0.0,R)*sunlight(p,m1,0.305)*sunlight(p,m2,0.17);
            float2 grainPos = turn(p.xz, t*0.62*pow(r/2.7,-1.5));
            float grain = hash(floor(grainPos*61.0));
            float3 tint = lerp(fillLight, keyLight,0.15 + 0.32*smoothstep(3.34,3.55,r));
            float forward = sq(saturate(dot(rd,sun)+0.25));
            float3 ring = (tint + 0.16*grain) * (0.12 + light*(0.48+1.07*opacity+forward));
            ring += (fillLight+0.44)*glow(r-3.28,25.0)*light*0.72;
            float coverage = 1.0-exp2(-2.35*opacity/max(abs(rd.y),0.35));
            lit = lerp(lit,ring,coverage);
        }
    }
    return film(lit);
}
"""


RIFT = ORBIT + """
// Intersect convex, chamfered pieces of the two rotating halves. The entry
// plane supplies an exact geometric normal, even at very shallow view angles.
struct Hit {
    float depth;
    float3 normal;
    float3 local;
    float part;
    float width;
    float height;
    float edge;
};

void clipPlane(float3 ro, float3 rd, float3 n, float d,
               inout float2 span, inout float3 face) {
    float denom = dot(rd,n);
    float numer = d-dot(ro,n);
    float t = numer / (denom < 0.0 ? min(denom,-1.e-7) : max(denom,1.e-7));
    if (denom < 0.0) {
        if (t > span.x) face = n;
        span.x = max(span.x,t);
    } else span.y = min(span.y,t);
}

void block(float3 ro, float3 rd, float2 spin, float side, float bottom, float height,
           float width, float slope, float part, inout Hit h) {
    ro.y -= bottom;
    float2 span = float2(0.0,h.depth);
    float3 face = float3(0,-1,0);
    clipPlane(ro,rd,float3(0,-1,0),0,span,face);
    clipPlane(ro,rd,float3(0, 1,0),height,span,face);
    clipPlane(ro,rd,float3( 1,slope,0),width,span,face);
    clipPlane(ro,rd,float3(-1,slope,0),width,span,face);
    clipPlane(ro,rd,float3(0,slope, 1),width,span,face);
    clipPlane(ro,rd,float3(0,slope,-1),width,span,face);
    [branch] if (span.x >= span.y) return;

    float chamfer = 1.76;
    float k = slope*chamfer;
    clipPlane(ro,rd,float3( 1,k, 1),width*chamfer,span,face);
    clipPlane(ro,rd,float3( 1,k,-1),width*chamfer,span,face);
    clipPlane(ro,rd,float3(-1,k, 1),width*chamfer,span,face);
    clipPlane(ro,rd,float3(-1,k,-1),width*chamfer,span,face);
    [branch] if (span.x >= span.y) return;
    h.depth = span.x;
    float3 pos = ro + rd*span.x;
    float w = width-slope*pos.y;
    float2 tile = abs(pos.xz);
    bool cap = abs(face.x)+abs(face.z) < 0.1;
    float bevel = w*chamfer - (tile.x+tile.y);
    float edge = min(w-tile.x,w-tile.y);
    h.edge = cap ? min(edge,bevel*0.707) :
            min(min(pos.y,height-pos.y), (face.x*face.z != 0.0) ? edge : bevel*0.707);
    h.local = pos;
    h.part = part;
    h.width = w;
    h.height = height;
    float3 n = normalize(face);
    h.normal = float3(n.x*spin.x-n.z*spin.y,n.y*side,n.x*spin.y+n.z*spin.x);
}

float2 unspin(float2 p, float2 sc) {
    return float2(p.x*sc.x+p.y*sc.y,p.y*sc.x-p.x*sc.y);
}

void fortress(float3 ro, float3 rd, float side, float gap, float time, inout Hit h) {
    float angle = 0.52 + side*0.135*time + 0.12*sin(time*0.57);
    float2 spin = float2(cos(angle),sin(angle));
    ro.y = ro.y*side - gap;
    rd.y *= side;
    ro.xz = unspin(ro.xz,spin);
    rd.xz = unspin(rd.xz,spin);
    // Each terrace is a solid with its own bottom, visible from below.
    [loop] for (int i=0; i<4; i++) {
        float lift = 0.044*float(i);
        float y = i==0 ? 0.0 : (i==1 ? 0.205 : (i==2 ? 0.63 : 1.08));
        float height = i==0 ? 0.205 : (i==1 ? 0.425 : (i==2 ? 0.45 : 0.99));
        float width = i==0 ? 1.27 : (i==1 ? 1.25 : (i==2 ? 1.025 : 0.76));
        float slope = i==0 ? 0.01 : (i==1 ? 0.48 : (i==2 ? 0.56 : 0.713));
        block(ro,rd,spin,side,y+lift,height,width*1.13,slope*1.13,float(i),h);
    }
}

float3 spirePosition(float a, float id, float farOrbit, float t) {
    float radius = lerp(2.74,3.78,farOrbit);
    float y = sin(a+farOrbit*1.44)*lerp(0.45,0.92,farOrbit) + 0.12*sin(t+id);
    return float3(radius*cos(a), y, radius*sin(a));
}

void satellites(float3 ro, float3 rd, float t, inout Hit h) {
    // Two inclined orbits at different depths. Reject rays outside each
    // spire's bounding cylinder before entering the plane clipper.
    [loop] for (int i=0; i<10; i++) {
        float id = float(i);
        float farOrbit = step(5.0,id);
        float speed = lerp(0.23,-0.16,farOrbit);
        float a = id*1.256637 + t*speed + farOrbit*0.62;
        float3 center = spirePosition(a,id,farOrbit,t);
        float3 delta = center-ro;
        float projected = dot(delta.xz,rd.xz)/max(0.01,dot(rd.xz,rd.xz));
        float2 miss = delta.xz-rd.xz*projected;
        float w = (0.16 + 0.042*cos(7.1*id))*(1.0-0.36*farOrbit);
        float halfH = (0.61 + 0.22*sin(10.0*id+0.3*t))*(1.0-0.32*farOrbit);
        if (dot(miss,miss) > 2.0*w*w || projected > h.depth+0.40 ||
            abs(delta.y-rd.y*projected) > halfH+0.39) continue;
        float2 spin = float2(cos(a*2.0),sin(a*2.0));
        float3 o = -delta, d = rd;
        o.xz = unspin(o.xz,spin);
        d.xz = unspin(d.xz,spin);
        block(o,d,spin,1.0,-halfH,2.0*halfH,w,0.040,5.0+id,h);
    }
}

float3 shadeHull(Hit h, float3 p, float3 rd, float t, float gap) {
    float3 n = h.normal;
    float3 l = normalize(float3(-0.63,0.73,0.35));
    float3 v = -rd;
    float3 toCore = -normalize(p);
    float distance2 = dot(p,p);
    float3 mirror = reflect(rd,n);
    float diffuse = saturate(dot(n,l));
    float facing = saturate(dot(n,v));
    float rim = pow(1.0-facing,3.5);
    float reflected = pow(saturate(dot(mirror,l)),17.0);
    float reflectedCore = pow(saturate(dot(mirror,toCore)),6.0);
    float coreLight = saturate(dot(n,toCore));
    float falloff = 1.0/(0.40+distance2);
    float border = glow(max(h.edge,0.0),95.0);

    // Surface coordinates stay glued to the physical facets as they rotate.
    float2 tile = abs(h.local.xz);
    float u = min(tile.x,tile.y);
    float y = h.local.y;
    float v0 = y/h.height;
    float2 plate = float2(u*8.0, y*11.0);
    float2 id = floor(plate);
    float seed = hash(id + h.part*3.1);
    float2 seam = abs(frac(plate)-0.5);
    float channels = smoothstep(0.40,0.49,max(seam.x,seam.y));
    float alloy = (0.51+0.69*seed)*(1.0-0.61*channels);
    float3 cold = fillLight*0.82+0.18;
    float3 heat = keyLight+0.14;
    float blue = saturate(dot(n,normalize(float3(-0.74,-0.55,0.32))));
    float warm = saturate(dot(n,normalize(float3(0.91,-0.38,-0.16))));
    float3 metal = cold * (0.065+0.59*diffuse + 0.27*rim) * alloy;
    metal += fillLight * (0.47*blue + 0.12*facing) * alloy;
    metal += keyLight * (0.55*warm*warm) * alloy;
    metal += cold * (1.12*reflected + 0.63*border)*(0.55+diffuse+blue);
    metal += heat * (2.2*coreLight*alloy + 1.65*reflectedCore) * falloff;
    metal += keyLight*0.17*glow(abs(p.y)-gap,3.25);

    float lit = 0.0;
    if (h.part >= 5.0) {
        // Near-side travelling beacons distinguish the orbital direction.
        lit = 1.8*glow(y-0.061,57.0) + 0.72*glow(v0-0.88,55.0);
        lit += 2.0*glow(u,105.0)*glow(v0-frac(t*0.37+h.part*0.365),9.0);
        metal += cold*0.38*rim;
        lit += 2.0*glow(v0-0.5,32.0);
    } else {
        float connector = glow(u-0.072,78.0) + 0.48*glow(u-0.116,97.0);
        float run = glow(frac(abs(p.y)*0.58 - t*0.41)-0.5,11.0);
        lit = (0.41+run*1.73)*connector;
        lit += step(0.82,seed)*glow(seam.y,6.3)*0.67;
        lit += (h.part < 0.5 ? 3.6 : 1.05)*glow(y-0.032,64.0);
        lit += 0.31*glow(y-h.height+0.025,71.0);
        // Light leaking from the exposed inner aperture on the end caps.
        if (abs(n.y)>0.97) {
            float r = max(tile.x,tile.y);
            lit += glow(r-0.74*h.width,51.0)*1.8 + glow(r-0.905*h.width,64.0);
            lit += glow(u-0.34*h.width,56.0);
        }
    }
    metal += heat * (lit*0.91);
    return metal;
}

// Discharge paths run from the core to the five moving inner spires.
// Find the closest point on each path to the camera ray, then perturb the
// path in its own transverse plane and depth test against the solid geometry.
float3 discharges(float3 ro, float3 rd, float depth, float t) {
    float3 light = 0;
    float3 offset = ro - rd*dot(ro,rd);
    [loop] for (int i=0; i<5; i++) {
        float a = i*1.256637 + t*0.23;
        float3 end = spirePosition(a,i,0.0,t);
        float3 axis = end - rd*dot(end,rd);
        float axis2 = max(0.0001,dot(axis,axis));
        float u = saturate(dot(offset,axis)/axis2);
        float3 delta = offset - u*axis;
        if (dot(delta,delta) > 0.15 || u < 0.02) continue;
        float3 across = normalize(cross(end,float3(0,1,0)));
        float envelope = 4.0*u*(1.0-u);
        float phase = a*4.0 + t*3.2;
        float dy = 0.071*sin(13.0*u + phase) + 0.04*sin(37.0*u-phase*1.7)
                 + 0.019*sin(89.0*u+phase*2.8);
        float3 pos = end*u + envelope*(across*(0.18+0.06*cos(21.0*u-phase))+float3(0,dy,0));
        float along = dot(pos-ro,rd);
        if (along >= depth) continue;
        float3 diff = ro + rd*along - pos;
        float shift = clamp(dot(diff,axis)/axis2, -u, 1.0-u);
        float dist = length(diff-axis*shift);
        float spark = glow(frac(u-0.69*t+i*0.36)-0.5,9.0);
        float flux = 0.49+0.28*sin(phase)+1.17*spark;
        float3 hue = lerp(keyLight,fillLight,smoothstep(0.34,0.94,u));
        light += flux*((hue+0.39)*2.6*glow(dist,56.0)+hue*0.33*glow(dist,13.0));
    }
    return light;
}

float3 plasma(float3 ro, float3 rd, float maxDepth, float t, float gap) {
    // Integrate a turbulent emitting volume only inside the central cavity.
    // All samples behind the first opaque hit are excluded, including halos.
    float2 bounds = sphere(ro,rd,1.36);
    float endT = min(bounds.y,maxDepth);
    if (bounds.x >= endT) return 0;
    float stepT = (endT-bounds.x)/21.0;
    float3 radiance = 0;
    float trans = 1.0;
    float radius = 0.345 + 0.05*sin(2.3*t);
    [loop] for (int j=0; j<21; j++) {
        float3 p = ro+rd*(bounds.x+(float(j)+0.5)*stepT);
        float d = length(p);
        float r = length(p.xz);
        float3 light = keyLight*0.081*glow(d,2.0);
        float opacity = 0;
        if (r < 0.77) {
            // Helical magnetic filaments joining the core to the two halves.
            float2 q = turn(p.xz,t*1.52-7.0*p.y);
            float twist = 0.153 + 0.072*sin(t*2.35+p.y*8.8);
            float strand = length(float2(abs(q.x)-twist,q.y));
            light += (keyLight+0.51)*(glow(strand,37.0)*4.9 + glow(r,23.0)*6.2);
            light += keyLight*glow(r,5.0)*0.8;
            if (d < 0.68) {
                float3 coord = float3(q.x,p.y,q.y)*6.4;
                float noise = noise3(coord+float3(0,0.76*t,0));
                float shell = glow(d-radius-(noise-0.5)*0.18,25.0);
                float fuel = saturate((radius-d)*9.0);
                opacity = 4.7*fuel;
                light += (keyLight+0.25)*(shell*8.4 + 3.1*fuel);
                light += (fillLight+0.81)*fuel*(2.8+9.0*noise);
            }
        }
        light += keyLight*0.98*glow(r,2.8)*glow(abs(p.y)-gap,13.0);
        radiance += light*trans*stepT;
        trans *= exp2(-opacity*stepT);
    }
    return radiance;
}

float4 main(PSIn inp) : SV_Target {
    float t = seconds;
    float gap = 0.51 + 0.069*sin(t*1.17);
    float yaw = 0.095 + mouse.x*1.41 + 0.16*sin(seconds*0.27);
    float pitch = -0.108 + 0.44*mouse.y + 0.073*cos(seconds*0.36);
    float roll = 0.083 + 0.082*lag.x + 0.041*sin(seconds*0.2);
    float3 ro,rd;
    float lens = min(aspect*2.45,3.12);
    camera(inp.uv,yaw,pitch,roll,9.86,lens,ro,rd);
    Hit h = (Hit)0;
    h.depth = 1000.0;
    [branch] if (sphere(ro,rd,3.36).y>0.0) {
        fortress(ro,rd,1.0,gap,t,h);
        fortress(ro,rd,-1.0,gap,t,h);
    }
    satellites(ro,rd,t,h);
    float3 color = 0;
    if (h.depth < 100.0) {
        float3 p = ro + rd*h.depth;
        color = shadeHull(h,p,rd,t,gap);
    }
    color += discharges(ro,rd,h.depth,t) + plasma(ro,rd,h.depth,t,gap);
    return film(color);
}
"""
