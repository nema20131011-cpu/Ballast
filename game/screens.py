# Ballast 1.6.0
"""The pages outside the night itself: menu, joining, lobby, settings, descent, result. Plain words on black, left aligned."""
import math
import random
import subprocess

from panda3d.core import LMatrix4f, LVector3f as V

from . import monster as M
from . import netcode, rig
from . import shared as S
from .ui import BONE, CENTER, DIM, GREEN, INK, LEFT, LINE, OFF, RED, RIGHT, WHITE, Button, Entry, Label, Rect, Shade, Slider

HOW = [("The job", "Each night your old research boat sits in a deeper cave. Collect specimens with the claw arm and the core drill, and record sounds on the hydrophone. Carry everything to the lab. When you have enough, pull the ballast lever in the control room and stay alive until you surface."),
       ("The boat", "The generator charges the battery but it is loud. The scrubber cleans the air until its filter is used up. Leaks grow until somebody patches them, and they flood rooms. Water runs through every open door until it stands equally high on both sides, so shut the doors to hold it back. The helm screen in the control room shows it all."),
       ("The other one", "Something black and very tall lives outside. It gets in through the moon pool, the vents, the windows, flooded rooms and the hatch in the corridor. It leaves the hatch open, and the sea pours in until you wind it shut. Most of these you can stop if you hear it in time. It hears running, drilling and the generator. It remembers where you hide. Light in its eyes and burning flares push it back, but not for long."),
       ("If you die", "You watch through the security cameras until the next night. You can tap on their speakers to warn the others, or to draw it away.")]
KEYS = [("W A S D", "Walk"), ("Shift", "Run"), ("C", "Crouch"), ("E", "Use, take, open"), ("F", "Flashlight"), ("G", "Drop a flare"), ("H", "Use a bandage"), ("R", "Throw a noise maker, from night 2"), ("V", "Motion tracker, from night 4"), ("X", "Wedge a closed door, from night 6"), ("Q", "Drop what you carry"), ("T", "Talk on the intercom"), ("Space", "Hold your breath while hiding"), ("Esc", "Pause menu"), ("F11", "Full screen")]
WHY = dict(crew="Nobody was left to bring the boat up.", hull="The hull gave way.", clock="Morning came before the work was done.", early="You blew the tanks and got away.")


