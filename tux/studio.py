#!/usr/bin/env python3
"""Tux Studio: wszystkie narzędzia z tux.core w jednym oknie (jak iLovePDF + 123apps, ale lokalnie)."""
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tux import core  # noqa: E402
from tux import settings  # noqa: E402
from tux import osdep  # noqa: E402
from tux.osdep import show_in_folder  # noqa: E402

APP_ID = 'io.github.tuxstudio.Studio'

# jeden kolor wiodący: niebieski z tła ikony aplikacji (jaśniejszy, ciemniejszy)
BLUE_A, BLUE_B = '#5cc8ff', '#1f6fe0'
GROUPS = ('all', 'pdf', 'convert', 'video', 'audio', 'image', 'doc', 'archive')
# kolory kategorii: stonowane, dobrane do niebieskiego koloru wiodącego (jaśniejszy, ciemniejszy)
CAT_COLORS = {
    'pdf': ('#ff8a80', '#e5484d'), 'convert': ('#ffc069', '#f08c00'), 'video': ('#b197fc', '#7048e8'),
    'audio': ('#faa2c1', '#d6336c'), 'image': ('#63e6be', '#0ca678'), 'doc': ('#74c0fc', '#1c7ed6'),
    'archive': ('#ffd43b', '#e67700'), 'files': ('#66d9e8', '#0c8599'),
    'print': ('#e599f7', '#ae3ec9')}
PALETTE = {'all': (BLUE_A, BLUE_B), **CAT_COLORS}
CAT_GROUP = {'pdf': 'pdf', 'video': 'video', 'audio': 'audio', 'image': 'image', 'doc': 'doc', 'sheet': 'doc',
             'slides': 'doc', 'subs': 'video', 'archive': 'archive'}
FEATURED = ['p-compress', 'p-merge', 'v-convert', 'i-compress', 'to-word', 'i-edit']

EASE = 'cubic-bezier(.22,1,.36,1)'  # płynne „ease-out-quint” dla wszystkich przejść

CSS = """
:root { --accent-bg-color: @B; --accent-color: @B; --accent-fg-color: white; }
/* Własne, w pełni kryjące tła: motywy typu WhiteSur robią okna półprzezroczyste (96%), a z rozmyciem
   (Blur my Shell) przez karty prześwituje to, co leży pod oknem. */
window.tux-studio { --window-bg-color: #f5f6f8; --view-bg-color: #ffffff; --card-bg-color: #ffffff;
  --headerbar-bg-color: #f5f6f8; --popover-bg-color: #ffffff; --dialog-bg-color: #f5f6f8;
  --headerbar-backdrop-color: #f5f6f8; background-color: #f5f6f8; }
window.tux-studio headerbar { background-color: #f5f6f8; box-shadow: inset 0 -1px alpha(black, .06); }
window.tux-studio list.boxed-list { background-color: var(--card-bg-color); }
window.tux-studio popover > contents { background-color: var(--popover-bg-color); }
/* motywy (np. WhiteSur) dodają polom siatki własne tło z prawie ostrymi rogami, a przyciskom ramkę 1 px –
   za zaokrągloną kartą widać wtedy jaśniejszy prostokąt i ciemny pasek przy obwódce */
window.tux-studio flowbox > flowboxchild, window.tux-studio flowbox > flowboxchild:hover,
window.tux-studio flowbox > flowboxchild:selected, window.tux-studio flowbox > flowboxchild:focus,
window.tux-studio flowbox > flowboxchild:active {
  background: none; box-shadow: none; outline: none; border: none; padding: 0; border-radius: 0; }
window.tux-studio button.tool-card, window.tux-studio button.feature, window.tux-studio button.chip,
window.tux-studio button.go, window.tux-studio button.hero-btn, window.tux-studio button.hero-ghost,
window.tux-studio menubutton.hero-ghost > button, window.tux-studio button.theme-btn,
window.tux-studio button.start-btn, window.tux-studio button.rec-btn {
  border: none; background-clip: border-box; outline-offset: 2px; }
@keyframes rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@keyframes pop { from { opacity: 0; transform: scale(.85); } to { opacity: 1; transform: none; } }
@keyframes pulse { 0% { box-shadow: 0 0 0 0 alpha(#e5384f, .45); } 70% { box-shadow: 0 0 0 22px alpha(#e5384f, 0); }
  100% { box-shadow: 0 0 0 0 alpha(#e5384f, 0); } }

/* ---------- baner powitalny ---------- */
.hero { border-radius: 32px; padding: 38px 42px; color: white;
  background: radial-gradient(circle at 88% 10%, alpha(white, .30), transparent 42%),
              radial-gradient(circle at 0% 100%, alpha(#0b3fa8, .35), transparent 55%),
              linear-gradient(135deg, @A 0%, @B 100%);
  box-shadow: 0 30px 60px -34px alpha(@B, .9); transition: all 400ms @E; }
.hero.drag { box-shadow: 0 0 0 4px alpha(white, .9), 0 0 0 9px alpha(@B, .35), 0 30px 60px -30px alpha(@B, 1); }
.hero .hero-title { font-size: 2.35em; font-weight: 800; letter-spacing: -0.035em; }
.hero .hero-sub { font-size: 1.06em; opacity: .9; }
.hero .penguin { -gtk-icon-shadow: 0 18px 30px alpha(#0b3fa8, .35); animation: pop 700ms @E; }
button.hero-btn { background: white; color: @B; font-weight: 800; border-radius: 999px; padding: 11px 24px;
  box-shadow: 0 10px 24px -12px alpha(#0b3fa8, .6); transition: all 300ms @E; }
button.hero-btn:hover { transform: translateY(-2px); box-shadow: 0 16px 30px -12px alpha(#0b3fa8, .7); }
button.hero-btn:active { transform: scale(.97); }
button.hero-ghost, menubutton.hero-ghost > button { background: alpha(white, .16); color: white; font-weight: 700;
  border-radius: 999px; padding: 11px 22px; box-shadow: inset 0 0 0 1px alpha(white, .22); transition: all 300ms @E; }
button.hero-ghost:hover, menubutton.hero-ghost > button:hover { background: alpha(white, .26); }
.file-chip { background: alpha(white, .2); border-radius: 999px; padding: 6px 14px; font-weight: 700;
  box-shadow: inset 0 0 0 1px alpha(white, .2); }
.kbd { border-radius: 8px; padding: 3px 10px; font-weight: 800; background: alpha(@B, .12); color: @B;
  box-shadow: inset 0 -2px alpha(@B, .22); }

/* ---------- filtry kategorii ---------- */
button.chip { border-radius: 999px; padding: 8px 17px; font-weight: 700; background: var(--card-bg-color);
  box-shadow: 0 0 0 1px alpha(currentColor, .07), 0 2px 6px -3px alpha(black, .12); transition: all 300ms @E; }
button.chip image { color: @B; }
button.chip:hover { background: alpha(@B, .07); box-shadow: 0 0 0 1px alpha(@B, .25), 0 6px 14px -8px alpha(@B, .5); }
button.chip:checked { color: white; background: linear-gradient(135deg, @A, @B);
  box-shadow: 0 10px 22px -10px alpha(@B, .9); }
button.chip:checked image { color: white; }

.section-title { font-size: 1.28em; font-weight: 800; letter-spacing: -0.015em; }
.count { font-weight: 700; font-size: .82em; border-radius: 999px; padding: 1px 9px; color: @B;
  background: alpha(@B, .12); }
.section-dot { background: alpha(@B, .12); color: @B; border-radius: 10px; }

/* ---------- karty narzędzi ---------- */
button.tool-card { border-radius: 22px; padding: 15px 17px; background: var(--card-bg-color);
  box-shadow: 0 0 0 1px alpha(currentColor, .06), 0 3px 10px -6px alpha(black, .14);
  animation: rise 520ms @E both; transition: transform 350ms @E, box-shadow 350ms @E, background-color 350ms @E; }
button.tool-card:hover { transform: translateY(-3px); background: mix(var(--card-bg-color), @B, .035);
  box-shadow: 0 0 0 1px alpha(@B, .35), 0 18px 34px -18px alpha(@B, .55); }
button.tool-card:active { transform: scale(.985); transition-duration: 120ms; }
.tool-card.disabled { filter: grayscale(1) opacity(.5); }
.tool-card .title, .feature .title { font-weight: 800; font-size: 1.03em; }
.tool-card .desc { opacity: .62; font-size: .9em; font-weight: 400; }
.bubble { border-radius: 15px; color: white; background: linear-gradient(135deg, @A, @B);
  box-shadow: 0 8px 16px -8px alpha(@B, .8); -gtk-icon-shadow: 0 1px 2px alpha(black, .15); }
.bubble.big { border-radius: 24px; box-shadow: 0 14px 26px -12px alpha(@B, .8); }

/* ---------- popularne ---------- */
button.feature { border-radius: 26px; padding: 22px; min-height: 120px;
  background: linear-gradient(145deg, alpha(@A, .16), alpha(@B, .05) 70%), var(--card-bg-color);
  box-shadow: 0 0 0 1px alpha(@B, .12), 0 6px 18px -14px alpha(@B, .45);
  animation: rise 600ms @E both; transition: all 380ms @E; }
button.feature:hover { transform: translateY(-4px);
  box-shadow: 0 0 0 1px alpha(@B, .4), 0 24px 44px -22px alpha(@B, .75); }
button.feature:active { transform: scale(.985); transition-duration: 120ms; }
.feature .desc { opacity: .66; font-weight: 500; }
.feature .ficon { color: white; background: linear-gradient(135deg, @A, @B); border-radius: 16px;
  box-shadow: 0 10px 20px -10px alpha(@B, .9); }

/* ---------- strona narzędzia ---------- */
.banner { border-radius: 30px; padding: 26px 28px;
  background: linear-gradient(120deg, alpha(@A, .20), alpha(@B, .04) 75%);
  box-shadow: 0 0 0 1px alpha(@B, .14); }
.banner .t { font-size: 2em; font-weight: 800; letter-spacing: -0.035em; }
.local-chip { border-radius: 999px; padding: 4px 12px; font-weight: 700; font-size: .85em;
  background: alpha(@B, .12); color: @B; }
.panel { border-radius: 26px; padding: 8px; background: var(--card-bg-color);
  box-shadow: 0 0 0 1px alpha(currentColor, .06), 0 8px 24px -16px alpha(black, .2); }
.panel .boxed-list { box-shadow: 0 0 0 1px alpha(currentColor, .06); border-radius: 18px; }
.panel-title { font-weight: 800; font-size: 1.02em; margin: 10px 12px 4px 12px; }

button.dropzone { border: 2px dashed alpha(@B, .28); border-radius: 26px; padding: 36px 20px;
  background: alpha(@B, .03); transition: all 380ms @E; }
button.dropzone:hover, button.dropzone.drag { border-color: @B; background: alpha(@B, .08);
  box-shadow: 0 16px 34px -22px alpha(@B, .8); }
button.dropzone.drag { transform: scale(1.01); }
button.dropzone.compact { padding: 12px; }
.drop-icon { border-radius: 999px; color: @B; background: alpha(@B, .12); transition: all 380ms @E; }
button.dropzone:hover .drop-icon { transform: translateY(-3px); }

.badge { border-radius: 10px; font-weight: 800; font-size: .75em; min-width: 42px; min-height: 30px;
  background: alpha(@B, .14); color: @B; }

button.go { color: white; font-weight: 800; min-height: 56px; border-radius: 20px; font-size: 1.1em;
  background: linear-gradient(135deg, @A, @B); box-shadow: 0 16px 30px -16px alpha(@B, .95);
  transition: all 320ms @E; }
button.go:hover { transform: translateY(-2px); box-shadow: 0 22px 36px -16px alpha(@B, 1); }
button.go:active { transform: scale(.98); transition-duration: 120ms; }
button.go:disabled { opacity: .38; box-shadow: none; }

.progress-card, .result-card { border-radius: 24px; padding: 20px; background: var(--card-bg-color);
  box-shadow: 0 0 0 1px alpha(currentColor, .06), 0 10px 28px -18px alpha(black, .25); }
progressbar > trough { min-height: 10px; border-radius: 99px; background: alpha(@B, .12); }
progressbar > trough > progress { min-height: 10px; border-radius: 99px;
  background: linear-gradient(90deg, @A, @B); }
.ok-circle { border-radius: 999px; color: white; background: linear-gradient(135deg, @A, @B);
  box-shadow: 0 12px 24px -10px @B; animation: pop 600ms @E; }
.result-title { font-size: 1.5em; font-weight: 800; letter-spacing: -0.02em; }
.preview { border-radius: 22px; background: alpha(currentColor, .04); }

/* ---------- dyktafon ---------- */
.rec-time { font-size: 3.6em; font-weight: 800; font-feature-settings: "tnum"; letter-spacing: -0.02em; }
button.rec-btn { -gtk-icon-size: 36px; min-width: 96px; min-height: 96px; border-radius: 999px; padding: 0;
  color: white; background: linear-gradient(135deg, @A, @B); box-shadow: 0 16px 32px -14px @B;
  transition: all 350ms @E; }
button.rec-btn:hover { transform: scale(1.04); }
button.rec-btn.recording { background: linear-gradient(135deg, #ff7a7a, #e5384f); animation: pulse 1.4s ease-in-out infinite; }
.pill-chip { border-radius: 999px; padding: 6px 14px; background: alpha(@B, .12); color: @B; font-weight: 700; }
button.start-btn { color: white; font-weight: 800; border-radius: 999px; padding: 12px 26px;
  background: linear-gradient(135deg, @A, @B); box-shadow: 0 14px 28px -14px @B; }

/* ---------- drobiazgi: płynne przewijanie i pole wyszukiwania ---------- */
button.theme-btn { border-radius: 999px; transition: all 300ms @E; }
button.theme-btn:hover { background: alpha(@B, .12); color: @B; }
searchbar entry, headerbar entry { border-radius: 999px; transition: all 300ms @E; }
headerbar entry:focus-within { box-shadow: 0 0 0 3px alpha(@B, .25); }
""".replace('@A', BLUE_A).replace('@B', BLUE_B).replace('@E', EASE)


