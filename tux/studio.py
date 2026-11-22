#!/usr/bin/env python3
"""Tux Studio: wszystkie narzędzia z tux.core w jednym oknie (jak iLovePDF + 123apps, ale lokalnie)."""
import os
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
from tux.wheel import show_in_folder  # noqa: E402

APP_ID = 'io.github.tuxstudio.Studio'
GROUP_COLOR = {'pdf': 'red', 'convert': 'orange', 'video': 'purple', 'audio': 'pink', 'image': 'green',
               'doc': 'blue', 'archive': 'brown'}

CSS = '''
button.tool-card { border-radius: 18px; padding: 16px; background-color: var(--card-bg-color);
  box-shadow: 0 1px 3px alpha(black, .08), 0 0 0 1px alpha(currentColor, .06);
  transition: transform 180ms cubic-bezier(.2,.8,.2,1), box-shadow 180ms ease, background 180ms ease; }
button.tool-card:hover { background-color: var(--card-bg-color); transform: translateY(-3px);
  box-shadow: 0 10px 24px alpha(black, .14), 0 0 0 1px alpha(#ff8a1f, .55); }
.tool-card:active { transform: scale(.98); }
.tool-card.disabled { opacity: .55; }
.tool-card .title { font-weight: 700; font-size: 1.02em; }
.tool-card .desc { opacity: .65; font-size: .9em; font-weight: 400; }
.bubble { border-radius: 14px; min-width: 46px; min-height: 46px; color: white; }
.bubble.red { background: linear-gradient(135deg, #ff6b6b, #e5484d); }
.bubble.orange { background: linear-gradient(135deg, #ffb35c, #ff7a00); }
.bubble.purple { background: linear-gradient(135deg, #b18cff, #7c4dff); }
.bubble.pink { background: linear-gradient(135deg, #ff8fc7, #e64980); }
.bubble.green { background: linear-gradient(135deg, #5fd68a, #2b9a52); }
.bubble.blue { background: linear-gradient(135deg, #6cb4ff, #2f74e0); }
.bubble.brown { background: linear-gradient(135deg, #d4a373, #9c6644); }
.bubble.big { min-width: 64px; min-height: 64px; border-radius: 20px; }
.hero { font-size: 2em; font-weight: 800; letter-spacing: -0.02em; }
.hero-sub { opacity: .65; }
button.dropzone { border: 2px dashed alpha(currentColor, .22); border-radius: 22px; padding: 36px;
  transition: all 200ms ease; background: alpha(currentColor, .02); }
button.dropzone.compact { padding: 10px; }
button.dropzone.compact .title-3 { font-size: 1em; }
button.dropzone:hover, button.dropzone.drag { border-color: #ff8a1f; background: alpha(#ff8a1f, .08); }
button.start-btn { background: linear-gradient(135deg, #ffa043, #ff6a00); color: white; font-weight: 700;
  min-height: 48px; border-radius: 999px; padding: 0 36px; font-size: 1.08em; }
button.start-btn:hover { filter: brightness(1.06); }
button.start-btn:disabled { opacity: .45; }
.preview { border-radius: 18px; background: alpha(currentColor, .05); }
.rec-time { font-size: 3em; font-weight: 800; font-feature-settings: "tnum"; }
button.rec-btn { -gtk-icon-size: 34px; min-width: 84px; min-height: 84px; border-radius: 999px; padding: 0;
  background: #e5484d; color: white; transition: all 200ms ease; }
button.rec-btn.recording { background: #2b2d38; animation: pulse 1.4s ease-in-out infinite; }
@keyframes pulse { 0% { box-shadow: 0 0 0 0 alpha(#e5484d, .55); } 70% { box-shadow: 0 0 0 18px alpha(#e5484d, 0); }
  100% { box-shadow: 0 0 0 0 alpha(#e5484d, 0); } }
.pill-chip { border-radius: 999px; padding: 4px 12px; background: alpha(#ff8a1f, .15); color: #e86c00;
  font-weight: 600; }
progressbar > trough > progress { background: linear-gradient(90deg, #ffa043, #ff6a00); border-radius: 99px; }
'''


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


