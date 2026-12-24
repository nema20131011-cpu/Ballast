# Ballast 1.6.0
"""Rendering on top of Panda3D: loads the models, keeps the light list, runs the picture through the post effects."""
import math
import os

import numpy as np
from panda3d.core import (BitMask32, Camera, CardMaker, ColorBlendAttrib, FrameBufferProperties, Geom, GeomEnums, GeomNode, GeomTriangles, GeomVertexArrayFormat, GeomVertexData,
                          GeomVertexFormat, GraphicsOutput, GraphicsPipe, InternalName, LMatrix4f, LVecBase4f, LVecBase3f, NodePath, OmniBoundingVolume, OrthographicLens, PerspectiveLens, PTA_float,
                          PTA_LMatrix4f, PTA_LVecBase4f, SamplerState, Shader, Texture, TransparencyAttrib, WindowProperties, Filename)

from . import shaders as G
from . import shared as S

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
MAIN, CCTV, SHADOW = BitMask32.bit(0), BitMask32.bit(1), BitMask32.bit(2)
QUALITY = {  # shadow size, second shadow, volumetric steps, ambient occlusion, render scale
    "Low": (512, False, 0, False, .70), "Medium": (1024, False, 7, True, .85), "High": (2048, True, 12, True, 1.0)}


def fmt(cols):
    a = GeomVertexArrayFormat()
    for name, n, kind in cols: a.addColumn(InternalName.make(name), n, Geom.NTFloat32, kind)
    f = GeomVertexFormat(); f.addArray(a); f = GeomVertexFormat.registerFormat(f)
    assert f.getArray(0).getStride() == 4 * sum(c[1] for c in cols), "vertex padding"
    return f


STATIC = fmt([("vertex", 3, Geom.CPoint), ("normal", 3, Geom.CNormal), ("texcoord", 2, Geom.CTexcoord), ("tint", 3, Geom.COther), ("mat", 4, Geom.COther)])
BODY = fmt([("vertex", 3, Geom.CPoint), ("normal", 3, Geom.CNormal), ("texcoord", 2, Geom.CTexcoord), ("tint", 3, Geom.COther), ("mat", 4, Geom.COther), ("bi", 4, Geom.COther), ("bw", 4, Geom.COther)])
PART = fmt([("vertex", 3, Geom.CPoint), ("pcol", 4, Geom.COther), ("pinf", 4, Geom.COther)])


def geom_node(name, v, i, f, dynamic=False):
    vd = GeomVertexData(name, f, Geom.UHDynamic if dynamic else Geom.UHStatic); vd.uncleanSetNumRows(len(v)); vd.modifyArray(0).modifyHandle().copyDataFrom(np.ascontiguousarray(v, np.float32).tobytes())
    t = GeomTriangles(Geom.UHStatic); t.setIndexType(Geom.NTUint32); a = t.modifyVertices(); a.uncleanSetNumRows(i.size); a.modifyHandle().copyDataFrom(np.ascontiguousarray(i, np.uint32).tobytes())
    g = Geom(vd); g.addPrimitive(t); n = GeomNode(name); n.addGeom(g); return n


def shader(v, f): return Shader.make(Shader.SL_GLSL, v, f)