def dark_css():
    """Dodatki dla ciemnego motywu: akcenty w jaśniejszym odcieniu, żeby nie ginęły na ciemnym tle."""
    css = [f'''
button.chip.g-{g} image, .section-dot.g-{g}, .count.g-{g}, .badge.g-{g}, .drop-icon.g-{g} {{ color: {a}; }}
.section-dot.g-{g}, .count.g-{g}, .badge.g-{g}, .drop-icon.g-{g} {{ background: alpha({a}, .16); }}'''
           for g, (a, b) in PALETTE.items()]
    css.append('''
window.tux-studio { --window-bg-color: #17181c; --view-bg-color: #1d1e23; --card-bg-color: #23252b;
  --headerbar-bg-color: #17181c; --popover-bg-color: #23252b; --dialog-bg-color: #1d1e23;
  --headerbar-backdrop-color: #17181c; background-color: #17181c; }
window.tux-studio headerbar { background-color: #17181c; box-shadow: inset 0 -1px alpha(white, .06); }''')
    css.append(f'''
.local-chip, .kbd, .pill-chip {{ color: {BLUE_A}; background: alpha({BLUE_A}, .14); }}
button.go:disabled {{ opacity: .3; }}''')
    return ''.join(css)


def palette_css():
    css = [CSS]
    for g, (a, b) in PALETTE.items():
        css.append(f'''
.bubble.g-{g}, .feature.g-{g} .ficon {{ background: linear-gradient(135deg, {a}, {b});
  box-shadow: 0 8px 16px -8px alpha({b}, .8); }}
button.chip.g-{g} image, .section-dot.g-{g}, .count.g-{g}, .badge.g-{g}, .drop-icon.g-{g} {{ color: {b}; }}
.section-dot.g-{g}, .count.g-{g}, .badge.g-{g}, .drop-icon.g-{g} {{ background: alpha({b}, .13); }}
button.tool-card.g-{g}:hover {{ background: mix(var(--card-bg-color), {b}, .045);
  box-shadow: 0 0 0 1px alpha({b}, .4), 0 18px 34px -18px alpha({b}, .6); }}
.banner.g-{g} {{ background: linear-gradient(120deg, alpha({a}, .24), alpha({b}, .04) 75%);
  box-shadow: 0 0 0 1px alpha({b}, .16); }}
button.dropzone.g-{g} {{ border-color: alpha({b}, .3); }}
button.dropzone.g-{g}:hover, button.dropzone.g-{g}.drag {{ border-color: {b}; background: alpha({b}, .08); }}
''')
        css.append(f'''
button.feature.g-{g} {{ background: linear-gradient(145deg, alpha({a}, .18), alpha({b}, .04) 70%), var(--card-bg-color);
  box-shadow: 0 0 0 1px alpha({b}, .14), 0 6px 18px -14px alpha({b}, .5); }}
button.feature.g-{g}:hover {{ box-shadow: 0 0 0 1px alpha({b}, .45), 0 24px 44px -22px alpha({b}, .75); }}
''')
    return ''.join(css)


