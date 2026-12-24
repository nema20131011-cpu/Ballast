# Ballast 1.6.0
"""Everything that moves or changes in the boat: doors, lockers, screens, the arm, water, items, bodies, hands and lights."""
import math
import random

import numpy as np
from panda3d.core import Camera, DepthOffsetAttrib, CardMaker, FontPool, LMatrix4f, LVector3f as V, NodePath, OrthographicLens, PTA_uchar, SamplerState, TextNode, Texture, TransparencyAttrib, FrameBufferProperties, GraphicsOutput, GraphicsPipe, WindowProperties

from . import monster as M
from . import rig
from . import shared as S
from .gfx import CCTV, MAIN, SHADOW

TEAM = [(.95, .42, .08), (.15, .50, .85), (.80, .75, .15), (.25, .70, .30), (.75, .18, .18), (.60, .35, .80)]
INKS = [tuple(.2 + .8 * v / max(c) for v in c) + (1,) for c in TEAM]          # the same colours, bright enough to read
DOOR_HANG = [  # hinge x, y, heading when shut, how far it swings
    (-.47, -8.05, 0, -100), (-.47, 8.05, 0, 100), (-.95, -6.07, 90, 100), (-.95, 2.13, 90, 100), (.95, -3.07, 90, -100), (.95, 4.93, 90, -100), (-2.77, -8.05, 0, -100), (-2.77, 8.05, 0, 100), (1.53, 0, 0, 100)]
ARM_BASE = V(0, 17.9, -.35)


def smooth(a, b, rate, dt): return a + (b - a) * (1 - math.exp(-rate * dt))
def clamp(v, a=0.0, b=1.0): return a if v < a else b if v > b else v


class Canvas:
    """A small flat picture drawn from text and rectangles, shown on a screen inside the boat."""
    def __init__(self, g, w, h, name):
        fb = FrameBufferProperties(); fb.setRgbColor(True); fb.setRgbaBits(8, 8, 8, 8); b = g.base; self.buf = b.graphicsEngine.makeOutput(b.pipe, name, -40, fb, WindowProperties.size(w, h), GraphicsPipe.BFRefuseWindow, b.win.getGsg(), b.win); self.tex = Texture(name); self.tex.setMinfilter(SamplerState.FT_linear); self.buf.addRenderTexture(self.tex, GraphicsOutput.RTMBindOrCopy, GraphicsOutput.RTPColor); self.buf.setClearColor((.004, .012, .010, 1)); self.buf.setClearColorActive(True)
        self.root = NodePath(name); self.root.setDepthTest(False); self.root.setDepthWrite(False); c = Camera(name); l = OrthographicLens(); a = w / h; l.setFilmSize(a, 1); l.setFilmOffset(a / 2, -.5); l.setNearFar(-5, 5); c.setLens(l); self.buf.makeDisplayRegion().setCamera(self.root.attachNewNode(c)); self.a = a; self.buf.setActive(False); self.last = None

    def draw(self, key, fn):
        """Redraws only when the key has changed."""
        if key == self.last: self.buf.setActive(False); return
        self.last = key
        for c in self.root.getChildren():
            if c.node().getClassType().getName() != "Camera": c.removeNode()
        fn(self); self.buf.setActive(True)

    def text(self, s, x, y, size, col=(.45, 1, .75, 1), font=None, align=TextNode.ALeft):
        t = TextNode("t"); t.setText(s); t.setFont(font); t.setTextColor(*col); t.setAlign(align); n = self.root.attachNewNode(t); n.setScale(size); n.setPos(x, 0, -y); return n

    def rect(self, x0, y0, x1, y1, col): c = CardMaker("r"); c.setFrame(x0, x1, -y1, -y0); c.setColor(*col); n = self.root.attachNewNode(c.generate()); n.setTransparency(TransparencyAttrib.MAlpha); return n


class Hands(rig.Body):
    """Your own arms. The rest of the body is folded away behind the camera."""
    def __init__(self, g):
        super().__init__(g, "crew", rig.CREW, rig.CREW_ENDS); self.np.hide(SHADOW | CCTV); self.np.setAttrib(DepthOffsetAttrib.make(0, 0.0, .12)); self.lag = V(0, 0, 0); self.last = None; self.reach = 0.0; self.throw = 0.0; self.heal = 0.0; self.device = False

    def update(self, dt, cam, h, p, torch, item, bob, run, struggle, using):
        self.t += dt; t = self.t; s = lambda k, v, r=11.0: self.s(k, v, r, dt)
        if self.last is None: self.last = (h, p)
        dh, dp = ((h - self.last[0] + 180) % 360 - 180), p - self.last[1]; self.last = (h, p); self.lag = V(smooth(self.lag.x, clamp(dh / max(dt, .001) * .00030, -.07, .07), 9, dt), 0, smooth(self.lag.z, clamp(-dp / max(dt, .001) * .00030, -.06, .06), 9, dt))
        self.root = LMatrix4f(cam); P, Q = self.p, self.q; ident = rig.euler()
        for n in self.names: P[n] = V(0, -.40, -.42); Q[n] = ident
        sway = V(math.sin(bob * .5) * .010, 0, -abs(math.sin(bob * .5)) * .014) * (1 + run) + V(math.sin(t * .9) * .002, 0, math.sin(t * 1.7) * .003); self.reach = max(0, self.reach - dt * 2.6); self.throw = max(0, self.throw - dt * 1.8); self.heal = max(0, self.heal - dt * .6); rc = math.sin(min(1, self.reach) * math.pi); th = self.throw
        for sg, sd in ((-1, "L"), (1, "R")):
            a = "arm" + sd; sh = V(sg * .21, -.10, -.27)
            if struggle: tg = V(sg * (.16 + .03 * math.sin(t * 31 + sg)), .46 + .03 * math.sin(t * 23), .06 + .05 * math.sin(t * 19 + sg * 2))
            elif self.heal > 0: tg = V(-.05 + sg * (.05 + .03 * math.sin(t * 9)), .38, -.20 + .03 * math.cos(t * 9))
            elif using: tg = V(sg * .20, .52, -.30 + .012 * math.sin(t * 6 + sg * 2))
            elif sg > 0: tg = V(.235 - .02 * run, .40 - .05 * run, -.225 - .05 * run) if torch is not None else V(.34, .20, -.62)
            elif th > 0: k = math.sin((1 - th) * math.pi); tg = V(-.20 + .10 * k, .30 + .32 * k, -.12 + .20 * k)
            elif item: tg = V(-.20, .47, -.215)
            elif self.device: tg = V(-.17, .36, -.30)
            else: tg = V(-.30, .22, -.60) + V(.20, .34, .42) * rc
            tg = s("t" + sd, tg + self.lag * (1.0 if sg > 0 else .8) + sway, 13); self.par2 = None; P["clav" + sd] = sh; Q["clav" + sd] = ident; P[a] = sh; self.hand(sd, sh, tg, V(sg * .55, -.2, -1))
        for n, i in self.idx.items():
            if n[:3] in ("arm", "for", "han"): m = LMatrix4f(); Q[n].extractToMatrix(m); m.setRow(3, P[n] - Q[n].xform(self.rest[n]))
            else: side = -1 if n.endswith("L") else 1 if n.endswith("R") else 0; q = V(side * .20, -.32, -.42); m = LMatrix4f(1e-4, 0, 0, 0, 0, 1e-4, 0, 0, 0, 0, 1e-4, 0, q.x, q.y, q.z, 1)
            self.mats[i] = m * self.root
        self.np.setShaderInput("bones", self.mats)

    def hand(self, sd, sh, tg, pole):
        up, lo, end = "arm" + sd, "fore" + sd, "hand" + sd; r1, r2 = self.rest[lo] - self.rest[up], self.rest[end] - self.rest[lo]; l1, l2 = r1.length(), r2.length(); d = V(tg - sh); L = min(d.length(), (l1 + l2) * .995); d.normalize(); c = clamp((l1 * l1 + L * L - l2 * l2) / (2 * l1 * L), -1, 1); pl = pole - d * pole.dot(d); pl.normalize(); e = sh + d * (l1 * c) + pl * (l1 * math.sqrt(1 - c * c)); self.q[up] = rig.between(r1, V(e - sh)); self.p[lo] = e; w = sh + d * L; q0 = self.q[up]; self.q[lo] = q0 * rig.between(q0.xform(r2), V(w - e)); self.p[end] = w; self.q[end] = self.q[lo]

    def grip(self, sd):
        """World matrix of what this hand is holding, pointing the way the camera looks."""
        d = V(self.p["hand" + sd] - self.p["fore" + sd]); d.normalize(); m = LMatrix4f(LMatrix4f.identMat()); m.setRow(3, self.p["hand" + sd] + d * .055 + V(0, .01, .012)); return m * self.root


