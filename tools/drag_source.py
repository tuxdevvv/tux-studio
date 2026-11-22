"""Pełnoekranowe okno, z którego można przeciągnąć plik (do testu e2e)."""
import sys, gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, Gio, GObject
F = sys.argv[1]
app = Gtk.Application(application_id='io.github.tuxstudio.DragTest')
def act(a):
    w = Gtk.ApplicationWindow(application=a, title='drag-source')
    lab = Gtk.Label(label='PRZECIĄGNIJ MNIE'); w.set_child(lab)
    ds = Gtk.DragSource(actions=Gdk.DragAction.COPY)
    ds.connect('prepare', lambda *_: Gdk.ContentProvider.new_for_value(
        GObject.Value(Gdk.FileList, Gdk.FileList.new_from_list([Gio.File.new_for_path(F)]))))
    ds.connect('drag-begin', lambda *a: print('drag-begin', flush=True))
    ds.connect('drag-end', lambda s, d, de: print('drag-end, delete=', de, flush=True))
    g = Gtk.GestureClick(); g.connect('pressed', lambda *a: print('pressed', a[1:], flush=True)); lab.add_controller(g)
    mo = Gtk.EventControllerMotion(); mo.connect('enter', lambda *a: print('enter', a[1:], flush=True)); lab.add_controller(mo)
    lab.add_controller(ds); lab.set_hexpand(True); lab.set_vexpand(True)
    w.connect('map', lambda *_: print('mapped', flush=True)); w.fullscreen(); w.present(); print('activate', flush=True)
app.connect('activate', act); app.run([])
