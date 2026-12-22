# Ballast 1.2.1
"""Plain user interface kit: words, thin lines, nothing else.
Colours are the paint in the boat. Green only ever means good, red only ever means danger."""
import ctypes
import math
import os

from panda3d.core import CardMaker, DynamicTextFont, Filename, Geom, GeomNode, GeomTristrips, GeomVertexData, GeomVertexFormat, GeomVertexWriter, LineSegs, NodePath, SamplerState, TextNode, TransparencyAttrib

from .gfx import ASSETS

BONE, DIM, WHITE, RED, GREEN, INK, LINE = (.87, .84, .76, 1), (.60, .595, .555, 1), (1, .99, .95, 1), (.86, .33, .24, 1), (.56, .78, .66, 1), (0, 0, 0, .72), (.87, .84, .76, .25)
OFF = (.38, .375, .35, 1)                      # a choice that cannot be made right now
LEFT, CENTER, RIGHT = TextNode.ALeft, TextNode.ACenter, TextNode.ARight


def load_fonts():
    out = {}
    for k, f in (("title", "SairaStencilOne-Regular"), ("text", "SairaCondensed-Medium"), ("bold", "SairaCondensed-Bold"), ("mono", "ShareTechMono-Regular")):
        t = DynamicTextFont(Filename.fromOsSpecific(os.path.join(ASSETS, "fonts", f + ".ttf"))); t.setPixelsPerUnit(72 if k != "title" else 110); t.setPageSize(512, 512); t.setMinfilter(SamplerState.FT_linear_mipmap_linear); t.setMagfilter(SamplerState.FT_linear); t.setAnisotropicDegree(4); out[k] = t
    return out


def clipboard():
    """Text on the Windows clipboard, for pasting an address."""
    try:
        u, k = ctypes.windll.user32, ctypes.windll.kernel32; u.GetClipboardData.restype = ctypes.c_void_p; k.GlobalLock.restype = ctypes.c_void_p; k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = [ctypes.c_void_p]
        if not u.OpenClipboard(None): return ""
        try:
            h = u.GetClipboardData(13)
            if not h: return ""
            p = k.GlobalLock(h); s = ctypes.wstring_at(p) if p else ""; k.GlobalUnlock(h); return s
        finally: u.CloseClipboard()
    except (AttributeError, OSError): return ""


class Label:
    def __init__(self, ui, s, x, y, size, col=BONE, font="text", align=LEFT, parent=None, wrap=None, shadow=True, strip=False):
        self.t = TextNode("l"); self.t.setFont(ui.fonts[font]); self.t.setAlign(align); self.t.setTextColor(*col); self.s = None; self.c = col; self.strip = strip
        if wrap: self.t.setWordwrap(wrap / size)
        if shadow: self.t.setShadow(.035, .035); self.t.setShadowColor(0, 0, 0, .75)
        self.np = (parent or ui.root).attachNewNode(self.t); self.np.setPos(x, 0, y); self.np.setScale(size); self.size = size; self.set(s)

    def set(self, s, col=None):
        if s != self.s:
            self.s = s; self.t.setText(s)
            if self.strip and s: self.t.setCardColor(0, 0, 0, .46); self.t.setCardAsMargin(.22, .22, .10, .06); self.t.setCardDecal(True)
            elif self.strip: self.t.clearCard()
        if col and col != self.c: self.c = col; self.t.setTextColor(*col)
        return self

    def alpha(self, a): self.np.setAlphaScale(a); self.np.setTransparency(TransparencyAttrib.MAlpha); (self.np.show if a > .01 else self.np.hide)(); return self
    def width(self): return self.t.getWidth() * self.size
    def height(self): return self.t.getHeight() * self.size
    def remove(self): self.np.removeNode()


class Rect:
    def __init__(self, ui, x0, y0, x1, y1, col, parent=None):
        c = CardMaker("r"); c.setFrame(0, 1, 0, 1); self.np = (parent or ui.root).attachNewNode(c.generate()); self.np.setTransparency(TransparencyAttrib.MAlpha); self.box(x0, y0, x1, y1); self.col(col)

    def box(self, x0, y0, x1, y1): self.np.setPos(x0, 0, y0); self.np.setScale(max(1e-5, x1 - x0), 1, max(1e-5, y1 - y0)); return self
    def col(self, c): self.np.setColor(*c); return self
    def remove(self): self.np.removeNode()