class View:
    def __init__(self, g, fonts):
        self.g = g; self.fonts = fonts; self.t = 0.0; self.r = random.Random(3); d = g.dyn; self.level = [1.0] * 7; self.flick = [0.0] * 7; self.spark = []; self.alarm = 0.0
        self.doors = []; self.door = [1.0] * 9; self.kick = [0.0] * 9
        for x, y, h, sw in DOOR_HANG: p = g.part("door"); p.setPos(x, y, .0); p.setH(h); self.doors.append((p, h, sw))
        self.lockers = {}; self.open = {}
        for i, (x, y, f, _, k) in enumerate(S.HIDES):
            if k != "locker": continue
            b = min((q for q in S.PROPS if q[5].startswith("locker")), key=lambda q: abs((q[0] + q[2]) / 2 - x) + abs((q[1] + q[3]) / 2 - y)); face = 1 if f < 0 else -1; w = b[3] - b[1] - .05; p = g.part("locker"); p.setPos(b[2] if face > 0 else b[0], b[1] + .025 if face > 0 else b[3] - .025, .05); p.setSx(w / .96); self.lockers[i] = (p, 90 * face); self.open[i] = 0.0; self.set_locker(i)
        self.inn = -1; self.slats = g.part("slats"); self.slats.hide(); self.slats.hide(CCTV);          # the door as you see it from the inside, only for the one who hides there
        self.cover = []
        for s in (0, 180):
            a = d.attachNewNode("c"); a.setPos(0, 11.4, .175); a.setH(s); h = a.attachNewNode("h"); h.setX(.92); c = g.part("cover", h); c.setX(-.92); self.cover.append(h)
        self.lever = g.part("lever"); self.lever.setPos(1.075, 4.35, 1.36); self.lever.setH(90); self.leverv = 0.0
        self.rack = g.part("rack"); self.rack.setPos(1.02, S.RACK[1], 1.45); self.rack.hide(); self.wedges = {}; self.lures = {}; self.sampler = 0.0; self.gasd = 0.0
        self.string = g.part("string"); self.drill = 0.0; self.drill_on = 0.0
        self.water = []
        for i, (x0, y0, x1, y1, _) in enumerate(S.ROOMS): w0, w1 = (x0 - .22 if x0 < -2 else x0 - .06), (x1 + .22 if x1 > 2 else x1 + .06); p = g.quad(w1 - w0, y1 - y0 + .2, d, g.sh_water); p.setPos((w0 + w1) / 2, (y0 + y1) / 2, 0); p.setShaderInput("wat", (1, 1, .45, 0)); g.blend(p, "transparent", 5); p.hide(); self.water.append(p)
        self.falls = []; self.rush = {}                              # water that runs through a doorway, and how much of it
        for _ in S.DOORS: p = g.fall(d, g.sh_fall); p.setShaderInput("fal", (1.7, .5, .45, 1)); g.blend(p, "transparent", 6); p.hide(); self.falls.append(p)
        self.pour = d.attachNewNode("pour"); self.pour.hide()
        for k, c in ((.30, 1.15), (.19, 1.6)): p = g.fall(self.pour, g.sh_fall, 41, 25, True); p.setScale(k, k, 1); p.setH(k * 900); p.setShaderInput("fal", (3.4, c, .40, 0)); g.blend(p, "transparent", 7)
        self.pool = g.quad(1.7, 1.7, d, g.sh_water); self.pool.setPos(0, 11.4, -.42); self.pool.setShaderInput("wat", (1.6, .6, .80, 0)); g.blend(self.pool, "transparent", 4)
        for sd, y, z, _ in S.PORTHOLES: a = math.asin((z - 1) / 3.6); p = g.quad(.5, .5, d, g.sh_glass); p.setPos(sd * (3.6 * math.cos(a) + .06), y, 1 + 3.6 * math.sin(a) + .02); p.setHpr(-90 * sd, 90, 0); p.setShaderInput("glass", (.012, .017, .016, .20)); g.blend(p, "transparent", 6)
        self.panes = []; self.shutters = []; self.cr = [0] * len(S.PORTHOLES)
        for sd, y, z, _ in S.PORTHOLES:
            a = math.asin((z - 1) / 3.6); x = sd * 3.6 * math.cos(a); row = []
            for i in (1, 2, 3): c = g.part(f"crack{i}"); c.setPos(x + sd * .045, y, z + .02); c.setHpr(-90 * sd, 90, 0); c.setTwoSided(True); c.hide(); row.append(c)
            c = g.part("shutter"); c.setPos(x - sd * .022, y, z); c.setHpr(-90 * sd, 90 + math.degrees(a), 0); c.hide(); self.panes.append(row); self.shutters.append([c, 1.0])
        hx, hy = S.HATCH; self.hatch = g.part("hatch"); self.hatch.setPos(hx, hy, 2.15); self.lid = d.attachNewNode("lid"); self.lid.setPos(hx - .37, hy, 2.15); g.part("hatchlid", self.lid); self.wheel = g.part("hatchwheel", self.lid); self.wheel.setPos(.37, 0, -.03); self.turn = 0.0; self.lidv = 0.0; self.wd = 0.0
        p = g.quad(1.6, 1.6, d, g.sh_glass); p.setPos(0, 16.70, 1.85); p.setHpr(0, 90, 0); p.setShaderInput("glass", (.10, .13, .12, .16)); g.blend(p, "transparent", 6)
        # the claw arm
        self.arm_l = [g.part("link"), g.part("link")]; self.wrist = g.part("wrist"); self.fingers = [g.part("finger", self.wrist) for _ in range(3)]; self.arm = [0.0, 20.0, .6, 0.0, 0]; self.arm_v = [0.0, 20.0, .6, 0.0]; self.jaw = None; self.jaw_id = 0; self.wrist.setScale(1.5)
        for i, f in enumerate(self.fingers): f.setZ(-.20)
        self.spec = {}; self.items = {}; self.item_s = {}; self.flares = []; self.crew = {}; self.ten = rig.Tenant(g); self.ten.show(False); self.hands = Hands(g); self.torch = g.part("torch"); self.torch.hide(SHADOW | CCTV); [q.setShaderInput("boost", (.16, .15, .13, 1)) for q in (self.torch, self.hands.np)]; self.torch.setAttrib(DepthOffsetAttrib.make(0, 0.0, .12)); self.held = None; self.held_id = 0; self.dust = 0.0
        # screens
        self.scr = {}; self.cctv_page = 0; self.cctv_t = 0.0
        def scr(name, w, h, x, y, z, hd, tex, reg=(0, 0, 1, 1)): p = g.quad(w, h, d, g.sh_screen); p.setPos(x, y, z); p.setHpr(hd, 90, 0); p.setTexture(tex); p.setShaderInput("reg", reg); p.setShaderInput("scr", (1, 0, 0, 0)); p.hide(SHADOW); self.scr[name] = p
        self.c_helm = Canvas(g, 448, 512, "helm"); self.c_arm = Canvas(g, 512, 246, "armscr"); scr("helm", .44, .50, 2.861, 2.35, 1.10, -90, self.c_helm.tex); scr("arm", .56, .27, 0, 16.231, .955, 0, self.c_arm.tex)
        self.fall = np.zeros((96, 128, 4), np.uint8); self.fall_t = Texture("fall"); self.fall_t.setup2dTexture(128, 96, Texture.T_unsigned_byte, Texture.F_rgba); self.fall_t.setMagfilter(SamplerState.FT_linear); self.upload_fall(); scr("sonar", .74, .52, -2.861, 3.74, 1.11, 90, self.fall_t); self.fall_dt = 0.0
        for i in range(4): scr(f"cctv{i}", .84, .44, 2.811, 5.09 - (i % 2) * .95, 1.65 - (i // 2) * .54, -90, g.cctv_tex, (i % 2 * .5, .5 - i // 2 * .5, .5, .5))
        self.tracker = g.part("tracker"); self.tracker.hide(); self.tracker.hide(SHADOW | CCTV); self.tracker.setShaderInput("boost", (.16, .15, .13, 1)); self.trk = np.zeros((72, 72, 4), np.uint8); self.trk_t = Texture("trk"); self.trk_t.setup2dTexture(72, 72, Texture.T_unsigned_byte, Texture.F_rgba); self.trk_t.setMagfilter(SamplerState.FT_linear); y, x = np.mgrid[0:72, 0:72] / 35.5 - 1; self.trk_xy = x, y; r = np.hypot(x, y); self.trk_bg = sum(np.exp(-((r - q) * 30) ** 2) for q in (.32, .64, .95)) * .22 + (np.abs(x) < .02) * (r < .95) * .12 + (np.abs(y) < .02) * (r < .95) * .12
        p = g.quad(.118, .100, self.tracker, g.sh_screen); p.setPos(0, -.0225, .013); p.setHpr(0, 90, 0); p.setTexture(self.trk_t); p.setShaderInput("reg", (0, 0, 1, 1)); p.setShaderInput("scr", (1.6, .02, 0, 0)); self.trk_s = p; self.trk_d = 0.0; self.up = 0.0
        self.signs(); self.hint_noise = 0.0

    def signs(self):
        g = self.g
        def sign(s, x, y, z, h, size, ink=(.03, .03, .03), parent=None):
            t = TextNode("sign"); t.setText(s); t.setFont(self.fonts["title"]); t.setAlign(TextNode.ACenter); n = (parent or g.dyn).attachNewNode(t.generate()); n.setShader(g.sh_decal); n.setPos(x, y, z); n.setH(h); n.setScale(size); n.setShaderInput("ink", V(*ink)); n.setShaderInput("wear", .35 if size > .3 else .85); g.blend(n, "transparent", 1); n.setDepthOffset(2); return t.getWidth() * size
        def plate(s, x, y, z, h, parent=None, size=.075):                 # an enamel name plate, readable on any wall
            a = math.radians(h); w = sign(s, x + math.sin(a) * .006, y - math.cos(a) * .006, z - size * .33, h, size, (.95, .88, .74), parent); p = g.part("plate", parent); p.setPos(x, y, z); p.setH(h); p.setScale(w + .06, 1, 1)
        nm = ["ENGINE", "QUARTERS", "LISTENING", "LAB", "CONTROL", "SAMPLING BAY", "CORRIDOR"]
        for (x, y, ax, a, b), (door, h, _) in zip(S.DOORS, self.doors):   # each side of a door says where it leads
            q = S.ROOMS[a]; v = math.radians(h); s = 1 if ((q[0] + q[2]) / 2 - x) * -math.sin(v) + ((q[1] + q[3]) / 2 - y) * math.cos(v) > 0 else -1
            for r, k in ((b, s), (a, -s)): plate(nm[r], S.DOOR_W / 2, k * .031, 1.735, 180 if k > 0 else 0, door)
        plate("BLOW BALLAST", 1.068, 4.35, 1.81, 90, None, .07); sign("DO NOT STAND\nON COVER", 0, 16.585, 2.72, 0, .07); sign("SPECIMENS", 2.415, -3.95, 1.86, -90, .055); sign("SUPPLIES", 1.55, -7.915, 2.02, 180, .07); sign("BALLAST", 1.85, -8.16, 1.62, 0, .62, (.42, .05, .03)); sign("Research vessel 7", 1.85, -8.16, 1.40, 0, .13, (.42, .05, .03))

    # ------------------------------------------------------------------------------ pieces
    def set_locker(self, i): p, h = self.lockers[i]; p.setH(h - 105 * self.open[i])

    def inside(self, i):
        """You are in locker i (or in none, -1): its door has real slats now. The security cameras still see the closed door."""
        if i != self.inn:
            self.inn = i; self.slats.hide()
            for k, (p, _) in self.lockers.items(): p.hide(MAIN | SHADOW) if k == i else p.show(MAIN | SHADOW)
            if i in self.lockers: self.slats.show()
        if i in self.lockers: p = self.lockers[i][0]; self.slats.setPosHprScale(p.getPos(), p.getHpr(), p.getScale()); k = .035 + .15 * self.level[S.room_at(*S.HIDES[i][3])]; self.slats.setShaderInput("boost", (k, k * .96, k * .84, 1))          # light that bounces around in the locker

    def upload_fall(self, freq=None):
        a = self.fall
        if freq is not None:                                              # the line you move with W and S
            a = a.copy(); x = freq * 126; i = int(x); r = np.arange(96) % 6 < 4
            for c, k in ((i, 1 - (x - i)), (i + 1, x - i)): a[r, c, :3] = np.maximum(a[r, c, :3], (np.array([190, 215, 222]) * k).astype(np.uint8))
        self.fall_t.setRamImage(PTA_uchar(a[::-1].tobytes()))

    def waterfall(self, dt, contacts, bearing, width, freq=None, power=True):
        """One new line of the hydrophone picture: noise, and a bright trace for everything in that direction."""
        self.fall_dt += dt
        if self.fall_dt < .06: return self.upload_fall(freq) if freq is not None else None
        self.fall_dt = 0; x = np.linspace(0, 1, 128); v = np.random.default_rng().random(128) ** 5 * .15 + .02
        for c in contacts: d = abs((c["b"] - bearing + 180) % 360 - 180); s = math.exp(-(d / (width * 1.7)) ** 2); v += s * np.exp(-((x - c["f"] - .006 * math.sin(self.t * 1.7 + c["f"] * 40)) / .012) ** 2) * (.6 + .4 * math.sin(self.t * 5 + c["f"] * 90))
        if not power: v *= 0
        v = np.clip(v, 0, 1); self.fall[1:] = self.fall[:-1]; self.fall[0, :, 0] = v * 170; self.fall[0, :, 1] = v ** .8 * 250; self.fall[0, :, 2] = v * 70; self.fall[0, :, 3] = 255; self.upload_fall(freq)          # BGRA

    def new_item(self, it):
        g = self.g; k = it["k"]; n = g.dyn.attachNewNode("item")
        if k == "jar": g.part("jar", n); s = g.part("s_" + it["s"], n); s.setScale(.40); s.setZ(.025); q = g.part("glass", n); q.setShader(g.sh_glass); q.setShaderInput("glass", (.13, .17, .15, .12)); q.setTwoSided(True); g.blend(q, "transparent", 7)
        elif k == "core": g.part("core", n)
        elif k == "tape": g.part("tape", n)
        elif k == "vial": g.part("vial", n)
        elif k == "harpoon": g.part("harpoon", n); it["s"] and g.part("spear", n)
        else: g.part("filter", n)
        return n

    def shelf_z(self, it):
        """How high a thing lies that nobody carries."""
        k, x, y = it["k"], it["x"], it["y"]; at = lambda a, b: abs(x - a) < .1 and abs(y - b) < .1
        return .925 if k == "jar" and at(1.45, 15.2) else .79 if k == "tape" and at(-2.1, 2.9) else .845 if k == "vial" and at(-2.1, 12.62) else 1.42 if k == "harpoon" and at(*S.RACK) else .01

    def sync_items(self, items, me, cam):
        for i in list(self.items):
            if i not in items or self.item_s.get(i) != items[i]["s"]: self.items.pop(i).removeNode()
        for i, it in items.items():
            if i not in self.items: self.items[i] = self.new_item(it); self.item_s[i] = it["s"]
            n = self.items[i]; h = it["h"]
            if h == -1:
                r = S.room_at(it["x"], it["y"]); z = self.shelf_z(it); n.show(); n.setShaderInput("boost", (0, 0, 0, 1)); n.setMat(LMatrix4f.identMat()); n.setPos(it["x"], it["y"] - (.05 if z < .5 else -.2), z); n.setH(i * 77 % 360); n.show(SHADOW | CCTV)
                if it["k"] == "tape" and z > .5: n.setPos(-2.62, 2.98, .79)
                elif it["k"] == "vial" and z > .5: n.setPos(-2.80, 12.92, .845)
                elif it["k"] == "harpoon": n.setPosHpr(*((1.075, it["y"], 1.42, 0, 0, 0) if z > .5 else (it["x"], it["y"], .03, i * 77 % 360, 0, 90)))
            elif it["k"] == "harpoon" and h == me: n.show(); n.hide(SHADOW | CCTV); n.setShaderInput("boost", (.20, .19, .16, 1)); k = self.hands.throw; n.setMat(LMatrix4f.rotateMat(6 + 10 * k, V(1, 0, 0)) * LMatrix4f.rotateMat(-7, V(0, 0, 1)) * LMatrix4f.translateMat(-.17, .40 - .10 * k, -.235) * cam)
            elif h == me: n.show(); n.hide(SHADOW | CCTV); n.setShaderInput("boost", (.34, .32, .28, 1)); m = self.hands.grip("L"); off = {"jar": -.12, "core": -.18, "tape": 0, "filter": -.12, "vial": -.13}[it["k"]]; n.setMat(LMatrix4f.translateMat(-.01, .035, off) * m) if it["k"] != "tape" else n.setMat(LMatrix4f.rotateMat(62, V(1, 0, 0)) * LMatrix4f.translateMat(.02, .07, .03) * m)
            elif h in self.crew: b = self.crew[h]; w = b.world("handL", V(0, .06, -.08)); n.show(); n.setMat(LMatrix4f.identMat()); n.setPos(w.x, w.y, w.z - .08); n.setH(b.h)
            else: n.hide()

    def sync_spec(self, spec):
        for i in list(self.spec):
            if i not in spec: self.spec.pop(i).removeNode()
        for i, s in spec.items():
            if i not in self.spec: n = self.g.part("s_" + s["k"]); n.setPos(s["x"], s["y"], self.ground(s["x"], s["y"]) + .02); n.setH(s["h"]); n.setScale(1.7); self.spec[i] = n

    def ground(self, x, y): return -2.30

    def pose_arm(self, dt, jaw):
        """Bends the two long links so that the claw hangs over the point in self.arm. jaw: specimen kind in the claw."""
        v = self.arm_v
        for i in range(4): v[i] = smooth(v[i], self.arm[i], 12, dt)
        c = V(v[0], v[1], v[2]); B = ARM_BASE; top = c + V(0, 0, .45); d = V(top - B); L = min(d.length(), 7.7); d.normalize(); l = 3.9; k = clamp(L / 2 / l, 0, 1); up = V(0, 0, 1) - d * d.z; up.normalize(); e = B + d * (l * k) + up * (l * math.sqrt(1 - k * k))
        for n, a, b in ((self.arm_l[0], B, e), (self.arm_l[1], e, top)): n.setPos(a.x, a.y, a.z); n.lookAt(b.x, b.y, b.z); n.setSy((b - a).length())
        self.wrist.setPos(c.x, c.y, c.z + .45); self.wrist.setH(rig.math.degrees(math.atan2(-d.x, d.y)))
        for i, f in enumerate(self.fingers): f.setHpr(120 * i, 30 - 46 * v[3], 0)
        if jaw != self.jaw_id:
            if self.jaw: self.jaw.removeNode(); self.jaw = None
            self.jaw_id = jaw
            if jaw: self.jaw = self.g.part("s_" + jaw, self.wrist); self.jaw.setScale(1.15); self.jaw.setZ(-.52)

    def sparks(self, x, y, z, n=26):
        self.g.emit(n, (x, y, z), (0, 0, .6), .02, 1.7, (6, 4.2, 1.6, 1), .007, .7, 1, 9.0); self.spark.append([x, y, z, .16])

    def steam(self, x, y, z, vel, n=4): self.g.emit(n, (x, y, z), vel, .03, .25, (.55, .56, .55, .10), .09, 1.3, 2)

    # ------------------------------------------------------------------------------ every frame
    def update(self, dt, st, me, cam):
        """st: the client's picture of the world. me: the local player's controls. cam: camera matrix."""
        g = self.g; self.t += dt; t = self.t; env = st.env; night = st.phase == "night" or st.demo; cp = V(cam.getRow3(3)); room = S.room_at(cp.x, cp.y)
        # doors, with a jolt when something hits them
        for i, (n, h, sw) in enumerate(self.doors): self.door[i] = smooth(self.door[i], st.door[i], 7 if st.door[i] < .5 else 9, dt); self.kick[i] = max(0, self.kick[i] - dt * 3.2); k = self.door[i]; n.setH(h + sw * (k + .05 * math.sin(k * 9) * (1 - k)) + math.sin(t * 46) * 2.2 * self.kick[i])
        used = {p.hide for p in st.players.values() if p.hide >= 0}
        for i in self.lockers: tg = st.locker.get(i, 0) if st.locker.get(i, 0) > 0 else (.06 if i in used and i != me.hide else 0); self.open[i] = smooth(self.open[i], min(1, tg), 7, dt); self.set_locker(i)
        for i in list(st.locker): st.locker[i] -= dt * .8; st.locker[i] <= 0 and st.locker.pop(i)
        bang = math.sin(t * 50) * 4 * st.coverbang; st.coverbang = max(0, st.coverbang - dt * 3); k = rig.ease(st.pool); [h.setR(-(102 * k) - max(0, bang)) for h in self.cover]
        self.leverv = smooth(self.leverv, 1.0 if env.get("asc") is not None else 0.0, 5, dt); self.lever.setP(14 + 112 * self.leverv)
        # light in each room
        br, on = env.get("br", [1] * 7), env.get("b", 100) > 0 and not env.get("bo"); low = env.get("b", 100) / max(1, env.get("cap", 100)); mon = st.mon
        for i in range(7):
            tg = (.45 if st.phase == "night" and S.cave_kind(st.night) == "dark" else 1.0) if br[i] and on else 0.0
            if tg and low < .12: tg = .62 + .12 * math.sin(t * 2.1 + i)
            if mon and night and mon[4] != M.HIDDEN and self.near_room(mon, i): self.flick[i] = max(self.flick[i], self.r.random() * .9 if self.r.random() < dt * 7 else 0)
            elif self.r.random() < dt * .04: self.flick[i] = .8
            self.flick[i] = max(0, self.flick[i] - dt * 2.4); tg *= 1 - (self.flick[i] if math.sin(t * 61 + i) > -.2 else 0); self.level[i] = smooth(self.level[i], tg, 34 if tg > self.level[i] else 22, dt); g.room_level[i] = self.level[i]; g.lamp_col[i] = (1.0, .84, .60) if low > .12 else (1.0, .66, .36)
        g.floods = smooth(g.floods, 1.0 if env.get("fl") and on else 0.0, 5, dt); pts = []
        if env.get("asc") is not None or env.get("hu", 100) < 25: a = t * 5; pts += [dict(pos=(0, y, 2.05), col=tuple(np.array((2.4, .12, .05)) * (.35 + .65 * max(0, math.sin(a + o)))), room=S.CORRIDOR, range=9) for y, o in ((-5.5, 0), (5.5, 2))]
        for f in st.flares:
            f["t"] -= dt; k = min(1, f["t"] / 2) * (.8 + .2 * self.r.random()); pts.append(dict(pos=(f["x"], f["y"], .28), col=(4.6 * k, .85 * k, .35 * k), room=min(6, S.room_at(f["x"], f["y"])), range=9)); f["n"].setHpr(f["x"] * 90, 0, 82)
            if self.r.random() < dt * 40: g.emit(2, (f["x"], f["y"], .08), (0, 0, .8), .01, .5, (7, 1.8, .7, 1), .006, .5, 1, 4); self.steam(f["x"], f["y"], .15, (0, 0, .5), 1)
        for f in [f for f in st.flares if f["t"] <= 0]: f["n"].removeNode(); st.flares.remove(f)
        for s in self.spark: s[3] -= dt; pts.append(dict(pos=(s[0] * .97, s[1], s[2]), col=(3.4, 2.8, 1.8), room=min(6, S.room_at(max(-3.2, min(3.2, s[0])), s[1])), range=5))
        self.spark = [s for s in self.spark if s[3] > 0]; c = self.level[S.CONTROL]; pts.append(dict(pos=(2.55, 4.6, 1.4), col=(.16 * c, .24 * c, .22 * c), room=S.CONTROL, range=3)); c = self.level[S.LISTEN]; pts.append(dict(pos=(-2.62, 3.74, 1.2), col=(.10 * c, .26 * c, .14 * c), room=S.LISTEN, range=2.5)); pts.sort(key=lambda p: (p["pos"][0] - cp.x) ** 2 + (p["pos"][1] - cp.y) ** 2 - 60 * (p["range"] > 8)); g.points = pts[:6]
        # water
        flood = env.get("w", [0] * 7); self.fl = [smooth(a, b, 4, dt) for a, b in zip(getattr(self, "fl", flood), flood)]
        bk = env.get("blk", -1); up = S.room_at(mon[0], mon[1]) if mon and mon[4] == M.RISE else -1; self.blk = [smooth(b, 1.0 if i in (bk, up) else 0.0, .9 if i in (bk, up) else .5, dt) for i, b in enumerate(getattr(self, "blk", [0.0] * 7))]
        for i, n in enumerate(self.water): z = self.fl[i]; (n.show(), n.setZ(z), n.setShaderInput("wat", (.8 + .9 * self.blk[i], 1 - .97 * self.blk[i], rig.lerp(min(.62, .15 + z * 1.6), .97, self.blk[i]), 0))) if z > .012 else n.hide()
        self.running(dt, cp, env.get("ho", 0) if night else 0)
        for i, s in st.leaks.items():
            x, y, z, r = S.LEAKS[i]; a = self.r.random() * 6.28
            if abs(y - cp.y) > 14: continue                                                        # too far away to see, and there are only so many drops
            if i >= S.CRACKS: y, z = y + .27 * math.cos(a), z + .27 * math.sin(a)                  # all around the steel cover
            sd = (-1 if x > 0 else 1, 0) if abs(x) > 3 else (0, 1 if y < 0 else -1); x, y = (x - .05 * -sd[0], y) if sd[0] else (x, y); k = 3 if self.r.random() < .5 + s else 1; v = 3.4 * (.5 + min(1.1, s)); big = i >= S.CRACKS; g.emit(k * 2 if not big else 3 + int(4 * s), (x, y, z), (sd[0] * v, sd[1] * v, .7), .012 if not big else .03, .20 if not big else .55, (.30, .36, .37, .40) if not big else (.42, .52, .53, .55), .0075 if not big else .013, .85, 0, 6.5, self.fl[r] if r < 7 else 0); self.steam(x + sd[0] * .15, y + sd[1] * .15, z, (sd[0] * (2.2 if big else .9), sd[1] * .9, 0), 1) if self.r.random() < (.10 + .10 * s if big else .06) else None
        self.extras(dt, st, me, cam, night, room)
        # dust hangs in the air and shows up in the beam of a flashlight; outside it is marine snow
        self.dust += dt * (55 if room == 7 else 26)
        while self.dust > 1: self.dust -= 1; o = V(self.r.uniform(-2.2, 2.2), self.r.uniform(.3, 5.5), self.r.uniform(-1.6, 1.6)); p = cam.xformPoint(o); g.emit(1, tuple(p), (.02, .02, -.02 if room == 7 else .01), 0, .03, (.8, .8, .75, .30 if room == 7 else .22), .0045 if room == 7 else .0026, 5.5, 0)
        # bodies
        spots = []
        for p in st.players.values():
            if p.id == st.me: continue
            b = self.crew.get(p.id)
            if b is None: b = self.crew[p.id] = rig.Crew(g, TEAM[p.id % 6]); b.torch = g.part("torch"); b.on_step = st.on_crew_step(p)
            if not night: b.np.hide(); b.torch.hide(); continue
            b.np.show(); b.np.show(SHADOW | CCTV); b.torch.show(); b.update(dt, p.x, p.y, p.h, p.p, p.f & 1, p.f & 2, p.item, p.f & 32, p.f & 16, 1.0 if p.f & 8 else 0.0, self.afloat(p.x, p.y)); m = LMatrix4f(); rt = math.radians(p.p); d = V(-math.sin(math.radians(p.h)) * math.cos(rt), math.cos(math.radians(p.h)) * math.cos(rt), math.sin(rt)); w = b.world("handR", V(.02, .05, -.03)); b.torch.setPos(w.x, w.y, w.z); b.torch.lookAt(w.x + d.x, w.y + d.y, w.z + d.z)
            if p.f & 2 and p.f & 16 and p.hide < 0: q = V(w + d * .2); spots.append(dict(pos=tuple(q), dir=tuple(d), col=(11, 10.4, 9.0), room=min(6, S.room_at(p.x, p.y)), k=(q - cp).length()))
        for i in [i for i in self.crew if i not in st.players]: b = self.crew.pop(i); b.torch.removeNode(); b.remove()
        spots.sort(key=lambda s: s["k"]); T = self.ten
        if mon and night and mon[4] != M.HIDDEN:
            if T.np.isHidden(): T.show(True)
            look = None
            if mon[7] == st.me and st.me in st.players and not me.dead and mon[4] != M.KILL: look = tuple(cp)
            elif mon[4] == M.KILL: look = None
            elif mon[7] >= 0: look = (mon[8], mon[9], 1.45)
            elif mon[4] in M.SEA: look = tuple(cp) if room == S.PORTHOLES[st.port][3] else (0, S.PORTHOLES[st.port][1], 1.5)
            r = min(6, S.room_at(mon[0], mon[1])); T.update(dt, mon[0], mon[1], mon[2], mon[3], mon[4], mon[5], look, S.ROOMS[r][4], bool(mon[10]))
            if mon[4] in (M.CLIMB, M.CLING, M.EXIT_POOL, M.RISE, M.THROUGH) or self.r.random() < .06: q = T.world("spine1"); g.emit(1 if self.r.random() < .5 else 0, (q.x, q.y, q.z), (0, 0, 0), .12, .1, (.6, .7, .7, .30), .0045, 1.0, 0, 9.0, .01)
        elif not T.np.isHidden(): T.show(False)
        # your own hands and light
        H = self.hands; H.np.setShaderInput("team", V(*TEAM[(st.me or 0) % 6]))
        H.device = me.tracker
        if me.hands: H.np.show(); H.np.hide(SHADOW | CCTV); H.update(dt, cam, me.h, me.p, True, me.item, me.bob, me.run, me.held, me.using); self.torch.show(); self.torch.hide(SHADOW | CCTV); self.torch.setMat(LMatrix4f.rotateMat(4, V(0, 0, 1)) * H.grip("R"))
        else: H.np.hide(); self.torch.hide()
        if me.light > .01: k = me.light; d = V(me.beam); q = V(cam.xformPoint(V(.17, .06, -.13))) if me.hands else V(cp); spots.insert(0, dict(pos=tuple(q), dir=tuple(d), col=(15 * k, 13.8 * k, 11.2 * k), room=min(6, room), cos=.875, range=17))
        if st.arm_light: spots.insert(0, dict(pos=(self.arm_v[0] - .5, self.arm_v[1] - 1.5, self.arm_v[2] + 1.3), dir=tuple(V(.22, .72, -.85).normalized()), col=(15, 15, 13.5), room=7, cos=.78, range=9))
        g.spots = spots[:4]
        self.sync_items(st.items, st.me, cam); self.sync_spec(st.spec); self.pose_arm(dt, st.jaw)
        # the drill pipe hangs over the moon pool
        busy = env.get("busy", {}); self.drill_on = smooth(self.drill_on, 1.0 if "drill" in busy else 0.0, 1.2, dt); self.drill += dt * 300 * self.drill_on; self.string.setPos(0, 11.4, 2.45 - 3.6 * rig.ease(self.drill_on) + .01 * math.sin(t * 40) * self.drill_on); self.string.setH(self.drill % 360)
        self.screens(dt, st, room, night)

    def running(self, dt, cp, ho):
        """Water on the move: through the doorways from the higher side to the lower, out of the seams of shut doors, and down through the open hatch."""
        g, r, fl = self.g, self.r, self.fl; self.rush = {}
        for i, (x, y, ax, a, b) in enumerate(S.DOORS):
            h = fl[a] - fl[b]; o = self.door[i]; n = self.falls[i]; lo, hi = min(fl[a], fl[b]), max(fl[a], fl[b]); to = b if h > 0 else a; q = S.ROOMS[to]
            s = (1 if (q[0] + q[2]) / 2 > x else -1) if ax == "x" else (1 if (q[1] + q[3]) / 2 > y else -1); dx, dy = (s, 0) if ax == "x" else (0, s); near = math.hypot(x - cp.x, y - cp.y) < 11; h = abs(h)
            if o > .3 and h > .03 and hi > .05:
                self.rush[i] = h; L = min(1.7, .40 + 1.0 * h) * o; n.setShaderInput("fal", (1.0 + .9 * min(1, h), min(1, .30 + .8 * h), .45, 1)); top = min(hi, S.DOOR_H); n.show(); n.setPos(x - dx * .10, y - dy * .10, lo); n.setHpr((0 if s > 0 else 180) if ax == "y" else (-90 if s > 0 else 90), 0, 0); n.setScale(S.DOOR_W * min(1, o * 1.1), L + .10, max(.01, top - lo))
                if near:
                    v = 1.6 * math.sqrt(h); f = x + dx * L, y + dy * L; w = r.uniform(-.42, .42)
                    g.emit(1 + int(5 * min(1, h)), (f[0] + dy * w, f[1] + dx * w, lo + .02), (dx * v * .5, dy * v * .5, .5 + v * .55), .07, .35, (.40, .47, .47, .40), .006, .7, 0, 7.0, lo)
                    r.random() < dt * 60 * min(1, h * 2) and self.steam(f[0] + dy * w, f[1] + dx * w, lo + .06, (dx * v * .5, dy * v * .5, .35), 2)
            else:
                n.hide()
                if o < .1 and h > .25 and near and r.random() < dt * 60 * min(1, h):                    # there is water behind this door
                    w = r.choice((-.46, .46)) * r.uniform(.9, 1); z = r.uniform(lo, min(hi, S.DOOR_H - .1)); v = 1.5 * math.sqrt(max(.05, hi - z)); g.emit(2, (x + dx * .08 + dy * w, y + dy * .08 + dx * w, z), (dx * v, dy * v, 0), .01, .12, (.36, .43, .44, .50), .007, .8, 0, 8.0, lo)
        hx, hy = S.HATCH; lv = fl[S.CORRIDOR]
        if ho > .02:
            k = min(1, .25 + ho); fall = max(.05, 2.16 - lv); self.pour.show(); self.pour.setPos(hx, hy, 2.16); self.pour.setScale(k * (1 + .05 * math.sin(self.t * 23)), k * (1 + .05 * math.sin(self.t * 19)), fall)
            if abs(hy - cp.y) < 15:
                a = r.random() * 6.28; c, s = math.cos(a), math.sin(a); g.emit(3, (hx + .31 * c * k, hy + .31 * s * k, 2.08), (.5 * c, .5 * s, -2.6), .03, .30, (.40, .47, .47, .40), .006, 1.0, 0, 9.0, lv)
                g.emit(int(4 + 6 * k), (hx + .36 * c * k, hy + .36 * s * k, lv + .03), (1.5 * c * k, 1.5 * s * k, 1.7 * k), .05, .45, (.42, .49, .49, .42), .006, .8, 0, 8.0, lv)
                r.random() < dt * 70 * k and self.steam(hx + .42 * c, hy + .42 * s, lv + .08, (1.1 * c, 1.1 * s, .35), 2)
        else: self.pour.hide()

    def afloat(self, x, y):
        """How far the water lifts somebody off the floor. Doorways are lower than the water can get, so everybody has to dive through them."""
        r = min(6, S.room_at(x, y)); top = 1.76 if any(math.hypot(d[0] - x, d[1] - y) < .8 for d in S.DOORS) else S.ROOMS[r][4] - .15
        return max(0.0, min(top, self.fl[r] + .13) - 1.62)

    def extras(self, dt, st, me, cam, night, room):
        """The things that come with later nights: rack, wedges, noise makers, gas and the motion tracker."""
        g, env, t = self.g, st.env, self.t; n = st.night if st.phase == "night" else 0; self.rack.show() if n and S.has("harpoon", n) else self.rack.hide(); wd = env.get("wd", {}) if n else {}
        for i in [i for i in self.wedges if i not in wd]: self.wedges.pop(i).removeNode()
        for i, s in wd.items():
            if i not in self.wedges: x, y, ax = S.DOORS[int(i)][:3]; p = self.wedges[i] = g.part("wedge"); p.setScale(1.25); p.setPos(x + (.10 * s if ax == "x" else .14), y + (.10 * s if ax == "y" else .14), .005); p.setH((0 if s > 0 else 180) if ax == "y" else (-90 if s > 0 else 90))
        # windows: cracks that grow with every blow, and a steel cover over the ones that are gone
        cr = env.get("cr") if n else None; gone = env.get("bw", []) if n else []
        for i, row in enumerate(self.panes):
            k = 0 if i in gone else max(self.cr[i], (cr[1] + 1) // 2 if cr and cr[0] == i else 0) if n else 0; k = min(3, k); self.cr[i] = k
            for j, c in enumerate(row): c.show() if j == k - 1 else c.hide()
            c = self.shutters[i]; busy = st.mon and st.mon[4] == M.THROUGH and abs(st.mon[1] - S.PORTHOLES[i][1]) < .3 and st.mon[0] * S.PORTHOLES[i][0] > 0 and st.mon[5] < 3.0
            if i in gone and not busy: c[0].show(); c[1] = min(1.0, c[1] + dt * 5); c[0].setZ(S.PORTHOLES[i][2] + .55 * (1 - c[1]) ** 2)
            else: c[0].hide(); c[1] = 0.0
        # the hatch: the wheel follows what the host says, the lid falls open when it comes through
        ho = env.get("ho", 0) if n else 0; hw = ho or env.get("hw", 0) if n else 0; v = self.turn; self.turn = smooth(self.turn, hw, 5, dt); self.wheel.setH(self.turn * 1080); op = ho > .02 or st.mon and st.mon[4] == M.LOWER; self.lidv = smooth(self.lidv, min(1.0, .12 + ho * 1.3) if ho > .02 else 1.0 if op else 0.0, 9 if op else 4, dt); self.lid.setR(96 * self.lidv); self.wd = (self.turn - v) / max(dt, 1e-3)
        if hw > .55 and not ho and self.r.random() < dt * (60 if op else 9): a = self.r.random() * 6.28; g.emit(1, (S.HATCH[0] + .34 * math.cos(a), S.HATCH[1] + .34 * math.sin(a), 2.12), (0, 0, -.4), .02, .1, (.34, .40, .42, .40), .006, 1.0, 0, 8.0, .01)
        if n and env.get("blk", -1) >= 0 and self.r.random() < dt * 26: q = S.ROOMS[env["blk"]]; g.emit(2, (self.r.uniform(q[0] + .3, q[2] - .3), self.r.uniform(q[1] + .3, q[3] - .3), self.fl[env["blk"]] + .01), (0, 0, .5), .05, .15, (.02, .02, .025, .9), .014, .7, 0, 5.0, self.fl[env["blk"]])
        ids = {id(f) for f in st.lures}
        for i in [i for i in self.lures if i not in ids]: self.lures.pop(i).removeNode()
        for f in st.lures:
            p = self.lures.get(id(f)) or self.lures.setdefault(id(f), g.part("lure")); a = f["a"]; p.setPos(f["fx"] + (f["x"] - f["fx"]) * a, f["fy"] + (f["y"] - f["fy"]) * a, 1.3 * (1 - a) + 1.6 * a * (1 - a) + (.012 * abs(math.sin(t * 60)) if a >= 1 else 0)); p.setHpr(720 * a + (6 * math.sin(t * 70) if a >= 1 else 0), 500 * (1 - a), 0)
        for r in env.get("gas", []) if n else []:
            q = S.ROOMS[r]
            if self.r.random() < dt * 46: g.emit(1, (self.r.uniform(q[0] + .2, q[2] - .2), self.r.uniform(q[1] + .2, q[3] - .2), self.r.uniform(.1, 1.5)), (.05, .05, .10), .3, .08, (.17, .22, .07, .11), .30, 4.5, 2)
        self.up = smooth(self.up, 1.0 if me.tracker and me.hands else 0.0, 9, dt)
        if self.up < .02: self.tracker.hide(); return
        self.tracker.show(); self.tracker.hide(SHADOW | CCTV); m = LMatrix4f.rotateMat(-16, V(1, 0, 0)) * LMatrix4f.rotateMat(10, V(0, 0, 1)) * LMatrix4f.translateMat(-.155 + self.hands.lag.x, .36, -.125 - .30 * (1 - self.up) + .004 * math.sin(me.bob) + self.hands.lag.z) * cam; self.tracker.setMat(m); self.trk_d -= dt
        if self.trk_d < 0:
            self.trk_d = .05; x, y = self.trk_xy; v = self.trk_bg + .03; red = np.zeros_like(v); w = 1 - me.beep / 1.3; v = v + .30 * np.exp(-((np.hypot(x, y) - w * 1.05) * 16) ** 2) * (1 - w)
            for a, b, k, f in st.ping: blob = np.exp(-((x - a) ** 2 + (y - b) ** 2) * (75 if k else 210)) * f; v = v + blob * (1.2 if k else .7); red = red + blob * (1.5 if k else 0)
            q = self.trk; q[..., 0] = np.clip(v * 95 - red * 90, 0, 255); q[..., 1] = np.clip(v * 235, 0, 255); q[..., 2] = np.clip(v * 80 + red * 255, 0, 255); q[..., 3] = 255; self.trk_t.setRamImage(PTA_uchar(q.tobytes()))

    def near_room(self, m, i): x0, y0, x1, y1, _ = S.ROOMS[i]; return x0 - 1.2 < m[0] < x1 + 1.2 and y0 - 1.2 < m[1] < y1 + 1.2

    def screens(self, dt, st, room, night):
        t = self.t; env = st.env; lv = self.level; mono = self.fonts["mono"]; ui = self.fonts["bold"]; near = night and (room == S.CONTROL or room in (S.LAB, S.CORRIDOR) and self.door[5 if room == S.CORRIDOR else 8] > .1); self.cctv_t -= dt
        if near and self.cctv_t <= 0 and lv[S.CONTROL] > .1: self.cctv_t = .10; self.g.show_cctv([0, 1, 2, 3] if self.cctv_page == 0 else [4, 5, 6, 0])
        else: self.g.show_cctv(None)
        mx = min(1, .10 + st.glitch + (.35 if self.flick[S.CONTROL] > .2 else 0))
        for i in range(4): self.scr[f"cctv{i}"].setShaderInput("scr", (.85 * lv[S.CONTROL], mx, 1, t % 100))
        self.scr["helm"].setShaderInput("scr", (1.5 * lv[S.CONTROL], .015, 0, t % 100)); self.scr["arm"].setShaderInput("scr", (1.5 * lv[S.BAY], .015, 0, t % 100)); self.scr["sonar"].setShaderInput("scr", (1.5 * lv[S.LISTEN], .015, 0, t % 100))
        if night and room == S.LISTEN and not st.listening: self.waterfall(dt, [dict(b=env.get("cb", {}).get(str(k), c["b"]), f=c["f"]) for k, c in st.contacts.items()], t * 14 % 360, 16)
        b, cap = env.get("b", 0), env.get("cap", 100); green, amber, red = (.45, 1, .75, 1), (1, .75, .3, 1), (1, .3, .2, 1); pc = lambda v: green if v > 45 else amber if v > 20 else red
        rows = [("HULL", env.get("hu", 100)), ("AIR", env.get("o2", 100)), ("BATT", 100 * b / max(1, cap)), ("FILT", env.get("fi", 100))]
        def helm(c):
            c.text("UMBRA MARINE  R/V 7", .05, .08, .055, (.3, .7, .5, 1), mono); c.text(S.clock(env.get("t", 0)), c.a - .05, .09, .075, green, mono, TextNode.ARight)
            for i, (n, v) in enumerate(rows): y = .20 + i * .105; c.text(n, .05, y, .07, green, mono); c.rect(.25, y - .045, .25 + .42 * clamp(v / 100), y + .005, pc(v)); c.text(f"{v:3.0f}", c.a - .05, y, .07, pc(v), mono, TextNode.ARight)
            w = env.get("w", [0] * 7); q = env.get("br", [1] * 7)
            for i in range(7): y = .635 + i * .05; c.text(S.ROOM_NAMES[i].upper(), .05, y, .042, green if q[i] else red, mono); c.text("NO POWER" if not q[i] else f"WATER {w[i] * 100:.0f} CM" if w[i] > .02 else "OK", c.a - .05, y, .042, red if not q[i] else amber if w[i] > .02 else green, mono, TextNode.ARight)
        if near or room == S.CONTROL: self.c_helm.draw((int(env.get("t", 0)) // 2, tuple(round(v) for _, v in rows), tuple(env.get("br", ()))), helm)
        else: self.c_helm.buf.setActive(False)
        def arm(c): c.text("CLAW ARM", .10, .20, .16, green, mono); c.text("NOT RESPONDING" if env.get("ao") else "IN USE" if "arm" in env.get("busy", {}) else "READY", .10, .48, .20, red if env.get("ao") else green, mono); c.text(f"{len(st.spec)} OBJECTS IN REACH", .10, .78, .12, amber, mono)
        if room in (S.BAY, S.CORRIDOR): self.c_arm.draw((env.get("ao"), "arm" in env.get("busy", {}), len(st.spec)), arm)
        else: self.c_arm.buf.setActive(False)

    def clear(self):
        """Back to an empty boat."""
        for i in list(self.items): self.items.pop(i).removeNode()
        for i in list(self.spec): self.spec.pop(i).removeNode()
        for b in self.crew.values(): b.torch.removeNode(); b.remove()
        self.inside(-1); [p.removeNode() for d in (self.wedges, self.lures) for p in d.values()]; self.wedges.clear(); self.lures.clear(); self.rack.hide(); self.tracker.hide(); self.cr = [0] * len(S.PORTHOLES); self.blk = [0.0] * 7; self.turn = self.lidv = 0.0
        self.crew = {}; self.ten.show(False); self.arm = [0.0, 20.0, .6, 0.0, 0]
