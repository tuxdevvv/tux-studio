#!/usr/bin/env python3
"""Tux Wheel: koło, które pojawia się pod kursorem w trakcie przeciągania pliku.

Działa w tle (autostart). Rozszerzenie GNOME woła przez D-Bus Show/SetMode/Hide
i ustawia okno pod kursorem. Upuszczenie pliku na wycinek uruchamia narzędzie z tux.core.
"""
import math
import os
import shutil
import subprocess
import sys
import threading

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tux import core  # noqa: E402
from tux import settings  # noqa: E402

APP_ID = 'io.github.tuxstudio.Wheel'
OBJ_PATH = '/io/github/tuxstudio/Wheel/Control'
IFACE = Gio.DBusNodeInfo.new_for_xml('''<node><interface name="io.github.tuxstudio.Wheel1">
  <method name="Show"><arg type="s" name="mode" direction="in"/></method>
  <method name="SetMode"><arg type="s" name="mode" direction="in"/></method>
  <method name="Hide"/>
  <method name="Cancel"/></interface></node>''').interfaces[0]

DEBUG = bool(os.environ.get('TUX_DEBUG'))
SIZE = 520
R_OUT, R_IN, R_CENTER = 196, 78, 70
MAX_ITEMS = 8
CANCEL = -2  # środek koła = Anuluj
MODES = {'convert': ('Konwertuj', '⇧'), 'tools': ('Narzędzia', 'Ctrl'), 'actions': ('Akcje', 'Alt')}
ACCENT = (0.12, 0.44, 0.88)  # niebieski z ikony aplikacji (#1f6fe0)
# wszystkie tryby w jednej, niebieskiej rodzinie kolorów (jaśniejszy -> ciemniejszy)
MODE_GRAD = {'convert': ((0.36, 0.78, 1.0), (0.12, 0.44, 0.88)),   # #5cc8ff -> #1f6fe0
             'tools': ((0.40, 0.66, 1.0), (0.16, 0.33, 0.86)),     # trochę głębszy
             'actions': ((0.30, 0.86, 0.96), (0.05, 0.55, 0.80))}  # trochę jaśniejszy, w stronę turkusu


def stop(offset, color):
    st = Gsk.ColorStop()
    st.offset, st.color = offset, color
    return st


def rgba(r, g, b, a=1.0):
    c = Gdk.RGBA()
    c.red, c.green, c.blue, c.alpha = r, g, b, a
    return c


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_out_back(t):
    c1 = 1.4
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


class Item:
    def __init__(self, label, icon, title, run):
        self.label, self.icon, self.title, self.run = label, icon, title, run
        self.hover = 0.0


# ------------------------------------------------------------------ akcje na plikach
def shell_clipboard(mime, data):
    """Schowek przez rozszerzenie (działa bez fokusu okna). Zapas: wl-copy."""
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
            'org.gnome.Shell', '/io/github/tuxstudio/Shell', 'io.github.tuxstudio.Shell1', 'SetClipboard',
            GLib.Variant('(ss)', (mime, data)), None, Gio.DBusCallFlags.NONE, 500, None)
    except GLib.Error:
        subprocess.Popen(['wl-copy', '-t', mime], stdin=subprocess.PIPE).communicate(data.encode())


def show_in_folder(paths):
    uris = [Gio.File.new_for_path(p).get_uri() for p in paths]
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION).call(
            'org.freedesktop.FileManager1', '/org/freedesktop/FileManager1', 'org.freedesktop.FileManager1',
            'ShowItems', GLib.Variant('(ass)', (uris, '')), None, Gio.DBusCallFlags.NONE, -1, None, None)
    except GLib.Error:
        subprocess.Popen(['xdg-open', os.path.dirname(paths[0])])


