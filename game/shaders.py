# Ballast 1.6.0
"""All GLSL. The layout of the boat is baked in from shared.py so that light can pass through open doors only."""
from . import shared as S


def _consts():
    d = ", ".join(f"vec3({a[0]:.3f}, {a[1]:.3f}, {0 if a[2] == 'y' else 1:.1f})" for a in S.DOORS)
    r = ", ".join(f"vec4({a[0] - .4 if a[0] < -2 else a[0] - .06:.3f}, {a[1] - .06:.3f}, {a[2] + .4 if a[2] > 2 else a[2] + .06:.3f}, {a[3] + .06:.3f})" for a in S.ROOMS)
    p = ", ".join(str(S.PAIR.get((a, b), -1)) for a in range(8) for b in range(8))
    return f"""
const vec3 DOORG[9] = vec3[9]({d});
const vec4 ROOMG[7] = vec4[7]({r});
const int PAIRS[64] = int[64]({p});
"""


COMMON = "#version 330\n" + _consts() + """
uniform vec4 lampP[10]; uniform vec4 lampC[10];          // xyz room | rgb radius
uniform vec4 spotP[4]; uniform vec4 spotD[4]; uniform vec4 spotC[4];   // xyz range | dir cos | rgb mode(0,1 shadow map; 10+room; -9 off)
uniform mat4 spotM[2]; uniform sampler2DShadow sh0; uniform sampler2DShadow sh1;
uniform vec4 ptP[6]; uniform vec4 ptC[6];                // extra lights: xyz room | rgb radius
uniform float doorO[9]; uniform vec4 amb[8]; uniform float flood[8];
uniform vec4 misc;                                        // time, flood lights, haze, shadow softness
uniform vec3 eye;

int roomOf(vec3 p) {
    for (int i = 0; i < 7; i++) if (p.x > ROOMG[i].x && p.x < ROOMG[i].z && p.y > ROOMG[i].y && p.y < ROOMG[i].w && p.z > -1.7) return i;
    return 7;
}
float portal(int a, int b, vec3 L, vec3 P) {
    if (a == b) return 1.0;
    int d = PAIRS[a * 8 + b]; if (d < 0) return 0.0;
    vec3 g = DOORG[d]; vec3 v = P - L; float t = g.z < .5 ? (g.y - L.y) / v.y : (g.x - L.x) / v.x;
    if (t <= 0.0 || t >= 1.02) return 0.0;
    vec3 h = L + v * t; float u = g.z < .5 ? h.x - g.x : h.y - g.y;
    float soft = .03 + .22 * clamp(1.0 - t, 0.0, 1.0);
    return smoothstep(.47 + soft * .4, .47 - soft, abs(u)) * smoothstep(1.98 + soft * .3, 1.98 - soft, h.z) * doorO[d];
}
float hash(vec3 p) { p = fract(p * vec3(443.897, 441.423, 437.195)); p += dot(p, p.yzx + 19.19); return fract((p.x + p.y) * p.z); }
float vnoise(vec3 p) {
    vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float shadowTap(int i, vec3 P, vec3 N, float soft) {
    P += N * .02 + normalize(spotP[i].xyz - P) * .018; vec4 q = spotM[i] * vec4(P, 1.0); if (q.w <= 0.0) return 0.0;
    vec3 c = q.xyz / q.w; if (c.x < 0.0 || c.x > 1.0 || c.y < 0.0 || c.y > 1.0) return 0.0;
    c.z -= .00025; float s = 0.0; float a = hash(P * 91.7) * 6.283; float r = soft;
    for (int k = 0; k < 8; k++) { float t = a + float(k) * 2.4; vec2 o = vec2(cos(t), sin(t)) * r * sqrt((float(k) + .5) / 8.0); s += i == 0 ? texture(sh0, vec3(c.xy + o, c.z)) : texture(sh1, vec3(c.xy + o, c.z)); }
    return s / 8.0;
}
float cookie(float cosA, float cosO) {                    // the uneven beam of a cheap torch: hot spot, rings, spill
    float r = acos(clamp(cosA, 0.0, 1.0)) / acos(cosO);
    return smoothstep(1.0, .82, r) * (.20 + .95 * smoothstep(.62, .10, r) + .16 * smoothstep(.07, .0, abs(r - .60)) + .09 * smoothstep(.05, .0, abs(r - .80)));
}
vec3 ggx(vec3 N, vec3 V, vec3 L, vec3 alb, float rough, float metal, float F0) {
    float nl = dot(N, L); if (nl <= 0.0) return vec3(0); vec3 H = normalize(V + L);
    float nv = max(dot(N, V), .06), nh = clamp(dot(N, H), 0.0, 1.0), vh = clamp(dot(V, H), 0.0, 1.0), a = rough * rough, a2 = a * a, d = nh * nh * (a2 - 1.0) + 1.0;
    float D = a2 / (3.14159 * d * d + 1e-5), k = (rough + 1.0) * (rough + 1.0) / 8.0, G = 1.0 / ((nl * (1.0 - k) + k) * (nv * (1.0 - k) + k) * 4.0);
    vec3 f0 = mix(vec3(F0), alb, metal); vec3 F = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
    return (alb * (1.0 - metal) * .318 * (1.0 - F) + min(D * G, 40.0) * F) * nl;
}
vec3 lighting(vec3 P, vec3 N, vec3 Ng, vec3 V, vec3 alb, float rough, float metal, float ao, int room, float F0) {
    vec3 c = alb * amb[room].rgb * (.55 + .45 * N.z) * ao + amb[room].rgb * mix(F0, 1.0, metal) * alb * .5 * ao;
    if (room < 7) for (int i = 0; i < 10; i++) {
        vec3 L = lampP[i].xyz - P; float d2 = dot(L, L), R = lampC[i].w; if (d2 > R * R || lampC[i].r + lampC[i].b < .001) continue;
        int lr = int(lampP[i].w + .5); float v = portal(lr, room, lampP[i].xyz, P); if (v <= 0.0) continue;
        float d = sqrt(d2), w = 1.0 - d2 / (R * R); c += ggx(N, V, L / d, alb, rough, metal, F0) * lampC[i].rgb * (v * w * w / (d2 + .35)) * mix(ao, 1.0, .4);
    }
    for (int i = 0; i < 6; i++) {
        float R = ptC[i].w; if (R <= 0.0) continue; vec3 L = ptP[i].xyz - P; float d2 = dot(L, L); if (d2 > R * R) continue;
        float v = portal(int(ptP[i].w + .5), room, ptP[i].xyz, P); if (v <= 0.0) continue; float d = sqrt(d2), w = 1.0 - d2 / (R * R);
        c += ggx(N, V, L / d, alb, rough, metal, F0) * ptC[i].rgb * (v * w * w / (d2 + .12));
    }
    for (int i = 0; i < 4; i++) {
        if (spotC[i].w < -1.0) continue; vec3 L = spotP[i].xyz - P; float d = length(L), R = spotP[i].w; if (d > R) continue; L /= d;
        float ca = dot(-L, spotD[i].xyz); if (ca < spotD[i].w) continue; float v = cookie(ca, spotD[i].w) * pow(1.0 - d / R, 1.5) / (1.0 + d * d * .10);
        if (spotC[i].w < 1.5) v *= shadowTap(int(spotC[i].w + .5), P, Ng, misc.w * (1.0 + d * .12)); else v *= portal(int(spotC[i].w - 9.5), room, spotP[i].xyz, P);
        c += ggx(N, V, L, alb, rough, metal, F0) * spotC[i].rgb * v;
    }
    if (room == 7 && misc.y > .001) for (int s = -1; s < 2; s += 2) {
        vec3 L = vec3(float(s) * 2.2, 17.4, 2.8) - P; float d = length(L); L /= d; float ca = dot(-L, normalize(vec3(-float(s) * .22, .80, -.62)));
        c += ggx(N, V, L, alb, rough, metal, F0) * vec3(1.0, 1.08, .95) * exp(-d * vec3(.16, .075, .07)) * smoothstep(.50, .86, ca) * misc.y * 17.0 / (3.0 + d * d * .09) * smoothstep(.3, 3.0, d) * 1.7;
    }
    return c;
}
vec3 seaFog(vec3 c, vec3 P, int room) {                   // water eats red light first
    if (room != 7) return c;
    bool out_ = roomOf(eye) == 7; float d = length(P - eye); if (!out_) d = max(0.0, d - 2.0);
    vec3 ext = exp(-d * vec3(.17, .085, .078)); return c * ext + vec3(.0022, .0070, .0082) * (1.0 - ext) * (.25 + misc.y);
}
"""