def fold(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn') \
        .replace('ł', 'l')


def human_size(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return f'{n:.0f} {unit}' if unit == 'B' else f'{n:.1f} {unit}'.replace('.', ',')
        n /= 1024


def file_size(p):
    try:
        if os.path.isdir(p):
            return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(p) for f in fs)
        return os.path.getsize(p)
    except OSError:
        return 0


def bubble(icon, group, size=44, icon_size=22):
    b = Gtk.Image(icon_name=icon, pixel_size=icon_size, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    b.set_size_request(size, size)
    b.add_css_class('bubble')
    b.add_css_class(f'g-{group}')
    if size >= 60:
        b.add_css_class('big')
    return b


def file_group(path):
    return CAT_GROUP.get(core.category(path), 'convert')


def ext_badge(path):
    ext = 'DIR' if os.path.isdir(path) else (core.ext_of(path)[:4].upper() or '?')
    lab = Gtk.Label(label=ext, valign=Gtk.Align.CENTER)
    lab.add_css_class('badge')
    lab.add_css_class(f'g-{file_group(path)}')
    return lab


def label(text, *classes, **kw):
    lab = Gtk.Label(label=text, xalign=kw.pop('xalign', 0), **kw)
    for c in classes:
        lab.add_css_class(c)
    return lab


class ToolCard(Gtk.Button):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.add_css_class('tool-card')
        self.add_css_class(f'g-{tool.group}')
        missing = tool.missing()
        if missing:
            self.add_css_class('disabled')
        desc = tool.desc if not missing else 'Wymaga dodatku: ' + ', '.join(missing)
        box = Gtk.Box(spacing=14)
        box.append(bubble(tool.icon, tool.group))
        txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER)
        txt.append(label(tool.name, 'title', wrap=True, max_width_chars=18))
        txt.append(label(desc, 'desc', wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END,
                         max_width_chars=22, width_chars=18))
        box.append(txt)
        self.set_child(box)
        self.search = fold(f'{tool.name} {tool.desc} {core.CAT_NAMES.get(tool.group, "")}')


class FeatureCard(Gtk.Button):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.add_css_class('feature')
        self.add_css_class(f'g-{tool.group}')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        ic = Gtk.Image(icon_name=tool.icon, pixel_size=24, halign=Gtk.Align.START)
        ic.set_size_request(46, 46)
        ic.add_css_class('ficon')
        box.append(ic)
        box.append(label(tool.name, 'title'))
        box.append(label(tool.desc, 'desc', wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END,
                         max_width_chars=28))
        self.set_child(box)


def reveal(child):
    r = Gtk.Revealer(child=child, transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN, transition_duration=280)
    return r


class ToolPage(Adw.NavigationPage):
    def __init__(self, win, tool, files=()):
        super().__init__(title=tool.name, tag=tool.id)
        self.win, self.tool = win, tool
        g = tool.group
        self.files = [f for f in files if tool.accepts_files([f]) or tool.multi]
        self.values = tool.defaults()
        self.choice_rows = []
        self.ctx = None
        self._pulse = 0

        tv = Adw.ToolbarView(top_bar_style=Adw.ToolbarStyle.FLAT)
        tv.add_top_bar(Adw.HeaderBar(show_title=False))
        bpbin = Adw.BreakpointBin(width_request=360, height_request=400)
        bpbin.add_css_class('page')
        bpbin.add_css_class(f'g-{g}')
        self.set_child(bpbin)
        bpbin.set_child(tv)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        tv.set_content(scroll)
        clamp = Adw.Clamp(maximum_size=1100, valign=Gtk.Align.START, margin_top=4, margin_bottom=40,
                          margin_start=24, margin_end=24)
        scroll.set_child(clamp)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        clamp.set_child(self.body)

        # baner narzędzia
        ban = Gtk.Box(spacing=20)
        ban.add_css_class('banner')
        ban.add_css_class(f'g-{g}')
        ban.append(bubble(tool.icon, g, 72, 34))
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=6, hexpand=True)
        tb.append(label(tool.name, 't'))
        tb.append(label(tool.desc, 'dim-label', wrap=True))
        chip = label('🔒 Lokalnie – bez wysyłania plików', 'local-chip', halign=Gtk.Align.START)
        tb.append(chip)
        ban.append(tb)
        self.body.append(ban)

        missing = tool.missing()
        if missing:
            self._missing_box(missing)
            return
        if tool.page == 'recorder':
            self.body.append(Recorder(win))
            return
        if tool.page == 'screencast':
            self._screencast_box()
            return

        cols = Gtk.Box(spacing=24)
        self.body.append(cols)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 860sp'))
        bp.add_setter(cols, 'orientation', Gtk.Orientation.VERTICAL)
        bpbin.add_breakpoint(bp)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, hexpand=True)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, width_request=360)
        cols.append(left)
        cols.append(right)

        # podgląd na żywo (narzędzia do zdjęć)
        self.prev_gen = 0
        self.prev_timer = 0
        self.prev_src = None
        self.prev_ctx = core.Ctx()
        self.connect('destroy', lambda *_: self.prev_ctx.cleanup())
        self.preview = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, height_request=380, visible=False)
        self.preview.add_css_class('preview')
        self.preview.set_overflow(Gtk.Overflow.HIDDEN)
        self.prev_spin = Adw.Spinner(halign=Gtk.Align.END, valign=Gtk.Align.START, margin_top=12, margin_end=12,
                                     visible=False)
        ov = Gtk.Overlay(child=self.preview)
        ov.add_overlay(self.prev_spin)
        left.append(ov)
        # podpis pod podglądem kartki (Druk): papier, orientacja, liczba stron/obrazów albo powód błędu
        self.prev_caption = label('', 'dim-label', xalign=0.5, wrap=True, visible=False)
        left.append(self.prev_caption)

        # strefa upuszczania
        self.drop = Gtk.Button()
        self.drop.add_css_class('dropzone')
        self.drop.add_css_class(f'g-{g}')
        dz = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.drop_icon = Gtk.Image(icon_name='folder-download-symbolic', pixel_size=30, halign=Gtk.Align.CENTER)
        self.drop_icon.set_size_request(72, 72)
        self.drop_icon.add_css_class('drop-icon')
        self.drop_icon.add_css_class(f'g-{g}')
        dz.append(self.drop_icon)
        self.drop_lab = label('Przeciągnij pliki tutaj', 'title-3', xalign=0.5)
        dz.append(self.drop_lab)
        hint = 'albo kliknij, żeby wybrać z dysku' + (f' · co najmniej {tool.min_files}' if tool.min_files > 1 else '')
        self.drop_hint = label(hint, 'dim-label', xalign=0.5)
        dz.append(self.drop_hint)
        self.drop.set_child(dz)
        self.drop.connect('clicked', lambda *_: self._pick_files())
        dt = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        dt.connect('drop', self._on_drop)
        dt.connect('enter', lambda *_: (self.drop.add_css_class('drag'), Gdk.DragAction.COPY)[1])
        dt.connect('leave', lambda *_: self.drop.remove_css_class('drag'))
        self.drop.add_controller(dt)
        left.append(self.drop)

        self.files_group = Adw.PreferencesGroup(title='Pliki')
        left.append(self.files_group)
        self.file_rows = []

        # panel ustawień
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panel.add_css_class('panel')
        if tool.opts:
            panel.append(label('Ustawienia', 'panel-title'))
            lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
            lb.add_css_class('boxed-list')
            self.opt_rows = []
            for o in tool.opts:
                r = self._opt_row(o)
                self.opt_rows.append((o, r))
                lb.append(r)
            self._update_visibility()
            panel.append(lb)
        olb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        if not (tool.inplace or tool.report):
            panel.append(label('Zapis', 'panel-title'))
        olb.add_css_class('boxed-list')
        self.out_row = Adw.ActionRow(title='Zapisz wyniki', subtitle='Obok oryginalnych plików')
        self.out_row.add_prefix(Gtk.Image(icon_name='folder-symbolic'))
        ob = Gtk.Button(label='Zmień', valign=Gtk.Align.CENTER)
        ob.add_css_class('flat')
        ob.connect('clicked', lambda *_: self._pick_outdir())
        self.out_row.add_suffix(ob)
        self.outdir = None
        olb.append(self.out_row)
        if not (tool.inplace or tool.report):
            panel.append(olb)
        if tool.opts or not (tool.inplace or tool.report):
            right.append(panel)

        self.start = Gtk.Button(child=Adw.ButtonContent(icon_name='media-playback-start-symbolic',
                                                        label=tool.name))
        self.start.add_css_class('go')
        self.start.add_css_class(f'g-{g}')
        self.start.connect('clicked', lambda *_: self._run())
        right.append(self.start)
        if tool.note:
            right.append(label('ℹ️  ' + tool.note, 'dim-label', wrap=True))

        pc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        pc.add_css_class('progress-card')
        prow = Gtk.Box(spacing=10)
        prow.append(Adw.Spinner())
        self.prog_lab = label('Start…', hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE)
        prow.append(self.prog_lab)
        cancel = Gtk.Button(label='Anuluj')
        cancel.add_css_class('flat')
        cancel.connect('clicked', lambda *_: self.ctx and self.ctx.cancel())
        prow.append(cancel)
        pc.append(prow)
        self.prog = Gtk.ProgressBar()
        self.prog.add_css_class(f'g-{g}')
        pc.append(self.prog)
        self.prog_rev = reveal(pc)
        right.append(self.prog_rev)

        rc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        rc.add_css_class('result-card')
        rh = Gtk.Box(spacing=14)
        ok = Gtk.Image(icon_name='object-select-symbolic', pixel_size=26, valign=Gtk.Align.START)
        ok.set_size_request(52, 52)
        ok.add_css_class('ok-circle')
        rh.append(ok)
        rt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        rt.append(label('Gotowe!', 'result-title'))
        self.res_sub = label('', 'dim-label')
        self.res_sub.set_wrap(True)
        rt.append(self.res_sub)
        rh.append(rt)
        rc.append(rh)
        self.res_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.res_list.add_css_class('boxed-list')
        rc.append(self.res_list)
        self.res_rev = reveal(rc)
        right.append(self.res_rev)
        self._refresh_files()

    # ----------------------------------------------------------- UI pomocnicze
    def _missing_box(self, missing):
        st = Adw.StatusPage(icon_name='dialog-information-symbolic', title='Brakuje programu',
                            description='To narzędzie potrzebuje darmowego dodatku.' +
                            ('' if osdep.WINDOWS else ' Wklej w terminalu:'))
        cmd = self.tool.install or osdep.install_hint(missing)
        row = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        lab = Gtk.Label(label=cmd, selectable=True)
        lab.add_css_class('monospace')
        lab.add_css_class('pill-chip')
        cp = Gtk.Button(icon_name='edit-copy-symbolic', tooltip_text='Kopiuj')
        cp.add_css_class('flat')
        cp.connect('clicked', lambda *_: (self.get_clipboard().set(cmd), self.win.toast('Skopiowano polecenie')))
        row.append(lab)
        row.append(cp)
        st.set_child(row)
        self.body.append(st)

    def _set(self, key, val):
        self.values[key] = val
        self._schedule_preview()
        self._update_visibility()
        if self.tool.names and self.file_rows:
            self._update_names()

    def _update_visibility(self):
        """Pokaż tylko opcje dotyczące wybranego trybu (Opt.show_if)."""
        for o, row in getattr(self, 'opt_rows', []):
            if o.show_if:
                key, vals = o.show_if
                row.set_visible(self.values.get(key) in vals)

    def _update_names(self):
        """Podgląd nowych nazw przy każdym pliku (narzędzia z Tool.names, np. zmiana nazw)."""
        try:
            names = self.tool.names(self.files, self.values)
        except Exception as e:  # np. niepełne opcje w trakcie wpisywania
            names = [f'⚠ {e}'] * len(self.files)
        for row, f, new in zip(self.file_rows, self.files, names):
            same = new == os.path.basename(f)
            row.set_subtitle(GLib.markup_escape_text('bez zmian' if same else f'→ {new}'))

    # ----------------------------------------------------------- podgląd
    def _schedule_preview(self):
        if not getattr(self, 'preview', None) or not self.tool.preview:
            return
        if self.prev_timer:
            GLib.source_remove(self.prev_timer)
        self.prev_timer = GLib.timeout_add(110, self._render_preview)

    def _render_preview(self):
        self.prev_timer = 0
        if self.tool.preview == 'pdf':
            return self._render_page_preview()
        imgs = [f for f in self.files if core.category(f) == 'image']
        if not imgs:
            self.preview.set_visible(False)
            return False
        src = imgs[0]
        self.prev_gen += 1
        gen, values = self.prev_gen, dict(self.values)
        self.prev_spin.set_visible(True)

        def work():
            try:
                if self.prev_src is None or self.prev_src[0] != src:  # mała kopia = podgląd w ułamku sekundy
                    small = self.prev_ctx.tmp(f'podglad{gen}.png')
                    subprocess.run(['magick', core._img_input(src, self.prev_ctx, True), '-auto-orient',
                                    '-resize', '900x900>', small], check=True, capture_output=True)
                    self.prev_src = (src, small)
                outd = self.prev_ctx.tmp(f'g{gen}')
                os.makedirs(outd, exist_ok=True)
                outs = self.tool.run([self.prev_src[1]], values, core.Ctx(outd))
                GLib.idle_add(self._show_preview, gen, outs[0])
            except Exception:
                GLib.idle_add(self._show_preview, gen, None)
        threading.Thread(target=work, daemon=True).start()
        return False

    def _render_page_preview(self):
        """Podgląd kartki: narzędzie robi PDF w niskiej rozdzielczości, pokazujemy strony jak na wydruku."""
        if not self.files:
            self.preview.set_visible(False)
            self.prev_caption.set_visible(False)
            return False
        self.prev_gen += 1
        gen, values, files = self.prev_gen, dict(self.values), list(self.files)
        self.prev_spin.set_visible(True)

        def work():
            try:
                outd = self.prev_ctx.tmp(f'g{gen}')
                os.makedirs(outd, exist_ok=True)
                pdf = self.tool.run(files, values | {'_dpi': 72}, core.Ctx(outd))[0]
                subprocess.run(['pdftoppm', '-r', '45', '-png', pdf, os.path.join(outd, 'p')], check=True,
                               capture_output=True)
                pages = sorted(f for f in os.listdir(outd) if f.startswith('p') and f.endswith('.png'))
                info = subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout
                w, h = map(float, re.search(r'Page size:\s+([\d.]+) x ([\d.]+)', info).groups())
                n = len(pages)
                shown = [os.path.join(outd, p) for p in pages[:4]]
                # kartka z cieniem, strony obok siebie (maks. 4)
                png = os.path.join(outd, 'podglad.png')
                subprocess.run(['magick', *shown, '-bordercolor', '#d0d0d6', '-border', '1',
                                '(', '+clone', '-background', 'black', '-shadow', '35x6+0+4', ')', '+swap',
                                '-background', 'none', '-layers', 'merge', '+repage',
                                '-bordercolor', 'none', '-border', '10', '+append', png] if n == 1 else
                               ['magick', *[a for p in shown for a in (p, '-bordercolor', '#d0d0d6', '-border', '1',
                                                                    '-bordercolor', 'none', '-border', '10')],
                                '-background', 'none', '+append', png], check=True, capture_output=True)
                paper = {'a4': 'A4', 'a5': 'A5', 'letter': 'Letter'}[values['paper']]
                cap = f'{paper} {"pionowo" if w < h else "poziomo"} · {n} {"strona" if n == 1 else "strony" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "stron"}'
                lst = subprocess.run(['pdfimages', '-list', pdf], capture_output=True, text=True).stdout
                k = sum(1 for line in lst.splitlines()[2:] if line.split()[2:3] == ['image'])
                cap += f' · {k} ' + ('zdjęcie' if k == 1 else 'zdjęcia' if 2 <= k % 10 <= 4 and not 12 <= k % 100 <= 14
                                     else 'zdjęć')
                if n > 4:
                    cap += ' (pokazuję 4 pierwsze strony)'
                cap += '  ·  podgląd – wydruk będzie w 300 dpi'
                GLib.idle_add(self._show_page_preview, gen, png, cap)
            except Exception as e:
                msg = str(e) if isinstance(e, core.ToolError) else f'Nie udało się zrobić podglądu: {e}'
                GLib.idle_add(self._show_page_preview, gen, None, '⚠ ' + msg)
        threading.Thread(target=work, daemon=True).start()
        return False

    def _show_page_preview(self, gen, png, caption):
        if gen != self.prev_gen:
            return False
        self.prev_caption.set_label(caption)
        self.prev_caption.set_visible(True)
        if not png:
            self.prev_spin.set_visible(False)
            self.preview.set_visible(False)
            return False
        return self._show_preview(gen, png)

    def _show_preview(self, gen, path):
        if gen != self.prev_gen:
            return False  # przyszedł nowszy podgląd
        self.prev_spin.set_visible(False)
        if path:
            self.preview.set_filename(path)
            self.preview.set_visible(True)
        for old in range(max(1, gen - 20), gen):  # usuń stare podglądy
            shutil.rmtree(self.prev_ctx.tmp(f'g{old}'), ignore_errors=True)
        return False

    def _screencast_box(self):
        if osdep.WINDOWS:
            desc = ('Windows ma wbudowane nagrywanie ekranu w <b>Narzędziu wycinania</b>: wybierz „Nagraj”, '
                    'zaznacz fragment ekranu i kliknij „Start”. Nagranie trafi do <b>Wideo → Nagrania ekranu</b>.'
                    '\n\nSkrót: <b>Win + Shift + R</b>')
        else:
            desc = ('GNOME ma wbudowany rejestrator: wybierz cały ekran, okno albo zaznacz '
                    'fragment i kliknij czerwony przycisk. Nagranie trafi do '
                    '<b>Wideo → Nagrania ekranu</b>.\n\nSkrót: <b>Ctrl + Shift + Alt + R</b>')
        st = Adw.StatusPage(icon_name='camera-video-symbolic', title='Nagrywanie ekranu', description=desc)
        b = Gtk.Button(label='Zacznij nagrywanie', halign=Gtk.Align.CENTER)
        b.add_css_class('start-btn')

        def go(*_):
            if osdep.WINDOWS:
                try:
                    os.startfile('ms-screenclip:?type=recording')
                except (OSError, AttributeError):
                    self.win.toast('Wciśnij Win + Shift + R', 6)
                return
            try:
                Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
                    'org.gnome.Shell', '/io/github/tuxstudio/Shell', 'io.github.tuxstudio.Shell1',
                    'OpenScreenRecorder', None, None, Gio.DBusCallFlags.NONE, 1000, None)
            except GLib.Error:
                self.win.toast('Wciśnij Ctrl + Shift + Alt + R (rozszerzenie Tux działa po ponownym zalogowaniu)', 6)
        b.connect('clicked', go)
        st.set_child(b)
        self.body.append(st)

    def _opt_row(self, o):
        if o.kind == 'slider':
            row = Adw.ActionRow(title=o.label)
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, o.lo, o.hi, o.step)
            sc.set_value(o.default)
            sc.set_hexpand(True)
            sc.set_size_request(260, -1)
            sc.set_draw_value(True)
            sc.set_digits(1 if o.step < 1 else 0)
            sc.set_value_pos(Gtk.PositionType.RIGHT)
            if o.lo < o.default < o.hi:
                sc.add_mark(o.default, Gtk.PositionType.BOTTOM, None)
            sc.connect('value-changed', lambda w: self._set(o.key, w.get_value()))
            reset = Gtk.Button(icon_name='edit-undo-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Przywróć')
            reset.add_css_class('flat')
            reset.connect('clicked', lambda *_: sc.set_value(o.default))
            row.add_suffix(sc)
            row.add_suffix(reset)
            return row
        if o.kind == 'choice':
            row = Adw.ComboRow(title=o.label)
            row.keys = []
            row.connect('notify::selected', lambda r, _: r.keys and r.get_selected() < len(r.keys) and
                        self._set(o.key, r.keys[r.get_selected()]))
            self.choice_rows.append((o, row))
            self._fill_choices(o, row)
            return row
        if o.kind == 'bool':
            row = Adw.SwitchRow(title=o.label, active=bool(o.default))
            row.connect('notify::active', lambda r, _: self._set(o.key, r.get_active()))
            return row
        if o.kind == 'number':
            row = Adw.SpinRow.new_with_range(o.lo, o.hi, o.step)
            row.set_digits(o.digits if o.digits is not None else (1 if o.step < 1 else 0))
            row.set_title(o.label)
            row.set_value(o.default)
            row.connect('notify::value', lambda r, _: self._set(o.key, r.get_value()))
            return row
        if o.kind == 'file':
            row = Adw.ActionRow(title=o.label, subtitle='Nie wybrano')
            b = Gtk.Button(label='Wybierz…', valign=Gtk.Align.CENTER)
            b.add_css_class('flat')

            def pick(*_):
                dlg = Gtk.FileDialog(title=o.label)

                def done(d, res):
                    try:
                        p = d.open_finish(res).get_path()
                    except GLib.Error:
                        return
                    self.values[o.key] = p
                    row.set_subtitle(os.path.basename(p))
                dlg.open(self.win, None, done)
            b.connect('clicked', pick)
            row.add_suffix(b)
            return row
        cls = Adw.PasswordEntryRow if o.kind == 'password' else Adw.EntryRow
        row = cls(title=o.label + (f'  ({o.hint})' if o.hint else ''))
        row.set_text(str(o.default or ''))
        row.connect('changed', lambda r: self._set(o.key, r.get_text()))
        return row

    def _fill_choices(self, o, row):
        """Pokaż tylko wybory pasujące do dodanych plików (np. TXT nie da się zapisać jako XLSX)."""
        choices = o.available(self.files)
        keys = [k for k, _ in choices]
        if keys == row.keys:
            return
        cur = self.values.get(o.key)
        want = cur if cur in keys else (o.default if o.default in keys else keys[0])
        row.keys = []  # na czas podmiany modelu ignoruj notify::selected
        row.set_model(Gtk.StringList.new([lbl for _, lbl in choices]))
        row.keys = keys
        row.set_selected(keys.index(want))
        self._set(o.key, want)

    def _pick_files(self):
        dlg = Gtk.FileDialog(title='Wybierz pliki')
        exts = sorted(e for e, c in core.EXT.items() if c in self.tool.accepts or e in self.tool.accepts)
        if exts:
            f = Gtk.FileFilter(name='Obsługiwane pliki')
            for e in exts:
                f.add_suffix(e)
            store = Gio.ListStore.new(Gtk.FileFilter)
            store.append(f)
            dlg.set_filters(store)

        def done(d, res):
            try:
                files = d.open_multiple_finish(res)
            except GLib.Error:
                return
            self.add_files([files.get_item(i).get_path() for i in range(files.get_n_items())])
        dlg.open_multiple(self.win, None, done)

    def _pick_outdir(self):
        def done(d, res):
            try:
                self.outdir = d.select_folder_finish(res).get_path()
            except GLib.Error:
                return
            self.out_row.set_subtitle(self.outdir)
        Gtk.FileDialog(title='Gdzie zapisać?').select_folder(self.win, None, done)

    # ----------------------------------------------------------- uruchamianie
    def _start_label(self):
        n = len(self.files)
        return self.tool.name if n <= 1 or self.tool.multi else f'{self.tool.name} · {core.plural_files(n)}'

    def _refresh_files(self):
        for o, row in self.choice_rows:
            self._fill_choices(o, row)
        for r in self.file_rows:
            self.files_group.remove(r)
        self.file_rows = []
        for i, f in enumerate(self.files):
            row = Adw.ActionRow(title=GLib.markup_escape_text(os.path.basename(f)),
                                subtitle=human_size(file_size(f)))
            row.add_prefix(ext_badge(f))
            if self.tool.multi and len(self.files) > 1:
                for icon, d in (('go-up-symbolic', -1), ('go-down-symbolic', 1)):
                    b = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, sensitive=0 <= i + d < len(self.files))
                    b.add_css_class('flat')
                    b.connect('clicked', lambda _b, i=i, d=d: self._move(i, d))
                    row.add_suffix(b)
            rm = Gtk.Button(icon_name='window-close-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Usuń z listy')
            rm.add_css_class('flat')
            rm.connect('clicked', lambda _b, f=f: (self.files.remove(f), self._refresh_files()))
            row.add_suffix(rm)
            self.files_group.add(row)
            self.file_rows.append(row)
        if self.tool.names and self.files:
            self._update_names()
        has = bool(self.files)
        self.files_group.set_visible(has)
        self.files_group.set_title('Pliki' if not has else f'Pliki · {core.plural_files(len(self.files))}')
        self.drop_hint.set_visible(not has)
        self.drop_icon.set_visible(not has)
        (self.drop.add_css_class if has else self.drop.remove_css_class)('compact')
        self.drop_lab.set_label('＋  Dodaj kolejne pliki' if has and self.tool.multi else
                                '↻  Zamień plik' if has else 'Przeciągnij pliki tutaj')
        ok = len(self.files) >= self.tool.min_files and self.tool.accepts_files(self.files)
        self.start.set_sensitive(ok)
        self.start.get_child().set_label(self._start_label())
        self._schedule_preview()

    def _move(self, i, d):
        self.files[i], self.files[i + d] = self.files[i + d], self.files[i]
        self._refresh_files()

    def add_files(self, paths):
        bad = [p for p in paths if not self.tool.accepts_files([p])]
        good = [p for p in paths if p not in bad and p not in self.files]
        if bad:
            self.win.toast(f'Pominięto {core.plural_files(len(bad))} – to narzędzie ich nie obsługuje')
        self.files = good[:1] if (not self.tool.multi and self.tool.preview) else self.files + good
        self._refresh_files()

    def _on_drop(self, target, value, x, y):
        self.drop.remove_css_class('drag')
        self.add_files([f.get_path() for f in value.get_files() if f.get_path()])
        return True

    def _run(self):
        self.ctx = core.Ctx(self.outdir)
        self.start.set_sensitive(False)
        self.res_rev.set_reveal_child(False)
        self.prog_rev.set_reveal_child(True)
        self.prog.set_fraction(0)
        self.prog_lab.set_label('Start…')
        single = self.tool.multi or len(self.files) == 1
        self._pulse = GLib.timeout_add(90, lambda: (self.prog.pulse(), True)[1]) if single else 0
        files, values, ctx = list(self.files), dict(self.values), self.ctx

        def progress(i, n, name):
            GLib.idle_add(self._progress, i, n, name)

        def work():
            try:
                outs = self.tool.run(files, values, ctx, progress)
                GLib.idle_add(self._finished, outs, None)
            except Exception as e:  # komunikat dla użytkownika zamiast cichej awarii
                GLib.idle_add(self._finished, [], str(e))
        threading.Thread(target=work, daemon=True).start()

    def _progress(self, i, n, name):
        self.prog_lab.set_label(f'{name}' + (f'  ·  {i + 1} z {n}' if n > 1 else ''))
        if n > 1 and not self._pulse:
            self.prog.set_fraction(i / n)

    def _finished(self, outs, err):
        if self._pulse:
            GLib.source_remove(self._pulse)
            self._pulse = 0
        self.prog_rev.set_reveal_child(False)
        self.start.set_sensitive(True)
        if err:
            self.win.toast(f'Nie udało się: {err}', 6)
            return False
        if self.tool.inplace:
            return self._finished_inplace(outs)
        if self.tool.report:
            return self._finished_report(outs)
        self.res_list.remove_all()
        before = sum(file_size(f) for f in self.files)
        after = sum(file_size(o) for o in outs)
        sub = f'Zapisano {core.plural_files(len(outs))}'
        if before and after and after < before * 0.97:
            sub += f' · {int(100 - after * 100 / before)}% mniej ({human_size(before)} → {human_size(after)})'
        self.res_sub.set_label(sub)
        for o in outs:
            row = Adw.ActionRow(title=GLib.markup_escape_text(os.path.basename(o)), subtitle=human_size(file_size(o)))
            row.add_prefix(ext_badge(o))
            ob = Gtk.Button(label='Otwórz', valign=Gtk.Align.CENTER)
            ob.add_css_class('flat')
            ob.connect('clicked', lambda _b, o=o: Gtk.FileLauncher.new(Gio.File.new_for_path(o)).launch(
                self.win, None, None))
            fb = Gtk.Button(icon_name='folder-open-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Pokaż w folderze')
            fb.add_css_class('flat')
            fb.connect('clicked', lambda _b, o=o: show_in_folder([o]))
            row.add_suffix(ob)
            row.add_suffix(fb)
            self.res_list.append(row)
        self.res_rev.set_reveal_child(True)
        return False


    def _finished_report(self, reports):
        """Raport (np. strony kolorowe): wiersze z liczbą stron i numerami do skopiowania."""
        self.res_list.remove_all()
        self.res_sub.set_label('  ·  '.join(f'{os.path.basename(r["file"])}: {r["pages"]} stron' for r in reports))
        for r in reports:
            if len(reports) > 1:
                head = Adw.ActionRow(title=GLib.markup_escape_text(os.path.basename(r['file'])))
                head.add_css_class('property')
                self.res_list.append(head)
            for name, ex, pages in r['groups']:
                rng = core._ranges(pages)
                row = Adw.ActionRow(title=f'{name}  <span alpha="60%">{GLib.markup_escape_text(ex)}</span>',
                                    subtitle=f'Strony: {rng}' if rng else 'brak', subtitle_selectable=True)
                row.set_subtitle_lines(0)
                n = Gtk.Label(label=str(len(pages)), valign=Gtk.Align.CENTER)
                n.add_css_class('title-2')
                if not pages:
                    n.add_css_class('dim-label')
                row.add_suffix(n)
                cp = Gtk.Button(icon_name='edit-copy-symbolic', valign=Gtk.Align.CENTER, sensitive=bool(pages),
                                tooltip_text='Kopiuj numery stron (do okna drukowania)')
                cp.add_css_class('flat')
                cp.connect('clicked', lambda _b, t=rng: (self.get_clipboard().set(t), self.win.toast('Skopiowano numery stron')))
                row.add_suffix(cp)
                self.res_list.append(row)
        self.res_rev.set_reveal_child(True)
        return False

    def _finished_inplace(self, outs):
        """Zmiana nazw: lista plików pokazuje nowe nazwy, toast z „Cofnij”."""
        pairs = [(a, b) for a, b in zip(self.files, outs) if a != b]
        self.files = list(outs)
        self._refresh_files()
        if not pairs:
            self.win.toast('Nic nie zmieniono – nazwy są już takie same')
            return False
        t = Adw.Toast(title=f'Zmieniono nazwy: {core.plural_files(len(pairs))}', button_label='Cofnij', timeout=10)
        t.connect('button-clicked', lambda *_: self._undo_rename(pairs))
        self.win.toaster.add_toast(t)
        return False

    def _undo_rename(self, pairs):
        back, bad = {}, []
        for old, new in pairs:
            try:
                if os.path.exists(old):
                    raise OSError('nazwa jest już zajęta')
                os.rename(new, old)
                back[new] = old
            except OSError as e:
                bad.append(f'{os.path.basename(new)}: {e.strerror or e}')
        self.files = [back.get(f, f) for f in self.files]
        self._refresh_files()
        self.win.toast('Przywrócono poprzednie nazwy' if not bad else 'Nie wszystko cofnięto: ' + '; '.join(bad), 5)


