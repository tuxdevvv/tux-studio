"""Różnice między Linuksem a Windows w jednym miejscu.

Na Windows Tux Studio działa na Pythonie i GTK4 z MSYS2 (UCRT64), a programy (ffmpeg, ImageMagick, Ghostscript,
poppler, qpdf, 7-Zip) pochodzą z tego samego MSYS2. LibreOffice i 7-Zip mogą też być zainstalowane zwyczajnie
(Program Files), więc dopisujemy ich foldery do PATH.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == 'win32'

# nazwa programu w kodzie -> nazwy, pod którymi może występować na danym systemie
_ALIASES = {'gs': ['gs', 'gswin64c', 'gswin32c'], '7z': ['7z', '7zz', '7za']} if WINDOWS else {}


def _windows_setup():
    extra = [os.path.dirname(sys.executable)]  # ucrt64\bin: ffmpeg, magick, gs, pdftoppm, qpdf, 7z…
    for env in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432'):
        base = os.environ.get(env)
        if base:
            extra += [os.path.join(base, 'LibreOffice', 'program'), os.path.join(base, '7-Zip')]
    path = os.environ.get('PATH', '').split(os.pathsep)
    os.environ['PATH'] = os.pathsep.join([d for d in extra if os.path.isdir(d) and d not in path] + path)

    # bez tego każde wywołanie ffmpeg/magick otwierałoby na chwilę czarne okno konsoli
    no_window = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
    orig = subprocess.Popen.__init__

    def init(self, *a, **kw):
        if not kw.get('creationflags'):
            kw['creationflags'] = no_window
        orig(self, *a, **kw)
    subprocess.Popen.__init__ = init


if WINDOWS:
    _windows_setup()


def exe(name):
    """Prawdziwa nazwa programu na tym systemie (np. gs -> gswin64c, jeśli tylko taki jest)."""
    for cand in _ALIASES.get(name, ()):
        if shutil.which(cand):
            return cand
    return name


def has(name):
    return shutil.which(exe(name)) is not None


def cache_dir():
    if WINDOWS:
        return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / 'tux-studio' / 'cache'
    return Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'tux'


def lock_nb(f):
    """Blokada pliku bez czekania; gdy zajęty – BlockingIOError (jak fcntl.flock z LOCK_NB)."""
    if WINDOWS:
        import msvcrt
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e:
            raise BlockingIOError(str(e)) from e
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def bold_font():
    """Ścieżka do pogrubionej czcionki bezszeryfowej (dla ffmpeg drawtext)."""
    if WINDOWS:
        fonts = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
        for name in ('segoeuib.ttf', 'arialbd.ttf', 'arial.ttf'):
            if (fonts / name).exists():
                return str(fonts / name)
    try:
        return subprocess.run(['fc-match', '-f', '%{file}', 'sans:bold'], capture_output=True, text=True).stdout
    except Exception:
        return ''


def ffmpeg_filter_path(path):
    """Ścieżka zapisana tak, żeby ffmpeg zrozumiał ją w opcji filtra (ukośniki /, dwukropek jako C\\:)."""
    p = str(path)
    if WINDOWS:
        p = p.replace('\\', '/')
    return p.replace(':', '\\:')


def install_hint(missing):
    if WINDOWS:
        return 'Uruchom ponownie install.bat z folderu Tux Studio (doinstaluje brakujące programy)'
    return f'sudo dnf install {" ".join(missing)}'


def show_in_folder(paths):
    if WINDOWS:
        subprocess.Popen(['explorer', '/select,', os.path.normpath(paths[0])])
        return
    from gi.repository import Gio, GLib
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
    if WINDOWS:
        if shutil.which('wt'):
            subprocess.Popen(['wt', '-d', d])
        else:
            subprocess.Popen(['cmd', '/K', 'cd', '/d', d], cwd=d,
                             creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0x10))
        return
    for cmd in (['ptyxis', '--new-window', '-d', d], ['kgx', f'--working-directory={d}'],
                ['gnome-terminal', f'--working-directory={d}'], ['konsole', '--workdir', d],
                ['xdg-terminal-exec', f'--dir={d}'], ['xterm']):
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd, cwd=d)
            return
    raise OSError('Nie znalazłem żadnego terminala')


# ---------------------------------------------------------------- nagrywanie mikrofonu
def recorder_needs():
    return ['ffmpeg'] if WINDOWS else ['pw-record']


def _dshow_mic():
    r = subprocess.run(['ffmpeg', '-hide_banner', '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
                       capture_output=True, text=True, errors='replace')
    import re
    found = re.findall(r'"([^"]+)"\s*\(audio\)', r.stderr)
    if not found:
        raise OSError('nie znalazłem mikrofonu')
    return found[0]


def start_recording(wav):
    """Uruchamia nagrywanie mikrofonu do WAV; zwraca proces, który zatrzymuje stop_recording."""
    if WINDOWS:
        return subprocess.Popen(['ffmpeg', '-hide_banner', '-v', 'error', '-y', '-f', 'dshow',
                                 '-i', f'audio={_dshow_mic()}', '-ac', '1', '-ar', '48000', wav],
                                stdin=subprocess.PIPE)
    return subprocess.Popen(['pw-record', '--channels', '1', '--rate', '48000', wav])


def stop_recording(proc):
    if WINDOWS:
        try:  # „q” = ffmpeg kończy porządnie i domyka plik WAV
            proc.communicate(b'q', timeout=5)
        except Exception:
            proc.kill()
        return
    proc.terminate()
    proc.wait(5)