class Shade:
    """Dark at x0, clear at x1."""
    def __init__(self, ui, x0, x1, a, parent=None):
        f = GeomVertexData("s", GeomVertexFormat.getV3c4(), Geom.UHStatic); v, c = GeomVertexWriter(f, "vertex"), GeomVertexWriter(f, "color"); t = GeomTristrips(Geom.UHStatic)
        for i in range(17): k = i / 16; x = x0 + (x1 - x0) * k; q = a * (1 - k * k * (3 - 2 * k)); [(v.addData3(x, 0, y), c.addData4(0, 0, 0, q)) for y in (-1.1, 1.1)]
        t.addNextVertices(34); t.closePrimitive(); g = Geom(f); g.addPrimitive(t); n = GeomNode("shade"); n.addGeom(g); self.np = (parent or ui.root).attachNewNode(n); self.np.setTransparency(TransparencyAttrib.MAlpha); self.np.setTwoSided(True)
    def remove(self): self.np.removeNode()


class Button:
    """A word you can choose. The chosen one turns white and gets a thin underline."""
    def __init__(self, ui, s, x, y, size, fn, align=LEFT, parent=None, on=True, w=None):
        self.ui, self.fn, self.on = ui, fn, on; self.l = Label(ui, s, x, y, size, BONE if on else OFF, "bold", align, parent); tw = self.l.width(); x0 = x if align == LEFT else x - tw / 2 if align == CENTER else x - tw
        self.line = Rect(ui, x0, y - size * .20, x0 + tw, y - size * .20 + .004, WHITE, parent); self.line.np.hide(); self.r = (x0 - .02, y - size * .38, x0 + (w or tw) + .02, y + size * .86); ui.widgets.append(self)

    def update(self, dt, mx, my, hot):
        sel = self.on and self.ui.sel is self; self.l.set(self.l.s, WHITE if sel else BONE if self.on else OFF); (self.line.np.show if sel else self.line.np.hide)()
        return self.on and hot and self.r[0] <= mx <= self.r[2] and self.r[1] <= my <= self.r[3]

    def click(self): self.ui.sound("switch", .4); self.fn()


class Entry:
    def __init__(self, ui, s, x, y, size, w, limit=40, enter=None, hint="", parent=None, focus=False):
        self.ui, self.s, self.x, self.y, self.w, self.limit, self.enter, self.hint = ui, s, x, y, w, limit, enter, hint; self.line = Rect(ui, x, y - size * .30, x + w, y - size * .30 + .004, LINE, parent); self.l = Label(ui, "", x, y, size, BONE, "bold", LEFT, parent); self.r = (x - .02, y - size * .5, x + w, y + size); self.t = 0.0; self.on = True; ui.widgets.append(self)
        if focus: ui.focus = self

    def update(self, dt, mx, my, hot):
        self.t += dt; f = self.ui.focus is self; self.line.col(WHITE if f or self.ui.sel is self else LINE); cur = "_" if f and self.t % 1 < .55 else ""
        if self.s or f: self.l.set(self.s + cur, BONE)
        else: self.l.set(self.hint, OFF)
        return hot and self.r[0] <= mx <= self.r[2] and self.r[1] <= my <= self.r[3]

    def click(self): self.ui.focus = self
    def key(self, c):
        if c == "\b": self.s = self.s[:-1]
        elif c == "\x16": self.s = (self.s + "".join(q for q in clipboard().strip() if q.isprintable()))[:self.limit]
        elif c == "\r": self.enter and self.enter(self.s)
        elif c.isprintable() and len(self.s) < self.limit: self.s += c


class Slider:
    def __init__(self, ui, name, x, y, w, v, fn, show=lambda v: f"{v * 100:.0f}%", parent=None):
        self.ui, self.fn, self.v, self.y, self.w, self.show = ui, fn, v, y, w, show; self.on = True; self.n = Label(ui, name, x, y, .050, BONE, "text", LEFT, parent); self.a = a = x + .62; self.val = Label(ui, show(v), a + w + .05, y, .050, BONE, "text", LEFT, parent); Rect(ui, a, y + .013, a + w, y + .017, LINE, parent); self.f = Rect(ui, a, y + .012, a + w * v, y + .018, BONE, parent); self.k = Rect(ui, a, y, a, y, BONE, parent); self.r = (x, y - .02, a + w + .02, y + .055); self.put(v, True); ui.widgets.append(self)

    def put(self, v, quiet=False):
        v = max(0.0, min(1.0, v)); self.v = v; self.f.box(self.a, self.y + .012, self.a + self.w * v, self.y + .018); self.k.box(self.a + self.w * v - .004, self.y - .008, self.a + self.w * v + .004, self.y + .038); self.val.set(self.show(v))
        if not quiet: self.fn(v)

    def update(self, dt, mx, my, hot):
        c = WHITE if self.ui.sel is self else BONE; self.n.set(self.n.s, c); self.k.col(c)
        if self.ui.drag is self and abs((mx - self.a) / self.w - self.v) > .002: self.put((mx - self.a) / self.w)
        return hot and self.r[0] <= mx <= self.r[2] and self.r[1] <= my <= self.r[3]

    def click(self): self.ui.drag = self