class Recorder(Gtk.Box):
    """Dyktafon: pw-record (Linux) albo ffmpeg+dshow (Windows) do WAV, potem konwersja do wybranego formatu."""

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=22, margin_top=12)
        self.win, self.proc, self.t0, self.timer = win, None, 0, 0
        self.time = Gtk.Label(label='00:00')
        self.time.add_css_class('rec-time')
        self.btn = Gtk.Button(icon_name='media-record-symbolic', halign=Gtk.Align.CENTER, tooltip_text='Nagrywaj')
        self.btn.add_css_class('rec-btn')
        self.btn.connect('clicked', lambda *_: self.stop() if self.proc else self.start())
        self.hint = Gtk.Label(label='Kliknij, żeby zacząć nagrywanie z mikrofonu')
        self.hint.add_css_class('dim-label')
        grp = Adw.PreferencesGroup()
        self.fmt = Adw.ComboRow(title='Format', model=Gtk.StringList.new(['MP3', 'M4A', 'OPUS', 'WAV']))
        grp.add(self.fmt)
        self.dir = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC) or os.path.expanduser('~')
        drow = Adw.ActionRow(title='Zapisz w', subtitle=self.dir)
        drow.add_prefix(Gtk.Image(icon_name='folder-music-symbolic'))
        grp.add(drow)
        self.results = Adw.PreferencesGroup(title='Nagrania', visible=False)
        for w in (self.time, self.btn, self.hint, grp, self.results):
            self.append(w)

    def start(self):
        self.ctx = core.Ctx()
        self.wav = self.ctx.tmp('nagranie.wav')
        try:
            self.proc = osdep.start_recording(self.wav)
        except OSError as e:
            self.win.toast(f'Nie mogę nagrywać: {e}')
            return
        self.t0 = time.monotonic()
        self.btn.add_css_class('recording')
        self.btn.set_icon_name('media-playback-stop-symbolic')
        self.hint.set_label('Nagrywam… kliknij, żeby zakończyć')
        self.fmt.set_sensitive(False)
        self.timer = GLib.timeout_add(250, self._tick)

    def _tick(self):
        s = int(time.monotonic() - self.t0)
        self.time.set_label(f'{s // 60:02d}:{s % 60:02d}')
        return True

    def stop(self):
        osdep.stop_recording(self.proc)
        self.proc = None
        GLib.source_remove(self.timer)
        self.btn.remove_css_class('recording')
        self.btn.set_icon_name('media-record-symbolic')
        self.fmt.set_sensitive(True)
        self.hint.set_label('Zapisuję…')
        fmt = ['mp3', 'm4a', 'opus', 'wav'][self.fmt.get_selected()]
        name = 'Nagranie ' + time.strftime('%Y-%m-%d %H.%M.%S')
        out = core.unique(os.path.join(self.dir, f'{name}.{fmt}'))
        wav = self.wav

        def work():
            try:
                core.ff(core.Ctx(), '-i', wav, *core.ACODEC[fmt], out)
                GLib.idle_add(self._saved, out, None)
            except Exception as e:
                GLib.idle_add(self._saved, out, str(e))
            finally:
                self.ctx.cleanup()
        threading.Thread(target=work, daemon=True).start()

    def _saved(self, out, err):
        self.hint.set_label('Kliknij, żeby nagrać kolejne')
        if err:
            self.win.toast(f'Nie udało się zapisać: {err}', 6)
            return False
        row = Adw.ActionRow(title=GLib.markup_escape_text(os.path.basename(out)), subtitle=self.time.get_label())
        row.add_prefix(Gtk.Image(icon_name='audio-x-generic-symbolic'))
        pb = Gtk.Button(icon_name='media-playback-start-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Odtwórz')
        pb.add_css_class('flat')
        pb.connect('clicked', lambda *_: Gtk.FileLauncher.new(Gio.File.new_for_path(out)).launch(self.win, None,
                                                                                                  None))
        fb = Gtk.Button(icon_name='folder-open-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Pokaż w folderze')
        fb.add_css_class('flat')
        fb.connect('clicked', lambda *_: show_in_folder([out]))
        row.add_suffix(pb)
        row.add_suffix(fb)
        self.results.add(row)
        self.results.set_visible(True)
        self.win.toast('Nagranie zapisane ✓')
        return False


class StudioWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Tux Studio', default_width=1240, default_height=860)
        self.set_size_request(380, 520)
        self.add_css_class('tux-studio')
        self.files = []
        self.group = 'all'

        self.toaster = Adw.ToastOverlay()
        self.set_content(self.toaster)
        self.nav = Adw.NavigationView()
        self.toaster.set_child(self.nav)

        home = Adw.ToolbarView(top_bar_style=Adw.ToolbarStyle.FLAT)
        hb = Adw.HeaderBar()
        tt = Gtk.Box(spacing=8)
        tt.append(Gtk.Image(icon_name=APP_ID, pixel_size=24))
        tt.append(label('Tux Studio', 'heading'))
        hb.pack_start(tt)
        self.search = Gtk.SearchEntry(placeholder_text='Szukaj narzędzia…  np. „połącz”, „mp3”, „kompresuj”',
                                      width_chars=42)
        self.search.connect('search-changed', lambda *_: self._apply_filter())
        hb.set_title_widget(self.search)
        menu = Gio.Menu()
        themes = Gio.Menu()
        themes.append('Motyw systemowy', 'app.theme::system')
        themes.append('Jasny', 'app.theme::light')
        themes.append('Ciemny', 'app.theme::dark')
        menu.append_section('Wygląd', themes)
        about = Gio.Menu()
        about.append('O programie', 'app.about')
        menu.append_section(None, about)
        hb.pack_end(Gtk.MenuButton(icon_name='open-menu-symbolic', menu_model=menu, tooltip_text='Menu'))
        # szybki przełącznik jasny/ciemny
        self.theme_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        self.theme_btn.add_css_class('flat')
        self.theme_btn.add_css_class('theme-btn')
        self.theme_btn.connect('clicked', lambda *_: app.toggle_theme())
        hb.pack_end(self.theme_btn)
        Adw.StyleManager.get_default().connect('notify::dark', lambda *_: self._update_theme_btn())
        self._update_theme_btn()
        home.add_top_bar(hb)

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        clamp = Adw.Clamp(maximum_size=1240, margin_start=28, margin_end=28)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=26, margin_top=8, margin_bottom=40)
        clamp.set_child(col)
        scroll.set_child(clamp)
        home.set_content(scroll)

        # baner powitalny
        self.hero = Gtk.Box(spacing=24)
        self.hero.add_css_class('hero')
        ht = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True, valign=Gtk.Align.CENTER)
        self.hero_title = label('Co dziś robimy?', 'hero-title', wrap=True)
        self.hero_sub = label('77 narzędzi do PDF, wideo, audio i zdjęć. Wszystko działa na tym komputerze – '
                              'nic nie jest wysyłane do internetu.', 'hero-sub', wrap=True)
        ht.append(self.hero_title)
        ht.append(self.hero_sub)
        self.hero_files = Gtk.Box(spacing=8, visible=False)
        ht.append(self.hero_files)
        btns = Gtk.Box(spacing=10, margin_top=8)
        pick = Gtk.Button(child=Adw.ButtonContent(icon_name='document-open-symbolic', label='Wybierz plik'))
        pick.add_css_class('hero-btn')
        pick.connect('clicked', lambda *_: self._pick_files())
        btns.append(pick)
        self.clear_btn = Gtk.Button(label='Pokaż wszystkie narzędzia', visible=False)
        self.clear_btn.add_css_class('hero-ghost')
        self.clear_btn.connect('clicked', lambda *_: self.set_files([]))
        btns.append(self.clear_btn)
        how = Gtk.MenuButton(label='Jak otwierać pliki z Eksploratora?' if osdep.WINDOWS
                             else 'Jak działa koło Tux?')
        how.add_css_class('hero-ghost')
        how.set_popover(self._wheel_help())
        btns.append(how)
        ht.append(btns)
        self.hero.append(ht)
        self.penguin = Gtk.Image(icon_name=APP_ID, pixel_size=150, valign=Gtk.Align.CENTER)
        self.penguin.add_css_class('penguin')
        self.hero.append(self.penguin)
        col.append(self.hero)

        # kategorie
        chips = Adw.WrapBox(child_spacing=8, line_spacing=8)
        first = None
        for gid, name, icon in [('all', 'Wszystko', 'view-grid-symbolic')] + core.TOOL_GROUPS:
            c = Gtk.ToggleButton(child=Adw.ButtonContent(icon_name=icon, label=name))
            c.add_css_class('chip')
            c.add_css_class(f'g-{gid}')
            if first:
                c.set_group(first)
            else:
                first = c
                c.set_active(True)
            c.connect('toggled', lambda b, gid=gid: b.get_active() and self._set_group(gid))
            chips.append(c)
        col.append(chips)

        # popularne
        self.feat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.feat_box.append(self._section_head('Popularne', 'starred-symbolic', 'all', None))
        ff = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=16,
                         row_spacing=16, min_children_per_line=1, max_children_per_line=3)
        for tid in FEATURED:
            fc = FeatureCard(core.TOOLS[tid])
            fc.connect('clicked', lambda c: self.open_tool(c.tool))
            ff.append(fc)
        self.feat_box.append(ff)
        col.append(self.feat_box)

        # sekcje narzędzi
        self.sections = []
        for gid, name, icon in core.TOOL_GROUPS:
            tools = [t for t in core.TOOLS.values() if t.group == gid]
            sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            sec.append(self._section_head(name, icon, gid, len(tools)))
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=14,
                               row_spacing=14, min_children_per_line=1, max_children_per_line=4,
                               valign=Gtk.Align.START)
            cards = []
            for t in tools:
                card = ToolCard(t)
                card.connect('clicked', lambda c: self.open_tool(c.tool))
                flow.append(card)
                cards.append(card)
            flow.set_filter_func(lambda child: self._match(child.get_child()))
            sec.append(flow)
            col.append(sec)
            self.sections.append((gid, sec, flow, cards))
        self.empty = Adw.StatusPage(icon_name='edit-find-symbolic', title='Nic nie znaleziono',
                                    description='Spróbuj innego słowa, np. „mp4”, „zdjęcie” albo „hasło”.',
                                    visible=False)
        col.append(self.empty)
        self.nav.add(Adw.NavigationPage(title='Tux Studio', child=home, tag='home'))

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 760sp'))
        bp.add_setter(self.penguin, 'visible', False)
        bp.add_setter(self.search, 'width-chars', 14)
        self.add_breakpoint(bp)

        dt = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        dt.connect('drop', self._on_drop)
        dt.connect('enter', lambda *_: (self.hero.add_css_class('drag'), Gdk.DragAction.COPY)[1])
        dt.connect('leave', lambda *_: self.hero.remove_css_class('drag'))
        home.add_controller(dt)
        key = Gtk.EventControllerKey()
        key.connect('key-pressed', self._on_key)
        self.add_controller(key)

    def _update_theme_btn(self):
        dark = Adw.StyleManager.get_default().get_dark()
        self.theme_btn.set_icon_name('weather-clear-symbolic' if dark else 'weather-clear-night-symbolic')
        self.theme_btn.set_tooltip_text('Włącz jasny motyw' if dark else 'Włącz ciemny motyw')

    def _section_head(self, name, icon, gid, count):
        h = Gtk.Box(spacing=10)
        dot = Gtk.Image(icon_name=icon, pixel_size=16)
        dot.set_size_request(30, 30)
        dot.add_css_class('section-dot')
        dot.add_css_class(f'g-{gid}')
        h.append(dot)
        h.append(label(name, 'section-title'))
        if count:
            c = label(str(count), 'count', valign=Gtk.Align.CENTER)
            c.add_css_class(f'g-{gid}')
            h.append(c)
        return h

    def _wheel_help(self):
        pop = Gtk.Popover()
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=14, margin_bottom=14,
                    margin_start=16, margin_end=16)
        if osdep.WINDOWS:  # koło wymaga GNOME; na Windows jest menu „Wyślij do”
            b.append(label('Tux Studio z menu Eksploratora', 'heading'))
            b.append(label('Zaznacz pliki, kliknij prawym przyciskiem i wybierz\n'
                           '<b>Wyślij do → Tux Studio</b> (w Windows 11: „Pokaż więcej opcji”).\n'
                           'Możesz też przeciągnąć pliki prosto do tego okna.', 'dim-label'))
            b.get_last_child().set_use_markup(True)
            pop.set_child(b)
            return pop
        b.append(label('Koło Tux – bez otwierania programu', 'heading'))
        b.append(label('Złap plik myszką w Plikach lub na pulpicie\ni w trakcie przeciągania przytrzymaj:', 'dim-label'))
        for key, what in (('Shift', 'zmień format (PNG, MP3, PDF…)'), ('Ctrl', 'narzędzia (kompresja, obrót…)'),
                          ('Alt', 'akcje (kopiuj, przenieś, kosz…)')):
            r = Gtk.Box(spacing=12)
            k = label(key, 'kbd', width_chars=5, xalign=0.5)
            r.append(k)
            r.append(label(what))
            b.append(r)
        b.append(label('Upuść plik na opcję, wciąż trzymając klawisz.\nPuść klawisz wcześniej = anuluj.', 'dim-label'))
        pop.set_child(b)
        return pop

    def _on_key(self, ctrl, keyval, code, state):
        if self.nav.get_visible_page().get_tag() == 'home' and not self.search.has_focus():
            ch = chr(Gdk.keyval_to_unicode(keyval)) if Gdk.keyval_to_unicode(keyval) else ''
            if ch.isalnum():
                self.search.grab_focus()
                self.search.set_text(self.search.get_text() + ch)
                self.search.set_position(-1)
                return True
        return False

    def toast(self, msg, timeout=3):
        self.toaster.add_toast(Adw.Toast(title=GLib.markup_escape_text(msg), timeout=timeout))

    def _set_group(self, gid):
        self.group = gid
        self._apply_filter()

    def _match(self, card):
        t = card.tool
        q = fold(self.search.get_text().strip())
        ok = (self.group == 'all' or t.group == self.group) and (not q or all(w in card.search for w in q.split()))
        if self.files:
            ok = ok and t.accepts_files(self.files if t.multi else self.files[:1])
        return ok

    def _apply_filter(self):
        any_vis = False
        for gid, sec, flow, cards in self.sections:
            flow.invalidate_filter()
            vis = any(self._match(c) for c in cards)
            sec.set_visible(vis)
            any_vis = any_vis or vis
        q = self.search.get_text().strip()
        self.feat_box.set_visible(self.group == 'all' and not q and not self.files)
        self.empty.set_visible(not any_vis)

    def set_files(self, files):
        self.files = files
        while (c := self.hero_files.get_first_child()):
            self.hero_files.remove(c)
        if files:
            for f in files[:3]:
                self.hero_files.append(label(os.path.basename(f), 'file-chip', ellipsize=Pango.EllipsizeMode.MIDDLE,
                                             max_width_chars=28))
            if len(files) > 3:
                self.hero_files.append(label(f'+{len(files) - 3}', 'file-chip'))
            self.hero_title.set_label('Co zrobić z tym plikiem?' if len(files) == 1 else 'Co zrobić z tymi plikami?')
            self.hero_sub.set_label('Pokazuję tylko narzędzia, które pasują. Wybierz jedno.')
        else:
            self.hero_title.set_label('Co dziś robimy?')
            self.hero_sub.set_label('77 narzędzi do PDF, wideo, audio i zdjęć. Wszystko działa na tym komputerze – '
                                    'nic nie jest wysyłane do internetu.')
        self.hero_files.set_visible(bool(files))
        self.clear_btn.set_visible(bool(files))
        self._apply_filter()
        self.nav.pop_to_tag('home')

    def _pick_files(self):
        def done(d, res):
            try:
                files = d.open_multiple_finish(res)
            except GLib.Error:
                return
            self.set_files([files.get_item(i).get_path() for i in range(files.get_n_items())])
        Gtk.FileDialog(title='Wybierz pliki').open_multiple(self, None, done)

    def _on_drop(self, target, value, x, y):
        self.hero.remove_css_class('drag')
        self.set_files([f.get_path() for f in value.get_files() if f.get_path()])
        return True

    def open_tool(self, tool):
        self.nav.push(ToolPage(self, tool, self.files))


class StudioApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.win = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        # ikona aplikacji prosto z data/icons (na Windows nie ma jej w systemowym motywie ikon)
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'icons'))
        css = Gtk.CssProvider()
        css.load_from_string(palette_css())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)  # ponad motyw z ~/.config/gtk-4.0
        self.dark_css = Gtk.CssProvider()
        self.dark_css.load_from_string(dark_css())
        sm = Adw.StyleManager.get_default()
        sm.connect('notify::dark', lambda *_: self._apply_dark())
        self._dark_on = False
        self._apply_dark()
        self.theme_action = Gio.SimpleAction.new_stateful('theme', GLib.VariantType.new('s'),
                                                          GLib.Variant('s', settings.theme()))
        self.theme_action.connect('change-state', self._on_theme)
        self.add_action(self.theme_action)
        settings.apply_theme()
        about = Gio.SimpleAction.new('about', None)
        about.connect('activate', self._about)
        self.add_action(about)
        self.set_accels_for_action('window.close', ['<Ctrl>w', '<Ctrl>q'])

    def _on_theme(self, action, value):
        name = value.get_string()
        if name not in settings.THEMES:
            return
        action.set_state(value)
        settings.apply_theme(name)
        settings.save(theme=name)

    def toggle_theme(self):
        dark = Adw.StyleManager.get_default().get_dark()
        self.theme_action.change_state(GLib.Variant('s', 'light' if dark else 'dark'))

    def _apply_dark(self):
        dark = Adw.StyleManager.get_default().get_dark()
        if dark == self._dark_on:
            return
        disp = Gdk.Display.get_default()
        if dark:
            Gtk.StyleContext.add_provider_for_display(disp, self.dark_css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
        else:
            Gtk.StyleContext.remove_provider_for_display(disp, self.dark_css)
        self._dark_on = dark

    def _window(self):
        if not self.win:
            self.win = StudioWindow(self)
        return self.win

    def do_activate(self):
        self._window().present()

    def do_open(self, files, n, hint):
        w = self._window()
        w.set_files([f.get_path() for f in files if f.get_path()])
        w.present()

    def _about(self, *_):
        Adw.AboutDialog(application_name='Tux Studio', application_icon=APP_ID, version='1.1',
                        comments='Konwerter i narzędzia do plików, które działają lokalnie na Twoim komputerze.' +
                                 ('' if osdep.WINDOWS else
                                  '\nKoło Tux: przeciągnij plik i przytrzymaj Shift, Ctrl lub Alt.'),
                        license_type=Gtk.License.GPL_3_0,
                        debug_info='Ikona inspirowana pingwinem Tux, którego stworzył Larry Ewing (w programie The GIMP).').present(self.win)


if __name__ == '__main__':
    sys.exit(StudioApp().run(sys.argv))
