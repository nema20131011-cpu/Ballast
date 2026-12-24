# Ballast 1.6.0
"""The player's side of the game: movement, camera, what the host tells us, and the head-up display."""
import collections
import ctypes
import gc
import json
import math
import os
import random
import time

from direct.showbase.ShowBase import ShowBase
from panda3d.core import ClockObject, KeyboardButton, LMatrix4f, LVector3f as V, ModifierButtons, MouseButton, Point2, Point3, WindowProperties

from . import monster as M
from . import netcode, rig
from . import shared as S
from . import work
from .audio import Audio
from .gfx import CCTV, SHADOW, Gfx
from .screens import Screens
from .ui import BONE, CENTER, DIM, GREEN, INK, LEFT, LINE, RED, RIGHT, UI, Label, Rect, load_fonts
from .view import INKS, View

clamp, smooth = work.clamp, work.smooth
HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    LONG2, LONG4 = ctypes.c_long * 2, ctypes.c_long * 4              # a point and a rectangle; ctypes.wintypes is not in the EXE
    USER = ctypes.WinDLL("user32"); USER.GetForegroundWindow.restype = ctypes.c_void_p; USER.GetClientRect.argtypes = USER.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.c_void_p]; USER.ClipCursor.argtypes = [ctypes.c_void_p]
except (AttributeError, OSError): USER = None                  # not Windows
DEFAULTS = dict(name="", sens=.5, invert=False, fx=.9, music=.7, quality="High", full=False, fov=.45, bright=.5, shake=True, flash=True, ip="")
CAVES = [("The Shelf", 214), ("The Throat", 386), ("The Chapel", 540), ("The Ribs", 702), ("The Well", 911), ("The Long Dark", 1120), ("The Nursery", 1381)]


def cave(n): return CAVES[n - 1] if n <= len(CAVES) else ("No name on the chart", 1381 + 170 * (n - len(CAVES)))


class Player:
    def __init__(self, i, name): self.id, self.name = i, name; self.alive = True; self.x = self.y = self.h = self.p = 0.0; self.f = 0; self.hp = 100; self.hide = -1; self.flares = self.bandages = self.item = self.lures = self.wedges = 0; self.buf = collections.deque(maxlen=12)


class State:
    """The client's copy of the world."""
    def __init__(self): self.players = {}; self.me = None; self.phase = "menu"; self.demo = False; self.night = self.top = 1; self.money = 0; self.up = {}; self.need = (2, 1); self.result = None; self.wipe()
    def wipe(self):
        self.lures = []; self.cur = [0.0, 0]; self.ping = []
        self.tape = {}; self.tuned = None        # how much of each signal is already recorded, and where the hydrophone was left
        self.env = dict(t=0, b=80, cap=100, br=[1] * 7, o2=100, fi=100, hu=100, w=[0] * 7, fl=True, got=[0, 0], need=[2, 1], st={}, busy={}, cb={}); self.door = [1.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0]; self.pool = 0.0; self.mon = None; self.mbuf = collections.deque(maxlen=12); self.locker = {}; self.coverbang = 0.0; self.leaks = {}; self.flares = []; self.items = {}; self.spec = {}; self.contacts = {}; self.port = 0; self.arm_light = False; self.jaw = 0; self.glitch = 0.0; self.listening = False; self.arm_cmd = None; self.ht = 0.0; self.tunnel = 0.0; self.crew_step = None
    def on_crew_step(self, p): return lambda key, pos: self.crew_step and self.crew_step(p, pos)


class Me:
    """The local player's body and controls."""
    def __init__(self): self.battery = 1.0; self.reset()
    def reset(self): self.tow = (0.0, 0.0); self.x = self.y = 0.0; self.h = 0.0; self.p = 0.0; self.eye = 1.62; self.crouch = False; self.runs = False; self.run = 0.0; self.stam = 1.0; self.torch = True; self.light = 0.0; self.beam = V(0, 1, 0); self.bob = 0.0; self.stride = 0.0; self.hands = False; self.tracker = False; self.beep = 0.0; self.item = 0; self.held = False; self.using = False; self.dead = False; self.hide = -1; self.breath = False; self.air = 1.0; self.gasp = 0.0; self.vx = self.vy = 0.0; self.placed = False; self.roll = 0.0; self.dip = 0.0; self.charge = 0.0; self.lh = self.lp = 0.0; self.battery = 1.0; self.pant = 0.0