STATIC_V = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix; uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex; in vec3 p3d_Normal; in vec2 p3d_MultiTexCoord0; in vec3 tint; in vec4 mat;
out vec3 wp; out vec3 wn; out vec2 uv; out vec3 vt; flat out vec4 vm;
void main() { gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex; wp = (p3d_ModelMatrix * p3d_Vertex).xyz; wn = mat3(p3d_ModelMatrix) * p3d_Normal; uv = p3d_MultiTexCoord0; vt = tint; vm = mat; }
"""

SURFACE = COMMON + """
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; flat in vec4 vm; out vec4 o;
uniform sampler2DArray tc; uniform sampler2DArray tn; uniform sampler2DArray tm;
uniform float glowR[8]; uniform vec4 boost;               // boost: extra glow rgb, alpha
void main() {
    vec3 Ng = normalize(gl_FrontFacing ? wn : -wn), V = normalize(eye - wp); int L = int(vm.x + .5);
    int room = vm.y < 6.5 ? int(vm.y + .5) : roomOf(wp);
    vec3 a0 = texture(tc, vec3(uv, L)).rgb, n = texture(tn, vec3(uv, L)).xyz * 2.0 - 1.0, m = texture(tm, vec3(uv, L)).rgb;
    if (L < 5 || L > 10) {                                 // swap in a second, larger copy in patches so that the pattern never visibly repeats
        vec2 u2 = vec2(uv.y, -uv.x) * .61 + vec2(.37, .19); float k = smoothstep(.46, .54, vnoise(wp * .9 + 7.0)); a0 = mix(a0, texture(tc, vec3(u2, L)).rgb, k); vec3 n2 = texture(tn, vec3(u2, L)).xyz * 2.0 - 1.0; n = mix(n, vec3(-n2.y, n2.x, n2.z), k); m = mix(m, texture(tm, vec3(u2, L)).rgb, k);
    }
    vec3 alb = pow(a0, vec3(2.2)) * vt;
    vec3 dx = dFdx(wp), dy = dFdy(wp); vec2 du = dFdx(uv), dv = dFdy(uv); vec3 a = cross(dy, Ng), b = cross(Ng, dx), T = a * du.x + b * dv.x, B = a * du.y + b * dv.y; float s = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
    vec3 N = normalize(T * s * n.x + B * s * n.y + Ng * n.z);
    float rough = clamp(m.g / max(vm.w, .3), .08, 1.0), metal = m.b, ao = m.r;
    if (room < 7) {                                        // years of dirt, and damp near the floor
        float g = vnoise(wp * 1.7) * .6 + vnoise(wp * 5.3) * .4; alb *= mix(.66, 1.10, smoothstep(.20, .75, g)); float low = smoothstep(.55, .0, wp.z) * step(Ng.z, .5); alb *= 1.0 - .45 * low * (.4 + g);
        float wl = flood[room], wet = max(smoothstep(wl + .07, wl + .01, wp.z) * step(.004, wl), smoothstep(.62, .80, vnoise(vec3(wp.xy * .8, 3.0))) * step(.8, Ng.z) * step(wp.z, .2) * .85);
        alb *= 1.0 - .45 * wet; rough = mix(rough, .10, wet); N = normalize(mix(N, Ng, wet * .75));
        if (wp.z < wl) alb *= mix(vec3(1), vec3(.45, .75, .70), clamp((wl - wp.z) * 3.0, 0.0, 1.0));
    }
    vec3 c = lighting(wp, N, Ng, V, alb, rough, metal, ao, room, .04);
    float gl = vm.z * (vm.y < 6.5 ? glowR[int(vm.y + .5)] : vm.z > 2.5 || (vm.z > 1.9 && wp.y > 17.0) ? misc.y : 1.0); c += vt * gl * .55 + alb * boost.rgb * (.6 + .4 * N.z);
    o = vec4(seaFog(c, wp, room), 1.0);
}
"""

BODY_V = """#version 330
uniform mat4 p3d_ViewProjectionMatrix; uniform mat4 bones[41];
in vec4 p3d_Vertex; in vec3 p3d_Normal; in vec2 p3d_MultiTexCoord0; in vec3 tint; in vec4 mat; in vec4 bi; in vec4 bw;
out vec3 wp; out vec3 wn; out vec2 uv; out vec3 vt; out vec4 vm; out vec3 rp; out vec3 rn;
void main() {
    mat4 M = bones[int(bi.x + .5)] * bw.x + bones[int(bi.y + .5)] * bw.y + bones[int(bi.z + .5)] * bw.z + bones[int(bi.w + .5)] * bw.w;
    vec4 p = M * p3d_Vertex; wp = p.xyz; wn = mat3(M) * p3d_Normal; uv = p3d_MultiTexCoord0; vt = tint; vm = mat; rp = p3d_Vertex.xyz; rn = p3d_Normal; gl_Position = p3d_ViewProjectionMatrix * vec4(wp, 1.0);
}
"""

TENANT_F = COMMON + """
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; in vec4 vm; in vec3 rp; in vec3 rn; out vec4 o;
uniform vec4 look;                                          // mouth open, wetness, eye glow, rage
float skin(vec3 p) { float v = vnoise(p * vec3(26, 26, 9)) * .55 + vnoise(p * vec3(70, 70, 34)) * .3 + vnoise(p * 160.0) * .15; float veins = 1.0 - abs(vnoise(p * vec3(17, 17, 6)) * 2.0 - 1.0); return v + .5 * pow(veins, 7.0); }
void main() {
    vec3 Ng = normalize(wn), V = normalize(eye - wp); int room = roomOf(wp); float e = .004, h = skin(rp); vec3 g = vec3(skin(rp + vec3(e, 0, 0)) - h, skin(rp + vec3(0, e, 0)) - h, skin(rp + vec3(0, 0, e)) - h) / e * .0036;
    vec3 dx = dFdx(wp), dy = dFdy(wp), rx = dFdx(rp), ry = dFdy(rp); vec3 r1 = cross(dy, Ng), r2 = cross(Ng, dx); float det = dot(dx, r1); vec3 grad = sign(det) * (dot(g, rx) * r1 + dot(g, ry) * r2);
    vec3 N = normalize(abs(det) * Ng - grad * .9); float flesh = vm.x * mix(.12, 1.0, look.x), tooth = vm.y, eyeb = vm.z;
    vec3 alb = mix(vec3(.0065, .0068, .0075) * (.7 + h * .8), vec3(.085, .018, .020) * (.5 + h), flesh); alb = mix(alb, vec3(.42, .37, .27), tooth); float rough = mix(mix(.46, .20, look.y) + (h - .5) * .30, .22, max(flesh, tooth));
    vec3 c = lighting(wp, N, Ng, V, alb, clamp(rough, .12, .9), 0.0, 1.0, room, mix(.045, .06, flesh));
    float rim = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 3.5); c += amb[room].rgb * rim * .16;
    if (eyeb > .5) {                                         // like a cat's: they throw the light straight back
        float back = 0.0; for (int i = 0; i < 4; i++) { if (spotC[i].w < -1.0) continue; vec3 L = normalize(spotP[i].xyz - wp); back += pow(max(dot(L, V), 0.0), 24.0) * smoothstep(spotD[i].w, 1.0, dot(-L, spotD[i].xyz)) * 5.0; }
        c = vec3(.75, .95, .80) * (back * 2.2 + look.z);
    }
    o = vec4(seaFog(c, wp, room), 1.0);
}
"""

CREW_F = COMMON + """
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; in vec4 vm; in vec3 rp; in vec3 rn; out vec4 o;
uniform sampler2DArray tc; uniform sampler2DArray tn; uniform sampler2DArray tm; uniform vec3 team; uniform float blood; uniform vec4 boost;
void main() {
    vec3 Ng = normalize(wn), V = normalize(eye - wp); int L = int(vm.x + .5), room = roomOf(wp); vec3 w = pow(abs(rn), vec3(4)); w /= w.x + w.y + w.z; vec3 q = rp * 2.6; float l = float(L);
    vec3 alb = pow(texture(tc, vec3(q.yz, l)).rgb * w.x + texture(tc, vec3(q.xz, l)).rgb * w.y + texture(tc, vec3(q.xy, l)).rgb * w.z, vec3(2.2)) * vt; vec3 m = texture(tm, vec3(q.xz, l)).rgb;
    alb = mix(alb, team * (.25 + .5 * dot(alb, vec3(.33))), smoothstep(.42, .55, vm.y)); vec3 n = (texture(tn, vec3(q.xz, l)).xyz * 2.0 - 1.0); vec3 N = normalize(Ng + (vec3(n.x, 0, n.y)) * .35);
    float b = blood * smoothstep(.42, .62, vnoise(rp * 7.0) * .7 + vnoise(rp * 23.0) * .3); alb = mix(alb, vec3(.09, .004, .004), b); float rough = mix(clamp(m.g / max(vm.w, .3), .1, 1.0), .25, b);
    vec3 c = lighting(wp, N, Ng, V, alb, rough, m.b, m.r, room, .04) + vt * vm.z + alb * boost.rgb * (.6 + .4 * N.z); o = vec4(seaFog(c, wp, room), 1.0);
}
"""

DEPTH_S = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix; in vec4 p3d_Vertex; void main() { gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex; }
"""
DEPTH_B = """#version 330
uniform mat4 p3d_ViewProjectionMatrix; uniform mat4 bones[41]; in vec4 p3d_Vertex; in vec4 bi; in vec4 bw;
void main() { mat4 M = bones[int(bi.x + .5)] * bw.x + bones[int(bi.y + .5)] * bw.y + bones[int(bi.z + .5)] * bw.z + bones[int(bi.w + .5)] * bw.w; gl_Position = p3d_ViewProjectionMatrix * M * p3d_Vertex; }
"""
DEPTH_F = "#version 330\nout vec4 o; void main() { o = vec4(1); }\n"