def bubble(icon, group, big=False):
    sz = 64 if big else 46
    b = Gtk.Image(icon_name=icon, pixel_size=30 if big else 22, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    b.set_size_request(sz, sz)
    b.add_css_class('bubble')
    b.add_css_class(GROUP_COLOR.get(group, 'orange'))
    if big:
        b.add_css_class('big')
    return b


class ToolCard(Gtk.Button):
    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.add_css_class('tool-card')
        missing = tool.missing()
        if missing:
            self.add_css_class('disabled')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=8, margin_bottom=10,
                      margin_start=6, margin_end=6)
        box.append(bubble(tool.icon, tool.group))
        t = Gtk.Label(label=tool.name, xalign=0, wrap=True, max_width_chars=20)
        t.add_css_class('title')
        d = Gtk.Label(label=tool.desc if not missing else f'Wymaga doinstalowania: {", ".join(missing)}',
                      xalign=0, yalign=0, wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END, max_width_chars=26,
                      width_chars=26)
        d.add_css_class('desc')
        box.append(t)
        box.append(d)
        self.set_child(box)
        self.set_size_request(230, -1)
        self.search = fold(f'{tool.name} {tool.desc} {core.CAT_NAMES.get(tool.group, "")}')


class ToolPage(Adw.NavigationPage):
    def __init__(self, win, tool, files=()):
        super().__init__(title=tool.name, tag=tool.id)
        self.win, self.tool = win, tool
        self.files = [f for f in files if tool.accepts_files([f]) or tool.multi]
        self.values = tool.defaults()
        self.ctx = None

        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        self.set_child(tv)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        tv.set_content(scroll)
        clamp = Adw.Clamp(maximum_size=720, valign=Gtk.Align.START, margin_top=24, margin_bottom=36, margin_start=18, margin_end=18)
        scroll.set_child(clamp)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        clamp.set_child(self.body)

        # nagłówek
        head = Gtk.Box(spacing=16)
        head.append(bubble(tool.icon, tool.group, big=True))
        tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
        h = Gtk.Label(label=tool.name, xalign=0)
        h.add_css_class('title-1')
        sub = Gtk.Label(label=tool.desc, xalign=0, wrap=True)
        sub.add_css_class('dim-label')
        tb.append(h)
        tb.append(sub)
        head.append(tb)
        self.body.append(head)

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

        # podgląd na żywo (narzędzia do zdjęć)
        self.prev_gen = 0
        self.prev_timer = 0
        self.prev_src = None
        self.prev_ctx = core.Ctx()
        self.connect('destroy', lambda *_: self.prev_ctx.cleanup())
        self.preview = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, height_request=340, visible=False)
        self.preview.add_css_class('preview')
        self.preview.set_overflow(Gtk.Overflow.HIDDEN)
        self.prev_spin = Adw.Spinner(halign=Gtk.Align.END, valign=Gtk.Align.START, margin_top=10, margin_end=10,
                                     visible=False)
        ov = Gtk.Overlay(child=self.preview)
        ov.add_overlay(self.prev_spin)
        self.body.append(ov)

        # strefa upuszczania
        self.drop = Gtk.Button()
        self.drop.add_css_class('dropzone')
        dz = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.drop_icon = Gtk.Image(icon_name='folder-download-symbolic', pixel_size=40, opacity=0.6)
        dz.append(self.drop_icon)
        lab = self.drop_lab = Gtk.Label(label='Upuść pliki tutaj')
        lab.add_css_class('title-3')
        dz.append(lab)
        hint = 'albo kliknij, żeby wybrać' + (f' (co najmniej {tool.min_files})' if tool.min_files > 1 else '')
        hl = self.drop_hint = Gtk.Label(label=hint)
        hl.add_css_class('dim-label')
        dz.append(hl)
        self.drop.set_child(dz)
        self.drop.connect('clicked', lambda *_: self._pick_files())
        dt = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        dt.connect('drop', self._on_drop)
        dt.connect('enter', lambda *_: (self.drop.add_css_class('drag'), Gdk.DragAction.COPY)[1])
        dt.connect('leave', lambda *_: self.drop.remove_css_class('drag'))
        self.drop.add_controller(dt)
        self.body.append(self.drop)

        self.files_group = Adw.PreferencesGroup(title='Pliki')
        self.body.append(self.files_group)
        self.file_rows = []

        if tool.opts:
            og = Adw.PreferencesGroup(title='Ustawienia')
            for o in tool.opts:
                og.add(self._opt_row(o))
            self.body.append(og)

        outg = Adw.PreferencesGroup()
        self.out_row = Adw.ActionRow(title='Zapisz wyniki', subtitle='Obok oryginalnych plików')
        self.out_row.add_prefix(Gtk.Image(icon_name='folder-symbolic'))
        ob = Gtk.Button(label='Zmień…', valign=Gtk.Align.CENTER)
        ob.add_css_class('flat')
        ob.connect('clicked', lambda *_: self._pick_outdir())
        self.out_row.add_suffix(ob)
        self.outdir = None
        outg.add(self.out_row)
        self.body.append(outg)

        # start / postęp / wyniki
        self.start = Gtk.Button(label=self._start_label(), halign=Gtk.Align.CENTER)
        self.start.add_css_class('start-btn')
        self.start.connect('clicked', lambda *_: self._run())
        self.body.append(self.start)

        self.prog_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False)
        self.prog = Gtk.ProgressBar()
        self.prog_lab = Gtk.Label(xalign=0)
        self.prog_lab.add_css_class('dim-label')
        cancel = Gtk.Button(label='Anuluj', halign=Gtk.Align.CENTER)
        cancel.add_css_class('pill')
        cancel.connect('clicked', lambda *_: self.ctx and self.ctx.cancel())
        self.prog_box.append(self.prog_lab)
        self.prog_box.append(self.prog)
        self.prog_box.append(cancel)
        self.body.append(self.prog_box)

        self.result_group = Adw.PreferencesGroup(title='Gotowe ✓', visible=False)
        self.body.append(self.result_group)
        self._refresh_files()

    # ----------------------------------------------------------- UI pomocnicze
    def _missing_box(self, missing):
        st = Adw.StatusPage(icon_name='dialog-information-symbolic', title='Brakuje programu',
                            description='To narzędzie potrzebuje darmowego dodatku. Wklej w terminalu:')
        cmd = self.tool.install or f'sudo dnf install {" ".join(missing)}'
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

    # ----------------------------------------------------------- podgląd
    def _schedule_preview(self):
        if not getattr(self, 'preview', None) or not self.tool.preview:
            return
        if self.prev_timer:
            GLib.source_remove(self.prev_timer)
        self.prev_timer = GLib.timeout_add(110, self._render_preview)

    def _render_preview(self):
        self.prev_timer = 0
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
        st = Adw.StatusPage(icon_name='camera-video-symbolic', title='Nagrywanie ekranu',
                            description='GNOME ma wbudowany rejestrator: wybierz cały ekran, okno albo zaznacz '
                                        'fragment i kliknij czerwony przycisk. Nagranie trafi do '
                                        '<b>Wideo → Nagrania ekranu</b>.\n\nSkrót: <b>Ctrl + Shift + Alt + R</b>')
        b = Gtk.Button(label='Zacznij nagrywanie', halign=Gtk.Align.CENTER)
        b.add_css_class('start-btn')

        def go(*_):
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
            row = Adw.ComboRow(title=o.label, model=Gtk.StringList.new([lbl for _, lbl in o.choices]))
            keys = [k for k, _ in o.choices]
            row.set_selected(keys.index(o.default) if o.default in keys else 0)
            row.connect('notify::selected', lambda r, _: self._set(o.key, keys[r.get_selected()]))
            return row
        if o.kind == 'bool':
            row = Adw.SwitchRow(title=o.label, active=bool(o.default))
            row.connect('notify::active', lambda r, _: self._set(o.key, r.get_active()))
            return row
        if o.kind == 'number':
            row = Adw.SpinRow.new_with_range(o.lo, o.hi, o.step)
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

    def _start_label(self):
        n = len(getattr(self, 'files', []))
        return 'Start' if n <= 1 or self.tool.multi else f'Start ({core.plural_files(n)})'

    def _refresh_files(self):
        for r in self.file_rows:
            self.files_group.remove(r)
        self.file_rows = []
        for i, f in enumerate(self.files):
            row = Adw.ActionRow(title=GLib.markup_escape_text(os.path.basename(f)),
                                subtitle=human_size(file_size(f)))
            row.add_prefix(Gtk.Image(icon_name=Gio.content_type_get_symbolic_icon(
                Gio.content_type_guess(f, None)[0]).get_names()[0]))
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
        self.files_group.set_visible(bool(self.files))
        self.drop_hint.set_visible(not self.files)
        self.drop_icon.set_visible(not self.files)
        (self.drop.add_css_class if self.files else self.drop.remove_css_class)('compact')
        self.drop_lab.set_label('Dodaj kolejne pliki' if self.files and self.tool.multi else
                                'Zamień plik' if self.files else 'Upuść pliki tutaj')
        ok = len(self.files) >= self.tool.min_files and self.tool.accepts_files(self.files)
        self.start.set_sensitive(ok)
        self.start.set_label(self._start_label())
        self._schedule_preview()

    def _move(self, i, d):
        self.files[i], self.files[i + d] = self.files[i + d], self.files[i]
        self._refresh_files()

    def add_files(self, paths):
        bad = [p for p in paths if not self.tool.accepts_files([p])]
        good = [p for p in paths if p not in bad and p not in self.files]
        if bad:
            self.win.toast(f'Pominięto {len(bad)} plik(i) – to narzędzie ich nie obsługuje')
        self.files = good[:1] if (not self.tool.multi and self.tool.preview) else self.files + good
        self._refresh_files()

    def _on_drop(self, target, value, x, y):
        self.drop.remove_css_class('drag')
        self.add_files([f.get_path() for f in value.get_files() if f.get_path()])
        return True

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
    def _run(self):
        self.ctx = core.Ctx(self.outdir)
        self.start.set_visible(False)
        self.prog_box.set_visible(True)
        self.result_group.set_visible(False)
        self.prog.set_fraction(0)
        self.prog_lab.set_label('Start…')
        self._pulse = GLib.timeout_add(120, lambda: (self.prog.pulse(), True)[1]) if self.tool.multi \
            or len(self.files) == 1 else 0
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
        self.prog_lab.set_label(f'Przetwarzam: {name}' + (f'  ({i + 1}/{n})' if n > 1 else ''))
        if n > 1 and not self._pulse:
            self.prog.set_fraction(i / n)

    def _finished(self, outs, err):
        if self._pulse:
            GLib.source_remove(self._pulse)
            self._pulse = 0
        self.prog_box.set_visible(False)
        self.start.set_visible(True)
        if err:
            self.win.toast(f'Nie udało się: {err}', 6)
            return
        for r in list(getattr(self, 'res_rows', [])):
            self.result_group.remove(r)
        self.res_rows = []
        for o in outs:
            row = Adw.ActionRow(title=GLib.markup_escape_text(os.path.basename(o)), subtitle=human_size(file_size(o)),
                                activatable=True)
            row.add_prefix(Gtk.Image(icon_name='emblem-ok-symbolic'))
            ob = Gtk.Button(label='Otwórz', valign=Gtk.Align.CENTER)
            ob.add_css_class('flat')
            ob.connect('clicked', lambda _b, o=o: Gtk.FileLauncher.new(Gio.File.new_for_path(o)).launch(
                self.win, None, None))
            fb = Gtk.Button(icon_name='folder-open-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Pokaż w folderze')
            fb.add_css_class('flat')
            fb.connect('clicked', lambda _b, o=o: show_in_folder([o]))
            row.add_suffix(ob)
            row.add_suffix(fb)
            self.result_group.add(row)
            self.res_rows.append(row)
        self.result_group.set_visible(True)
        self.win.toast('Gotowe ✓')


