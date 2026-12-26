"""Two independent 3D scenes rendered at the resolution of the ASCII grid."""

from orbital_scenes import ORBIT


SKYLINE = ORBIT + """
// Each city block occupies one cell in XZ. The grid traversal visits only
// blocks intersected by the current ray, in order from the camera.
static const float deck = -0.94;

float3 safeInverse(float3 d) {
    return (2.0*step(0.0,d)-1.0)/max(abs(d),0.000001);
}

struct BlockHit {
    float depth;
    float3 normal;
    float3 halfSize;
    float3 local;
    float seed;
    float material;
};

// Axis-aligned box slabs. Reuse the reciprocal direction for every block.
void boxHit(float3 offset, float3 inv, float3 size, float seed,
            float material, inout BlockHit hit) {
    float3 d = -offset*inv;
    float3 r = abs(inv)*size;
    float3 low = d-r, high = d+r;
    float t = max(max(low.x,low.y),low.z);
    if (t > min(min(high.x,high.y),high.z) || t >= hit.depth) return;
    hit.depth = t;
    hit.normal = -sign(inv) * step(t,low);
    hit.local = offset + t/inv;
    hit.halfSize = size;
    hit.seed = seed;
    hit.material = material;
}

void city(float3 ro, float3 rd, inout BlockHit hit) {
    float3 inv = safeInverse(rd);
    float3 d = -ro*inv;
    float3 radius = abs(inv)*float3(10.5,10.0,10.5);
    float3 start = d-radius, stop = d+radius;
    float enter = max(max(start.x,start.y),start.z);
    float leave = min(min(stop.x,stop.y),stop.z);
    if (enter > leave) return;

    float2 stepDir = sign(inv.xz);
    float2 cell = floor(ro.xz+rd.xz*(enter+0.0001)+0.5);
    float2 next = (cell+0.5*stepDir-ro.xz)*inv.xz;
    [loop] for (int i=0; i<44; i++) {
        float exitT = min(next.x,next.y);
        float dist2 = dot(cell,cell);
        float seed = hash(cell+33.1);
        float radial = 1.0 - dist2*0.00924;
        [branch] if (radial > 0.24*seed) {
            float3 q = float3(ro.x-cell.x,ro.y-deck,ro.z-cell.y);
            // Underside: a tapered mass of uneven basalt pillars.
            float rock = 0.49 + (0.9 + 5.9*seed)*radial;
            float2 heights = q.y+rd.y*float2(enter,exitT);
            float lower = min(heights.x,heights.y);
            if (lower <= 0.0) {
                boxHit(q+float3(0,rock*0.5,0), inv, float3(0.5,rock*0.5,0.5),seed,0.0,hit);
            }
            if (max(heights.x,heights.y) >= 0.0) {
                float h = 0.19 + (0.28+4.37*seed*seed)*radial*radial;
                // The central district has several individually stepped spires.
                if (dist2 < 0.5) h = 8.98;
                if (all(cell == float2(4,2))) h = 6.30;
                if (all(cell == float2(-5,1))) h = 6.78;
                if (all(cell == float2(2,-4))) h = 7.28;
                if (all(cell == float2(-2,5))) h = 5.6;
                if (lower <= h+0.98) {
                    float w = h > 4.6 ? 0.43 : 0.283 + 0.106*frac(17.31*seed);
                    float mainH = h > 4.6 ? h*0.82 : h;
                    boxHit(q-float3(0,mainH*0.5,0),inv,float3(w,mainH*0.5,w),seed,1.0,hit);
                    if (h > 4.6) {
                        boxHit(q-float3(0,0.91*h,0),inv,float3(0.249,h*0.09,0.249),seed,2.0,hit);
                        boxHit(q-float3(0,h+0.49,0),inv,float3(0.075,0.49,0.075),seed,3.0,hit);
                    }
                }
            }
        }
        if (hit.depth <= exitT || exitT >= leave) break;
        float2 mask = step(next.xy,next.yx);
        next += mask*abs(inv.xz);
        cell += mask*stepDir;
        enter = exitT;
    }
}

float3 street(float3 p, float t) {
    float2 lane = abs(frac(p.xz)-0.5);
    float across = min(lane.x,lane.y);
    float u = lane.x < lane.y ? p.z : p.x;
    float side = lane.x < lane.y ? p.x : p.z;
    float seed = hash(floor(side)*float2(0.27,8.55));
    float s = u*0.27 + (0.59+0.22*seed)*t*sign(frac(side)-0.5) + seed*16.0;
    float headlights = glow(across-0.066,21.0)*glow(frac(s)-0.5,9.0);
    return keyLight*0.14 + fillLight*(0.62*glow(across,14.0)+1.8*headlights);
}

float3 surface(BlockHit b, float3 p, float3 rd, float t) {
    float3 n = b.normal;
    float3 q = b.local;
    float3 size = b.halfSize;
    float seed = b.seed;
    float key = saturate(dot(n,float3(-0.81,0.52,0.27)));
    float side = saturate(dot(n,float3(0.71,0.26,-0.61)));
    float u = abs(n.x)>0.5 ? q.z : q.x;
    float edge = size.x-abs(u);
    float up = p.y-deck;
    float cap = size.y-q.y;
    float fresnel = sq(1.0-saturate(-dot(rd,n)));
    float3 shine = keyLight*(0.12+0.64*key) + fillLight*0.57*side;
    [branch] if (b.material < 0.5) {
        if (n.y > 0.5) return street(p,t);
        float veins = hash(float2(floor(u*5.0),floor(seed*73.0)));
        float glowLine = glow(edge,32.0)*glow(q.y+size.y,0.93);
        float layer = 0.34+0.56*veins+0.18*sin(11.0*up+seed*16.0);
        float3 basalt = shine*(layer+0.29*fresnel);
        float drop = frac(0.18*up+0.39*t+seed*24.0);
        basalt += keyLight*glow(u-0.1,20.0)*(1.64*glow(drop-0.5,7.0)+0.15);
        basalt += keyLight*(1.45*glowLine+0.53*glow(q.y+size.y,4.0));
        basalt += fillLight*(0.77*glow(up+0.14,13.0)+0.65*glow(up+0.42,16.0));
        return basalt;
    }
    if (b.material > 2.5) {
        float beacon = pow(saturate(cos(4.9*t+40.0*seed)),4.0);
        return keyLight*0.66 + (fillLight+0.42)*(1.1+3.2*beacon)*glow(cap,6.0);
    }
    float3 tint = lerp(keyLight,fillLight,step(0.66,frac(seed*19.17)));
    if (n.y>0.5) {
        float rim = size.x-max(abs(q.x),abs(q.z));
        return shine*0.67 + tint*(0.19+0.69*glow(rim,23.0));
    }
    // Individual lit floors, reflective glass and building-mounted light strips.
    float2 window = float2((u+size.x)*6.4, up*5.6);
    float2 id = floor(window);
    float2 pane = abs(frac(window)-0.5);
    float occupancy = hash(id+floor(seed*64.0));
    float lamps = smoothstep(0.42,0.74,occupancy+0.10*sin(t*1.42+id.y+seed*40.0));
    lamps *= (1.0-smoothstep(0.22,0.50,pane.y))*(1.0-smoothstep(0.29,0.50,pane.x));
    float elevator = glow(frac(up*0.095-t*0.14+seed)-0.5,18.0);
    float vertical = glow(edge,25.0)*(0.39+elevator*1.9);
    float roof = glow(cap-0.12,22.0);
    float glass = 0.26 + 0.69*seed + 0.29*fresnel + 0.24*glow(up-3.1,0.82);
    float3 c = shine*glass*lerp(0.37,1.0,saturate(0.44*up));
    c += tint*(1.26*lamps + roof*1.13 + 1.39*vertical);
    c += fillLight*0.31*glow(up,2.4);
    return c;
}

// Inclined skyways pass in front of and behind the island. The ray-plane
// intersection also gives the distance used to hide trains behind buildings.
float3 skyway(float3 ro, float3 rd, float nearest, float t, float direction) {
    float3 normal = float3(0.096*direction,1.0,0.047);
    float slope = dot(rd,normal);
    if (abs(slope)<0.00001) return 0;
    float at = (1.06*direction-0.48-dot(ro,normal))/slope;
    if (at < 0.0 || at >= nearest) return 0;
    float3 p = ro + rd*at;
    float radius = length(p.xz);
    float v = radius-(11.66+0.71*direction);
    if (abs(v) > 0.95) return 0;
    float a = atan2(p.x,p.z)/TAU;
    float3 tint = direction>0.0 ? fillLight : keyLight;
    float traffic = frac(4.0*a + direction*t*0.115);
    float train = (1.0-smoothstep(0.02,0.20,traffic))*step(0.22,frac(traffic*27.0));
    float light = glow(v,6.0);
    float pylons = glow(frac(64.0*a)-0.5,6.0);
    return tint*light*(0.27+0.47*pylons+2.5*train)
         + (tint+0.86)*glow(traffic-0.008,87.0)*glow(v,3.4)*1.4;
}

float4 main(PSIn inp) : SV_Target {
    float t = seconds;
    float3 ro, rd;
    float pitch = 0.191+mouse.y*0.28+0.036*cos(0.29*t);
    float yaw = 0.57+1.36*mouse.x+0.086*t;
    float lens = min(2.34,aspect*1.48) - 0.33*smoothstep(0.31,0.52,pitch);
    camera(inp.uv,yaw,pitch,0.022*sin(t*0.35)+0.083*(mouse.x-lag.x),25.0,lens,ro,rd);
    ro.y -= 0.12 + 0.19*sin(0.67*t);
    BlockHit b = (BlockHit)0;
    b.depth = 1000.0;
    [branch] if (sphere(ro,rd,13.6).y < 0) return float4(0,0,0,0);
    city(ro,rd,b);
    float3 c = 0;
    [branch] if (b.depth < 100.0) c = surface(b,ro+rd*b.depth,rd,t);
    c += skyway(ro,rd,b.depth,t,1.0) + skyway(ro,rd,b.depth,t,-1.0);
    return film(c);
}
"""