WATER_F = COMMON + """
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; flat in vec4 vm; out vec4 o; uniform vec4 wat;   // choppiness, darkness, alpha, -
float hgt(vec2 p) { float t = misc.x; return sin(p.x * 3.1 + t * 1.3 + sin(p.y * 2.3 + t)) * .35 + sin(p.y * 4.3 - t * 1.7 + sin(p.x * 1.9)) * .25 + (vnoise(vec3(p * 5.0, t * .9)) - .5) * .9 + (vnoise(vec3(p * 13.0, t * 1.6)) - .5) * .35; }
void main() {
    vec3 V = normalize(eye - wp); float e = .03, h = hgt(wp.xy); vec3 N = normalize(vec3((h - hgt(wp.xy + vec2(e, 0))) / e * .05 * wat.x, (h - hgt(wp.xy + vec2(0, e))) / e * .05 * wat.x, 1.0)); int room = roomOf(vec3(wp.xy, max(wp.z, .1)));
    float fr = .02 + .98 * pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 5.0); vec3 c = lighting(wp, N, vec3(0, 0, 1), V, vec3(.010, .020, .018) * wat.y, .07, 0.0, 1.0, room, .03) * 1.4 + amb[room].rgb * fr * .5;
    o = vec4(c, clamp(wat.z + fr * .5 + dot(c, vec3(.5)), 0.0, 1.0));
}
"""