class UI:
    def __init__(self, base, fonts):
        self.base, self.fonts = base, fonts; self.top = base.aspect2d.attachNewNode("ui"); self.root = self.top.attachNewNode("page"); self.widgets = []; self.focus = None; self.drag = None; self.sound = lambda n, v=1, p=1: None; self.hover = None; self.sel = None; self.last = (9, 9)
        base.accept("mouse1", self.down); base.accept("mouse1-up", self.up); base.buttonThrowers and base.buttonThrowers[0].node().setKeystrokeEvent("keystroke"); base.accept("keystroke", self.key)
        for k in ("backspace", "backspace-repeat"): base.accept(k, self.key, ["\b"])
        for k, d in (("arrow_up", -1), ("arrow_down", 1)): base.accept(k, self.move, [d]); base.accept(k + "-repeat", self.move, [d])
        for k, d in (("arrow_left", -.05), ("arrow_right", .05)): base.accept(k, self.nudge, [d]); base.accept(k + "-repeat", self.nudge, [d])
        base.accept("v", self.paste); self.on_down = None

    def page(self):
        """A clean sheet."""
        self.root.removeNode(); self.root = self.top.attachNewNode("page"); self.widgets = []; self.focus = self.drag = self.hover = self.sel = None; return self.root

    def key(self, c):
        if self.focus and len(c) == 1 and (ord(c) >= 32 or c == "\b"): self.focus.key(c)

    def paste(self):
        if self.focus and self.base.ctrl(): self.focus.key("\x16")

    def move(self, d):
        """Arrow keys walk through the choices."""
        w = [q for q in self.widgets if q.on]
        if not w: return
        i = w.index(self.sel) if self.sel in w else (-1 if d > 0 else 0); self.sel = w[(i + d) % len(w)]; self.focus = self.sel if isinstance(self.sel, Entry) else None; self.sound("click", .2, 1.5)

    def nudge(self, d):
        if isinstance(self.sel, Slider): self.sel.put(self.sel.v + d)

    def enter(self):
        """True if the Enter key was used up by the page."""
        if self.focus and self.focus.enter: self.focus.enter(self.focus.s); return True
        if isinstance(self.sel, Button): self.sel.click(); return True
        return False

    def down(self):
        if self.hover: self.focus = None; self.hover.click(); return
        if self.widgets: self.focus = self.focus if getattr(self.focus, "sticky", False) else None
        if self.on_down: self.on_down()

    def up(self): self.drag = None

    def update(self, dt):
        mw = self.base.mouseWatcherNode; has = bool(mw) and mw.hasMouse(); hot = has and not self.base.locked; ar = self.base.getAspectRatio(); mx, my = (mw.getMouseX() * ar, mw.getMouseY()) if has else (9, 9); self.hover = None
        for w in list(self.widgets):
            if w.update(dt, mx, my, hot): self.hover = w
        if self.hover and (mx, my) != self.last and self.sel is not self.hover: self.sel = self.hover; self.sound("click", .2, 1.5)
        self.last = (mx, my)

    def label(self, *a, **k): return Label(self, *a, **k)
    def rect(self, *a, **k): return Rect(self, *a, **k)
    def button(self, *a, **k): return Button(self, *a, **k)


class Ring:
    """A dial drawn with lines: used by the skill checks and gauges."""
    def __init__(self, ui, x, y, r, parent=None): self.ui, self.r = ui, r; self.np = (parent or ui.root).attachNewNode("ring"); self.np.setPos(x, 0, y); self.parts = {}

    def arc(self, key, a0, a1, r0, col, thick=4):
        """Angles in degrees, 0 = up, clockwise."""
        k = (round(a0, 1), round(a1, 1), r0, col, thick); old = self.parts.get(key)
        if old and old[0] == k: return
        if old: old[1].removeNode()
        s = LineSegs(); s.setThickness(thick); s.setColor(*col); n = max(2, int(abs(a1 - a0) / 5) + 2)
        for i in range(n): a = math.radians(a0 + (a1 - a0) * i / (n - 1)); (s.moveTo if i == 0 else s.drawTo)(math.sin(a) * r0 * self.r, 0, math.cos(a) * r0 * self.r)
        self.parts[key] = k, self.np.attachNewNode(s.create())

    def hand(self, key, a, r0, r1, col, thick=4):
        k = (round(a, 1), r0, r1, col); old = self.parts.get(key)
        if old and old[0] == k: return
        if old: old[1].removeNode()
        s = LineSegs(); s.setThickness(thick); s.setColor(*col); a = math.radians(a); s.moveTo(math.sin(a) * r0 * self.r, 0, math.cos(a) * r0 * self.r); s.drawTo(math.sin(a) * r1 * self.r, 0, math.cos(a) * r1 * self.r); self.parts[key] = k, self.np.attachNewNode(s.create())

    def remove(self): self.np.removeNode()