# Two RGBA32F rows hold both backbones and the orbiting particles for
# the whole helix. The 1 KiB table is evaluated only once per time sample.
LINK_POSITIONS = """
float4 main(PSIn inp) : SV_Target {
    float t = seconds;
    float x = (floor(inp.pos.x)-15.0-frac(t*1.08))*0.475;
    float s,c;
    sincos(x*1.32 - t*0.79 + 0.14*sin(1.5*x+t),s,c);
    float build = smoothstep(3.23,6.68,abs(x));
    float2 spine = float2(0.25*sin(0.88*x+t*0.81),0.32*sin(0.68*x-t*0.72));
    float2 axis = float2(c,s)*(1.23+0.31*build+0.10*cos(1.15*x+t));
    float2 curl = build*float2(cos(3.0*x+t),sin(3.0*x+t))*0.41;
    if (inp.pos.y < 1.0) return float4(spine+axis+curl,spine-axis+curl.yx);
    sincos(1.74*t-2.62*x,s,c);
    float size = 1.0-build;
    return float4(float2(c,s)*(1.92+0.27*size), size, 0.237*sqrt(size));
}
"""

GENESIS = ORBIT + """
Texture2D<float4> links : register(t0);

struct Hit {
    float depth;
    float3 normal;
    float kind;
    float u;
    float mixColor;
    float size;
};

float4 sq4(float4 x) { return x*x; }
// Intersect all four spheres in the same slice as a vector. Only the
// nearest visible sphere needs a normal and material.
void nodes(float3 ro, float3 rd, float x, float4 pair, float4 aux, inout Hit hit) {
    float dx = ro.x-x;
    float4 dy = ro.y-float4(pair.xz,aux.x,aux.y*0.89);
    float4 dz = ro.z-float4(pair.yw,aux.y,aux.x*0.89);
    float4 proj = rd.x*dx+rd.y*dy+rd.z*dz;
    float4 discr = aux.w*aux.w*float4(1.0,1.0,0.1024,0.0576)
                 - (sq4(dx-rd.x*proj)+sq4(dy-rd.y*proj)+sq4(dz-rd.z*proj));
    float4 at = discr>0 ? -proj-sqrt(max(discr,0)) : 1000.0;
    float nearest = min(min(at.x,at.y),min(at.z,at.w));
    if (nearest >= hit.depth) return;
    float2 n = nearest==at.x ? pair.xy : (nearest==at.y ? pair.zw : (nearest==at.z ? aux.xy : aux.yx*0.89));
    hit.depth = nearest;
    hit.normal = normalize(ro-float3(x,n)+nearest*rd);
    hit.kind = (nearest==at.z || nearest==at.w) ? -1.0 : 0.0;
    hit.u = 0;
    hit.mixColor = (nearest==at.y || nearest==at.z) ? 1.0 : 0.0;
    hit.size = aux.z;
}

// Solve in the plane perpendicular to the bond. The end spheres cover
// the joints; the near intersection gives both the position and normal.
void bond(float3 ro, float3 rd, float3 a, float3 b, float r, float hue, float kind, inout Hit hit) {
    float3 axis = b-a;
    float3 o = ro-a;
    float len2 = dot(axis,axis);
    float ad = dot(axis,rd);
    float ao = dot(axis,o);
    float3 perp = cross(rd,axis);
    float k = dot(perp,perp);
    float discr = r*r*k - sq(dot(perp,o));
    if (discr <= 0.0) return;
    float at = (ao*ad-len2*dot(o,rd)-sqrt(discr))/k;
    float u = (ao + ad*at)/len2;
    if (u < 0.0 || u > 1.0 || at >= hit.depth) return;
    hit.depth = at;
    hit.normal = normalize(o+rd*at-axis*u);
    hit.kind = kind;
    hit.u = u;
    hit.mixColor = hue;
    hit.size = 1.0;
}

float3 porcelain(Hit hit, float3 p, float3 rd, float t) {
    float3 n = hit.normal, v = -rd;
    float3 key = normalize(float3(-0.37,0.86,0.42));
    float3 reflected = reflect(rd,n);
    float facing = saturate(dot(n,v));
    float edge = sq(1.0-facing);
    float diff = saturate(dot(n,key));
    float spec = pow(saturate(dot(reflected,key)),16.0);
    float strip = glow(reflected.y+0.44,9.0);
    float3 color = lerp(keyLight,fillLight,hit.mixColor);
    float3 other = lerp(fillLight,keyLight,hit.mixColor);
    // A scanning front briefly lights a link and both nodes attached to it.
    float phase = frac(p.x*0.081-t*0.155);
    float signal = glow(phase-0.5,19.0);
    float3 light;
    [branch] if (hit.kind < 0.5) {
        light = color*(0.185+diff*1.36 + 1.82*edge);
        light += other*(0.43*max(-n.y,0.0)+0.36*strip);
        light += (color+0.57)*(2.08*spec + 0.64*strip + 1.19*signal);
        if (hit.kind < -0.5) light += color*0.83 + 0.23;
        light *= 0.50 + hit.size*0.50;
    } else if (hit.kind < 1.5) {
        float rib = glow(abs(hit.u-0.5)-0.16,29.0);
        light = color*(0.135+1.28*diff+0.74*edge+1.12*signal);
        light += (0.35+color)*(0.54*strip+1.22*spec+0.56*rib);
    } else {
        // Two differently coloured halves and a luminous splice in the middle.
        float u = hit.u-0.5;
        float3 dye = lerp(keyLight,fillLight,smoothstep(-0.045,0.045,u));
        float collar = glow(abs(u)-0.16,57.0)+glow(abs(u)-0.34,54.0);
        float streak = glow(u-0.36*sin(2.36*t+1.7*p.x),30.0);
        light = dye*(0.16+0.71*diff + 0.55*edge + 0.78*collar);
        light += (dye+0.63)*(0.31*strip + spec + 1.47*streak + 1.57*signal);
    }
    return light*clamp(1.91-0.125*hit.depth,0.27,1.16);
}

float4 main(PSIn inp) : SV_Target {
    float t = seconds;
    float yaw = -0.15+0.86*mouse.x+0.10*cos(0.43*t);
    float pitch = 0.12+0.73*mouse.y+0.13*sin(0.39*t);
    float roll = -0.34+0.12*lag.y+0.07*sin(t*0.31);
    float3 ro,rd;
    float lens = min(2.43,1.57*aspect)+0.30*saturate(aspect-1.9);
    camera(inp.uv,yaw,pitch,roll,8.68,lens,ro,rd);

    // Project onto YZ to find where the ray enters/leaves the outer cylinder.
    float k = max(dot(rd.yz,rd.yz),0.000001);
    float b = dot(rd.yz,ro.yz);
    float disc = b*b-k*(dot(ro.yz,ro.yz)-2.49*2.49);
    if (disc <= 0.0) return 0;
    float x = ro.x - rd.x*b/k;
    float span = abs(rd.x)*sqrt(disc)/k;
    float spacing = 0.475;
    float shift = frac(t*1.08);
    // For a smaller cylinder R the ray's axial half-span squared is
    // (R*R - radial2) * travel2. Reject whole bonds before the exact solve.
    float radial2 = dot(ro.yz,ro.yz)-b*b/k;
    float travel2 = rd.x*rd.x/k;
    int first = max(-15,(int)floor((x-span-0.147)/spacing+shift));
    int last  = min( 15,(int)ceil((x+span+0.147)/spacing+shift));
    if (first>last) return 0;
    Hit hit = (Hit)0;
    hit.depth = 1000.0;
    float3 prevA = 0, prevB = 0;
    float prevSize = 0;
    [loop] for (int i=first; i<=last; i++) {
        float pos = (float(i)-shift)*spacing;
        float4 pair = links.Load(int3(i+15,0,0));
        float4 aux = links.Load(int3(i+15,1,0));
        float3 a = float3(pos,pair.xy), bNode = float3(pos,pair.zw);
        float size = aux.z, r = aux.w;
        if (r>0.005) {
            nodes(ro,rd,pos,pair,aux,hit);
            // Bound the rung by its larger endpoint radius plus its thickness.
            float maxRadius2 = max(dot(pair.xy,pair.xy),dot(pair.zw,pair.zw)) + 0.51;
            if (size>0.28 && sq(max(abs(pos-x)-0.097,0.0)) <= (maxRadius2-radial2)*travel2) {
                float radius = 0.096*smoothstep(0.28,0.84,size);
                bond(ro,rd,a,bNode,radius,0.5,2.0,hit);
            }
        }
        // Bound both rails between successive samples by the maximum
        // centreline displacement, helical radius and bond thickness.
        float extension = 1.0-min(size,prevSize);
        float maxRail2 = sq(1.89+0.72*extension);
        float dx = max(abs(pos-0.2375-x)-0.389,0.0);
        if (extension<0.80 && dx*dx <= (maxRail2-radial2)*travel2) {
            float radius = 0.146*smoothstep(0.20,0.86,min(size,prevSize));
            bond(ro,rd,prevA,a,radius,0.0,1.0,hit);
            bond(ro,rd,prevB,bNode,radius,1.0,1.0,hit);
        }
        prevA = a;
        prevB = bNode;
        prevSize = size;
    }
    if (hit.depth>100.0) return 0;
    float3 p = ro+rd*hit.depth;
    return film(porcelain(hit,p,rd,t));
}
"""