FALL_F = COMMON + """
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; flat in vec4 vm; out vec4 o; uniform vec4 fal;   // speed, foam, alpha, how soft the sides are
void main() {                                                     // water that falls: streaks that race down uv.y and break up into white
    float t = misc.x * fal.x, y = uv.y * 2.2; vec3 V = normalize(eye - wp); int room = roomOf(vec3(wp.xy, max(wp.z, .1)));
    float a = vnoise(vec3(uv.x * 7.0, y * 1.1 - t, 3.0)), b = vnoise(vec3(uv.x * 21.0, y * 2.0 - t * 1.3, 7.0)), c = vnoise(vec3(uv.x * 54.0, y * 5.0 - t * 1.6, 1.0));
    float s = a * .42 + b * .36 + c * .22 + uv.y * .16, foam = smoothstep(.74 - fal.y * .27, 1.06 - fal.y * .27, s), x = uv.x + (a - .5) * .20 * fal.w;
    float side = mix(1.0, smoothstep(.0, .16, x) * smoothstep(1.0, .84, x), fal.w), tail = mix(1.0, smoothstep(1.0, .80, uv.y + (b - .5) * .3), fal.w);
    vec3 N = normalize(V + vec3(a - .5, c - .5, b - .2) * .9); vec3 col = lighting(wp, N, N, V, mix(vec3(.020, .042, .038), vec3(.25, .31, .30), foam), mix(.12, .75, foam), 0.0, 1.0, room, .03) + amb[room].rgb * foam * .2;
    o = vec4(col, side * tail * mix(fal.z, .88, foam));
}
"""