class Gfx:
    def __init__(self, base, quality="High", progress=lambda t: None):
        self.base = base; self.render = base.render; self.passes = []; self.time = 0.0; base.camLens.setNearFar(.045, 75)
        self.sh_static, self.sh_tenant, self.sh_crew = shader(G.STATIC_V, G.SURFACE), shader(G.BODY_V, G.TENANT_F), shader(G.BODY_V, G.CREW_F)
        self.sh_fall = shader(G.STATIC_V, G.FALL_F); self.sh_water, self.sh_glass, self.sh_screen, self.sh_part = shader(G.STATIC_V, G.WATER_F), shader(G.STATIC_V, G.GLASS_F), shader(G.STATIC_V, G.SCREEN_F), shader(G.PART_VQ, G.PART_F); self.sh_decal = shader(G.DECAL_V, G.DECAL_F)
        self.sh_ds, self.sh_db = shader(G.DEPTH_S, G.DEPTH_F), shader(G.DEPTH_B, G.DEPTH_F)
        # light lists. the shaders read these arrays directly
        A = PTA_LVecBase4f.emptyArray
        self.lampP, self.lampC, self.spotP, self.spotD, self.spotC, self.ptP, self.ptC, self.amb = A(10), A(10), A(4), A(4), A(4), A(6), A(6), A(8)
        self.doorO, self.flood, self.glowR, self.spotM = PTA_float.emptyArray(9), PTA_float.emptyArray(8), PTA_float.emptyArray(8), PTA_LMatrix4f.emptyArray(2)
        for i, (x, y, z, r) in enumerate(S.LAMPS): self.lampP[i] = LVecBase4f(x, y, z - .06, r)
        self.room_level = [1.0] * 7; self.lamp_col = [(1.0, .86, .64)] * 7; self.spots = []; self.points = []; self.floods = 1.0; self.haze = .019; self.nv = 0.0
        self.uniforms = dict(lampP=self.lampP, lampC=self.lampC, spotP=self.spotP, spotD=self.spotD, spotC=self.spotC, spotM=self.spotM, ptP=self.ptP, ptC=self.ptC, amb=self.amb, doorO=self.doorO, flood=self.flood)
        progress("Loading textures"); self.load_textures()
        r = self.render; [r.setShaderInput(k, v) for k, v in self.uniforms.items()]; r.setShaderInput("glowR", self.glowR); r.setShaderInput("misc", (0, 1, .03, .002)); r.setShaderInput("eye", (0, 0, 0)); r.setShaderInput("boost", (0, 0, 0, 1))
        r.setShaderInput("tc", self.tc); r.setShaderInput("tn", self.tn); r.setShaderInput("tm", self.tm)
        progress("Building the boat"); self.load_models()
        self.make_particles(); self.set_quality(quality)

    # ------------------------------------------------------------------------------ loading
    def load_textures(self):
        n = len([f for f in os.listdir(os.path.join(ASSETS, "textures")) if f.startswith("c")])
        for k in "cnm":
            t = Texture("tex_" + k); t.setup2dTextureArray(1024, 1024, n, Texture.T_unsigned_byte, Texture.F_rgb)
            for i in range(n):
                if not t.read(Filename.fromOsSpecific(os.path.join(ASSETS, "textures", f"{k}{i:02d}.jpg")), i, 0, False, False): raise RuntimeError(f"A texture is missing: {k}{i:02d}.jpg")
            t.setMinfilter(SamplerState.FT_linear_mipmap_linear); t.setMagfilter(SamplerState.FT_linear); t.setAnisotropicDegree(8); t.setWrapU(SamplerState.WM_repeat); t.setWrapV(SamplerState.WM_repeat); setattr(self, "t" + k, t)

    def load_models(self):
        d = np.load(os.path.join(ASSETS, "models", "world.npz")); self.parts = {}; self.world = self.render.attachNewNode("world"); self.world.setShader(self.sh_static); self.rooms = []
        for k in d.files:
            if not k.endswith(".v"): continue
            k = k[:-2]; n = geom_node(k, d[k + ".v"], d[k + ".i"], STATIC)
            if k.startswith("room"): p = self.world.attachNewNode(n); p.setTag("k", "s"); self.rooms.append(p)
            else: self.parts[k] = n
        b = np.load(os.path.join(ASSETS, "models", "bodies.npz")); self.bodies = {k: (geom_node(k, b[k + ".v"], b[k + ".i"], BODY), [str(n) for n in b[k + ".names"]]) for k in ("tenant", "crew")}
        self.dyn = self.render.attachNewNode("dynamic"); self.dyn.setShader(self.sh_static)

    def part(self, name, parent=None):
        """A new copy of a loose model."""
        p = (parent or self.dyn).attachNewNode(name); p.attachNewNode(self.parts[name]); p.setTag("k", "s"); return p      # own node for every copy: the same node cannot hang twice under one parent

    def body(self, kind):
        n, names = self.bodies[kind]; c = n.makeCopy(); p = self.render.attachNewNode(c); p.setShader(self.sh_tenant if kind == "tenant" else self.sh_crew); p.setTag("k", "b"); m = PTA_LMatrix4f.emptyArray(41)
        for i in range(41): m[i] = LMatrix4f.identMat()
        p.setShaderInput("bones", m); c.setBounds(OmniBoundingVolume()); c.setFinal(True)
        if kind == "tenant": p.setShaderInput("look", (1, .5, .02, 0))
        else: p.setShaderInput("team", (1, 1, 1)); p.setShaderInput("blood", 0.0)
        return p, m, names

    def quad(self, w, h, parent, sh, sub=1):
        """A flat rectangle in the static vertex format, for water, glass and screens. Lies in xy."""
        n = sub + 1; g = np.linspace(0, 1, n); X, Y = np.meshgrid(g, g, indexing="ij"); k = n * n; v = np.zeros((k, 15), np.float32); v[:, 0] = (X.ravel() - .5) * w; v[:, 1] = (Y.ravel() - .5) * h; v[:, 5] = 1; v[:, 6] = X.ravel(); v[:, 7] = Y.ravel(); v[:, 8:11] = 1; v[:, 12] = 7
        i = np.arange(k).reshape(n, n); q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4); t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        p = parent.attachNewNode(geom_node("quad", v, t, STATIC)); p.setShader(sh); p.setTwoSided(True); return p

    def fall(self, parent, sh, m=3, k=12, tube=False):
        """Water that shoots over an edge: one metre wide, from one metre up at y = 0 down to nothing at y = 1. Or a round column, one metre high, that hangs down from z = 0."""
        X, Y = np.meshgrid(np.linspace(0, 1, m), np.linspace(0, 1, k), indexing="ij"); X, Y = X.ravel(), Y.ravel(); n = m * k; v = np.zeros((n, 15), np.float32); a = X * 2 * np.pi; r = 1 + .10 * Y + .16 * Y ** 6
        v[:, :3] = np.stack([np.cos(a) * r, np.sin(a) * r, -Y], -1) if tube else np.stack([X - .5, Y, 1 - Y ** 2], -1); v[:, 3:6] = np.stack([np.cos(a), np.sin(a), a * 0], -1) if tube else (0, 0, 1); v[:, 6] = X; v[:, 7] = Y; v[:, 8:11] = 1; v[:, 12] = 7
        i = np.arange(n).reshape(m, k); q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4); p = parent.attachNewNode(geom_node("fall", v, q[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3), STATIC)); p.setShader(sh); p.setTwoSided(True); return p

    def blend(self, p, bin="transparent", sort=0, add=False):
        p.setDepthWrite(False); p.setBin(bin, sort); p.hide(SHADOW)
        if add: p.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha, ColorBlendAttrib.OOne))
        else: p.setTransparency(TransparencyAttrib.MAlpha)

    # ------------------------------------------------------------------------------ particles
    def make_particles(self, n=1400):
        self.pn = n; self.pp = np.zeros((n, 3), np.float32); self.pv = np.zeros((n, 3), np.float32); self.pc = np.zeros((n, 4), np.float32); self.ps = np.zeros(n, np.float32); self.pk = np.zeros(n, np.float32); self.pl = np.zeros(n, np.float32); self.pm = np.ones(n, np.float32); self.pg = np.zeros(n, np.float32); self.pi = 0; self.pfloor = np.zeros(n, np.float32)
        self.pbuf = np.zeros((n * 4, 11), np.float32); self.pbuf[:, 9] = np.tile([-1, 1, 1, -1], n); self.pbuf[:, 10] = np.tile([-1, -1, 1, 1], n); b = np.arange(n)[:, None] * 4; t = np.concatenate([b + [0, 1, 2], b + [0, 2, 3]], 1).reshape(-1, 3)
        nd = geom_node("particles", self.pbuf, t, PART, True); nd.setBounds(OmniBoundingVolume()); nd.setFinal(True); self.pnode = nd; self.pnp = self.render.attachNewNode(nd); self.pnp.setShader(self.sh_part); self.pnp.setShaderInput("camR", (1, 0, 0)); self.pnp.setShaderInput("camU", (0, 0, 1)); self.pnp.setTwoSided(True); self.blend(self.pnp, "fixed", 20)

    def emit(self, k, pos, vel=(0, 0, 0), spread=0.0, vspread=0.0, col=(1, 1, 1, .5), size=.01, life=1.0, kind=0, grav=0.0, floor=0.0):
        """kind 0: lit dust and drops, 1: glowing sparks, 2: soft steam."""
        i = (self.pi + np.arange(k)) % self.pn; self.pi = (self.pi + k) % self.pn; r = np.random
        self.pp[i] = np.asarray(pos) + r.normal(0, 1, (k, 3)) * spread; self.pv[i] = np.asarray(vel) + r.normal(0, 1, (k, 3)) * vspread; self.pc[i] = col; self.ps[i] = size * r.uniform(.6, 1.4, k); self.pl[i] = self.pm[i] = life * r.uniform(.6, 1.3, k); self.pk[i] = kind; self.pg[i] = grav; self.pfloor[i] = floor

    def step_particles(self, dt):
        a = self.pl > 0; self.pl -= dt; self.pv[:, 2] -= self.pg * dt; self.pp += self.pv * dt; soft = self.pk == 2; self.pv[soft] *= max(0, 1 - 1.8 * dt); self.ps[soft] += dt * .22; hit = a & (self.pp[:, 2] < self.pfloor) & (self.pg > 0); spark = hit & (self.pk == 1); self.pv[spark, 2] *= -.35; self.pp[spark, 2] = self.pfloor[spark]; self.pl[hit & ~spark] = 0
        f = np.clip(self.pl / self.pm, 0, 1); al = np.where(self.pk == 1, np.minimum(1, f * 2), np.minimum(1, np.minimum(f * 3, (1 - f) * 6 + .15))); b = self.pbuf; b[:, 0:3] = np.repeat(self.pp, 4, 0); b[:, 3:6] = np.repeat(self.pc[:, :3], 4, 0); b[:, 6] = np.repeat(self.pc[:, 3] * al, 4); b[:, 7] = np.repeat(np.where(self.pl > 0, self.ps, 0), 4); b[:, 8] = np.repeat(self.pk, 4)
        self.pnode.modifyGeom(0).modifyVertexData().modifyArray(0).modifyHandle().copyDataFrom(b.tobytes())

    # ------------------------------------------------------------------------------ picture pipeline
    def buffer(self, name, sort, w, h, hdr=True, depth=False, depth_only=False, window=False):
        fb = FrameBufferProperties()
        if depth or depth_only: fb.setDepthBits(24)
        if not depth_only:
            fb.setRgbColor(True); fb.setRgbaBits(16, 16, 16, 16) if hdr else fb.setRgbaBits(8, 8, 8, 8)
            if hdr: fb.setFloatColor(True)
        b = self.base.graphicsEngine.makeOutput(self.base.pipe, name, sort, fb, WindowProperties.size(max(2, int(w)), max(2, int(h))), GraphicsPipe.BFRefuseWindow, self.base.win.getGsg(), self.base.win)
        if not b: raise RuntimeError("This graphics card could not create the buffer " + name)
        t = d = None
        if not depth_only:
            t = Texture(name); t.setWrapU(SamplerState.WM_clamp); t.setWrapV(SamplerState.WM_clamp); t.setMinfilter(SamplerState.FT_linear); t.setMagfilter(SamplerState.FT_linear); b.addRenderTexture(t, GraphicsOutput.RTMBindOrCopy, GraphicsOutput.RTPColor)
        if depth or depth_only:
            d = Texture(name + "_d"); d.setWrapU(SamplerState.WM_clamp); d.setWrapV(SamplerState.WM_clamp); mf = SamplerState.FT_shadow if depth_only else SamplerState.FT_nearest; d.setMinfilter(mf); d.setMagfilter(mf); b.addRenderTexture(d, GraphicsOutput.RTMBindOrCopy, GraphicsOutput.RTPDepth)
        b.setClearColorActive(True); b.setClearColor((0, 0, 0, 1)); self.passes.append(b); return b, t, d

    def quad_pass(self, out, frag, inputs, sort=0, uniforms=False):
        root = NodePath("pass"); c = CardMaker("q"); c.setFrame(-1, 1, -1, 1); n = root.attachNewNode(c.generate()); n.setShader(shader(G.QUAD_V, frag)); n.setDepthTest(False); n.setDepthWrite(False); [n.setShaderInput(k, v) for k, v in inputs.items()]
        n.node().setBounds(OmniBoundingVolume()); n.node().setFinal(True)
        if uniforms: [n.setShaderInput(k, v) for k, v in self.uniforms.items()]; n.setShaderInput("sh0", self.shadow[0][1]); n.setShaderInput("sh1", self.shadow[1][1])
        cam = Camera("c"); l = OrthographicLens(); l.setFilmSize(2, 2); l.setNearFar(-10, 10); cam.setLens(l); dr = out.makeDisplayRegion(); dr.setSort(sort); dr.setCamera(root.attachNewNode(cam)); self.quads.append((n, dr, out)); return n

    def set_quality(self, q):
        self.quality = q if q in QUALITY else "High"; self.rebuild()

    def rebuild(self):
        b = self.base; ge = b.graphicsEngine
        for n, dr, out in getattr(self, "quads", []):
            if out is b.win: b.win.removeDisplayRegion(dr)
        for p in self.passes: ge.removeWindow(p)
        self.passes = []; self.quads = []; size, two, steps, ao, scale = QUALITY[self.quality]; W, H = b.win.getXSize(), b.win.getYSize(); self.size = (W, H); w, h = W * scale, H * scale; self.steps = steps; self.ao = ao
        for i in range(b.win.getNumDisplayRegions() - 1, -1, -1):
            d = b.win.getDisplayRegion(i)
            if not d.getCamera().isEmpty() and d.getCamera() == b.cam: b.win.removeDisplayRegion(d)
        # shadows of the two most important flashlights
        self.shadow = []
        for i in range(2):
            sz = size if i == 0 else max(256, size // 2); buf, _, tex = self.buffer(f"shadow{i}", -30 + i, sz, sz, depth_only=True); cam = Camera(f"sh{i}"); l = PerspectiveLens(); l.setFov(62); l.setNearFar(.07, 16); cam.setLens(l); cam.setCameraMask(SHADOW); cam.setScene(self.render); np_ = self.render.attachNewNode(cam)
            cam.setTagStateKey("k")
            for k, s in (("s", self.sh_ds), ("b", self.sh_db)): t = NodePath("t"); t.setShader(s, 100); t.setTwoSided(True, 100); cam.setTagState(k, t.getState())
            dr = buf.makeDisplayRegion(); dr.setCamera(np_); self.shadow.append((buf, tex, np_)); self.render.setShaderInput(f"sh{i}", tex)
        self.two = two; self.shadow[1][0].setActive(False)
        # security camera picture
        buf, self.cctv_tex, _ = self.buffer("cctv", -25, 800, 450, hdr=False, depth=True); self.cctv = []; self.cctv_buf = buf; buf.setActive(False)
        for i in range(4):
            cam = Camera(f"cctv{i}"); l = PerspectiveLens(); l.setFov(84, 54); l.setNearFar(.06, 40); cam.setLens(l); cam.setScene(self.render); cam.setCameraMask(CCTV); n = self.render.attachNewNode(cam); self.cctv.append(n); x, y = i % 2 * .5, .5 - i // 2 * .5; d = buf.makeDisplayRegion(x, x + .5, y, y + .5); d.setCamera(n); d.setClearDepthActive(True)
        self.scene_buf, scene, depth = self.buffer("scene", -20, w, h, depth=True); b.cam.node().setScene(self.render); b.cam.node().setCameraMask(MAIN); self.scene_buf.makeDisplayRegion().setCamera(b.cam)
        hw, hh = w / 2, h / 2; v0, tv, _ = self.buffer("vol", -15, hw, hh); self.q_vol = self.quad_pass(v0, G.FXVOL_F, dict(depth=depth, invVP=LMatrix4f.identMat(), fx=(steps, ao, 1, 0), misc=(0, 1, .03, .002), eye=(0, 0, 0)), uniforms=True)
        def blur(name, sort, src, bw, bh, k, thr): b1, t1, _ = self.buffer(name + "h", sort, bw, bh); self.quad_pass(b1, G.BLUR_F, dict(src=src, bl=(k, 0, thr, 0))); b2, t2, _ = self.buffer(name + "v", sort + 1, bw, bh); self.quad_pass(b2, G.BLUR_F, dict(src=t1, bl=(0, k, 0, 0))); return t2
        tv = blur("volb", -14, tv, hw, hh, .8, 0); b1 = blur("bl1", -12, scene, w / 4, h / 4, 1.0, .9); b2 = blur("bl2", -10, b1, w / 12, h / 12, 1.0, 0)
        lb, ldr, _ = self.buffer("ldr", -5, W, H, hdr=False); self.q_final = self.quad_pass(lb, G.FINAL_F, dict(scene=scene, vol=tv, blo1=b1, blo2=b2, pp=(0, 0, 0, 0), pq=(1, 0, 1, 0), pr=(0, 0, 0, 1))); self.ldr = ldr
        self.q_fxaa = self.quad_pass(b.win, G.FXAA_F, dict(src=ldr), sort=-50); b.camLens.setAspectRatio(W / max(1, H))

    def resized(self):
        if (self.base.win.getXSize(), self.base.win.getYSize()) != self.size and self.base.win.getXSize() > 8: self.rebuild(); return True

    # ------------------------------------------------------------------------------ every frame
    def show_cctv(self, cams):
        """cams: up to four camera numbers to draw this frame, or nothing."""
        self.cctv_buf.setActive(bool(cams))
        for i, c in enumerate(cams or []):
            x, y, z, h, p, r = S.CAMS[c]; self.cctv[i].setPosHpr(x, y, z, h, p, 0); t = NodePath("t"); t.setShaderInput("eye", LVecBase3f(x, y, z), 10); self.cctv[i].node().setInitialState(t.getState())

    def visible_rooms(self, room, doors, all_=False):
        """Rooms that can be seen from here through open doors."""
        if all_ or room > 6: return set(range(8))
        seen = {room}; edge = [room]
        for _ in range(3):
            nxt = []
            for a in edge:
                for i, d in enumerate(S.DOORS):
                    if doors[i] > .02 and a in d[3:5]:
                        o = d[4] if d[3] == a else d[3]
                        if o not in seen: seen.add(o); nxt.append(o)
            edge = nxt
        if seen & {S.QUARTERS, S.LISTEN, S.LAB, S.CONTROL, S.BAY}: seen.add(7)
        return seen

    def frame(self, dt, doors, flood, post, all_rooms=False):
        """post: dict of the picture effects."""
        self.time += dt; t = self.time; b = self.base; r = self.render; cam = b.cam.getPos(r); room = S.room_at(cam.x, cam.y) if cam.z > -1.6 and abs(cam.x) < 3.6 else 7
        if post.get("room") is not None: room = post["room"]
        vis = self.visible_rooms(room, doors, all_rooms)
        for i, n in enumerate(self.rooms): (n.show(MAIN | SHADOW), n.show(CCTV)) if i in vis else n.hide(MAIN | SHADOW)
        for i in range(9): self.doorO[i] = max(0.0, min(1.0, doors[i] * 1.25 - .2))
        for i in range(7): self.flood[i] = flood[i]; self.glowR[i] = self.room_level[i]
        self.glowR[7] = 1.0; self.flood[7] = 0.0
        for i, (x, y, z, rm) in enumerate(S.LAMPS): c = self.lamp_col[rm]; big = rm in (S.ENGINE, S.BAY); k = self.room_level[rm] * (4.6 if big else 2.5); self.lampC[i] = LVecBase4f(c[0] * k, c[1] * k, c[2] * k, 10.5 if big else 8)
        for i in range(7): c = self.lamp_col[i]; k = .0035 + .042 * self.room_level[i] + self.nv * .035; self.amb[i] = LVecBase4f(c[0] * k, c[1] * k, c[2] * k * 1.15, 1)
        self.amb[7] = LVecBase4f(.0012, .0030, .0034, 1) * (1 + 2.0 * self.floods)
        # flashlights: the first keeps its shadow map, the second gets one on High
        for i in range(4):
            if i >= len(self.spots): self.spotC[i] = LVecBase4f(0, 0, 0, -9); continue
            s = self.spots[i]; mode = i if i < (2 if self.two else 1) else 10 + s.get("room", 0); self.spotP[i] = LVecBase4f(*s["pos"], s.get("range", 15)); self.spotD[i] = LVecBase4f(*s["dir"], s.get("cos", .885)); self.spotC[i] = LVecBase4f(*s["col"], mode)
            if mode < 2:
                np_ = self.shadow[i][2]; np_.setPos(*s["pos"]); np_.lookAt(s["pos"][0] + s["dir"][0], s["pos"][1] + s["dir"][1], s["pos"][2] + s["dir"][2]); m = LMatrix4f(np_.getMat(r)); m.invertInPlace(); m = m * np_.node().getLens().getProjectionMat() * LMatrix4f(.5, 0, 0, 0, 0, .5, 0, 0, 0, 0, .5, 0, .5, .5, .5, 1); self.spotM[i] = m
        self.shadow[0][0].setActive(bool(self.spots)); self.shadow[1][0].setActive(self.two and len(self.spots) > 1)
        for i in range(6):
            if i < len(self.points): p = self.points[i]; self.ptP[i] = LVecBase4f(*p["pos"], p["room"]); self.ptC[i] = LVecBase4f(*p["col"], p.get("range", 6))
            else: self.ptC[i] = LVecBase4f(0, 0, 0, 0)
        misc = LVecBase4f(t % 1000, self.floods, self.haze, .0022); eye = LVecBase3f(cam); r.setShaderInput("misc", misc); r.setShaderInput("eye", eye); m = b.cam.getMat(r); up, rt = m.getRow3(2), m.getRow3(0); self.pnp.setShaderInput("camR", LVecBase3f(rt)); self.pnp.setShaderInput("camU", LVecBase3f(up)); self.step_particles(min(dt, .05))
        vp = LMatrix4f(m); vp.invertInPlace(); vp = vp * b.camLens.getProjectionMat(); vp.invertInPlace(); v = self.q_vol; v.setShaderInput("invVP", vp); v.setShaderInput("misc", misc); v.setShaderInput("eye", eye); v.setShaderInput("fx", (self.steps, float(self.ao), post.get("vol", 1.0), int(t * 60) % 64))
        f = self.q_final; f.setShaderInput("pp", (t % 1000, post.get("hurt", 0), post.get("air", 0), post.get("fear", 0))); f.setShaderInput("pq", (post.get("exposure", 1.35), post.get("cctv", 0), post.get("fade", 1), post.get("under", 0))); f.setShaderInput("pr", (post.get("glitch", 0), post.get("noise", 0), post.get("flash", 0), post.get("gamma", 1)))