def open_terminal(path):
    """Terminal w folderze – pierwszy, który jest zainstalowany."""
    d = path if os.path.isdir(path) else os.path.dirname(path)
    for cmd in (['ptyxis', '--new-window', '-d', d], ['kgx', f'--working-directory={d}'],
                ['gnome-terminal', f'--working-directory={d}'], ['konsole', '--workdir', d],
                ['xdg-terminal-exec', f'--dir={d}'], ['xterm']):
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd, cwd=d)
            return
    raise core.ToolError('Nie znalazłem żadnego terminala')


def studio_cmd():
    here = os.path.dirname(os.path.abspath(__file__))
    return [sys.executable, os.path.join(here, 'studio.py')]


class WheelWidget(Gtk.Widget):
    __gtype_name__ = 'TuxWheelWidget'

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.mode = 'convert'
        self.files = []
        self.items = []
        self.hovered = -1
        self.open_t = 0.0        # 0..1 animacja otwarcia
        self.opening = True
        self.items_age = 0.0     # czas od pojawienia się wycinków
        self.cancel_hover = 0.0  # 0..1 podświetlenie środka (Anuluj)
        self.fired = -1
        self.fire_t = 0.0
        self.last_us = 0
        self.tick_id = 0
        self.closed_cb = None
        self.dark = Adw.StyleManager.get_default().get_dark()
        Adw.StyleManager.get_default().connect('notify::dark', lambda m, _: setattr(self, 'dark', m.get_dark()))

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY | Gdk.DragAction.MOVE | Gdk.DragAction.LINK)
        drop.set_preload(True)
        drop.connect('notify::value', self._on_value)
        drop.connect('enter', self._on_motion)
        drop.connect('motion', self._on_motion)
        drop.connect('leave', lambda *_: self._set_hover(-1))
        drop.connect('drop', self._on_drop)
        self.add_controller(drop)
        self.drop = drop

    # ----------------------------------------------------------- stan
    def reset(self, mode):
        self.mode = mode
        self.files = []
        self.items = []
        self.hovered = -1
        self.open_t = 0.0
        self.opening = True
        self.fired = -1
        self.fire_t = 0.0
        self.cancel_hover = 0.0
        self._start_anim()

    def set_mode(self, mode):
        if mode != self.mode and self.fired < 0:
            self.mode = mode
            self._build_items()

    def close(self, cb=None):
        self.opening = False
        self.closed_cb = cb
        self._start_anim()

    def _on_value(self, target, _pspec):
        val = target.get_value()
        if val is None:
            return
        self.files = [f.get_path() for f in val.get_files() if f.get_path()]
        self._build_items()

    def _build_items(self):
        f = self.files
        items = []
        if f and self.mode == 'convert':
            for fmt in core.targets_for(f)[:MAX_ITEMS]:
                t = core.convert_tool(fmt)
                items.append(Item(core.fmt_label(fmt), None, t.name, self._job(t)))
        elif f and self.mode == 'tools':
            for t in core.tools_for(f, wheel_only=True)[:MAX_ITEMS - 1]:
                items.append(Item(t.short, t.icon, t.name, self._job(t)))
            items.append(Item('Studio', 'applications-graphics-symbolic', 'Więcej w Tux Studio',
                              lambda fs: subprocess.Popen(studio_cmd() + fs)))
        elif f:
            items = [
                Item('Kopiuj', 'edit-copy-symbolic', 'Kopiuj pliki do schowka',
                     lambda fs: shell_clipboard('x-special/gnome-copied-files',
                                                'copy\n' + '\n'.join(Gio.File.new_for_path(p).get_uri() for p in fs))),
                Item('Ścieżka', 'insert-link-symbolic', 'Kopiuj ścieżkę',
                     lambda fs: shell_clipboard('text/plain;charset=utf-8', '\n'.join(fs))),
                Item('Przenieś', 'folder-open-symbolic', 'Przenieś do folderu…', lambda fs: self.app.pick_folder(fs, True)),
                Item('Kopiuj do', 'folder-new-symbolic', 'Kopiuj do folderu…', lambda fs: self.app.pick_folder(fs, False)),
                Item('Terminal', 'utilities-terminal-symbolic', 'Otwórz terminal tutaj',
                     lambda fs: open_terminal(fs[0])),
                Item('Pokaż', 'folder-symbolic', 'Pokaż w folderze', show_in_folder),
                Item('Studio', 'applications-graphics-symbolic', 'Otwórz w Tux Studio',
                     lambda fs: subprocess.Popen(studio_cmd() + fs)),
                Item('Kosz', 'user-trash-symbolic', 'Przenieś do kosza', lambda fs: self.app.trash(fs)),
            ]
        self.items = items
        self.hovered = -1
        self.items_age = 0.0
        self._start_anim()

    def _job(self, tool):
        return lambda fs: self.app.run_job(tool, fs)

    # ----------------------------------------------------------- geometria
    def hit(self, x, y):
        dx, dy = x - SIZE / 2, y - SIZE / 2
        d = math.hypot(dx, dy)
        if d <= R_CENTER + 2:
            return CANCEL
        n = len(self.items)
        if not n or d < R_IN - 4 or d > R_OUT + 24:
            return -1
        a = (math.atan2(dy, dx) + math.pi / 2 + math.pi / n) % (2 * math.pi)
        return int(a / (2 * math.pi / n)) % n

    def _set_hover(self, i):
        if i != self.hovered:
            self.hovered = i
            self._start_anim()

    def _on_motion(self, target, x, y):
        if DEBUG:
            print('motion', int(x), int(y), self.hit(x, y), len(self.items), flush=True)
        if self.fired >= 0 or not self.opening:  # koło się zamyka (anulowano) – nie przyjmuj pliku
            return 0
        i = self.hit(x, y)
        self._set_hover(i)
        return Gdk.DragAction.COPY if i >= 0 or i == CANCEL else 0

    def _on_drop(self, target, value, x, y):
        if DEBUG:
            print('drop', int(x), int(y), value, flush=True)
        i = self.hit(x, y) if self.opening else -1
        files = [f.get_path() for f in value.get_files() if f.get_path()] if value else self.files
        if i == CANCEL:  # Anuluj: zamknij koło, nic nie rób (odrzucone upuszczenie – plik zostaje na miejscu)
            self.app.hide_wheel()
            return False
        if i < 0 or not files:
            self.app.hide_wheel()
            return False
        self.fired, self.fire_t = i, 0.0
        item = self.items[i]
        GLib.idle_add(lambda: (self.app.safe_run(item, files), False)[1])
        self._start_anim()
        GLib.timeout_add(170, lambda: (self.app.hide_wheel(), False)[1])
        return True

    # ----------------------------------------------------------- animacja
    def _start_anim(self):
        if not self.tick_id:
            self.last_us = 0
            self.tick_id = self.add_tick_callback(self._tick)
        self.queue_draw()

    def _tick(self, widget, clock):
        now = clock.get_frame_time()
        dt = min(0.05, (now - self.last_us) / 1e6) if self.last_us else 1 / 60
        self.last_us = now
        busy = False
        if self.opening and self.open_t < 1:
            self.open_t = min(1.0, self.open_t + dt / 0.22)
            busy = True
        elif not self.opening and self.open_t > 0:
            self.open_t = max(0.0, self.open_t - dt / 0.14)
            busy = True
            if self.open_t == 0 and self.closed_cb:
                cb, self.closed_cb = self.closed_cb, None
                GLib.idle_add(cb)
        if self.items_age < 1:
            self.items_age += dt
            busy = True
        if self.fired >= 0 and self.fire_t < 1:
            self.fire_t = min(1.0, self.fire_t + dt / 0.16)
            busy = True
        k = 1 - math.exp(-dt * 20)
        ct = 1.0 if self.hovered == CANCEL else 0.0
        if abs(self.cancel_hover - ct) > 0.002:
            self.cancel_hover += (ct - self.cancel_hover) * k
            busy = True
        else:
            self.cancel_hover = ct
        for i, it in enumerate(self.items):
            tgt = 1.0 if i == self.hovered or i == self.fired else 0.0
            if abs(it.hover - tgt) > 0.002:
                it.hover += (tgt - it.hover) * k
                busy = True
            else:
                it.hover = tgt
        self.queue_draw()
        if not busy:
            self.tick_id = 0
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    # ----------------------------------------------------------- rysowanie
    def do_snapshot(self, s):
        draw_wheel(s, self, self.dark)