GLASS_F = COMMON + """
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; flat in vec4 vm; out vec4 o; uniform vec4 glass;
void main() { vec3 V = normalize(eye - wp), N = normalize(dot(wn, V) < 0.0 ? -wn : wn); float d = vnoise(wp * 9.0) * .6 + vnoise(wp * 31.0) * .4; vec3 c = lighting(wp, N, N, V, glass.rgb * (.4 + d), .12 + .25 * d, 0.0, 1.0, roomOf(eye) == 7 ? 7 : roomOf(wp - sign(wp.x) * vec3(.3, 0, 0) - vec3(0, wp.y > 16.0 ? .4 : 0.0, 0)), .05); c = c * .06 / (.06 + dot(c, vec3(.33))); float fr = pow(1.0 - max(dot(N, V), 0.0), 4.0); o = vec4(c, clamp(glass.a * (.5 + d) + fr * .35 + dot(c, vec3(.33)), 0.0, 1.0)); }
"""

SCREEN_F = """#version 330
in vec3 wp; in vec3 wn; in vec2 uv; in vec3 vt; flat in vec4 vm; out vec4 o; uniform sampler2D p3d_Texture0; uniform vec4 scr; uniform vec4 reg;   // scr: brightness, noise, kind, time
float h(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
    vec2 q = uv; vec2 c2 = q - .5; q = .5 + c2 * (1.0 + dot(c2, c2) * .12); float t = scr.w; q.x += (h(vec2(floor(q.y * 90.0), floor(t * 24.0))) - .5) * .02 * scr.y; vec3 c = texture(p3d_Texture0, reg.xy + clamp(q, .003, .997) * reg.zw).rgb; c = scr.z > .5 ? pow(clamp(c * 2.0, 0.0, 1.0), vec3(.75)) : pow(c, vec3(1.9));
    float n = h(q * vec2(311.0, 173.0) + fract(t) * 7.0); c = mix(c, vec3(n) * vec3(.5, .6, .55), clamp(scr.y, 0.0, 1.0)); if (scr.z > .5) { float g = dot(c, vec3(.3, .6, .1)); c = vec3(.55, .95, .75) * pow(g, .8); }
    c *= .82 + .18 * sin(uv.y * 520.0); c *= smoothstep(.0, .03, uv.x) * smoothstep(.0, .03, uv.y) * smoothstep(1.0, .97, uv.x) * smoothstep(1.0, .97, uv.y); o = vec4(c * scr.x + vec3(.002, .003, .003), 1.0);
}
"""