class Recorder(Gtk.Box):
    """Dyktafon: pw-record do WAV, potem konwersja do wybranego formatu."""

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
            self.proc = subprocess.Popen(['pw-record', '--channels', '1', '--rate', '48000', self.wav])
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
        self.proc.terminate()
        self.proc.wait(5)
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
        super().__init__(application=app, title='Tux Studio', default_width=1180, default_height=800)
        self.set_size_request(380, 500)
        self.files = []
        self.group = 'all'

        self.toaster = Adw.ToastOverlay()
        self.set_content(self.toaster)
        self.split = Adw.NavigationSplitView(min_sidebar_width=220, max_sidebar_width=260)
        self.toaster.set_child(self.split)

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 720sp'))
        bp.add_setter(self.split, 'collapsed', True)
        self.add_breakpoint(bp)

        # pasek boczny
        side = Adw.ToolbarView()
        sh = Adw.HeaderBar()
        tt = Gtk.Box(spacing=8)
        tt.append(Gtk.Image(icon_name=APP_ID, pixel_size=22))
        tl = Gtk.Label(label='Tux Studio')
        tl.add_css_class('heading')
        tt.append(tl)
        sh.set_title_widget(tt)
        side.add_top_bar(sh)
        self.sidebar = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.sidebar.add_css_class('navigation-sidebar')
        cats = [('all', 'Wszystkie narzędzia', 'view-grid-symbolic')] + core.TOOL_GROUPS
        for gid, name, icon in cats:
            n = sum(1 for t in core.TOOLS.values() if gid in ('all', t.group))
            r = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
            r.append(Gtk.Image(icon_name=icon))
            r.append(Gtk.Label(label=name, xalign=0, hexpand=True))
            c = Gtk.Label(label=str(n))
            c.add_css_class('dim-label')
            c.add_css_class('caption')
            r.append(c)
            row = Gtk.ListBoxRow(child=r)
            row.gid = gid
            self.sidebar.append(row)
        self.sidebar.connect('row-selected', self._on_group)
        sscroll = Gtk.ScrolledWindow(child=self.sidebar, vexpand=True)
        sbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sbox.append(sscroll)
        tip = Gtk.Label(label='Wskazówka: przeciągnij plik w dowolnym miejscu i stuknij Shift, Ctrl lub Alt, '
                              'żeby otworzyć koło Tux.', wrap=True, xalign=0, margin_start=18, margin_end=18,
                        margin_bottom=18)
        tip.add_css_class('dim-label')
        tip.add_css_class('caption')
        sbox.append(tip)
        side.set_content(sbox)
        self.split.set_sidebar(Adw.NavigationPage(title='Tux Studio', child=side))

        # zawartość
        self.nav = Adw.NavigationView()
        self.split.set_content(Adw.NavigationPage(title='Narzędzia', child=self.nav))
        home = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        self.search = Gtk.SearchEntry(placeholder_text='Szukaj narzędzia…  (np. „połącz”, „mp3”)', width_chars=36)
        self.search.connect('search-changed', lambda *_: self.flow.invalidate_filter())
        hb.set_title_widget(self.search)
        menu = Gio.Menu()
        menu.append('O programie', 'app.about')
        hb.pack_end(Gtk.MenuButton(icon_name='open-menu-symbolic', menu_model=menu))
        home.add_top_bar(hb)

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=28, margin_bottom=28,
                      margin_start=28, margin_end=28)
        self.hero = Gtk.Label(label='Co dziś robimy?', xalign=0)
        self.hero.add_css_class('hero')
        self.hero_sub = Gtk.Label(label='Wszystko działa na tym komputerze – pliki nigdzie nie są wysyłane. '
                                        'Upuść plik w oknie, a pokażę pasujące narzędzia.', xalign=0, wrap=True)
        self.hero_sub.add_css_class('hero-sub')
        col.append(self.hero)
        col.append(self.hero_sub)

        self.files_bar = Gtk.Box(spacing=8, visible=False)
        self.files_lab = Gtk.Label(xalign=0)
        self.files_lab.add_css_class('pill-chip')
        clear = Gtk.Button(icon_name='window-close-symbolic', tooltip_text='Pokaż wszystkie narzędzia')
        clear.add_css_class('flat')
        clear.add_css_class('circular')
        clear.connect('clicked', lambda *_: self.set_files([]))
        self.files_bar.append(self.files_lab)
        self.files_bar.append(clear)
        col.append(self.files_bar)

        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=14,
                                row_spacing=14, min_children_per_line=1, max_children_per_line=6,
                                valign=Gtk.Align.START)
        self.cards = []
        order = [g for g, _, _ in core.TOOL_GROUPS]
        for t in sorted(core.TOOLS.values(), key=lambda t: order.index(t.group)):
            card = ToolCard(t)
            card.connect('clicked', lambda c: self.open_tool(c.tool))
            self.flow.append(card)
            self.cards.append(card)
        self.flow.set_filter_func(self._filter)
        col.append(self.flow)
        self.empty = Adw.StatusPage(icon_name='edit-find-symbolic', title='Nic nie znaleziono', visible=False)
        col.append(self.empty)
        scroll.set_child(col)
        home.set_content(scroll)
        self.nav.add(Adw.NavigationPage(title='Narzędzia', child=home, tag='home'))

        dt = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        dt.connect('drop', self._on_drop)
        home.add_controller(dt)
        key = Gtk.EventControllerKey()
        key.connect('key-pressed', self._on_key)
        self.add_controller(key)
        self.sidebar.select_row(self.sidebar.get_row_at_index(0))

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

    def _on_group(self, lb, row):
        if row:
            self.group = row.gid
            self.flow.invalidate_filter()
            self.split.set_show_content(True)
            self.nav.pop_to_tag('home')

    def _filter(self, child):
        card = child.get_child()
        t = card.tool
        q = fold(self.search.get_text().strip())
        ok = (self.group == 'all' or t.group == self.group) and (not q or all(w in card.search for w in q.split()))
        if self.files:
            ok = ok and t.accepts_files(self.files if t.multi else self.files[:1])
        GLib.idle_add(self._update_empty)
        return ok

    def _update_empty(self):
        any_visible = any(c.get_parent().get_child_visible() for c in self.cards)
        self.empty.set_visible(not any_visible)
        return False

    def set_files(self, files):
        self.files = files
        if files:
            names = os.path.basename(files[0]) if len(files) == 1 else core.plural_files(len(files))
            self.files_lab.set_label(f'Wybrano: {names} – pokazuję pasujące narzędzia')
            self.hero.set_label('Co zrobić z tym plikiem?' if len(files) == 1 else 'Co zrobić z tymi plikami?')
        else:
            self.hero.set_label('Co dziś robimy?')
        self.files_bar.set_visible(bool(files))
        self.flow.invalidate_filter()
        self.nav.pop_to_tag('home')

    def _on_drop(self, target, value, x, y):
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
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)  # ponad motyw z ~/.config/gtk-4.0
        about = Gio.SimpleAction.new('about', None)
        about.connect('activate', self._about)
        self.add_action(about)
        self.set_accels_for_action('window.close', ['<Ctrl>w', '<Ctrl>q'])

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
        Adw.AboutDialog(application_name='Tux Studio', application_icon=APP_ID, version='1.0',
                        comments='Konwerter i narzędzia do plików, które działają lokalnie na Twoim Linuksie.\n'
                                 'Koło Tux: przeciągnij plik i stuknij Shift, Ctrl lub Alt.',
                        license_type=Gtk.License.GPL_3_0,
                        debug_info='Ikona inspirowana pingwinem Tux, którego stworzył Larry Ewing (w programie The GIMP).').present(self.win)


if __name__ == '__main__':
    sys.exit(StudioApp().run(sys.argv))