class Screens:
    def __init__(self, g): self.g = g; self.ui = g.ui; self.name = ""; self.finder = None; self.t = 0.0; self.dive = None; self.msgs = []; self.key = None; self.scare = 12.0; self.from_ = "menu"; self.ping = 0.0; self.cont = False

    # ------------------------------------------------------------------------------ building blocks
    def open(self, name, shade=.80):
        self.ui.page(); self.name = name; self.t = 0.0; self.key = None; ar = self.g.getAspectRatio(); self.x = -ar + .20; self.ar = ar
        if name != "join" and self.finder: self.finder.stop(); self.finder = None
        if shade: Rect(self.ui, -ar - .1, -1.1, ar + .1, 1.1, (0, 0, 0, shade))
        if name not in ("lobby", "result"): [m[0].remove() for m in self.msgs]; self.msgs = []

    def text(self, s, x, y, size=.050, col=BONE, font="text", align=LEFT, wrap=None): return Label(self.ui, s, x, y, size, col, font, align, None, wrap, False)
    def title(self, s): return self.text(s, self.x, .76, .100, BONE, "bold")
    def button(self, s, x, y, fn, size=.062, on=True, align=LEFT): return Button(self.ui, s, x, y, size, fn, align, None, on)

    def say(self, s):
        """A short message at the bottom of a page."""
        l = Label(self.ui, s, self.g.getAspectRatio() - .20, -.90, .044, DIM, "text", RIGHT, self.ui.top); [m[0].remove() for m in self.msgs]; self.msgs = [[l, 5.0]]

    def back(self):
        if self.name in ("join", "settings", "how"): self.pause() if self.from_ == "pause" else self.menu()
        elif self.name == "wait": self.g.leave()

    # ------------------------------------------------------------------------------ pages
    def menu(self, why=None):
        g = self.g; self.open("menu", 0); Shade(self.ui, -self.ar - .1, self.x + 1.5, .86); self.from_ = "menu"; g.st.demo = True; g.st.phase = "menu"; g.audio.only("menu", fade=.5); g.audio.song("menu", .8, .5); y = .22
        for s, f in (("Host a boat", lambda: g.open_boat(False)), ("Join a boat", self.join), ("Play alone", lambda: g.open_boat(True)), ("Settings", self.settings), ("How to play", self.how), ("Quit", g.quit)): self.button(s, self.x, y, f, .074); y -= .125
        if why: self.text(why, self.x, .62, .050, RED, wrap=1.25)
        self.note = self.text("", self.x, -.88, .046, DIM); self.text(S.VERSION, self.ar - .20, -.88, .046, DIM, align=RIGHT)

    def wait(self, s): self.open("wait"); self.text(s, self.x, .10, .074, BONE, "bold"); self.button("Cancel", self.x, -.10, self.g.leave)

    def join(self):
        g = self.g; self.open("join"); self.finder = self.finder or netcode.Finder(); self.title("Join a boat"); self.text("Your name", self.x, .60, .044, DIM); self.nm = Entry(self.ui, g.cfg["name"], self.x, .52, .060, .80, 16); self.text("Address of the host", self.x, .36, .044, DIM); self.ip = Entry(self.ui, g.cfg["ip"], self.x, .28, .060, .80, 40, lambda s: self.go(), "26.0.0.0"); self.button("Join", self.x, .12, self.go); self.button("Back", self.x + .24, .12, self.back)
        self.text("The host sees this address in the lobby. In Radmin VPN you\nboth have to be in the same network. Ctrl+V pastes.", self.x, -.02, .046, DIM); self.lx = .28; self.text("Open boats nearby", self.lx, .60, .044, DIM); self.empty = self.text("Looking for boats", self.lx, .52, .050, DIM); self.rows = []

    def go(self, ip=None, port=S.PORT):
        g = self.g; a = (ip or self.ip.s).strip(); g.cfg["name"] = netcode.clean_name(self.nm.s); g.cfg["ip"] = a if not ip else g.cfg["ip"]; g.save_settings()
        if not a: self.say("Type the address of the host first."); return
        if ":" in a and a.rsplit(":", 1)[1].isdigit(): a, q = a.rsplit(":", 1); port = min(65535, int(q))
        g.join(a, port)

    def settings(self, from_=None):
        g = self.g; c = g.cfg; self.from_ = from_ or self.from_; self.open("settings", .80 if self.from_ == "menu" else .86); self.title("Settings"); x = self.x; y = .56
        def put(k, v): c[k] = v; g.apply_settings()
        def flip(k, name, after=None):
            nonlocal y
            def f(): c[k] = not c[k]; b.l.set("On" if c[k] else "Off"); g.apply_settings(); after and after()
            self.text(name, x, y); b = self.button("On" if c[k] else "Off", x + .62, y, f, .050); y -= .092
        self.text("Your name", x, y); self.nm = Entry(self.ui, c["name"], x + .62, y, .050, .60, 16); y -= .11
        for k, n, sh in (("sens", "Mouse speed", None), ("fov", "Field of view", lambda v: f"{66 + 30 * v:.0f}°"), ("bright", "Brightness", None), ("fx", "Sound", None), ("music", "Music", None)): Slider(self.ui, n, x, y, .60, c[k], lambda v, k=k: put(k, v), *([sh] if sh else [])); y -= .092
        def quality(): q = ["Low", "Medium", "High"]; c["quality"] = q[(q.index(c["quality"]) + 1) % 3]; b.l.set(c["quality"]); g.g.set_quality(c["quality"])
        self.text("Graphics", x, y); b = self.button(c["quality"], x + .62, y, quality, .050, True); y -= .092; flip("full", "Full screen", g.set_window); flip("invert", "Invert the mouse"); flip("shake", "Camera shake"); flip("flash", "Bright flashes"); self.button("Back", x, -.86, self.close_settings)

    def close_settings(self): self.g.cfg["name"] = netcode.clean_name(self.nm.s); self.g.save_settings(); self.back()

    def how(self, from_=None):
        self.from_ = from_ or self.from_; self.open("how", .84); self.title("How to play"); y = .58
        for h, t in HOW: self.text(h, self.x, y, .054, BONE, "bold"); l = self.text(t, self.x, y - .068, .043, DIM, wrap=1.62); y -= .068 + l.height() + .055
        x = .52; y = .58; self.text("Controls", x, y, .054, BONE, "bold"); y -= .080
        for k, t in KEYS: self.text(k, x, y, .044); self.text(t, x + .26, y, .044, DIM); y -= .068
        self.button("Back", self.x, -.86, self.back)

    def pause(self):
        g = self.g; self.open("pause", .66); self.from_ = "pause"; self.title("Paused"); self.text("The night goes on while this page is open.", self.x, .66, .046, DIM); g.update_note and self.text(g.update_note, self.x, -.88, .046, DIM); y = .40
        for s, f in (("Continue", g.key_esc), ("Settings", lambda: self.settings("pause")), ("How to play", lambda: self.how("pause")), ("Close the boat for everyone" if g.host and len(g.st.players) > 1 else "Leave the boat", g.leave)): self.button(s, self.x, y, f, .070); y -= .125
        n = g.st.night; x = .05; y = .76; c = S.cave_kind(n)
        if c: self.text("This cave", x, y, .054, BONE, "bold"); l = self.text(S.CAVE[c], x, y - .066, .044, DIM, wrap=self.ar - .20 - x); y -= .066 + l.height() + .06
        q = [S.NEW[i] for i in S.NEW if i <= n]
        if q: self.text("What you have so far", x, y, .054, BONE, "bold"); y -= .080
        for a, b, _ in q: self.text(a, x, y, .046); l = self.text(b, x, y - .050, .042, DIM, wrap=self.ar - .20 - x); y -= .050 + l.height() + .034

    def lobby(self):
        """The dock: who is here, what the next night asks, and what the money can buy."""
        g, s = self.g, self.g.st; self.open("lobby"); self.cont = True; s.demo = True; g.audio.only("menu"); g.audio.song("menu", .55, .5); self.draw_lobby()

    def refresh(self):
        if self.name == "lobby": self.draw_lobby()
        elif self.name == "result" and not self.key: pass

    def draw_lobby(self):
        g, s = self.g, self.g.st; key = str((s.night, s.top, s.money, s.up, s.need, [(p.id, p.name) for p in s.players.values()]))
        if key == self.key: return
        self.open("lobby"); self.key = key; from .client import cave; from .view import TEAM; c, d = cave(s.night); a, b = s.need; self.title(f"Night {s.night}"); self.text(f"{c}, {d} meters down", self.x, .67, .054, DIM); self.text(f"The company wants {a} specimens and {b} recording{'s' * (b > 1)}.", self.x, .575, .048); s.night in S.NEW and self.text(f"New {'tonight' if s.night == s.top else 'in this night'}: {S.NEW[s.night][0].lower()}", self.x, .505, .048, GREEN); s.night < s.top and self.text("You have what you had when you first came to this night.", self.x, .435 if s.night in S.NEW else .505, .044, DIM); y = .41 if s.night == s.top else .33; first = min(s.players, default=0); self.text("Crew", self.x, y, .054, BONE, "bold")
        if s.me == first and s.top > 1:                       # the host may go back to any night the crew has reached
            for t, n, x in (("Previous", s.night - 1, .56), ("Next", s.night + 1, .86)): self.button(t, self.x + x, .765, lambda n=n: g.send(dict(k="choose", n=n)), .052, 1 <= n <= s.top)
        for i, p in sorted(s.players.items()): y -= .068; Rect(self.ui, self.x, y + .002, self.x + .016, y + .034, TEAM[i % 6] + (1,)); self.text(p.name + (" is the host" if i == first and len(s.players) > 1 else ""), self.x + .04, y, .048)
        if g.host and not g.host.solo:
            y -= .13; ad = netcode.my_addresses(); self.text("Friends join with this address", self.x, y, .054, BONE, "bold")
            for ip, w in ad[:3]: y -= .072; self.button(ip, self.x, y, lambda ip=ip: self.copy(ip), .058); self.text(w, self.x + .42, y, .044, DIM)
            if not any(w.startswith("Radmin") for _, w in ad): y -= .068; self.text("Radmin VPN is not connected on this PC.", self.x, y, .044, RED)
            self.text("Click an address to copy it. If a friend cannot connect, allow\nBallast or Python in Windows Firewall, on public networks too.", self.x, y - .068, .046, DIM)
        if s.me == first: self.button("Descend", self.x, -.88, lambda: g.send(dict(k="start")), .080)
        else: self.text(f"Waiting for {s.players[first].name if first in s.players else 'the host'} to start", self.x, -.88, .054, DIM)
        self.button("Leave", self.x + (.42 if s.me == first else .95), -.88, g.leave, .060); x = .26; r = self.ar - .20; self.text("Refit", x, .76, .070, BONE, "bold"); self.text(f"{s.money} to spend", r, .76, .054, GREEN if s.money else DIM, align=RIGHT); y = .63
        for k, (n, price, top, t) in S.SHOP.items():
            l = s.up.get(k, 0); full = l >= top; cost = 0 if full else S.cost(k, l); self.button(n, x, y, lambda k=k: g.send(dict(k="buy", i=k)), .052, not full and s.money >= cost); self.text(t, x, y - .046, .044, DIM); self.text("Fitted" if full else f"{cost}", r, y, .050, DIM if full else BONE if s.money >= cost else OFF, align=RIGHT); self.text(f"{l} of {top}", r - .20, y, .046, DIM, align=RIGHT) if l else None; y -= .158

    def copy(self, ip):
        try: subprocess.run("clip", input=ip.encode(), creationflags=0x08000000, timeout=3); self.say("Copied. Send it to your friends.")
        except (OSError, subprocess.SubprocessError): self.say("Could not copy it. Type it instead.")

    def result(self):
        g, s = self.g, self.g.st; r = s.result; self.open("result", .84); self.title(f"Night {r['night']} {'survived' if r['won'] else 'lost'}"); self.text(WHY.get(r["why"], ""), self.x, .66, .050, DIM); y = .50
        if r["won"]:
            for n, v in (("Samples", r["pay"]), ("Night bonus", r["bonus"]), ("Total", r["total"])): self.text(n, self.x, y, .054, BONE, "bold" if n == "Total" else "text"); self.text(str(v), self.x + .75, y, .054, GREEN if n == "Total" else BONE, "bold" if n == "Total" else "text", RIGHT); y -= .075
        else:
            for n, i in (("Specimens", 0), ("Recordings", 1)): self.text(n, self.x, y, .054); self.text(f"{r['got'][i]} of {r['need'][i]}", self.x + .75, y, .054, BONE, align=RIGHT); y -= .075
            self.text("The samples went down with the boat. The company sends another one.", self.x, y, .044, DIM); y -= .07
        y -= .05
        for n, l, c in (("Came back", r["alive"], BONE), ("Lost", r["dead"], RED)):
            if l: self.text(n, self.x, y, .048, DIM); self.text(", ".join(l), self.x + .30, y, .048, c, wrap=.95); y -= .075
        if r["found"]:
            x = .22; y = .50; self.text("What you recorded", x, y, .054, BONE, "bold"); y -= .085
            for f in r["found"][:6]: q = S.SIGNALS.get(f); self.text(q[0], x, y, .046); l = self.text(q[2], x, y - .050, .044, DIM, wrap=1.25); y -= .062 + l.height() + .03
        self.button("Back to the dock", self.x, -.86, self.lobby, .070)

    def descent(self):
        g, s = self.g, self.g.st; self.open("descent", 0); from .client import cave; g.lock(False); g.audio.only("dread", fade=.4); g.audio.song("dread", .6, .3); g.sfx("dive_alarm", None, .55); g.hud.hide(); self.build_dive(); c, d = cave(s.night); self.d1 = d; self.t = 0; self.nl = self.text(f"Night {s.night}", self.x, -.60, .060, DIM); self.cl = self.text(c, self.x, -.70, .090, BONE, "bold"); self.dl = self.text("", self.x, -.82, .060); self.tip = self.text(random.choice(S.TIPS), self.ar - .20, -.82, .046, DIM, align=RIGHT); self.bang = [3.4, 6.1, 8.8, 11.2]; self.news = []; y = .78; new = S.NEW.get(s.night); k = S.cave_kind(s.night)
        for h, t in ([(new[0], new[1])] if new else []) + ([("This cave", S.CAVE[k])] if k else []) + ([("The other one", new[2])] if new else []): self.news += [Label(self.ui, h, self.x, y, .058, GREEN if new and h == new[0] else BONE, "bold")]; l = Label(self.ui, t, self.x, y - .066, .048, BONE, "text", LEFT, None, 1.35); self.news.append(l); y -= .066 + l.height() + .055

    # ------------------------------------------------------------------------------ the pictures behind the pages
    def build_dive(self):
        if self.dive: return
        g = self.g.g; n = self.dive = g.dyn.attachNewNode("dive"); n.setPos(200, 0, 0); self.sub = n.attachNewNode("sub"); g.part("exterior", self.sub); self.prop = g.part("propeller", self.sub); self.prop.setPos(0, -24.1, 1); self.sub.setScale(.105); self.shaft = n.attachNewNode("shaft"); self.shaft.setHpr(0, 90, 0); g.rooms[7].instanceTo(self.shaft)

    def scene(self, dt, post):
        G = self.g; g, v, s, A = G.g, G.view, G.st, G.audio; self.t += dt; t = G.t
        if s.phase == "descent": return self.scene_dive(dt, post)
        if self.dive: self.dive.hide()
        e = s.env; e["br"] = [1, 0, 0, 0, 0, 0, 1]; e["fl"] = True; e["asc"] = None; s.door = [1.0, 0, 0, 0, 0, 0, 0, 0, 0]; s.pool = 0.0; self.scare -= dt; mon = None
        if self.scare < .12 and self.scare > -.1: v.flick[S.ENGINE] = v.flick[S.CORRIDOR] = 1.0; v.level[S.ENGINE] = v.level[S.CORRIDOR] = 0.02
        if -1.7 < self.scare < 0: mon = [-.33, -5.4, 0, 180, M.LOOK, -self.scare, 0, -1, 0, 0, 0]
        if -1.8 < self.scare < -1.6: v.level[S.ENGINE] = v.level[S.CORRIDOR] = 0.02; v.flick[S.ENGINE] = 1.0
        if self.scare < -2: self.scare = random.uniform(16, 34)
        s.mon = mon; G.cam.setPosHpr(G.render, .82 + .05 * math.sin(t * .21), -12.1 + .06 * math.sin(t * .16), 1.52 + .02 * math.sin(t * .5), 1.6 * math.sin(t * .13) - 2, 1.0 + .5 * math.sin(t * .19), .3 * math.sin(t * .27))
        if abs(G.camLens.getHfov() - 74) > .1: G.camLens.setFov(74)
        G.eye = tuple(G.cam.getPos(G.render)); me = G.me; me.hands = False; me.light = 0; v.update(dt, s, me, LMatrix4f(G.cam.getMat(G.render))); post.update(exposure=1.35, vol=1.0, fear=0); A.loop("amb", "amb_loop", None, .30); A.loop("lamp", "lamp_loop", (1.1, -10.4, 2.8), .30, 1, 5); A.loop("vent", "vent_loop", (0, -11.5, 2.6), .20, 1, 6); self.ping -= dt
        if self.ping < 0: self.ping = random.uniform(7, 17); G.sfx(random.choice(("groan", "drip", "drip")), (random.uniform(-3, 3), random.uniform(-14, -6), 2), .45, .9)
        A.duck = 1; A.update(dt, G.eye, G.cam.getH(G.render), S.ENGINE, v.door)

    def scene_dive(self, dt, post):
        G = self.g; g, A = G.g, G.audio; t = self.t; self.dive.show(); k = min(1, t / 13); z = -30 + 47 * k; self.shaft.setPos(0, 1, z); self.sub.setHpr(6 * math.sin(t * .23) + 24, -5 + 2 * math.sin(t * .4), 2.0 * math.sin(t * .31)); self.sub.setPos(.2 * math.sin(t * .3), 0, .16 * math.sin(t * .5)); self.prop.setR(t * 90); a = math.radians(-34 + 26 * k); r = 4.6 - .9 * k; c = V(200 + math.sin(a) * r, -math.cos(a) * r + .4, .7 - .5 * k); G.cam.setPos(G.render, c); G.cam.lookAt(G.render, 200.15, .5, -.12); G.cam.setR(G.cam, 1.5 * math.sin(t * .5))
        if abs(G.camLens.getHfov() - 62) > .1: G.camLens.setFov(62)
        m = self.sub.getMat(G.render); b = []
        for sd in (-1, 1): p = m.xformPoint(V(sd * 1.9, 18.6, 3.4)); d = m.xformVec(V(sd * .30, 1, -.35)); d.normalize(); b.append(dict(pos=tuple(p), dir=tuple(d), col=(15, 17, 16), room=7, cos=.86, range=16))
        top = V(200 - 1.5, -2.5, 5.2); d = V(200, 0, 0) - top; d.normalize(); b.append(dict(pos=tuple(top), dir=tuple(d), col=(4.2, 6.0, 6.4), room=7, cos=.80, range=13)); g.spots = b; g.points = []; g.floods = 0.10
        for _ in range(int(dt * 160 + random.random())): p = c + V(random.uniform(-3, 3), random.uniform(-1, 6), random.uniform(-3, 2)); g.emit(1, tuple(p), (0, 0, 1.6), 0, .06, (.75, .85, .85, .26), .010, 2.4, 0)
        if random.random() < dt * 14: p = m.xformPoint(V(random.uniform(-2, 2), random.uniform(-16, 14), 4)); g.emit(3, tuple(p), (0, 0, 2.4), .05, .1, (.8, .95, .95, .40), .022, 1.6, 0)
        g.nv = .05; post.update(room=7, all=True, under=1, exposure=1.6, fade=min(1, t / 1.6) * (1 - rig.ease((t - 12.2) / .8))); q = rig.ease(k); self.dl.set(f"{12 + (self.d1 - 12) * q:.0f} meters"); f = min(1, t / 1.5) * (1 - rig.ease((t - 12.2) / .7)); [l.alpha(f) for l in [self.nl, self.cl, self.dl, self.tip] + self.news]
        A.loop("under", "under_loop", None, .55); A.loop("ball", "ballast_loop", None, .5 * (1 - k)); A.loop("mot", "motor_loop", None, .45 * (1 - max(0, k - .8) * 5)); A.loop("amb", "amb_loop", None, .3)
        if self.bang and t > self.bang[0]: self.bang.pop(0); G.sfx("groan", None, .35 + .3 * k); G.shake(.3); self.ping = 1
        A.duck = max(.05, 1 - rig.ease((t - 12.4) / .6)); A.update(dt, (200, 0, 0), 0, 7, G.view.door)

    def update(self, dt):
        for m in self.msgs: m[1] -= dt; m[0].alpha(max(0, min(1, m[1])))
        if self.name == "menu" and self.g.update_note: self.note.set(self.g.update_note)
        if self.name == "join" and self.finder:
            f = sorted((ip, d) for ip, d in list(self.finder.found.items())); seen = {}; [seen.setdefault((d["name"], d["night"]), (ip, d)) for ip, d in sorted(f, key=lambda q: not q[0].startswith("26."))]; f = list(seen.values()); k = str([(ip, d["name"], d["n"], d["phase"]) for ip, d in f])
            if k != self.key:
                self.key = k; [(r.l.remove(), r.line.remove(), r in self.ui.widgets and self.ui.widgets.remove(r)) if isinstance(r, Button) else r.remove() for r in self.rows]; self.rows = []; self.empty.alpha(0 if f else 1); y = .52
                for ip, d in f[:7]: self.rows.append(self.button(d["name"], self.lx, y, lambda ip=ip, d=d: self.go(ip, d["port"]), .060)); self.rows.append(self.text(f"Night {d['night']}, {d['n']} on board, {ip}" + ("" if d["v"] == S.VERSION else f", needs version {d['v']}"), self.lx, y - .052, .046, DIM)); y -= .15
