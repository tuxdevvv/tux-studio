"""Uruchom polecenie w niewidocznej sesji GNOME (osobny bus, katalog i ustawienia w pamięci)."""
import os, subprocess, sys, tempfile, time
from gi.repository import Gio, GLib
RT = tempfile.mkdtemp(prefix='txr', dir='/tmp/claude-1000')
env = dict(os.environ, XDG_RUNTIME_DIR=RT, GSETTINGS_BACKEND='memory', WAYLAND_DISPLAY='tux-h', GTK_A11Y='none')
log = open(os.path.join(RT, 'shell.log'), 'w')
sh = subprocess.Popen(['gnome-shell', '--headless', '--wayland', '--no-x11', '--wayland-display=tux-h',
                       '--virtual-monitor', '1280x860'], env=env, stdout=log, stderr=log)
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
for _ in range(100):
    try:
        bus.call_sync('org.gnome.Shell', '/org/gnome/Shell', 'org.freedesktop.DBus.Peer', 'Ping', None, None, 0, 500, None); break
    except GLib.Error: time.sleep(0.2)
time.sleep(1.5)
r = subprocess.run(sys.argv[1:], env=env)
sh.terminate(); sh.wait(5)
sys.exit(r.returncode)