class Game(ShowBase):
    def __init__(self, title="Ballast", save=None, offscreen=False):
        super().__init__(windowType="offscreen" if offscreen else None); self.title = title; self.sub = False; self.clip_t = 0.0; self.savefile = save or os.path.join(HOME, "ballast_save.json"); self.setfile = os.path.join(HOME, "ballast_settings.json"); self.disableMouse(); self.setBackgroundColor(0, 0, 0); self.locked = False; self.offscreen = offscreen; self.cfg = dict(DEFAULTS); self.test_keys = set()
        try:
            with open(self.setfile, encoding="utf8") as f: d = json.load(f); self.cfg.update({k: v for k, v in d.items() if k in DEFAULTS and type(v) in (type(DEFAULTS[k]), int, float, str, bool)})
        except (OSError, ValueError, AttributeError): pass
        if not self.cfg["name"]: self.cfg["name"] = netcode.clean_name(os.environ.get("USERNAME", "Diver"))
        for n in ((self.mouseWatcherNode, self.buttonThrowers[0].node()) if self.buttonThrowers else ()): n.setModifierButtons(ModifierButtons())
        self.fonts = load_fonts(); self.ui = UI(self, self.fonts); self.load = Label(self.ui, "Starting", 0, -.03, .06, BONE, "text", CENTER, self.ui.top); self.hud = None; self.busy_text("Starting"); self.g = Gfx(self, self.cfg["quality"], self.busy_text); self.audio = Audio(self.busy_text); self.audio.fx, self.audio.mus = self.cfg["fx"], self.cfg["music"]; self.ui.sound = lambda n, v=1, p=1: self.audio.play(n, None, v, p)
        self.busy_text("Filling the ballast tanks"); self.st = State(); self.st.crew_step = self.crew_step; self.me = Me(); self.view = View(self.g, self.fonts); self.view.ten.on_step = self.ten_step; self.net = None; self.host = None; self.job = None; self.trauma = 0.0; self.hum = 0.0; self.t = 0.0; self.fade = 0.0; self.fade_to = 1.0; self.hurt = 0.0; self.fear = 0.0; self.flash = 0.0; self.kill_t = None; self.dead_t = None; self.why = ""; self.cam_i = 5; self.send_t = 0.0; self.chat = None; self.panel = None; self.target = None; self.seen_t = -99; self.tap_t = -99; self.steps = {}; self.menu_t = 0.0; self.paused = False; self.near = 99.0; self.update_note = None; self.air_t = 0.0; self.exp = 1.35
        self.make_hud(); self.warm_up(); self.screens = Screens(self); self.load.remove(); self.load = None
        for k, f in dict(e=self.key_use, f=self.key_light, g=self.key_flare, h=self.key_heal, r=self.key_lure, x=self.key_wedge, v=self.key_tracker, q=self.key_drop, c=self.key_crouch, t=self.key_chat, enter=self.key_enter, escape=self.key_esc, a=lambda: self.key_side("a"), d=lambda: self.key_side("d"), space=self.key_space).items(): self.accept(k, f)
        for i in range(1, 8): self.accept(str(i), self.key_num, [i])
        self.ui.on_down = self.click; self.accept("window-event", self.window_event); self.accept("f11", self.toggle_full); self.apply_settings(); self.screens.menu(); self.taskMgr.add(self.tick, "game")
        gc.collect(); gc.freeze(); gc.set_threshold(20000, 20, 50)        # what is loaded now stays: do not search through it again and again while playing

    def warm_up(self):
        """Draws everything once behind the loading text. Otherwise the graphics driver prepares the creature's shader at the moment it first appears, and the picture stands still right then."""
        self.busy_text("Checking the lights"); g, T = self.g, self.view.ten; C = rig.Crew(g, (.5, .5, .5)); T.show(True); extra = []; step, T.on_step = T.on_step, lambda *a: None; cover = Rect(self.ui, -4, -1.2, 4, 1.2, (0, 0, 0, 1)); g.emit(4, (0, -11, 1), (0, 0, 0), .2, .1, (1, 1, 1, .5), .01, 1, 0); g.emit(4, (0, -11, 1), (0, 0, 0), .2, .1, (1, 1, 1, .5), .01, 1, 2)
        for i, k in enumerate(k for k in g.parts if k != "exterior"): n = g.part(k); n.setPos(-1.5 + i % 8 * .4, -12.5, .3 + i // 8 * .4); extra.append(n)
        W = [self.view.falls[0], self.view.pour]; [(n.setPos(.6 * i, -11.2, 1.9 * i), n.show()) for i, n in enumerate(W)]           # water on the move has its own shader
        for x, y, z, h, cctv in ((0, -9.2, 1.6, 180, None), (0, -9.2, 1.6, 180, [0, 3, 5, 6]), (2.1, 4.6, 1.6, 0, None), (-1.9, 3.7, 1.5, 90, None), (0, 9.5, 1.6, 0, None), (0, 19, -.5, 0, None), (0, 7, 1.6, 180, None)):
            self.cam.setPosHpr(x, y, z, h, 0, 0); v = self.render.getRelativeVector(self.cam, V(0, 1, 0)); spot = dict(pos=(x, y, z), dir=tuple(v), col=(9, 9, 8), room=S.room_at(x, y), cos=.85); g.spots = [dict(spot), dict(spot)]; q = V(x, y, z) + v * 1.6
            for _ in range(2): T.update(.016, q.x, q.y, 0, h + 180, M.LOOK, .5, None, 2.5); C.update(.016, q.x + .5, q.y, h, 0, False, True, None, False, True); g.show_cctv(cctv); g.frame(.016, [1] * 9, [.3] * 7, {}, True); self.graphicsEngine.renderFrame()
        g.show_cctv(None); T.show(False); T.on_step = step; C.np.removeNode(); cover.remove(); [n.hide() for n in W]; g.spots = []; [n.removeNode() for n in extra]

    def quit(self): self.leave(False); self.save_settings(); raise SystemExit

    def busy_text(self, s):
        if self.load: self.load.set(s); self.graphicsEngine.renderFrame()

    # ------------------------------------------------------------------------------ settings and window
    def save_settings(self):
        try:
            with open(self.setfile, "w", encoding="utf8") as f: json.dump(self.cfg, f, indent=1)
        except OSError: pass

    def apply_settings(self): self.audio.fx, self.audio.mus = self.cfg["fx"], self.cfg["music"]; self.fov = 66 + 30 * self.cfg["fov"]

    def toggle_full(self): self.cfg["full"] = not self.cfg["full"]; self.set_window(); self.save_settings()

    def set_window(self):
        if self.offscreen: return
        p = WindowProperties(); w, h = self.pipe.getDisplayWidth(), self.pipe.getDisplayHeight()
        if self.cfg["full"]: p.setUndecorated(True); p.setOrigin(0, 0); p.setSize(w, h)
        else: p.setUndecorated(False); p.setSize(int(w * .75), int(h * .75)); p.setOrigin(int(w * .125), int(h * .11))
        self.win.requestProperties(p)

    def window_event(self, win):
        self.windowEvent(win)
        if win == self.win and not win.isClosed():                  # not "is": Panda3D sends a new object for the same window every time
            if not win.getProperties().getForeground() and self.locked and self.st.phase == "night": self.key_esc(force=True)

    def lock(self, on):
        if on == self.locked: return
        self.locked = on
        if self.offscreen: return
        p = WindowProperties(); p.setCursorHidden(on); p.setMouseMode(WindowProperties.M_confined if on else WindowProperties.M_absolute); self.win.requestProperties(p); self.center()

        if not on and USER: USER.ClipCursor(None)

    def hold_mouse(self):
        """Keeps the mouse inside the window. Windows forgets that as soon as another program interferes, and then a click lands beside the window and pauses the game."""
        if not USER or self.t < self.clip_t: return
        self.clip_t = self.t + .2; h = self.win.getWindowHandle(); h = h and h.getIntHandle()
        if not h or USER.GetForegroundWindow() != h: return
        r, o = LONG4(), LONG2()
        if USER.GetClientRect(h, ctypes.byref(r)) and USER.ClientToScreen(h, ctypes.byref(o)) and r[2] > 40 and r[3] > 40: USER.ClipCursor(ctypes.byref(LONG4(o[0] + 8, o[1] + 8, o[0] + r[2] - 8, o[1] + r[3] - 8)))

    def center(self):
        if not self.offscreen: self.win.movePointer(0, self.win.getXSize() // 2, self.win.getYSize() // 2)

    def ctrl(self): return self.mouseWatcherNode.isButtonDown(KeyboardButton.control())

    def held_key(self, k):
        if k in self.test_keys: return 1
        if self.chat or self.paused or not self.mouseWatcherNode: return 0
        b = dict(space=KeyboardButton.space(), shift=KeyboardButton.shift()).get(k) or KeyboardButton.asciiKey(k); return int(self.mouseWatcherNode.isButtonDown(b))

    @property
    def mouse_down(self): return "mouse" in self.test_keys or bool(not self.paused and self.locked and self.mouseWatcherNode and self.mouseWatcherNode.isButtonDown(MouseButton.one()))

    # ------------------------------------------------------------------------------ small helpers
    def sfx(self, name, pos=None, vol=1.0, pitch=1.0, reach=10.0): return self.audio.play(name, pos, vol, pitch, reach)
    def send(self, m): self.net and self.net.send(m)
    def shake(self, v, floor=False): self.trauma = max(self.trauma, v) if floor else min(1, self.trauma + v)

    def note(self, s):
        """A line in the middle of the screen that fades away."""
        if self.notes and self.notes[0][2] == s and self.notes[0][1] > 1: self.notes[0][1] = 4.5; return
        self.notes.insert(0, [Label(self.ui, s, 0, -.40, .050, BONE, "text", CENTER, self.hud, strip=True), 4.5, s]); [n[0].remove() for n in self.notes[3:]]; del self.notes[3:]
        for i, n in enumerate(self.notes): n[0].np.setZ(-.40 - .065 * i)

    def say(self, who, where, text, col=BONE):
        l = Label(self.ui, f"{who}{', ' + where if where else ''}: {text}", -self.getAspectRatio() + .08, -.55, .046, col, "text", LEFT, self.talk, 1.15, strip=True); self.lines.insert(0, [l, 11.0]); [n[0].remove() for n in self.lines[6:]]; del self.lines[6:]; y = -.70
        for n in self.lines: h = n[0].height(); n[0].np.setZ(y + h - .044); y += h + .012

    # ------------------------------------------------------------------------------ starting and leaving
    def open_boat(self, solo):
        self.leave(False)
        try: self.host = netcode.Host(solo=solo, save=self.savefile); self.host.name = self.cfg["name"]; self.host.start()
        except OSError: self.host = None; self.screens.menu("Another boat is already open on this PC. Close it first, then try again."); return
        self.join("127.0.0.1", self.host.port)

    def join(self, ip, port=S.PORT): self.st = State(); self.st.crew_step = self.crew_step; self.view.clear(); self.net = netcode.Client(ip, port, self.cfg["name"]); self.join_t = time.monotonic(); self.screens.wait("Opening the boat" if ip == "127.0.0.1" else f"Calling {ip}")

    def leave(self, menu=True, why=None):
        if self.net: self.net.close(); self.net = None
        if self.host: self.host.stop(); self.host = None
        self.end_job(); self.close_chat(); self.paused = False; self.lock(False); self.view.clear(); [f["n"].removeNode() for f in self.st.flares]; self.st = State(); self.st.crew_step = self.crew_step; self.audio.stop_all(); self.kill_t = self.dead_t = None; self.hud.hide(); self.me.reset(); self.panel_close()
        if menu: self.screens.menu(why)

    # ------------------------------------------------------------------------------ keys
    def free(self): return self.st.phase == "night" and not self.me.dead and not self.paused and not self.chat and not self.me.held

    def key_use(self):
        if not self.free(): return
        if self.panel: return self.panel_close()
        if self.job: return self.leave_job()
        if self.me.hide >= 0: return self.send(dict(k="hide", i=self.me.hide))
        if self.target and self.target[2]: self.view.hands.reach = 1.0; self.target[2]()

    def key_light(self):
        if self.free() and not self.job:
            self.me.torch = not self.me.torch; self.sfx("click", None, .5)
            if self.me.torch and self.me.battery <= 0: self.note("The flashlight is empty. Charge it in the engine room or the control room.")

    def key_flare(self):
        p = self.st.players.get(self.st.me)
        if self.free() and not self.job and p:
            if p.flares: self.view.hands.throw = 1.0; self.send(dict(k="flare"))
            else: self.note("No flares left. The supply shelf is in the lab.")

    def key_lure(self):
        p = self.st.players.get(self.st.me)
        if self.free() and not self.job and p and S.has("lure", self.st.night):
            if p.lures: self.view.hands.throw = 1.0; self.send(dict(k="lure"))
            else: self.note("No noise maker. They are on the supply shelf in the lab.")

    def key_wedge(self):
        p, me = self.st.players.get(self.st.me), self.me
        if not self.free() or self.job or not p or not S.has("wedge", self.st.night): return
        if not p.wedges: return self.note("No wedge. They are on the supply shelf in the lab.")
        off = lambda d: abs((math.degrees(math.atan2(-(d[0] - me.x), d[1] - me.y)) - me.h + 180) % 360 - 180); c = [i for i, d in enumerate(S.DOORS) if math.hypot(d[0] - me.x, d[1] - me.y) < 1.9 and off(d) < 50]
        if not c: return self.note("Look at a closed door.")
        i = min(c, key=lambda i: off(S.DOORS[i]))
        self.view.hands.reach = 1.0; self.send(dict(k="wedge", i=i))

    def key_tracker(self):
        me = self.me
        if not self.free() or self.job or not S.has("tracker", self.st.night): return
        if me.item and not me.tracker: return self.note("Your hands are full. Q to drop what you carry.")
        me.tracker = not me.tracker; me.beep = .25; self.sfx("switch", None, .5, 1.5)

    def current(self):
        """How hard the current pulls right now, -1 to 1. Plus is to the right."""
        t, d = self.st.cur; return d * min(1.0, t / 2, (12 - t) / 2) if t > 0 else 0.0

    def armed(self): it = self.st.items.get(self.me.item); return it if it and it["k"] == "harpoon" else None
    def shelf(self):
        n = self.st.night; return [q for q in (("flare", "Flare", "It hates fire. Burns for 20 seconds. G to drop one."), ("medkit", "Bandage", "Heals you or the friend next to you. H to use it."), ("filter", "Air filter", "Fit it to the scrubber in the engine room."), ("lure", "Noise maker", "Rings for 13 seconds and lures the creature. R to throw it."), ("wedge", "Door wedge", "A closed door holds three times as long. X to place it.")) if q[0] not in S.FROM or S.has(q[0], n)]

    def key_heal(self):
        p = self.st.players.get(self.st.me)
        if self.free() and not self.job and p:
            if p.bandages: self.send(dict(k="heal"))
            else: self.note("No bandage. The supply shelf is in the lab.")

    def key_drop(self): self.free() and not self.job and self.me.item and self.send(dict(k="drop"))
    def key_crouch(self):
        if self.free() and not self.job: self.me.crouch = not self.me.crouch
    def key_side(self, k):
        if self.chat or self.paused: return
        if isinstance(self.job, work.Struggle): self.job.press(k)
        elif self.me.dead and self.st.phase == "night" and self.spectating(): self.cam_i = (self.cam_i + (1 if k == "d" else -1)) % len(S.CAMS); self.st.tunnel = 1.0; self.sfx("switch", None, .3)

    def key_space(self):
        if self.chat or self.paused or self.st.phase != "night": return
        if self.me.dead:
            if self.spectating() and self.t - self.tap_t > 12: self.tap_t = self.t; self.send(dict(k="tap", c=self.cam_i))
        elif isinstance(self.job, work.Leak): self.job.click()

    def key_num(self, i):
        if self.free() and self.panel == "breakers": self.send(dict(k="breaker", r=i - 1))
        elif self.free() and self.panel == "supplies" and i <= len(self.shelf()): self.send(dict(k="shelf", w=self.shelf()[i - 1][0]))

    def click(self):
        if self.paused or self.chat or self.st.phase != "night": return
        if self.job: self.job.click()
        elif self.me.dead: self.key_side("d")
        elif self.free() and self.me.hide < 0 and self.armed(): self.send(dict(k="fire"))

    def key_chat(self):
        if self.st.phase in ("night", "lobby", "result") and not self.chat and not self.paused and not self.ui.focus: self.open_chat()

    def key_enter(self):
        if self.chat: self.chat.enter(self.chat.s)
        elif not self.ui.enter(): self.key_chat()

    def open_chat(self):
        from .ui import Entry
        self.chat = Entry(self.ui, "", -self.getAspectRatio() + .08, -.90, .05, 1.2, 140, self.send_chat, "", self.ui.top); self.chat.sticky = True; self.chat.skip = 1
        self.ui.focus = self.chat

    def send_chat(self, s): s.strip() and self.send(dict(k="say", t=s)); self.close_chat()

    def close_chat(self):
        if self.chat:
            self.chat.l.remove(); self.chat.line.remove()
            if self.chat in self.ui.widgets: self.ui.widgets.remove(self.chat)
            self.chat = None; self.ui.focus = None

    def key_esc(self, force=False):
        if self.chat: self.close_chat()
        if self.st.phase == "night":
            if self.panel and not force and not self.paused: return self.panel_close()
            if self.job and not force and not self.paused and not self.me.held: return self.leave_job()          # coming back from the pause page keeps the work going
            if force and self.paused: return
            self.paused = not self.paused; self.lock(not self.paused); self.screens.pause() if self.paused else self.ui.page()
        elif self.st.phase in ("menu", "lobby", "result"): self.screens.back()

    # ------------------------------------------------------------------------------ jobs and panels
    def start_job(self, j): self.end_job(); self.job = j; self.me.using = isinstance(j, (work.Sonar, work.Drill, work.Water, work.Scope)); self.me.tracker = False
    def end_job(self):
        if self.job: self.job.close(); self.job = None
        self.me.using = False
    def leave_job(self):
        if self.job and self.job.station: self.send(dict(k="exit"))
        self.end_job()

    def panel_open(self, kind): self.panel_close(); self.panel = kind; self.panel_np = self.hud.attachNewNode("panel"); self.panel_key = None; self.sfx("click", None, .4)
    def panel_close(self):
        if self.panel: self.panel = None; self.panel_np.removeNode()

    def panel_update(self):
        e = self.st.env; st = S.STATIONS[self.panel]
        if math.hypot(self.me.x - st[0], self.me.y - st[1]) > 2.0 or self.me.hide >= 0: return self.panel_close()
        key = str((e.get("br"), e.get("st"), [round(w, 1) for w in e.get("w", [])]))
        if key == self.panel_key: return
        self.panel_key = key; n = self.panel_np; [c.removeNode() for c in n.getChildren()]; ui = self.ui; sh = self.shelf(); low = -.36 - (.15 * max(0, len(sh) - 3) if self.panel == "supplies" else 0); Rect(ui, .30, low, 1.30, .36, (0, 0, 0, .88), n)
        if self.panel == "breakers":
            Label(ui, "Breakers", .36, .27, .060, BONE, "bold", LEFT, n)
            for i in range(7): on = e["br"][i]; y = .175 - i * .068; Label(ui, f"{i + 1}", .36, y, .048, DIM, "text", LEFT, n); Label(ui, S.ROOM_NAMES[i], .42, y, .048, BONE, "text", LEFT, n); Label(ui, "On" if on else "Under water" if e["w"][i] > .45 else "Off", 1.24, y, .048, GREEN if on else RED, "text", RIGHT, n)
            Label(ui, "Press the number to switch a room. E to close.", .36, -.32, .044, DIM, "text", LEFT, n)
        else:
            Label(ui, "Supply shelf", .36, .27, .060, BONE, "bold", LEFT, n)
            for i, (k, t, w) in enumerate(sh): y = .16 - i * .15; q = e["st"].get(k, 0); Label(ui, f"{i + 1}", .36, y, .050, DIM, "text", LEFT, n); Label(ui, t, .42, y, .050, BONE, "bold", LEFT, n); Label(ui, f"{q} left" if q else "None left", 1.24, y, .048, BONE if q else RED, "text", RIGHT, n); Label(ui, w, .42, y - .048, .036, DIM, "text", LEFT, n)
            Label(ui, "Press the number to take one. E to close.", .36, low + .04, .044, DIM, "text", LEFT, n)

    # ------------------------------------------------------------------------------ what can I use here?
    def scan(self):
        st, me = self.st, self.me; ex, ey, ez = self.eye; rt = math.radians(me.p); h = math.radians(me.h); d = (-math.sin(h) * math.cos(rt), math.cos(h) * math.cos(rt), math.sin(rt)); room = S.room_at(me.x, me.y); best = None; e = st.env; it = st.items.get(me.item)
        def add(x, y, z, label, fn, reach=2.0, r=None, pull=0.0):
            nonlocal best
            if r is not None and r != room: return
            v = (x - ex, y - ey, z - ez); L = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2); f = math.hypot(v[0], v[1])
            if f > reach: return
            a = math.acos(clamp((v[0] * d[0] + v[1] * d[1] + v[2] * d[2]) / max(L, .01), -1, 1))
            if a < (.42 if L > 1 else .75): s = a + L * .05 - pull; best = (s, label, fn) if best is None or s < best[0] else best
        for i, q in enumerate(S.DOORS):
            wp = st.players.get(st.me); wp = wp and wp.wedges
            if room in q[3:5]: add(q[0], q[1], 1.15, "Close the door" if st.door[i] > .5 else "Pull out the wedge" if str(i) in e.get("wd", {}) else "Open the door" + (". X to wedge it" if wp else ""), lambda i=i: self.send(dict(k="door", i=i)), 1.9)
        for i in st.leaks: x, y, z, r = S.LEAKS[i]; add(x * .95, y, z, "Patch the leak" if i < S.CRACKS else "Seal the window", lambda i=i: self.start_job(work.Leak(self, i)), 2.2, r, .12)
        if e.get("hw") or e.get("ho"): add(S.HATCH[0], S.HATCH[1], 2.05, "Wind the hatch shut" if e.get("ho") else "Hold the hatch shut", lambda: self.start_job(work.Hatch(self)), 1.6, S.CORRIDOR, .35)
        used = {p.hide for p in st.players.values()}
        for i, (x, y, _, q, k) in enumerate(S.HIDES):
            if i not in used and math.hypot(q[0] - me.x, q[1] - me.y) < 1.6: add(x, y, 1.1 if k == "locker" else .4, "Hide in the locker" if k == "locker" else "Hide under the bunk", lambda i=i: self.send(dict(k="hide", i=i)), 2.0, S.room_at(*q))
        for i, t in st.items.items():
            if t["h"] == -1:
                n = S.SPECIMENS[t["s"]][0] if t["k"] == "jar" else S.WATER[t["s"]][0] if t["k"] == "vial" else {"core": "rock core", "tape": "tape", "filter": "air filter", "harpoon": "harpoon gun" if t["s"] else "empty harpoon gun"}[t["k"]]; zz = self.view.shelf_z(t); add(*((-2.80, 12.92) if t["k"] == "vial" and zz > .5 else (t["x"], t["y"])), zz + .10, f"Take the {n.lower()}" if not me.item else "Your hands are full. Q to drop what you carry", lambda i=i: self.send(dict(k="pick", i=i)), 2.0, None, .30 if t["k"] == "vial" else .10)
        ok = [e["got"][i] >= e["need"][i] for i in (0, 1)]; use = lambda s: lambda: self.send(dict(k="use", s=s))
        L = dict(pool="Close the moon pool" if st.pool > .5 else "Open the moon pool", freezer=("Put it in the freezer" + (". Not studied yet" if S.has("scope", st.night) and not it.get("st") else "")) if it and it["k"] in ("jar", "core", "vial") else "Freezer. Specimens and rock cores go here", archive="File the tape" if it and it["k"] == "tape" else "Tape archive. Recordings go here", board="Flood lights off" if e.get("fl") else "Flood lights on",
                 shock="Electrify the hull" if not e.get("sh") else f"Charging, {e['sh']} seconds", ascend="Blow the ballast tanks and go up" if all(ok) else "Ballast lever. Bring the samples first", generator="Stop the generator" if e.get("g") else f"Start the generator{'' if e.get('ht', 0) < 60 else '. It is too hot'}", breakers="Open the breaker panel", scrubber="Fit the new filter" if it and it["k"] == "filter" else f"Air scrubber {'off' if e.get('sc') else 'on'}. Filter {e.get('fi', 0)}%", pump="Stop the bilge pump" if e.get("pu") else "Start the bilge pump", supplies="Look at the supply shelf", arm="Use the claw arm", drill="Use the core drill", sonar="Listen on the hydrophone", sampler="Take a water sample" if not e.get("wc") else f"Rinsing the bottles, {e['wc']} seconds", scope="Study it under the microscope" if it and it["k"] in ("jar", "core", "vial") and not it.get("st") else "Microscope. Bring a specimen")
        for k, (x, y, z, r, _) in S.STATIONS.items():
            if k in S.FROM and not S.has(k, st.night): add(x, y, z, f"{S.STATIONS[k][4]}. It works from night {S.FROM[k]}", None, 1.65, r); continue
            if k == "sampler" and e.get("wc"): f = None
            elif k in S.CONSOLES: f = lambda k=k: self.send(dict(k="enter", s=k))
            elif k in ("breakers", "supplies"): f = lambda k=k: self.panel_open(k)
            elif k.startswith("charger"):
                if me.battery > .95: continue
                f = self.charge
            else: f = use(k)
            if k == "ascend" and e.get("asc") is not None: continue
            add(x, y, z, L.get(k, "Charge the flashlight"), f, 1.65 if k not in ("arm",) else 1.9, r)
        add(2.8, 4.6, 1.4, "Switch cameras", self.cams, 2.0, S.CONTROL); self.target = best

    def cams(self): self.view.cctv_page ^= 1; self.view.cctv_t = 0; self.st.glitch = .6; self.sfx("switch", (2.6, 4.6, 1.2), .6)
    def charge(self): self.me.charge = 3.2; self.sfx("switch", None, .5)

    # ------------------------------------------------------------------------------ news from the host
    def read_net(self):
        n = self.net
        if not n: return
        for m in n.poll():
            f = getattr(self, "ev_" + str(m.get("k")), None)
            if f: f(m)
            if self.net is not n: return
        if n.error: self.leave(True, n.error)

    def pl(self, i): return self.st.players.get(i)
    def head(self, i): p = self.pl(i); return (p.x, p.y, 1.4) if p else None

    def ev_welcome(self, m):
        s = self.st; s.me = m["id"]; s.night = m["night"]; self.fill(m); s.result = m.get("result"); s.phase = m["phase"]; self.me.reset(); self.join_t = None
        if s.phase == "night": self.me.dead = True; self.dead_t = -99; self.begin_night(); self.note("The boat is already down. You can watch until the next night.")
        elif s.phase == "descent": self.screens.descent()
        else: s.phase = "lobby"; self.screens.lobby()

    def fill(self, m):
        s = self.st; num = lambda d: {int(k): v for k, v in d.items()}
        if "items" in m: s.items = {i["i"]: i for i in m["items"]}
        if "spec" in m: s.spec = num(m["spec"])
        if "contacts" in m: s.contacts = num(m["contacts"])
        if "leaks" in m: s.leaks = num(m["leaks"])
        if "env" in m: s.env = m["env"]

    def ev_roster(self, m):
        s = self.st; ids = {q[0] for q in m["p"]}
        for i, n, a in m["p"]:
            if i not in s.players: s.players[i] = Player(i, n)
            s.players[i].name = n; s.players[i].alive = a
        for i in [i for i in s.players if i not in ids]: del s.players[i]
        s.night, s.top, s.money, s.up, s.need = m["night"], m["top"], m["money"], m["up"], m["need"]
        if s.phase in ("lobby", "result"): self.screens.refresh()

    def ev_bye(self, m): self.leave(True, str(m.get("why", "The host closed the boat."))[:200])
    def ev_note(self, m): (self.note if self.st.phase == "night" else self.screens.say)(m["t"])
    def ev_env(self, m): s = self.st; s.env = m["e"]; lk = s.env.get("lk", {}); s.leaks = {i: lk.get(str(i), v) for i, v in s.leaks.items()}
    def ev_descent(self, m): s = self.st; self.audio.stop_all(); self.view.clear(); s.wipe(); self.fill(m); s.phase = "descent"; s.night = m["night"]; s.need = m["need"]; self.close_chat(); self.me.reset(); self.kill_t = self.dead_t = None; self.screens.descent()

    def ev_night(self, m): self.fill(m); self.st.phase = "night"; self.begin_night()

    def begin_night(self): self.end_job(); self.ui.page(); self.hud.show(); self.lock(True); self.paused = False; self.fade = 0; self.st.ht = 0; self.st.mbuf.clear(); [p.buf.clear() for p in self.st.players.values()]; self.audio.only("dread", fade=.3); self.hint_t = 0.0; self.night_t = 0.0; self.exp = 1.35

    def ev_n(self, m):
        s = self.st; t = m["t"]
        if s.phase != "night": return
        if abs(t - s.ht) > .4: s.ht = t
        else: s.ht += (t - s.ht) * .08
        s.door = [float(m["d"] >> i & 1) for i in range(9)]; s.pool_to = m["po"]; s.mbuf.append((t, m["m"]))
        for i, x, y, h, p, f, hp, hide, fl, bd, it, ex in m["p"]:
            q = s.players.get(i)
            if not q: continue
            q.f, q.hp, q.hide, q.flares, q.bandages, q.item, q.lures, q.wedges = f, hp, hide, fl, bd, it, ex & 1, ex >> 1; q.buf.append((t, x, y, h, p))
            if i == s.me:
                me = self.me; me.item = it; me.held = bool(f & 8); me.tracker = me.tracker and not it and not me.held
                if not me.placed and f & 16: me.placed = True; me.x, me.y = x, y; me.h = 180.0 if y > 0 else 0.0
                me.hide = hide

    def ev_result(self, m): s = self.st; s.result = m["r"]; s.phase = "result"; self.end_job(); self.close_chat(); self.panel_close(); self.paused = False; self.lock(False); self.hud.hide(); self.audio.stop_all(); self.audio.only(); self.audio.song("win" if m["r"]["won"] else "lose", .9, 2, False); self.screens.result(); self.kill_t = self.dead_t = None

    def ev_enter(self, m):
        if m["p"] == self.st.me: self.start_job({"arm": work.Arm, "drill": work.Drill, "sonar": work.Sonar, "sampler": work.Water, "scope": work.Scope}[m["s"]](self)); self.sfx("switch", None, .6)
    def ev_exit_st(self, m): m["p"] == self.st.me and self.end_job()
    def ev_spec(self, m): self.fill(m)
    def ev_contacts(self, m): old = self.st.contacts; self.fill(m); [c.update(b=old[i]["b"]) for i, c in self.st.contacts.items() if i in old]
    def ev_arm(self, m):
        if m["p"] != self.st.me: a = m["a"]; self.view.arm = [a[0], a[1], a[2], a[3], 0]; self.st.jaw = list(S.SPECIMENS)[int(a[4]) - 1] if a[4] > 0 else 0; self.arm_busy = self.t
    def ev_item(self, m):
        it = m["it"]; new = it["i"] not in self.st.items; self.st.items[it["i"]] = it
        if m.get("by") is not None: self.sfx("pickup", None if m["by"] == self.st.me else self.head(m["by"]), .7)
        elif it["h"] == -1 and not new: self.sfx("jar" if it["k"] == "jar" else "pickup", (it["x"], it["y"], .1), .8, .85)
        elif new: self.sfx("jar", (it["x"], it["y"], .9), .8)
    def ev_itemgone(self, m): self.st.items.pop(m["i"], None)
    def ev_leak(self, m):
        i = m["i"]; p = S.LEAKS[i][:3]
        if m["s"] > 0:
            if i not in self.st.leaks: self.sfx("burst", p, 1.0, 1, 18); self.view.steam(p[0] * .95, p[1], p[2], (-p[0] * .4, 0, 0), 14)
            self.st.leaks[i] = m["s"]
        elif self.st.leaks.pop(i, None) is not None: self.sfx("patch_ok", p, .9)
    def ev_trip(self, m): r = m["r"]; self.sfx("trip", (2.7, -12.9, 1.3), 1, 1, 14); l = self.r_lamp(r); self.view.sparks(*l); self.sfx("spark", l, .8); self.view.flick[r] = 1
    def r_lamp(self, r): return min((l for l in S.LAMPS if l[3] == r), key=lambda l: (l[0] - self.me.x) ** 2 + (l[1] - self.me.y) ** 2)[:3]
    def ev_breaker(self, m): self.sfx("breaker", (2.7, -12.9, 1.3), .9)
    def ev_gen(self, m): p = (-.8, -13.4, 1); self.sfx("gen_start" if m["o"] else "gen_stop", p, 1, 1, 16); m.get("trip") and self.note("The generator shut itself down.")
    def ev_pool(self, m): self.sfx("pool_cover", (0, 11.4, .2), 1, 1, 14)
    def ev_shock(self, m): self.sfx("shock", None, .9); self.flash = .35 if self.cfg["flash"] else .08; self.shake(.35); m["hit"] and self.sfx("scream", (3.8 if random.random() < .5 else -3.8, self.me.y + 3, 1), .8, .9, 22); self.note("It let go of the hull." if m["hit"] else "Nothing was touching the hull.")
    def ev_ascend(self, m): self.sfx("ballast_blow", None, .9); self.note("Tanks blown. Stay alive for 40 seconds.")
    def ev_dead_batt(self, m): self.sfx("trip", None, .8); self.note("The battery is empty. Start the generator in the engine room.")
    def ev_filter_out(self, m): self.sfx("buzzer", (2.5, -10.8, 1.2), .8, 1, 20); self.note("The air filter is used up. New ones are on the shelf in the lab.")
    def ev_implode(self, m): self.sfx("burst", None, 1, .6); self.sfx("groan", None, 1, .7); self.shake(1); self.flash = .5 if self.cfg["flash"] else .1
    def ev_steam(self, m): x, y, z = self.r_lamp(m["r"]); self.sfx("hiss", (x, y, z), .6, 1.4); [self.view.steam(x + .4, y, z - .1, (.2, .3, -.9), 8) for _ in range(2)]
    def ev_groan(self, m): q = S.ROOMS[m["r"]]; self.sfx("groan", ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, 2.4), .9, 1, 24)
    def ev_quota(self, m): self.sfx("bell", None, .7); self.note("That is enough. Pull the ballast lever in the control room, or stay and earn more.")
    def ev_bank(self, m): self.sfx("patch_ok" if m["w"] == 0 else "switch", self.head(m["p"]), .8); self.note(f"{m['n']} stored. {m['pay']} earned.")
    def ev_took(self, m): self.sfx("pickup", self.head(m["p"]), .8)
    def ev_bought(self, m): self.sfx("bell", None, .5); self.screens.say(f"{m['who']} bought {S.SHOP[m['i']][0].lower()}.")
    def ev_heal(self, m): self.sfx("pickup", self.head(m["p"]), .8, .8); m["by"] == self.st.me and setattr(self.view.hands, "heal", 1.0)
    def ev_door(self, m):
        d = S.DOORS[m["i"]]; self.sfx("door_open" if m["o"] else "door_close", (d[0], d[1], 1.2), .9, 1, 12); w = self.st.env["w"]; h = abs(w[d[3]] - w[d[4]])
        if m["o"] and h > .15: self.sfx("splash", (d[0], d[1], .4), min(1, .4 + h * .5), .8, 18); math.hypot(d[0] - self.me.x, d[1] - self.me.y) < 3 and self.shake(min(.5, h * .4))
    def ev_flare(self, m): n = self.g.part("flare"); n.setPos(m["x"], m["y"], .03); self.st.flares.append(dict(x=m["x"], y=m["y"], t=20.0, n=n)); self.sfx("flare_start", (m["x"], m["y"], .2), .9)
    def ev_lure(self, m): p = self.head(m["p"]) or (m["x"], m["y"], 1.4); self.st.lures.append(dict(x=m["x"], y=m["y"], t=13.0, a=0.0, fx=p[0], fy=p[1])); self.sfx("pickup", p, .7, 1.4)
    def ev_luredead(self, m): self.st.lures = [f for f in self.st.lures if math.hypot(f["x"] - m["x"], f["y"] - m["y"]) > .1]; self.sfx("bash", (m["x"], m["y"], .2), .8, 1.5, 16); self.sfx("jar", (m["x"], m["y"], .2), .9, .7, 14); self.view.sparks(m["x"], m["y"], .2, 8)
    def ev_wedge(self, m): d = S.DOORS[m["i"]]; self.sfx("wrench" if m["o"] else "pickup", (d[0], d[1], .1), .8, .8, 9)
    def ev_shot(self, m):
        p = self.head(m["p"]) or self.eye; mine = m["p"] == self.st.me; self.sfx("door_break", None if mine else p, .8, 1.7, 26); self.sfx("swipe", None if mine else p, .9, 1.5, 20)
        if mine: self.shake(.5); self.view.hands.throw = .6; self.note("A hit. It is running." if m["hit"] else "Missed.")
        if m["hit"] and self.st.mon: q = self.mpos(); self.sfx("flesh", q, 1, .8, 20); self.g.emit(24, q, (0, 0, .6), .10, 1.4, (.02, .02, .025, .9), .020, 1.2, 0, 6.0)
    def ev_current(self, m): self.st.cur = [float(m["t"]), m["d"]]; self.sfx("groan", None, .8, .8); self.note(f"The current pulls to the {'right' if m['d'] > 0 else 'left'}.")
    def ev_gas(self, m): q = S.ROOMS[m["r"]]; self.sfx("hiss", ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, 1), 1, .6, 24); self.note(f"Gas in the {S.ROOM_NAMES[m['r']].lower()}. No flares in there.")
    def ev_cough(self, m): m["p"] == self.st.me and self.note("You are breathing gas. Get out.")
    def ev_blast(self, m):
        q = S.ROOMS[m["r"]]; c = ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, 1.2); d = math.hypot(c[0] - self.me.x, c[1] - self.me.y); self.sfx("ram", c, 1, 1.3, 45); self.sfx("burst", c, 1, .7, 40); self.shake(1 if d < 5 else .5); self.view.flick = [1.0] * 7; self.note(f"The gas in the {S.ROOM_NAMES[m['r']].lower()} exploded.")
        if d < 5: self.flash = .5 if self.cfg["flash"] else .1
        for _ in range(26): self.g.emit(3, (random.uniform(q[0] + .3, q[2] - .3), random.uniform(q[1] + .3, q[3] - .3), random.uniform(.2, 2)), (0, 0, 1.0), .3, 1.2, (7, 2.4, .7, 1), .05, .7, 1, -1.0)
    def ev_studied(self, m): self.sfx("patch_ok", None if m["p"] == self.st.me else self.head(m["p"]), .8); m["p"] == self.st.me and self.note("Studied. This one counts as two. Put it in the freezer.")
    def ev_sabotage(self, m): p = (m["x"], m["y"], 1.2); self.sfx("bash", p, 1, .9, 30); self.sfx("spark", p, 1, 1, 24); self.view.sparks(*p); self.note("Something broke in the engine room.")
    def ev_tap(self, m): c = S.CAMS[m["c"]]; self.sfx("knock", c[:3], .9, 1.5, 14)
    def ev_egg(self, m): self.sfx("tenant_call", (0, 24, 0), 1, .8, 30); self.st.glitch = 1.2

    def ev_say(self, m):
        r = m["room"]; where = {-1: "", -2: "dead"}.get(r, S.ROOM_NAMES[r].lower() if 0 <= r < 8 else ""); self.sfx("radio_on", None, .35, .8 if r == 7 else 1)
        if r == 7: self.sfx("whisper", None, .22)
        self.say(str(m["who"])[:16], where, str(m["text"])[:140], DIM if r == -2 else BONE)

    def ev_hurt(self, m):
        if m["p"] == self.st.me: self.hurt = min(1, self.hurt + .3 + m["d"] / 90); self.shake(.7); self.sfx("flesh", None, .9); a = math.degrees(math.atan2(-(m["x"] - self.me.x), m["y"] - self.me.y)); self.me.roll = 9 if (a - self.me.h) % 360 < 180 else -9; self.end_job()
        else: self.sfx("flesh", self.head(m["p"]), .9)
    def ev_hide(self, m): h = S.HIDES[m["i"]]; self.sfx("locker_close" if h[4] == "locker" else "slosh_loop" if 0 else "pickup", (h[0], h[1], 1), .7); self.st.locker[m["i"]] = .5; self.hide_in(m)
    def hide_in(self, m):
        if m["p"] == self.st.me: self.me.hide = m["i"]; self.me.crouch = False; self.me.lh = self.me.lp = 0; self.panel_close(); self.hide_t = self.t
    def ev_unhide(self, m):
        i = self.pl(m["p"]).hide if self.pl(m["p"]) else -1; self.sfx("locker_open", (m["x"], m["y"], 1), .7)
        if m["p"] == self.st.me: i = self.me.hide; self.me.x, self.me.y = m["x"], m["y"]; self.me.h = -S.HIDES[i][2] * 0 + S.HIDES[i][2] if i >= 0 else self.me.h; self.me.hide = -1; self.me.breath = False
        if i >= 0: self.st.locker[i] = 1.3
    def ev_died(self, m):
        p = self.pl(m["p"])
        if not p: return
        p.alive = False
        if m["p"] == self.st.me: self.end_job(); self.panel_close(); self.close_chat(); self.me.dead = True; self.me.held = False; self.dead_t = self.t; self.why = m["why"]; self.why in ("gas", "fire") and self.note("You breathed the gas for too long." if self.why == "gas" else "You were in the room when the gas exploded."); self.cam_i = min(range(7), key=lambda i: (S.CAMS[i][0] - m["x"]) ** 2 + (S.CAMS[i][1] - m["y"]) ** 2); self.sfx("bodyfall", None, .8)
        else: self.sfx("bodyfall", (m["x"], m["y"], .2), .9); self.note(f"{p.name} is dead.")

    # -- the creature
    def ev_scream(self, m): f = m.get("far"); mon = self.st.mon; p = (random.choice((-9, 9)), self.me.y + random.uniform(-12, 12), 0) if f or not mon else (mon[0], mon[1], 1.9); self.sfx("scream", p, .9 if f else 1.0, .85 if f else 1, 30 if f else 20); f or self.shake(.35 if self.near < 6 else .1)
    def ev_hiss(self, m): self.sfx("hiss", (m["x"], m["y"], 1.7), .9)
    def ev_knock(self, m):
        for i in range(m["n"]): self.taskMgr.doMethodLater(i * .42, lambda t, p=(m["x"], m["y"], 1.2): self.sfx("knock", p, 1, 1, 18) and None, "knock")
    def ev_scrape(self, m): self.sfx("scrape", (m["x"], (m["y"] + m["y2"]) / 2, 1.5), .9, 1, 18)
    def ev_porthole(self, m): self.st.port = m["i"]
    def near_note(self, x, y, reach, s):
        """Words for a sound, only for those who are close enough to know where it came from."""
        if math.hypot(x - self.me.x, y - self.me.y) < reach and not self.me.dead: self.note(s)

    def ev_window(self, m): q = S.PORTHOLES[m["i"]]; self.st.port = m["i"]; self.sfx("scrape", (q[0] * 3.5, q[1], 1.5), .9, .8, 18)
    def ev_winhit(self, m):
        q = S.PORTHOLES[m["i"]]; p = (q[0] * 3.4, q[1], q[2]); n = m["n"]; self.sfx("bash", p, 1, 1.25, 26); self.sfx("jar", p, .5 + .08 * n, .75 + .06 * n, 24); math.hypot(p[0] - self.me.x, p[1] - self.me.y) < 5 and self.shake(.18 + .03 * n)
        if n in (1, 4): self.near_note(p[0], p[1], 11, ("Something hammers on the window in the {}." if n == 1 else "The glass in the {} is about to break.").format(S.ROOM_NAMES[q[3]].lower()))
    def ev_winbreak(self, m):
        q = S.PORTHOLES[m["i"]]; p = (q[0] * 3.3, q[1], q[2]); self.sfx("burst", p, 1, .8, 34); self.sfx("jar", p, 1, .6, 30); self.sfx("jar", p, 1, 1.3, 30); self.sfx("splash", p, 1, .9, 24); self.shake(.7 if math.hypot(p[0] - self.me.x, p[1] - self.me.y) < 5 else .25); self.view.steam(p[0], p[1], p[2], (-q[0] * 1.6, 0, 0), 24)
        self.g.emit(70, p, (-q[0] * 3.2, 0, .6), .10, 1.3, (.55, .70, .70, .55), .012, 1.1, 0, 8.0, .01); self.near_note(p[0], p[1], 30, f"The window in the {S.ROOM_NAMES[q[3]].lower()} broke. Seal it, or shut the doors.")
        self.taskMgr.doMethodLater(3.2, lambda t: self.st.phase == "night" and self.sfx("door_break", p, .9, 1.25, 26) and None, "shutter")
    def ev_seep(self, m): q = S.ROOMS[m["r"]]; p = ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, .2); self.sfx("groan", p, .8, .7, 16); self.near_note(p[0], p[1], 7, f"The water in the {S.ROOM_NAMES[m['r']].lower()} turns black.")
    def ev_rise(self, m): self.sfx("pool_exit", (m["x"], m["y"], .1), .8, .75, 15)
    def ev_hatch(self, m): self.sfx("scrape", (*S.HATCH, 2.2), 1, 1.2, 24); self.near_note(*S.HATCH, 12, "The hatch in the corridor is turning.")
    def ev_hatchopen(self, m): self.sfx("door_open", (*S.HATCH, 2.2), 1, .7, 30); self.sfx("splash", (*S.HATCH, .2), .8, 1.1, 20); self.sfx("growl", (*S.HATCH, 2), .8, .9, 16); self.taskMgr.doMethodLater(3.05, lambda t: self.st.phase == "night" and self.sfx("bash", (*S.HATCH, .1), .9, .7, 18) and None, "land"); self.near_note(*S.HATCH, 12, "The hatch is open and the sea pours in. Somebody has to wind it shut.")
    def ev_hatchshut(self, m): self.sfx("door_close", (*S.HATCH, 2.2), 1, .8, 26); self.near_note(*S.HATCH, 12, "The hatch is shut.")
    def ev_driven(self, m):
        w = m["w"]; q = S.PORTHOLES[m["i"]]; p = (q[0] * 3.5, q[1], 1.5) if w == "window" else (*S.HATCH, 2.3) if w == "hatch" else (0, self.me.y, 0); self.sfx("hiss" if w != "water" else "tenant_call", p, .9 if w != "water" else .5, .8, 20)
        w != "water" and self.near_note(p[0], p[1], 7, "It let go of the window." if w == "window" else "The hatch is shut.")
    def ev_ram(self, m): self.sfx("ram", (m["x"], m["y"], 1), 1, 1, 40); self.sfx("groan", (m["x"], m["y"], 1), .8, 1, 30); self.shake(.75); self.view.flick = [1.0] * 7; [self.g.emit(5, (self.me.x + random.uniform(-1, 1), self.me.y + random.uniform(-2, 2), 2.2), (0, 0, -.2), .2, .1, (.5, .46, .4, .4), .012, 2.2, 0, 1.5, .02) for _ in range(5)]
    def ev_ventopen(self, m): v = min(S.VENTS, key=lambda v: abs(v[1] - self.me.y)); self.sfx("scrape", (v[0], v[1], 2.6), .6, 1.3)
    def ev_ventalarm(self, m): self.sfx("buzzer", (2.6, 2.4, 1.5), .9, 1, 22); self.note("Vent alarm. Something is in the ducts.")
    def ev_duct(self, m): self.sfx("claw", (m["x"], m["y"], 2.7), 1, .8, 14); self.sfx("bash", (m["x"], m["y"], 2.7), .35, 1.2, 14)
    def ev_coverbang(self, m): self.sfx("bash", (0, 11.4, .1), 1, .8, 26); self.st.coverbang = 1.0; math.hypot(self.me.x, self.me.y - 11.4) < 6 and self.shake(.2)
    def ev_coverbreak(self, m): self.sfx("door_break", (0, 11.4, .2), 1, .8, 28); self.sfx("splash", (0, 11.4, 0), 1, 1, 20)
    def ev_climb(self, m): self.sfx("splash", (0, 11.4, 0), 1, .9, 20); self.sfx("growl", (0, 11.4, .5), .8, 1, 16)
    def ev_ventarm(self, m): self.sfx("hiss", (m["x"], m["y"], 2.3), 1); self.sfx("swipe", (m["x"], m["y"], 2), 1); m["p"] == self.st.me and self.sting()
    def ev_drop(self, m): self.sfx("bash", (m["x"], m["y"], .2), .9, .7, 18); self.sfx("growl", (m["x"], m["y"], .8), .8, 1, 14)
    def ev_swipe(self, m): p = self.mpos(); self.taskMgr.doMethodLater(.30, lambda t: self.sfx("swipe", p, 1) and None, "sw"); self.sfx("growl", p, .9)
    def ev_grab(self, m):
        self.sfx("growl", self.mpos(), 1); self.near < 4 and self.sting()
        if m["p"] == self.st.me: self.end_job(); self.panel_close(); self.me.held = True; self.job = work.Struggle(self, m["need"])
        else: self.note(f"It has {self.pl(m['p']).name if self.pl(m['p']) else 'someone'}. Shine your light on it.")
    def ev_free(self, m):
        if m["p"] == self.st.me: self.me.held = False; isinstance(self.job, work.Struggle) and self.end_job()
    def ev_kill(self, m):
        self.sfx("scream", (m["x"], m["y"], 1.8), 1, .9)
        if m["p"] == self.st.me: self.kill_t = self.t; self.sting(); self.taskMgr.doMethodLater(1.5, lambda t: (self.sfx("kill", None, 1), self.shake(1), setattr(self, "hurt", 1.0)) and None, "bite")
        else: self.taskMgr.doMethodLater(1.5, lambda t, p=(m["x"], m["y"], 1.5): self.sfx("kill", p, 1, 1, 14) and None, "bite")
    def ev_bash(self, m): d = S.DOORS[m["d"]]; self.sfx(f"bash{m['n']}", (d[0], d[1], 1.4), 1, 1, 24); self.view.kick[m["d"]] = 1.0; math.hypot(d[0] - self.me.x, d[1] - self.me.y) < 5 and self.shake(.22)
    def ev_doorbreak(self, m): d = S.DOORS[m["d"]]; self.sfx("door_break", (d[0], d[1], 1.3), 1, 1, 26); self.view.kick[m["d"]] = 1.0; self.view.sparks(d[0], d[1], 1.2, 12)
    def ev_sniff(self, m): self.sfx("hiss", (m["x"], m["y"], 1.7), .7, .7)
    def ev_lockeropen(self, m): h = S.HIDES[m["i"]]; self.sfx("door_break", (h[0], h[1], 1.2), 1, 1.3); self.st.locker[m["i"]] = 2.4; m["p"] == self.st.me and self.sting()
    def ev_drip(self, m): self.sfx("drip", (m["x"], m["y"], .1), .9, 1, 9)
    def ev_pounce(self, m): self.sfx("scream", (m["x"], m["y"], 1.5), 1); m["p"] == self.st.me and self.sting()
    def ev_exit(self, m): self.sfx("pool_exit" if m["w"] == "pool" else "claw", (m["x"], m["y"], 0 if m["w"] == "pool" else 2.6), 1, 1, 18)
    def ev_gone(self, m): self.sfx("tenant_call", (random.choice((-10, 10)), self.me.y, -2), .6, .9, 26)
    def ev_armattack(self, m):
        self.sfx("bash", (0, 17, 1), 1, .7, 26); self.sfx("tenant_call", (0, 19, 0), 1, 1, 24); self.st.glitch = 1.6
        if isinstance(self.job, work.Arm): self.armscare = self.t; self.sting(); self.shake(.8); self.taskMgr.doMethodLater(1.1, lambda t: self.leave_job(), "armout")
    def mpos(self): m = self.st.mon; return (m[0], m[1], 1.7) if m else (self.me.x, self.me.y, 1.7)
    def sting(self): self.t - self.seen_t > 6 and self.sfx("stinger", None, .9); self.seen_t = self.t

    # -- footsteps of others
    def crew_step(self, p, pos):
        if p.hide >= 0 or not p.f & 16: return
        q = (pos.x, pos.y, .05); wet = self.st.env["w"][min(6, S.room_at(p.x, p.y))] > .05; k = math.hypot(self.view.crew[p.id].vx, self.view.crew[p.id].vy) if p.id in self.view.crew else 1; self.sfx("wade" if wet else "run" if k > 2.7 else "step", q, .20 if p.f & 1 else .55 if k < 2.7 else .85, 1, 9)
    def ten_step(self, key, pos):
        m = self.st.mon; mode = m[4] if m else 0; fast = mode in (M.CHASE, M.FLEE)
        if key[0] == "f": self.sfx("mstep", tuple(pos), .95 if fast else .6, 1.15 if fast else 1, 15); self.near < 4 and self.shake(.06 if fast else .03, True)
        elif key[0] in "hw": self.sfx("claw", tuple(pos), .7 if fast else .35, 1, 12)

    # ------------------------------------------------------------------------------ one frame
    def tick(self, task):
        dt = min(.1, globalClock.getDt()); self.step(dt); return task.cont

    def step(self, dt):
        self.t += dt; self.read_net()
        if self.host and self.host.error: self.leave(True, "The game on the host stopped with an error. Details are in the black window.")
        if self.net and self.st.me is None and getattr(self, "join_t", None) and time.monotonic() - self.join_t > 9: self.leave(True, "No answer from that address.")
        self.g.resized(); self.ui.update(dt); s = self.st
        if self.chat: self.chat.update(dt, 9, 9, False)
        post = dict(gamma=.72 + .56 * self.cfg["bright"], fade=1.0); self.eye = (self.me.x, self.me.y, self.me.eye)
        if s.phase == "night": self.night(dt, post)
        else: self.screens.scene(dt, post)
        self.screens.update(dt); st = self.st; self.flash = max(0, self.flash - dt * 1.8); post["flash"] = self.flash
        self.g.frame(dt, self.view.door, getattr(self.view, "fl", [0] * 7), post, post.get("all", False))

    def interpolate(self, dt):
        s = self.st; s.ht += dt; rt = s.ht - .11; s.pool = smooth(s.pool, getattr(s, "pool_to", 0), 12, dt); s.glitch = max(0, s.glitch - dt); s.tunnel = max(0, s.tunnel - dt * 3)
        for p in s.players.values():
            b = p.buf
            if not b: continue
            a = c = b[-1]
            for i in range(len(b) - 1, 0, -1):
                if b[i - 1][0] <= rt <= b[i][0]: a, c = b[i - 1], b[i]; break
            else:
                if rt < b[0][0]: a = c = b[0]
            k = 0 if a is c else (rt - a[0]) / max(1e-4, c[0] - a[0]); k = 1 if abs(a[1] - c[1]) + abs(a[2] - c[2]) > 1.2 else k; p.x = a[1] + (c[1] - a[1]) * k; p.y = a[2] + (c[2] - a[2]) * k; p.h = a[3] + ((c[3] - a[3] + 180) % 360 - 180) * k; p.p = a[4] + (c[4] - a[4]) * k
        b = s.mbuf
        if b:
            a = c = b[-1]
            for i in range(len(b) - 1, 0, -1):
                if b[i - 1][0] <= rt <= b[i][0]: a, c = b[i - 1], b[i]; break
            k = 0 if a is c else (rt - a[0]) / max(1e-4, c[0] - a[0]); m, n = a[1], c[1]; l = list(m); jump = abs(m[0] - n[0]) + abs(m[1] - n[1]) > 1.5 or M.HIDDEN in (m[4], n[4])
            if not jump: l[0:3] = [m[i] + (n[i] - m[i]) * k for i in range(3)]; l[3] = m[3] + ((n[3] - m[3] + 180) % 360 - 180) * k
            l[5] = m[5] + (rt - a[0]); s.mon = l

    def spectating(self): return self.me.dead and self.dead_t is not None and self.t - self.dead_t > (5.2 if self.kill_t else 3.4)

    def look(self, sx=1.0):
        """Mouse movement since the last frame, in degrees."""
        if not self.locked or self.paused or self.offscreen: return 0.0, 0.0
        self.hold_mouse()
        w = self.win; p = w.getPointer(0); cx, cy = w.getXSize() // 2, w.getYSize() // 2; dx, dy = p.getX() - cx, p.getY() - cy
        if dx or dy: w.movePointer(0, cx, cy)
        k = .028 + .20 * self.cfg["sens"] ** 2; return -dx * k * sx, (dy if self.cfg["invert"] else -dy) * k * sx

    def night(self, dt, post):
        s, me, e = self.st, self.me, self.st.env; self.night_t += dt; self.interpolate(dt); p = s.players.get(s.me); hp = p.hp if p else 100; self.fade = min(1, self.fade + dt * .7); mon = s.mon; vis = mon and mon[4] != M.HIDDEN; self.near = math.hypot(mon[0] - me.x, mon[1] - me.y) if vis else 99.0; room = min(6, S.room_at(me.x, me.y)); self.hurt = max(0, self.hurt - dt * .45); self.trauma = max(0, self.trauma - dt * 1.3); depth = getattr(self.view, "fl", [0] * 7)[room]
        for q in s.players.values(): q.alive = bool(q.f & 16) if q.buf else q.alive
        dx, dy = self.look(); free = self.free() and me.hide < 0 and not self.job; s.cur[0] = max(0.0, s.cur[0] - dt); gas = room in e.get("gas", []) and not me.dead; self.g.haze = smooth(self.g.haze, .13 if gas else .045 if self.sub else .019, 9 if self.sub or self.g.haze < .05 else 2, dt)
        for f in s.lures: f["t"] -= dt; f["a"] = min(1.0, f["a"] + dt / .55)
        s.lures = [f for f in s.lures if f["t"] > 0]; self.track(dt, mon if vis else None)
        # ---- moving
        fx = fy = 0.0
        if free: fx = self.held_key("d") - self.held_key("a"); fy = self.held_key("w") - self.held_key("s")
        n = math.hypot(fx, fy); me.runs = bool(free and n and fy > 0 and self.held_key("shift") and me.stam > .02 and me.pant <= 0)
        if me.runs: me.crouch = False
        sp = (3.7 if me.runs else 1.15 if me.crouch else 2.25) * (1 - .45 * clamp(depth / 1.0)) * (.86 if hp < 40 else 1) * (.9 if me.item else 1); h = math.radians(me.h); c, q = math.cos(h), math.sin(h); wx, wy = ((fx * c - fy * q) / n * sp, (fx * q + fy * c) / n * sp) if n else (0, 0); me.vx = smooth(me.vx, wx, 11, dt); me.vy = smooth(me.vy, wy, 11, dt); me.stam = clamp(me.stam + (-dt / 6.5 if me.runs else dt / 9)); me.run = smooth(me.run, float(me.runs), 7, dt)
        if me.runs and me.stam <= .02: me.pant = 2.5
        me.pant = max(0, me.pant - dt)
        if me.placed and not me.dead and me.hide < 0:
            ox, oy = me.x, me.y; tx, ty = S.stream(me.x, me.y, self.view.fl, self.view.door) if not me.using and not me.held and hasattr(self.view, "fl") else (0, 0); me.tow = (smooth(me.tow[0], tx, 5, dt), smooth(me.tow[1], ty, 5, dt))
            me.x, me.y = S.collide(me.x + (me.vx + me.tow[0]) * dt, me.y + (me.vy + me.tow[1]) * dt, .27, self.view.door, s.pool > .5); v = min(math.hypot(me.vx, me.vy), math.hypot(me.x - ox, me.y - oy) / max(dt, 1e-4)); d = v * dt; me.stride += d; L = 1.12 if me.runs else .58 if me.crouch else .78; me.bob += d / L * 2 * math.pi
            if me.stride > L: me.stride = 0; self.sfx("wade" if depth > .05 else "run" if me.runs else "step", None, .22 if me.crouch else .42 if not me.runs else .62, 1); me.dip = .5 if me.runs else .25; depth > .05 and self.g.emit(10, (me.x, me.y, depth), (0, 0, 1.0), .12, .5, (.5, .6, .6, .5), .008, .6, 0, 9)
        else: me.vx = me.vy = 0; me.tow = (0.0, 0.0)
        if not self.job and not me.held: me.h += dx; me.p = clamp(me.p + dy, -84, 84)
        elif me.held and mon: a = math.degrees(math.atan2(-(mon[0] - me.x), mon[1] - me.y)); me.h += ((a - me.h + 180) % 360 - 180) * min(1, dt * 9); me.p = smooth(me.p, 24, 6, dt)
        me.dip = max(0, me.dip - dt * 1.8)
        # ---- hiding and breath
        if me.hide >= 0 and not me.dead:
            me.lh = clamp(me.lh + dx, -38, 38); me.lp = clamp(me.lp + dy, -16, 16); me.gasp = max(0, me.gasp - dt); me.breath = bool(self.held_key("space") and me.gasp <= 0 and me.air > 0); me.air = clamp(me.air + (-dt / 9 if me.breath else dt / 7))
            if me.breath and me.air <= 0: me.gasp = 2.5; self.sfx("pant", None, .8) if "pant" in self.audio.groups else None
        else: me.breath = False; me.air = 1.0
        # ---- flashlight
        if me.charge > 0: me.charge -= dt; me.battery = min(1, me.battery + dt / 3); self.audio.loop("charge", "charge_loop", None, .35); me.charge = 0 if math.hypot(me.vx, me.vy) > .6 or me.battery >= 1 else me.charge
        kc = self.kill_t is not None and self.t - self.kill_t < 2.7; on = (me.torch or kc) and me.battery > 0 and (not me.dead or kc) and me.hide < 0 and not isinstance(self.job, work.Arm)
        if on: me.battery = max(0, me.battery - dt / (230 * (1 + .4 * s.up.get("battery", 0))))
        fl = 1.0 if on else 0.0
        if on and me.battery < .15: fl *= .45 + .35 * (math.sin(self.t * 23) * math.sin(self.t * 7.1) > -.3)
        if on and not kc and self.near < 5.5 and mon[4] not in M.SEA and random.random() < .16: fl *= random.uniform(.15, .8)
        me.light = smooth(me.light, fl, 32, dt); rt = math.radians(me.p + 1.5 * math.sin(self.t * .8) * .3); hh = math.radians(me.h); me.beam = me.beam + (V(-math.sin(hh) * math.cos(rt), math.cos(hh) * math.cos(rt), math.sin(rt)) - me.beam) * (1 - math.exp(-16 * dt)); me.beam.normalize()
        # ---- telling the host
        self.send_t -= dt
        if self.send_t <= 0 and me.placed and not me.dead: self.send_t = 1 / 30; self.net and self.net.state(dict(k="s", x=round(me.x, 3), y=round(me.y, 3), h=round(me.h % 360, 1), p=round(me.p, 1), f=me.crouch | (on and me.light > .1) << 1 | me.breath << 2 | me.runs << 3))
        if self.job: self.job.update(dt); self.job and self.job.over and self.end_job()
        if self.panel: self.panel_update()
        self.camera_night(dt, post, mon, vis); me.hands = not me.dead and me.hide < 0 and not isinstance(self.job, work.Arm) and post.get("cctv", 0) == 0; s.arm_light = isinstance(self.job, work.Arm)
        self.view.update(dt, s, me, LMatrix4f(self.cam.getMat(self.render)))
        # ---- how afraid you are
        sees = vis and self.near < 13 and S.sees(self.eye[0], self.eye[1], mon[0], mon[1], self.view.door) and mon[4] not in M.SEA; front = False
        if sees: a = math.degrees(math.atan2(-(mon[0] - me.x), mon[1] - me.y)); front = abs((a - me.h + 180) % 360 - 180) < 45
        tg = 0.0
        if vis and mon[4] not in M.SEA: tg = clamp(1.15 - self.near / 9) * (1 if sees else .45)
        if vis and mon[4] in (M.CHASE, M.SWIPE, M.GRAB) and mon[7] == s.me: tg = max(tg, .75)
        self.fear = smooth(self.fear, tg if not me.dead else 0, 3 if tg > self.fear else .7, dt)
        if front and self.near < 9 and not me.dead: self.sting()
        post.update(fear=self.fear, hurt=clamp(max(self.hurt, (45 - hp) / 60 if hp < 45 and not me.dead else 0)), air=clamp((24 - e.get("o2", 100)) / 24) if not me.dead else 0, glitch=max(post.get("glitch", 0), s.tunnel * .5)); post["fade"] = min(post.get("fade", 1), self.fade)
        lit = self.view.level[room]; self.exp = smooth(self.exp, 1.30 if lit > .5 else 1.75, .8, dt); post.setdefault("exposure", self.exp); self.sounds(dt, room, mon, vis, sees, depth); self.hud_update(dt, p, hp, room)

    def track(self, dt, mon):
        """The motion tracker: every beep shows what has moved nearby."""
        me, s = self.me, self.st
        for q in s.ping: q[3] -= dt / 1.5
        s.ping = [q for q in s.ping if q[3] > 0]
        if not me.tracker or me.dead or me.hide >= 0: return
        me.beep -= dt
        if me.beep > 0: return
        me.beep = 1.3; h = math.radians(me.h); see = []
        if mon and mon[4] not in M.SEA and (mon[6] > .15 or mon[4] in (M.CLIMB, M.DROP, M.SWIPE, M.CHASE, M.BASH, M.SEARCH, M.THROUGH, M.RISE, M.LOWER)): see.append((mon[0], mon[1], 1))
        see += [(p.x, p.y, 0) for p in s.players.values() if p.id != s.me and p.alive and p.hide < 0 and len(p.buf) > 1 and math.hypot(p.buf[-1][1] - p.buf[0][1], p.buf[-1][2] - p.buf[0][2]) > .06]; close = 99
        for x, y, k in see:
            dx, dy = x - me.x, y - me.y; d = math.hypot(dx, dy)
            if d < 14: s.ping.append([(dx * math.cos(h) + dy * math.sin(h)) / 14, (-dx * math.sin(h) + dy * math.cos(h)) / 14, k, 1.0]); close = min(close, d) if k else close
        self.sfx("contact" if close < 99 else "click", None, .55 if close < 99 else .25, 1.9 - close * .05 if close < 99 else 1.8); self.send(dict(k="beep"))

    def camera_night(self, dt, post, mon, vis):
        s, me = self.st, self.me; t = self.t; room = min(6, S.room_at(me.x, me.y)); wl = getattr(self.view, "fl", [0] * 7)[room]; me.eye = smooth(me.eye, 1.02 if me.crouch and wl < S.SWIM else 1.62 + self.view.afloat(me.x, me.y) if wl else 1.62, 9, dt); me.roll = smooth(me.roll, 0, 4, dt); fov = self.fov + 5 * me.run; amp = self.trauma ** 2 * (1 if self.cfg["shake"] else .25); sh = [amp * math.sin(t * f + o) for f, o in ((37, 0), (43, 2), (31, 4))]; self.g.nv = 0.0; q = None
        if me.dead and self.spectating():
            x, y, z, h, p, r = S.CAMS[self.cam_i]; q = (x, y, z, h + 7 * math.sin(t * .23), p, 0); post.update(cctv=1, exposure=1.55, glitch=.0 + s.glitch * .5 + (.5 if vis and math.hypot(mon[0] - x, mon[1] - y) < 5 and random.random() < .06 else 0), noise=.25, room=r); fov = 82; self.g.nv = .30
        elif me.dead:
            d = t - self.dead_t; me.beam = V(self.render.getRelativeVector(self.cam, V(0, 1, 0)))
            if self.kill_t is not None and vis:                       # it picks you up and opens its head
                k = t - self.kill_t; T = self.view.ten; w = T.world("head", V(0, .78 - .30 * rig.ease((k - 1.45) / .16), .02)); a = T.world("head", V(0, .1, .04)); o = V(*self.eye) if d < .05 else V(self.cam.getPos(self.render)); w = o + (V(w) - o) * min(1, dt * (5 if k < .8 else 14)); self.cam.setPos(self.render, w.x, w.y, w.z); self.cam.lookAt(self.render, a.x, a.y, a.z); h, p, r = self.cam.getHpr(self.render); q = (w.x, w.y, w.z, h, p + sh[1] * 3, 5 * math.sin(t * 9) * (k < 1.5) + sh[0] * 6); post["fade"] = 1 - rig.ease((k - 1.9) / .7); fov = 74
            elif self.kill_t is not None: post["fade"] = 0
            else: k = rig.ease(d / .9); q = (me.x, me.y, 1.62 - 1.42 * k, me.h, me.p * (1 - k) + 8 * k, 68 * k); post["fade"] = 1 - rig.ease((d - 1.6) / 1.5)
        elif isinstance(self.job, work.Arm):
            v = self.view.arm_v; q = (v[0] + .85, v[1] - 1.75 + sh[0] * .2, max(v[2] + .55, -1.55), 0, 0, sh[1] * 5); dx, dy, dz = v[0] - q[0], v[1] - q[1], v[2] - .30 - q[2]; h = math.degrees(math.atan2(-dx, dy)); p = math.degrees(math.atan2(dz, math.hypot(dx, dy))); q = (q[0], q[1], q[2], h, p, q[5]); post.update(cctv=.6, exposure=1.7, noise=.08, vol=.5, glitch=s.glitch * .7, under=1, room=7, all=True); fov = 62
        elif isinstance(self.job, (work.Sonar, work.Drill, work.Water, work.Scope)):
            tx = {work.Sonar: (-1.80, 3.74, 1.30, 90, -10), work.Water: (-2.05, 12.62, 1.50, 90, -24), work.Scope: (2.25, -6.95, 1.50, -90, -34)}.get(type(self.job), (1.85, 9.55, 1.55, -34 + 95, -30)); k = rig.ease(self.job.t / .5); me.h += ((tx[3] - me.h + 180) % 360 - 180) * min(1, dt * 7); me.p = smooth(me.p, tx[4], 7, dt); q = (rig.lerp(me.x, tx[0], k), rig.lerp(me.y, tx[1], k), rig.lerp(me.eye, tx[2], k), me.h + sh[0] * 2, me.p + sh[1] * 2, sh[2] * 2); fov = 64 if isinstance(self.job, work.Sonar) else self.fov
        elif me.hide >= 0:
            x, y, f, _, k = S.HIDES[me.hide]; a = math.radians(f); o = .34
            if k == "locker":                                         # the eyes are in front of the neck, so turning your head moves them along the slats
                n = self.view.lockers[me.hide][0]; o = abs(n.getX() - x) - .34; b = math.radians(f + me.lh); q = (x - math.sin(a) * o - math.sin(b) * .08, y + math.cos(a) * o + math.cos(b) * .08, 1.46 + .08 * math.sin(math.radians(me.lp)) + (0 if me.breath else .005 * math.sin(t * 1.7)), f + me.lh, me.lp, .4 * math.sin(t * 1.4))
            else: q = (x - math.sin(a) * o, y + math.cos(a) * o, .30, f + me.lh, me.lp, .4 * math.sin(t * 1.4))
            post["room"] = S.room_at(*S.HIDES[me.hide][3]); fov = 66
        if q is None: b = me.bob; k = min(1, math.hypot(me.vx, me.vy) / 2) * (1 + .5 * me.run); r = math.radians(me.h); side = math.sin(b * .5) * .022 * k; st = (me.vx * math.cos(r) + me.vy * math.sin(r)); q = (me.x + math.cos(r) * side, me.y + math.sin(r) * side, me.eye - abs(math.sin(b * .5)) * .045 * k + .022 * k - .05 * me.dip * me.run + .004 * math.sin(t * 1.6), me.h + sh[0] * 3, me.p + sh[1] * 3 + .35 * math.sin(b) * k + .15 * math.sin(t * 1.3), me.roll + st * .45 + sh[2] * 4 + .35 * math.sin(b * .5) * k)
        if abs(self.current()) > .01 and not me.dead: q = q[:5] + (q[5] + 2.2 * self.current() + .5 * abs(self.current()) * math.sin(t * 2.3),)
        self.sub = not me.dead and not isinstance(self.job, work.Arm) and q[2] < wl - .01                    # the eyes are under water
        if self.sub: post.update(under=2, exposure=1.0); q = q[:5] + (q[5] + 1.6 * math.sin(t * .9),)
        self.cam.setPosHpr(self.render, *q); self.eye = q[:3]; self.camLens.setFov(2 * math.degrees(math.atan(math.tan(math.radians(fov / 2)) * min(1.0, 1.0)))) if abs(self.camLens.getHfov() - fov) > .02 else None; self.view.inside(-1 if me.dead else me.hide)

    def sounds(self, dt, room, mon, vis, sees, depth):
        A, s, e, me = self.audio, self.st, self.st.env, self.me; L = A.loop; arm = isinstance(self.job, work.Arm); ear, hd, rm = self.eye, me.h, room
        if arm: rm = 7
        if self.spectating(): c = S.CAMS[self.cam_i]; ear, hd, rm = c[:3], self.cam.getH(self.render), c[5]
        A.duck = 1.0 if self.fade > .9 else self.fade; pw = lambda r: self.view.level[r]
        L("amb", "amb_loop", None, .34); L("hum", "hum_loop", None, .10 * pw(min(6, rm)))
        if arm: L("under", "under_loop", None, .6)
        L("bay", "bay_loop", (0, 11.4, 0), .30 + .45 * s.pool, 1, 9); L("bub", "bubble_loop", (0, 11.4, -.3), .5 * s.pool, 1, 7)
        if e.get("g"): L("gen", "gen_loop", (-.85, -13.4, .8), 1.0, .92 + .10 * clamp(e.get("ht", 0) / 100), 15)
        if e.get("sc"):
            L("scrub", "pump_loop", (2.7, -10.8, 1), .40 * pw(S.ENGINE), 1.2, 6)
            for i, v in enumerate(S.VENTS): abs(v[1] - ear[1]) < 9 and L(f"v{i}", "vent_loop", (v[0], v[1], 2.4), .22 * pw(v[2]), 1, 5)
        if e.get("pu"): L("pump", "pump_loop", (-2.8, -16.2, .5), .8, .8, 9)
        for i, l in enumerate(S.LAMPS): abs(l[1] - ear[1]) < 5 and pw(l[3]) > .2 and L(f"l{i}", "lamp_loop", l[:3], .16, 1, 3)
        for i, k in s.leaks.items(): L(f"k{i}", "leak_loop", S.LEAKS[i][:3], min(1, .45 + .4 * k), 1 if i < S.CRACKS else .7, 8 if i < S.CRACKS else 15)
        if self.sub and not me.dead: L("under", "under_loop", None, .7)
        w = sum(e.get("w", [0])); w > .15 and L("fl", "flood_loop", (me.x, me.y - 1, 0), min(.6, w * .5), 1, 6)
        for i, f in enumerate(s.flares): L(f"f{i}", "flare_loop", (f["x"], f["y"], .2), .8, 1, 7)
        for i, f in enumerate(s.lures): L(f"r{i}", "bell_loop", (f["x"], f["y"], .2), .85 if f["a"] >= 1 else 0, 1.55, 24)
        if abs(self.current()) > .02: L("cur", "under_loop", None, .55 * abs(self.current())); L("cur2", "flood_loop", (4, me.y, 1), .5 * abs(self.current()), .7, 12)
        if e.get("hw") and not e.get("ho"): L("hatch", "servo_loop", (*S.HATCH, 2.2), min(1, .35 + abs(self.view.wd) * 6), .55 + .5 * e["hw"], 20)
        if e.get("ho"): k = .35 + .65 * e["ho"]; L("pour", "flood_loop", (*S.HATCH, 1.2), k, .72, 30); L("pour2", "leak_loop", (*S.HATCH, 2.1), .8 * k, .5, 18)
        for i, q in self.view.rush.items(): q > .03 and L(f"d{i}", "flood_loop", (*S.DOORS[i][:2], .5), min(1, .25 + q * .5), .85, 14)
        if e.get("blk", -1) >= 0: q = S.ROOMS[e["blk"]]; L("blk", "bubble_loop", ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, .1), 1, .55, 12)
        for r in e.get("gas", []): q = S.ROOMS[r]; L(f"g{r}", "leak_loop", ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, .3), .45, .55, 9)
        if rm in e.get("gas", []) and not me.dead: L("gasp", "pant_loop", None, .45, .85)
        b = e.get("busy", {}); "sampler" in b and b["sampler"] != s.me and L("wat2", "bubble_loop", (-2.9, 12.6, 1), .6, 1.1, 6); "drill" in b and b["drill"] != s.me and L("drill", "drill_loop", (0, 11.4, .5), .8, 1, 16); "sonar" in b and b["sonar"] != s.me and L("tape", "tape_loop", (-2.6, 4.4, .9), .5, 1, 5); "arm" in b and b["arm"] != s.me and L("servo2", "servo_loop", (0, 17.4, 1.5), .4, 1, 7)
        if e.get("asc") is not None: L("bell", "bell_loop", (0, 0, 2), .45, 1, 20); L("bal", "ballast_loop", None, .4)
        if e.get("hu", 100) < 25 or e.get("o2", 100) < 15: L("alarm", "alarm_loop", (1.3, 4.3, 2), .55, 1, 20)
        if vis: L("breath", "breath_loop", (mon[0], mon[1], 1.9 if mon[2] > -.5 else .3), .95 if mon[4] not in M.SEA else .35, 1.0 + .25 * (mon[4] == M.CHASE), 6.5)
        if me.stam < .45 and not me.dead: L("pant", "pant_loop", None, .55 * (1 - me.stam / .45) + .1)
        hb = 0 if me.dead else max(self.fear, .55 * (me.hide >= 0 and self.near < 8), clamp((40 - (s.players[s.me].hp if s.me in s.players else 100)) / 40)); self.hum += dt * (.95 + 1.15 * hb)
        if self.hum > 1: self.hum = 0; hb > .18 and self.sfx("heart1", None, .75 * hb, 1)
        chase = vis and mon[4] in (M.CHASE, M.SWIPE, M.GRAB, M.BASH, M.KILL) and (mon[7] == s.me or self.near < 9) and not self.spectating(); A.song("dread", .55 if not chase else .15, .25); A.song("near", clamp(1.25 - self.near / 10) * .8 if vis and not chase and mon[4] not in M.SEA else 0, .45); A.song("chase", .85 if chase else 0, 1.6 if chase else .35); A.update(dt, ear, hd, rm, self.view.door, .85 if self.kill_t and me.dead and self.t - self.kill_t > 1.7 and not self.spectating() else 0)

    # ------------------------------------------------------------------------------ head-up display
    def make_hud(self):
        self.hud = self.ui.top.attachNewNode("hud"); self.talk = self.ui.top.attachNewNode("talk"); u, H = self.ui, self.hud; self.notes = []; self.lines = []; self.tags = {}; L = lambda *a: Label(u, *a, strip=True); y = 1.0
        self.dot = Rect(u, -.0025, -.0025, .0025, .0025, (.87, .84, .76, .55), H); self.prompt = L("", 0, -.22, .052, BONE, "text", CENTER, H); self.clock = L("", 0, .90, .060, BONE, "bold", LEFT, H); self.goal = L("", 0, .83, .046, BONE, "text", LEFT, H); self.warn = L("", 0, .90, .046, RED, "text", RIGHT, H, 1.0); self.carry = L("", 0, -.92, .046, BONE, "text", RIGHT, H); self.torchl = L("", 0, -.85, .046, BONE, "text", RIGHT, H); self.stamb = Rect(u, 0, 0, 0, 0, (.87, .84, .76, .6), H); self.watch = L("", 0, -.86, .046, BONE, "text", CENTER, H); self.camn = L("", 0, .82, .060, BONE, "bold", CENTER, H); H.hide()

    def objective(self):
        """What to do next, in one line."""
        e, me = self.st.env, self.me; it = self.st.items.get(me.item); got, need = e["got"], e["need"]
        if e.get("asc") is not None: return f"Going up. Stay alive for {math.ceil(e['asc'])} more seconds"
        if it and it["k"] != "harpoon": return dict(vial="Take the bottle to the freezer in the lab", jar="Take the specimen to the freezer in the lab", core="Take the core to the freezer in the lab", tape="Take the tape to the archive in the lab", filter="Fit the filter to the scrubber in the engine room")[it["k"]]
        a = max(0, need[0] - got[0]); b = max(0, need[1] - got[1])
        if a and b: return f"Collect {a} more specimen{'s' * (a > 1)} in the sampling bay and {b} recording{'s' * (b > 1)} in the listening room"
        if a: return f"Collect {a} more specimen{'s' * (a > 1)} with the claw arm or the drill in the sampling bay"
        if b: return f"Make {b} more recording{'s' * (b > 1)} on the hydrophone in the listening room"
        return "Pull the ballast lever in the control room when you want to leave"

    def name_tags(self, dt):
        """The names above the others, only for those you could see from here."""
        st = self.st; cam = self.cam.getPos(self.render); spec = self.spectating(); ar = self.getAspectRatio(); far = 19 if spec else 13; on = not isinstance(self.job, work.Arm) and (spec or not self.me.dead)
        for i in [i for i in self.tags if i not in st.players]: self.tags.pop(i)[0].remove()
        for p in st.players.values():
            b = self.view.crew.get(p.id)
            if p.id == st.me or b is None: continue
            t = self.tags.get(p.id)
            if t is None: t = self.tags[p.id] = [Label(self.ui, p.name, 0, 0, .054, INKS[p.id % 6], "bold", CENTER, self.hud, strip=True), 0.0]
            q = b.world("head", V(0, 0, .27)); d = (q - cam).length(); at = Point2(); see = on and p.alive and p.hide < 0 and d < far and self.camLens.project(self.cam.getRelativePoint(self.render, Point3(q)), at) and S.sees(cam.x, cam.y, p.x, p.y, self.view.door)
            t[1] = smooth(t[1], 1.0 if see else 0.0, 14, dt); t[0].alpha(t[1] if d < far - 3 else t[1] * clamp((far - d) / 3))
            if see:
                x, y = at.x / 2, at.y / 2
                if spec:                                                  # the picture of a security camera is bent, so bend the place too
                    u, v = x, y
                    for _ in range(4): k = .93 + (x * x + y * y) * .26; x, y = u / k, v / k
                k = .054 * clamp(4.5 / max(d, .1), .76, 1.0); t[0].np.setScale(k); t[0].np.setPos(x * 2 * ar, 0, min(.93, y * 2))

    def hud_update(self, dt, p, hp, room):
        (self.hud.hide if self.paused else self.hud.show)()
        self.name_tags(dt)
        s, me, e = self.st, self.me, self.st.env; ar = self.getAspectRatio(); x = -ar + .08; spec = self.spectating(); live = not me.dead
        self.clock.np.setX(x); self.goal.np.setX(x); self.warn.np.setX(-x); self.carry.np.setX(-x); self.torchl.np.setX(-x); self.clock.set(S.clock(e.get("t", 0))); self.goal.set(self.objective() if live else "")
        w = []; pc = 100 * e.get("b", 0) / max(1, e.get("cap", 100))
        if pc < 25: w.append("Ship battery is empty" if pc <= 0 else f"Ship battery {pc:.0f}%")
        if e.get("o2", 100) < 45: w.append(f"Air {e['o2']:.0f}%")
        if e.get("hu", 100) < 55: w.append(f"Hull {e['hu']:.0f}%")
        e.get("gas") and w.append("Gas: " + ", ".join(S.ROOM_NAMES[i].lower() for i in e["gas"]))
        off = [S.ROOM_NAMES[i].lower() for i, v in enumerate(e.get("br", [])) if not v]; off and w.append("No power: " + ", ".join(off)); wet = [S.ROOM_NAMES[l[3]].lower() for i, l in enumerate(S.LEAKS) if i in s.leaks and i < S.CRACKS]; wet and w.append("Leak: " + ", ".join(dict.fromkeys(wet))); gone = [S.ROOM_NAMES[S.LEAKS[i][3]].lower() for i in s.leaks if i >= S.CRACKS]; gone and w.append("Broken window: " + ", ".join(dict.fromkeys(gone))); e.get("ho") and w.append("The hatch in the corridor is open"); self.warn.set("\n".join(w))
        busy = self.job or self.panel or me.held or me.hide >= 0 or not live; self.target = None
        if self.free() and not busy: self.scan()
        pr = ""
        if self.target: pr = ("E   " if self.target[2] and not self.target[1].startswith("Your hands") else "") + self.target[1]
        elif me.charge > 0: pr = f"Charging {me.battery * 100:.0f}%"
        elif live and me.hide >= 0: pr = "You have to breathe" if me.gasp > 0 else "Holding your breath" if me.breath else "Hold Space to hold your breath. E to get out"
        self.prompt.set(pr); self.prompt.np.setZ(-.80 if me.hide >= 0 else -.22); (self.dot.np.show if live and not busy else self.dot.np.hide)()
        q = []
        if p and live:
            if p.flares: q.append(f"{p.flares} flare{'s' * (p.flares > 1)}")
            if p.bandages: q.append("1 bandage")
            if p.lures: q.append("1 noise maker")
            if p.wedges: q.append(f"{p.wedges} wedge{'s' * (p.wedges > 1)}")
            if self.armed(): q = [("Click to shoot" if self.armed()["s"] else "Empty harpoon gun") + (". " + ", ".join(q) if q else "")]
        self.carry.set(", ".join(q)); self.torchl.set(f"Flashlight {me.battery * 100:.0f}%" if live and me.battery < .5 else "", RED if me.battery < .15 else DIM); v = me.air if me.hide >= 0 else me.stam
        if live and v < .985: self.stamb.np.show(); self.stamb.box(-.16 * v, -.265, .16 * v, -.261)
        else: self.stamb.np.hide()
        if spec: c = S.CAMS[self.cam_i]; al = [q.name for q in s.players.values() if q.alive]; self.camn.set(S.ROOM_NAMES[c[5]]); n = 12 - (self.t - self.tap_t); self.watch.set(f"You are dead until the next night. A and D change camera. Space taps on its speaker{f' in {n:.0f} s' if n > 0 else ''}.\nStill alive: {', '.join(al) if al else 'nobody'}")
        else: self.camn.set(""); self.watch.set("")
        for l in (self.notes, self.lines):
            for n in l: n[1] -= dt; n[0].alpha(clamp(n[1] / .8))
            while l and l[-1][1] <= 0: l.pop()[0].remove()