def sector_path(cx, cy, r0, r1, a0, a1, gap):
    g1, g0 = gap / (2 * r1), gap / (2 * r0)
    o0, o1, i0, i1 = a0 + g1, a1 - g1, a0 + g0, a1 - g0
    large = 1 if (o1 - o0) > math.pi else 0
    p = lambda r, a: f'{cx + r * math.cos(a):.2f} {cy + r * math.sin(a):.2f}'
    return Gsk.Path.parse(f'M {p(r1, o0)} A {r1} {r1} 0 {large} 1 {p(r1, o1)} L {p(r0, i1)} '
                          f'A {r0} {r0} 0 {large} 0 {p(r0, i0)} Z')


def circle_path(cx, cy, r):
    b = Gsk.PathBuilder.new()
    b.add_circle(Graphene.Point().init(cx, cy), r)
    return b.to_path()


def rounded(cx, cy, r):
    rr = Gsk.RoundedRect()
    rr.init_from_rect(Graphene.Rect().init(cx - r, cy - r, 2 * r, 2 * r), r)
    return rr


_icon_cache = {}


def icon_paintable(widget, name, size):
    key = (name, size)
    if key not in _icon_cache:
        theme = Gtk.IconTheme.get_for_display(widget.get_display())
        _icon_cache[key] = theme.lookup_icon(name, None, size, widget.get_scale_factor(), Gtk.TextDirection.NONE, 0)
    return _icon_cache[key]


