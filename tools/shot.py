"""Zrzut okna Tux Studio do PNG (uruchamiać w sesji testowej). shot.py out.png [plik...] [--tool id]"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from tux import studio as S
from gi.repository import GLib, Gtk, Graphene, Gio
out = sys.argv[1]; args = sys.argv[2:]
tool = args[args.index('--tool') + 1] if '--tool' in args else None
files = [a for a in args if a.startswith('/')]
dark = '--dark' in args
app = S.StudioApp()
def go(a):
    if dark: S.Adw.StyleManager.get_default().set_color_scheme(S.Adw.ColorScheme.FORCE_DARK)
    w = a._window(); w.set_default_size(1180, 800); w.present()
    if files: w.set_files(files)
    sets = [a.split('=', 1) for a in args if '=' in a]
    def opent():
        w.open_tool(S.core.TOOLS[tool])
        pg = w.nav.get_visible_page()
        GLib.timeout_add(800, lambda: [pg._set(k, float(v)) for k, v in sets] and False)
    if tool: GLib.timeout_add(600, opent)
    def snap():
        p = Gtk.WidgetPaintable(widget=w); sn = Gtk.Snapshot()
        W, H = w.get_width(), w.get_height(); p.snapshot(sn, W, H)
        tex = w.get_renderer().render_texture(sn.to_node(), Graphene.Rect().init(0, 0, W, H))
        tex.save_to_png(out); a.quit()
    GLib.timeout_add(3200, snap)
app.connect('activate', go)
app.register(None); app.activate(); app.run([])
