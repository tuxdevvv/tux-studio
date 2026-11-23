"""Uruchamiane wewnątrz dbus-run-session: headless GNOME + rozszerzenie + koło + symulowane przeciąganie.
Użycie: e2e_inner.py <katalog-z-foto.jpg> [ffe1|ffe3|ffe9] [hold|cancel|center]"""
import os, subprocess, sys, time
from gi.repository import Gio, GLib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = sys.argv[1]; F = os.path.join(D, 'foto.jpg')
import tempfile; RT = tempfile.mkdtemp(prefix='txr', dir='/tmp/claude-1000')
env = dict(os.environ, XDG_RUNTIME_DIR=RT, GSETTINGS_BACKEND='memory', WAYLAND_DISPLAY='tux-e2e', TUX_DEBUG='1', GTK_A11Y='none', PYTHONUNBUFFERED='1')
log = open(os.path.join(D, 'shell.log'), 'w')
shell = subprocess.Popen(['gnome-shell', '--headless', '--wayland', '--no-x11', '--wayland-display=tux-e2e',
                          '--virtual-monitor', '1280x800'], env=env, stdout=log, stderr=log)
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
def call(name, path, iface, method, args=None, sig=None):
    return bus.call_sync(name, path, iface, method, GLib.Variant(sig, args) if sig else None, None, 0, 5000, None)
for _ in range(100):
    try: call('org.gnome.Shell', '/org/gnome/Shell', 'org.freedesktop.DBus.Properties', 'Get', ('org.gnome.Shell', 'ShellVersion'), '(ss)'); break
    except GLib.Error: time.sleep(0.2)
time.sleep(1.5)
print('shell up')
r = call('org.gnome.Shell', '/org/gnome/Shell', 'org.gnome.Shell.Extensions', 'EnableExtension', ('tux-wheel@tuxstudio.github.io',), '(s)')
time.sleep(1)
info = call('org.gnome.Shell', '/org/gnome/Shell', 'org.gnome.Shell.Extensions', 'GetExtensionInfo', ('tux-wheel@tuxstudio.github.io',), '(s)').unpack()[0]
print('extension state', info.get('state'), info.get('error', ''))
wl = subprocess.Popen([sys.executable, os.path.join(ROOT, 'tux', 'wheel.py')], env=env, stdout=log, stderr=log)
src = subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'drag_source.py'), F], env=env, stdout=log, stderr=log)
time.sleep(2.5)
print('windows:', call('org.gnome.Shell','/org/gnome/Shell','org.gnome.Shell.Introspect','GetWindows').unpack()[0] if False else '')
RD = 'org.gnome.Mutter.RemoteDesktop'
sp = call(RD, '/org/gnome/Mutter/RemoteDesktop', RD, 'CreateSession').unpack()[0]
S = RD + '.Session'
call(RD, sp, S, 'Start')
mv = lambda dx, dy: call(RD, sp, S, 'NotifyPointerMotionRelative', (float(dx), float(dy)), '(dd)')
btn = lambda st: call(RD, sp, S, 'NotifyPointerButton', (272, st), '(ib)')
KEY = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0xffe1
key = lambda st: call(RD, sp, S, 'NotifyKeyboardKeysym', (KEY, st), '(ub)')
esc = lambda st: call(RD, sp, S, 'NotifyKeyboardKeysym', (0xff1b, st), '(ub)')
esc(True); esc(False); time.sleep(0.8)
mv(-3000, -3000); time.sleep(0.1); mv(640, 400); time.sleep(0.3)
btn(True); time.sleep(0.1)
for _ in range(8): mv(4, 0); time.sleep(0.03)
time.sleep(0.2)
# scenariusz: hold = trzymam klawisz aż do upuszczenia (ma zadziałać),
#             cancel = puszczam klawisz przed upuszczeniem (koło ma się zamknąć, nic się nie dzieje)
MODE = sys.argv[3] if len(sys.argv) > 3 else 'hold'
key(True)
print('key down')
time.sleep(0.6)
if MODE != 'center':  # center = zostań na środku koła (Anuluj) i tam upuść
    for _ in range(14): mv(0, -10); time.sleep(0.03)   # w górę, na wycinek nr 0
else:  # lekki ruch nad środkiem (protokół przeciągania wysyła pozycję dopiero przy ruchu)
    for d in (6, -6, 4, -4): mv(d, 0); time.sleep(0.05)
time.sleep(0.4)
if MODE == 'cancel':
    key(False); print('key up (anuluj)'); time.sleep(0.6)
btn(False)
print('released')
if MODE != 'cancel':
    time.sleep(0.1); key(False)
time.sleep(4)
outs = sorted(f for f in os.listdir(D) if f.startswith('foto') and f != 'foto.jpg')
print('WYNIK:', outs)
print('OK' if (bool(outs) == (MODE not in ('cancel', 'center'))) else 'BŁĄD', MODE)
for p in (src, wl, shell): p.terminate()