def text(s, widget, txt, font, color, cx, cy, max_w=None):
    lay = widget.create_pango_layout(txt)
    lay.set_font_description(Pango.FontDescription.from_string(font))
    if max_w:
        lay.set_width(int(max_w * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_height(-2)  # maks. 2 linie
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_alignment(Pango.Alignment.CENTER)
    _, log = lay.get_pixel_extents()
    s.save()
    w = max_w if max_w else log.width
    s.translate(Graphene.Point().init(cx - w / 2 - (0 if max_w else log.x), cy - log.height / 2))
    s.append_layout(lay, color)
    s.restore()


def draw_wheel(s, w, dark):
    t = w.open_t
    if t <= 0:
        return
    cx = cy = SIZE / 2
    e = ease_out_back(t) if w.opening else ease_out_cubic(t)
    scale = 0.78 + 0.22 * e
    alpha = clamp(t * 1.6)

    pal = dict(
        disc=(0.11, 0.11, 0.13, 0.96), seg=(1, 1, 1, 0.055), center=(0.16, 0.16, 0.19, 1),
        fg=(1, 1, 1), sub=(1, 1, 1, 0.55), line=(1, 1, 1, 0.09), shadow=(0, 0, 0, 0.45),
    ) if dark else dict(
        disc=(0.985, 0.985, 0.99, 0.97), seg=(0, 0, 0, 0.045), center=(1, 1, 1, 1),
        fg=(0.12, 0.12, 0.14), sub=(0, 0, 0, 0.5), line=(0, 0, 0, 0.08), shadow=(0, 0, 0, 0.28),
    )

    s.push_opacity(alpha)
    s.save()
    s.translate(Graphene.Point().init(cx, cy))
    s.scale(scale, scale)
    s.translate(Graphene.Point().init(-cx, -cy))

    # tło + cień
    s.append_outset_shadow(rounded(cx, cy, R_OUT + 8), rgba(*pal['shadow']), 0, 10, 0, 34)
    disc = circle_path(cx, cy, R_OUT + 8)
    s.append_fill(disc, Gsk.FillRule.WINDING, rgba(*pal['disc']))
    s.append_stroke(disc, Gsk.Stroke.new(1), rgba(*pal['line']))

    n = len(w.items)
    step = 2 * math.pi / n if n else 0
    for i, it in enumerate(w.items):
        appear = ease_out_cubic(clamp((w.items_age - i * 0.022) / 0.2))
        if appear <= 0:
            continue
        h = it.hover
        fire_dim = (1 - w.fire_t) if (w.fired >= 0 and i != w.fired) else 1
        mid = -math.pi / 2 + i * step
        push = 7 * h - 14 * (1 - appear) + (6 * w.fire_t if i == w.fired else 0)
        ox, oy = math.cos(mid) * push, math.sin(mid) * push
        r0, r1 = R_IN + ox * 0, R_OUT
        path = sector_path(cx + ox, cy + oy, r0, r1, mid - step / 2, mid + step / 2, 6 if n > 1 else 0)
        s.push_opacity(appear * fire_dim)
        s.append_fill(path, Gsk.FillRule.WINDING, rgba(*pal['seg']))
        if h > 0.01:  # gradient w kolorze trybu, od środka na zewnątrz
            ga, gb = MODE_GRAD[w.mode]
            s.push_opacity(h)
            s.push_fill(path, Gsk.FillRule.WINDING)
            s.append_linear_gradient(
                Graphene.Rect().init(0, 0, SIZE, SIZE),
                Graphene.Point().init(cx + math.cos(mid) * R_IN, cy + math.sin(mid) * R_IN),
                Graphene.Point().init(cx + math.cos(mid) * R_OUT, cy + math.sin(mid) * R_OUT),
                [stop(0, rgba(*gb)), stop(1, rgba(*ga))])
            s.pop()
            s.pop()
        # etykieta
        rm = (R_IN + R_OUT) / 2 + 4
        lx, ly = cx + ox + math.cos(mid) * rm, cy + oy + math.sin(mid) * rm
        fg = mix(pal['fg'], (1, 1, 1), h)
        if it.icon:
            p = icon_paintable(w, it.icon, 24)
            s.save()
            s.translate(Graphene.Point().init(lx - 12, ly - 22))
            p.snapshot_symbolic(s, 24, 24, [rgba(*fg, 0.95)])
            s.restore()
            text(s, w, it.label, 'Inter, Cantarell, sans 9.5', rgba(*fg, 0.9), lx, ly + 14)
        else:
            text(s, w, it.label, 'Inter, Cantarell, sans Bold 15', rgba(*fg, 0.95), lx, ly)
        s.pop()

    # środek
    cpath = circle_path(cx, cy, R_CENTER)
    ch = w.cancel_hover
    red = (0.90, 0.22, 0.27)
    s.append_fill(cpath, Gsk.FillRule.WINDING, rgba(*mix(pal['center'][:3], red, ch), 1))
    s.append_stroke(cpath, Gsk.Stroke.new(2), rgba(*mix(MODE_GRAD[w.mode][1], red, ch), 0.55 + 0.45 * ch))
    title, _ = MODES[w.mode]
    hov = w.items[w.hovered] if 0 <= w.hovered < n else None
    if ch > 0.5:  # najechano plikiem na środek: Anuluj
        text(s, w, '✕  Anuluj', 'Inter, Cantarell, sans Bold 15', rgba(1, 1, 1, 0.98), cx, cy - 12)
        text(s, w, 'nic nie zrobię', 'Inter, Cantarell, sans 9.5', rgba(1, 1, 1, 0.85), cx, cy + 12,
             max_w=R_CENTER * 1.6)
        s.restore()
        s.pop()
        return
    text(s, w, '✕ anuluj', 'Inter, Cantarell, sans 8', rgba(*mix(pal['sub'][:3], red, 0.6), 0.9), cx, cy - 47)
    text(s, w, title, 'Inter, Cantarell, sans Bold 13', rgba(*pal['fg'], 0.95), cx, cy - 27)
    if hov:
        sub = hov.title
    elif w.files:
        sub = os.path.basename(w.files[0]) if len(w.files) == 1 else core.plural_files(len(w.files))
    else:
        sub = 'przesuń nad koło'
    if w.files and not n:
        sub = 'brak opcji – spróbuj Ctrl/Alt'
    text(s, w, sub, 'Inter, Cantarell, sans 9.5', rgba(*pal['sub']), cx, cy + 1, max_w=R_CENTER * 1.6)
    # klawisze trybów
    keys = list(MODES.items())
    kw, gap = 34, 5
    x0 = cx - (len(keys) * kw + (len(keys) - 1) * gap) / 2
    for k, (mode, (_, cap)) in enumerate(keys):
        active = mode == w.mode
        kx = x0 + k * (kw + gap)
        rr = Gsk.RoundedRect()
        rr.init_from_rect(Graphene.Rect().init(kx, cy + 23, kw, 20), 6)
        s.push_rounded_clip(rr)
        s.append_color(rgba(*MODE_GRAD[mode][1]) if active else rgba(*pal['seg'][:3], pal['seg'][3] * 2.2),
                       Graphene.Rect().init(kx, cy + 23, kw, 20))
        s.pop()
        text(s, w, cap, 'Inter, Cantarell, sans Bold 8.5',
             rgba(1, 1, 1, 1) if active else rgba(*pal['sub']), kx + kw / 2, cy + 33)

    s.restore()
    s.pop()


class WheelApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None
        self.hide_pending = 0
        self.jobs = 0

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.hold()
        css = Gtk.CssProvider()
        css.load_from_string('window.tuxwheel, window.tuxwheel > * { background: none; box-shadow: none; '
                             'border: none; }')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)  # ponad motyw z ~/.config/gtk-4.0
        self.get_dbus_connection().register_object(OBJ_PATH, IFACE, self._dbus_call, None, None)
        act = Gio.SimpleAction.new('show-result', GLib.VariantType.new('s'))
        act.connect('activate', lambda a, v: show_in_folder([v.get_string()]))
        self.add_action(act)
        self.widget = WheelWidget(self)
        self.win = Gtk.Window(application=self, decorated=False, resizable=False, title='Tux Wheel')
        self.win.add_css_class('tuxwheel')
        self.win.set_default_size(SIZE, SIZE)
        self.widget.set_size_request(SIZE, SIZE)
        self.win.set_child(self.widget)
        self.win.realize()  # przygotuj powierzchnię zawczasu: pierwsze pokazanie bez opóźnienia
        threading.Thread(target=core.tools_for, args=(['/x.pdf'],), daemon=True).start()  # rozgrzej which()

    def do_activate(self):
        pass

    def _dbus_call(self, conn, sender, path, iface, method, params, inv):
        if DEBUG:
            print('dbus', method, params, flush=True)
        if method == 'Show':
            self.show_wheel(params.unpack()[0])
        elif method == 'SetMode':
            if self.win.get_visible():
                self.widget.set_mode(params.unpack()[0])
                self.widget.queue_draw()
        elif method == 'Cancel':
            # puszczono Shift/Ctrl/Alt w trakcie przeciągania: zamknij od razu, upuszczenie już nic nie zrobi
            if self.hide_pending:
                GLib.source_remove(self.hide_pending)
                self.hide_pending = 0
            if self.widget.fired < 0:
                self.widget._set_hover(-1)
                self.hide_wheel()
        elif method == 'Hide':
            # krótka zwłoka: zdarzenie upuszczenia może przyjść chwilę po puszczeniu przycisku
            if not self.hide_pending:
                self.hide_pending = GLib.timeout_add(220, self._hide_timeout)
        inv.return_value(None)

    def show_wheel(self, mode):
        if self.hide_pending:
            GLib.source_remove(self.hide_pending)
            self.hide_pending = 0
        settings.apply_theme()  # ten sam motyw co w Tux Studio (mógł się zmienić od ostatniego razu)
        self.widget.dark = Adw.StyleManager.get_default().get_dark()
        self.widget.reset(mode if mode in MODES else 'convert')
        self.win.present()

    def _hide_timeout(self):
        self.hide_pending = 0
        if self.widget.fired < 0:
            self.hide_wheel()
        return False

    def hide_wheel(self):
        if self.win.get_visible() and self.widget.opening:
            self.widget.close(lambda: self.win.set_visible(False))

    # ----------------------------------------------------------- zadania
    def run_job(self, tool, files):
        self.jobs += 1
        jid = f'job{self.jobs}'
        name = os.path.basename(files[0]) if len(files) == 1 else core.plural_files(len(files))
        GLib.timeout_add(900, self._notify_busy, jid, tool, name)
        self._busy = getattr(self, '_busy', set()) | {jid}

        def work():
            try:
                outs = tool.run(files)
                GLib.idle_add(self._done, jid, tool, outs, None)
            except Exception as e:  # pokaż błąd użytkownikowi, nie wywalaj demona
                GLib.idle_add(self._done, jid, tool, [], str(e))
        threading.Thread(target=work, daemon=True).start()

    def _notify_busy(self, jid, tool, name):
        if jid in self._busy:
            n = Gio.Notification.new(f'{tool.name}…')
            n.set_body(f'Pracuję nad: {name}')
            n.set_priority(Gio.NotificationPriority.LOW)
            self.send_notification(jid, n)
        return False

    def _done(self, jid, tool, outs, err):
        self._busy.discard(jid)
        self.withdraw_notification(jid)
        if err:
            n = Gio.Notification.new('Nie udało się 😕')
            n.set_body(f'{tool.name}: {err}')
        else:
            n = Gio.Notification.new('Gotowe ✓')
            n.set_body(', '.join(os.path.basename(o) for o in outs[:3]) + (' …' if len(outs) > 3 else ''))
            if outs:
                n.set_default_action_and_target('app.show-result', GLib.Variant('s', outs[0]))
                n.add_button_with_target('Pokaż w folderze', 'app.show-result', GLib.Variant('s', outs[0]))
        n.set_icon(Gio.ThemedIcon.new('io.github.tuxstudio.Studio'))
        self.send_notification(jid + '-done', n)
        return False

    def notify_error(self, title, err):
        n = Gio.Notification.new('Nie udało się 😕')
        n.set_body(f'{title}: {err}')
        n.set_icon(Gio.ThemedIcon.new('io.github.tuxstudio.Studio'))
        self.send_notification(None, n)

    def safe_run(self, item, files):
        try:
            item.run(files)
        except Exception as e:  # np. brak programu – pokaż, zamiast nic nie robić
            self.notify_error(item.title, e)

    def trash(self, files):
        bad = []
        for p in files:
            try:
                Gio.File.new_for_path(p).trash(None)
            except GLib.Error as e:
                bad.append(f'{os.path.basename(p)} ({e.message})')
        if bad:
            self.notify_error('Przenieś do kosza', ', '.join(bad))

    def pick_folder(self, files, move):
        dlg = Gtk.FileDialog(title='Przenieś do…' if move else 'Kopiuj do…', modal=True)

        def done(d, res):
            try:
                folder = d.select_folder_finish(res).get_path()
            except GLib.Error:
                return
            op = shutil.move if move else (lambda a, b: shutil.copytree(a, b) if os.path.isdir(a) else shutil.copy2(a, b))

            def work():
                bad = []
                for f in files:
                    try:
                        op(f, core.unique(os.path.join(folder, os.path.basename(f))))
                    except OSError as e:
                        bad.append(f'{os.path.basename(f)} ({e.strerror or e})')
                if bad:
                    GLib.idle_add(lambda: (self.notify_error('Przenieś' if move else 'Kopiuj', ', '.join(bad)),
                                           False)[1])
            threading.Thread(target=work, daemon=True).start()
        dlg.select_folder(None, None, done)


if __name__ == '__main__':
    sys.exit(WheelApp().run(sys.argv))