DECAL_V = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix; uniform mat4 p3d_ModelMatrix; in vec4 p3d_Vertex; in vec2 p3d_MultiTexCoord0; out vec3 wp; out vec2 uv;
void main() { gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex; wp = (p3d_ModelMatrix * p3d_Vertex).xyz; uv = p3d_MultiTexCoord0; }
"""
DECAL_F = COMMON + """
in vec3 wp; in vec2 uv; out vec4 o; uniform sampler2D p3d_Texture0; uniform vec3 ink; uniform float wear;
void main() { float a = texture(p3d_Texture0, uv).a * mix(wear, 1.0, smoothstep(.28, .46, vnoise(wp * 38.0) * .6 + vnoise(wp * 9.0) * .4)); vec3 N = normalize(cross(dFdx(wp), dFdy(wp))); if (dot(N, eye - wp) < 0.0) N = -N; o = vec4(lighting(wp, N, N, normalize(eye - wp), ink, .7, 0.0, 1.0, roomOf(wp + N * .05), .04), a * .9); }
"""

PART_VQ = """#version 330
uniform mat4 p3d_ViewProjectionMatrix; uniform vec3 camR; uniform vec3 camU; in vec4 p3d_Vertex; in vec4 pcol; in vec4 pinf; out vec4 c; out vec3 wp; out vec2 q; flat out float kind;
void main() { wp = p3d_Vertex.xyz + (camR * pinf.z + camU * pinf.w) * pinf.x; q = pinf.zw; c = pcol; kind = pinf.y; gl_Position = p3d_ViewProjectionMatrix * vec4(wp, 1.0); }
"""
PART_F = COMMON + """
in vec4 c; in vec3 wp; in vec2 q; flat in float kind; out vec4 o;
void main() {
    float r = dot(q, q); if (r > 1.0) discard; float a = kind > 1.5 ? exp(-r * 3.0) : (1.0 - r); int room = roomOf(wp); vec3 l = vec3(1);
    if (kind < .5 || kind > 1.5) { l = amb[room].rgb * 1.5; for (int i = 0; i < 4; i++) { if (spotC[i].w < -1.0) continue; vec3 L = spotP[i].xyz - wp; float d = length(L); float ca = dot(-L / d, spotD[i].xyz); if (ca > spotD[i].w && d < spotP[i].w) l += spotC[i].rgb * cookie(ca, spotD[i].w) / (1.0 + d * d * .15) * (spotC[i].w < 1.5 ? shadowTap(int(spotC[i].w + .5), wp, vec3(0), .001) : 1.0) * .5; }
        for (int i = 0; i < 10; i++) { vec3 L = lampP[i].xyz - wp; float d2 = dot(L, L); if (room < 7 && int(lampP[i].w + .5) == room) l += lampC[i].rgb * .16 / (d2 + .5); } if (room == 7) l += vec3(.5, .6, .55) * misc.y * exp(-distance(wp, vec3(0, 19, 0)) * .12); }
    o = vec4(c.rgb * l, c.a * a);
}
"""

QUAD_V = "#version 330\nin vec4 p3d_Vertex; out vec2 uv; void main() { gl_Position = vec4(p3d_Vertex.xz, 0.0, 1.0); uv = p3d_Vertex.xz * .5 + .5; }\n"

FXVOL_F = COMMON + """
in vec2 uv; out vec4 o; uniform sampler2D depth; uniform mat4 invVP; uniform vec4 fx;      // steps, ssao on, vol strength, frame
vec3 world(vec2 u) { vec4 p = invVP * vec4(vec3(u, texture(depth, u).r) * 2.0 - 1.0, 1.0); return p.xyz / p.w; }
void main() {
    vec3 P = world(uv); float D = length(P - eye); vec2 px = 1.0 / vec2(textureSize(depth, 0)); float j = fract(52.9829189 * fract(dot(gl_FragCoord.xy + fx.w * 5.588, vec2(.06711056, .00583715)))); float ao = 1.0;
    if (fx.y > .5 && D < 30.0) {
        vec3 dx1 = world(uv + vec2(px.x * 2.0, 0)) - P, dx2 = P - world(uv - vec2(px.x * 2.0, 0)), dy1 = world(uv + vec2(0, px.y * 2.0)) - P, dy2 = P - world(uv - vec2(0, px.y * 2.0));
        vec3 N = normalize(cross(dot(dx1, dx1) < dot(dx2, dx2) ? dx1 : dx2, dot(dy1, dy1) < dot(dy2, dy2) ? dy1 : dy2)); float occ = 0.0, R = .42; float k = R / max(D, .3) * .9;
        for (int i = 0; i < 12; i++) { float a = (float(i) + j) * 2.39996, r = sqrt((float(i) + .5) / 12.0) * k; vec3 v = world(uv + vec2(cos(a) * .5625, sin(a)) * r) - P; float d = length(v); occ += max(0.0, dot(v / max(d, 1e-4), N) - .10) * smoothstep(R * 1.6, R * .3, d); }
        ao = clamp(1.0 - occ / 12.0 * 2.6, 0.0, 1.0);
    }
    vec3 acc = vec3(0); if (fx.x > .5) { bool sea = roomOf(eye) == 7; float mx = min(D, sea ? 16.0 : 11.0), st = mx / fx.x; vec3 dir = (P - eye) / D; 
        for (float i = 0.0; i < fx.x; i += 1.0) { vec3 q = eye + dir * (i + j) * st; int rm = roomOf(q); float dens = rm == 7 ? .010 * (.4 + 1.2 * vnoise(q * .5 + misc.x * .05)) : misc.z * (.6 + .8 * vnoise(q * 1.4 + vec3(0, misc.x * .06, misc.x * .03)));
            for (int s = 0; s < 4; s++) { if (spotC[s].w < -1.0) continue; vec3 L = spotP[s].xyz - q; float d = length(L), ca = dot(-L / d, spotD[s].xyz); if (ca < spotD[s].w || d > spotP[s].w) continue; float v = cookie(ca, spotD[s].w) * (1.0 - d / spotP[s].w) / (1.0 + d * d * .22);
                if (spotC[s].w < 1.5) { vec4 c = spotM[int(spotC[s].w + .5)] * vec4(q, 1.0); vec3 z = c.xyz / c.w; v *= spotC[s].w < .5 ? texture(sh0, vec3(z.xy, z.z - .0004)) : texture(sh1, vec3(z.xy, z.z - .0004)); } else v *= portal(int(spotC[s].w - 9.5), rm, spotP[s].xyz, q);
                acc += spotC[s].rgb * v * dens * st * (s == 0 ? .055 : .24 * smoothstep(.1, 1.4, d)); }
            if (rm < 7) for (int s = 0; s < 10; s++) { if (int(lampP[s].w + .5) != rm) continue; vec3 L = lampP[s].xyz - q; acc += lampC[s].rgb * dens * st * .10 / (dot(L, L) + .10); }
            for (int s = 0; s < 6; s++) { if (ptC[s].w <= 0.0) continue; vec3 L = ptP[s].xyz - q; float w = max(0.0, 1.0 - dot(L, L) / (ptC[s].w * ptC[s].w)); if (int(ptP[s].w + .5) == rm) acc += ptC[s].rgb * dens * st * .14 * w / (dot(L, L) + .06); }
            if (rm == 7 && misc.y > .001) for (int s = -1; s < 2; s += 2) { vec3 L = q - vec3(float(s) * 2.2, 17.4, 2.8); float d = length(L); acc += vec3(.55, .95, .90) * smoothstep(.55, .93, dot(L / d, normalize(vec3(-float(s) * .22, .80, -.62)))) * exp(-d * .11) * misc.y * dens * st * 2.0 / (1.0 + d * d * .06) * exp(-distance(q, eye) * .08); }
        } }
    o = vec4(acc * fx.z, ao);
}
"""

BLUR_F = """#version 330
in vec2 uv; out vec4 o; uniform sampler2D src; uniform vec4 bl;                            // dx, dy, bright pass threshold, -
void main() {
    vec2 px = bl.xy / vec2(textureSize(src, 0)); vec4 s = vec4(0); float w = 0.0;
    for (int i = -5; i <= 5; i++) { float g = exp(-float(i * i) / 9.0); vec4 c = texture(src, uv + px * float(i)); if (bl.z > 0.0) { float l = max(c.r, max(c.g, c.b)); c.rgb = min(c.rgb, vec3(24)) * max(0.0, l - bl.z) / max(l, 1e-4); } s += c * g; w += g; }
    o = s / w;
}
"""

FINAL_F = """#version 330
in vec2 uv; out vec4 o; uniform sampler2D scene; uniform sampler2D vol; uniform sampler2D blo1; uniform sampler2D blo2; uniform vec4 pp; uniform vec4 pq; uniform vec4 pr;
// pp: time, hurt, low air, fear | pq: exposure, cctv, fade, underwater | pr: glitch, noise, flash, gamma
float h(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
vec3 aces(vec3 x) { return clamp((x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14), 0.0, 1.0); }
void main() {
    vec2 q = uv, c = uv - .5; float t = pp.x; if (pq.y > .5) { q = .5 + c * (.93 + dot(c, c) * .26); q.x += (h(vec2(floor(q.y * 240.0), floor(t * 30.0))) - .5) * .0022; }
    if (pq.w > .5) q += vec2(sin(q.y * 18.0 + t * 1.6), cos(q.x * 15.0 + t * 1.3)) * .0016;
    if (pr.x > .001) { float b = floor(q.y * 22.0), k = h(vec2(b, floor(t * 18.0))); if (k < pr.x * .5) q.x += (h(vec2(b, floor(t * 31.0))) - .5) * .18 * pr.x; }
    q += c * sin(t * 5.2) * .008 * pp.z; float ca = (.0009 + .006 * pp.y + .0035 * pp.w + .003 * pr.x) * (.4 + 2.4 * dot(c, c)); vec3 s;
    s.r = texture(scene, q + c * ca * 2.0).r; s.g = texture(scene, q).g; s.b = texture(scene, q - c * ca * 2.0).b; vec4 v = texture(vol, q); s = s * mix(1.0, v.a, .85) + v.rgb; s += texture(blo1, q).rgb * .10 + texture(blo2, q).rgb * .12;
    if (pq.w > 1.5) s = s * vec3(.34, .74, .62) + vec3(.0006, .0026, .0024);                       // a flooded room, seen from under the water
    s = aces(s * pq.x); s = pow(s, vec3(1.0 / 2.2 * pr.w)); float l = dot(s, vec3(.3, .59, .11));
    s = mix(s, vec3(l) * vec3(.94, 1.02, 1.0), .14 + .5 * pp.z); s = mix(s, s * s * (3.0 - 2.0 * s), .22); s += (vec3(.0, .010, .014)) * (1.0 - l);
    if (pq.y > .5) { l = dot(s, vec3(.3, .59, .11)); float cv = smoothstep(.5, 1.0, pq.y); s = mix(vec3(l), s, mix(.92, .22, cv)) * mix(vec3(1), vec3(.80, 1.06, .92), cv) * 1.18 + .012; s *= .94 + .06 * sin(uv.y * 900.0); s *= 1.0 - .10 * smoothstep(.06, .0, abs(fract(uv.y - t * .11) - .5)); }
    float vg = dot(c, c); s *= 1.0 - vg * (1.05 + 1.5 * pp.z + .5 * pp.w); s = mix(s, vec3(.22, .0, .0) * (.4 + l), clamp(pp.y * smoothstep(.05, .55, vg) * 1.9, 0.0, .95));
    float n = h(uv * vec2(1731.0, 947.0) + fract(t * 7.13)); s += (n - .5) * (.026 + .10 * pr.y + (pq.y > .5 ? .05 : 0.0) + .03 * pp.w) * (1.0 - .5 * l); if (pr.y > .5) s = mix(s, vec3(n) * .55, pr.y - .5);
    s = mix(s, vec3(.95, .97, 1.0), pr.z); o = vec4(max(s, 0.0) * pq.z, 1.0);
}
"""

FXAA_F = """#version 330
in vec2 uv; out vec4 o; uniform sampler2D src;
float L(vec3 c) { return dot(c, vec3(.299, .587, .114)); }
void main() {
    vec2 p = 1.0 / vec2(textureSize(src, 0)); vec3 m = texture(src, uv).rgb; float a = L(texture(src, uv + vec2(-1, -1) * p).rgb), b = L(texture(src, uv + vec2(1, -1) * p).rgb), c = L(texture(src, uv + vec2(-1, 1) * p).rgb), d = L(texture(src, uv + vec2(1, 1) * p).rgb), e = L(m);
    float lo = min(e, min(min(a, b), min(c, d))), hi = max(e, max(max(a, b), max(c, d))); if (hi - lo < max(.03, hi * .10)) { o = vec4(m, 1); return; }
    vec2 g = vec2(-((a + b) - (c + d)), (a + c) - (b + d)); float r = max((a + b + c + d) * .03125, .0078); g = clamp(g / (min(abs(g.x), abs(g.y)) + r), -8.0, 8.0) * p;
    vec3 A = .5 * (texture(src, uv + g * (1.0 / 3.0 - .5)).rgb + texture(src, uv + g * (2.0 / 3.0 - .5)).rgb), B = A * .5 + .25 * (texture(src, uv - g * .5).rgb + texture(src, uv + g * .5).rgb); float l = L(B); o = vec4(l < lo || l > hi ? A : B, 1);
}
"""
