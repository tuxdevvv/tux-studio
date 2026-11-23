"""Renderuje koło do PNG (bez okna). python3 tools/preview_wheel.py out.png [mode] [hover] [dark]"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from tux import wheel as W
from gi.repository import Gtk, Gsk, Graphene, Gdk
out, mode, hov, dark = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4] == '1'
w = W.WheelWidget(app=None)
w.mode = mode
w.files = {'convert': ['/home/x/wakacje.jpg'], 'tools': ['/home/x/umowa.pdf'], 'actions': ['/home/x/raport.docx']}[mode]
w._build_items()
w.open_t, w.items_age = 1.0, 5
for i, it in enumerate(w.items): it.hover = 1.0 if i == hov else 0.0
w.hovered = hov
w.cancel_hover = 1.0 if hov == W.CANCEL else 0.0  # hover = -2: środek (Anuluj)
s = Gtk.Snapshot()
W.draw_wheel(s, w, dark)
node = s.to_node()
r = Gsk.CairoRenderer.new(); r.realize_for_display(Gdk.Display.get_default())
bg = Gtk.Snapshot()
bg.append_color(W.rgba(*( (0.2,0.22,0.27) if dark else (0.78,0.82,0.88))), Graphene.Rect().init(0, 0, W.SIZE, W.SIZE))
bg.append_node(node)
r.render_texture(bg.to_node(), Graphene.Rect().init(0, 0, W.SIZE, W.SIZE)).save_to_png(out)
r.unrealize()
