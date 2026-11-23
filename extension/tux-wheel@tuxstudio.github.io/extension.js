// Tux Wheel – wykrywa "przeciągam plik + trzymam Shift/Ctrl/Alt" i pokazuje koło pod kursorem (puszczenie klawisza = anuluj).
// Zwykła aplikacja na Waylandzie nie widzi klawiatury w trakcie przeciągania; powłoka GNOME widzi.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_ID = 'io.github.tuxstudio.Wheel';
const OBJ = '/io/github/tuxstudio/Wheel/Control';
const IFACE = 'io.github.tuxstudio.Wheel1';
const SIZE = 520;
const M = Clutter.ModifierType;
const KEYS = [[M.SHIFT_MASK, 'convert'], [M.CONTROL_MASK, 'tools'], [M.MOD1_MASK, 'actions']];
const MIN_MOVE = 10;       // px – musi to być przeciąganie, nie zwykły klik
const IDLE_MS = 90;        // odpytywanie, gdy przycisk myszy puszczony
const ACTIVE_MS = 16;      // gdy przycisk wciśnięty

const SHELL_IFACE = `<node><interface name="io.github.tuxstudio.Shell1">
  <method name="SetClipboard"><arg type="s" direction="in" name="mime"/><arg type="s" direction="in" name="data"/></method>
  <method name="OpenScreenRecorder"/>
</interface></node>`;

export default class TuxWheelExtension extends Extension {
    enable() {
        this._prev = new Map();
        this._down = false;
        this._open = false;
        this._pending = null;
        this._winSig = global.display.connect('window-created', (_d, w) => this._onWindow(w));
        this._dbus = Gio.DBusExportedObject.wrapJSObject(SHELL_IFACE, this);
        this._dbus.export(Gio.DBus.session, '/io/github/tuxstudio/Shell');
        this._schedule(IDLE_MS);
    }

    disable() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        global.display.disconnect(this._winSig);
        this._dbus.unexport();
        this._dbus = null;
    }

    SetClipboard(mime, data) {
        const cb = St.Clipboard.get_default();
        if (mime.startsWith('text/plain'))
            cb.set_text(St.ClipboardType.CLIPBOARD, data);
        else
            cb.set_content(St.ClipboardType.CLIPBOARD, mime, new GLib.Bytes(new TextEncoder().encode(data)));
    }

    OpenScreenRecorder() {
        Main.screenshotUI.open(1).catch(logError);  // 1 = UIMode.SCREENCAST
    }

    _schedule(ms) {
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timer = 0;
            this._tick();
            return GLib.SOURCE_REMOVE;
        });
    }

    _tick() {
        const [x, y, mods] = global.get_pointer();
        const down = (mods & M.BUTTON1_MASK) !== 0;
        if (down && !this._down) {
            this._startX = x;
            this._startY = y;
        }
        if (!down && this._down && this._open) {
            this._call('Hide');
            this._open = false;
        }
        this._down = down;
        const moved = down && Math.hypot(x - this._startX, y - this._startY) > MIN_MOVE;

        // Koło jest otwarte TYLKO póki trzymasz Shift/Ctrl/Alt. Puszczenie klawisza = anulowanie.
        // this._stack: klawisze trybów w kolejności wciśnięcia (ostatni wygrywa).
        this._stack ??= [];
        for (const [mask, mode] of KEYS) {
            const held = (mods & mask) !== 0;
            const was = this._prev.get(mask);
            // wciśnięty w trakcie przeciągania (klawisz trzymany już przy kliknięciu się nie liczy)
            if (held && !was && moved)
                this._stack.push(mode);
            if (!held)
                this._stack = this._stack.filter(m => m !== mode);
            this._prev.set(mask, held);
        }
        if (!down)
            this._stack = [];
        const want = this._stack.at(-1) ?? null;
        if (down && want && !this._open) {
            this._open = true;
            this._mode = want;
            this._pending = {x, y, until: Date.now() + 1500};
            this._call('Show', want);
        } else if (this._open && down && !want) {
            this._open = false;           // puszczono klawisz w trakcie przeciągania → zamknij od razu
            this._pending = null;
            this._call('Cancel');
        } else if (this._open && want && want !== this._mode) {
            this._mode = want;
            this._call('SetMode', want);
        }
        if (this._pending)
            this._placeExisting();
        this._schedule(down ? ACTIVE_MS : IDLE_MS);
    }

    _call(method, mode) {
        Gio.DBus.session.call(APP_ID, OBJ, IFACE, method, mode ? new GLib.Variant('(s)', [mode]) : null,
            null, Gio.DBusCallFlags.NONE, 1000, null, null);
    }

    _isWheel(w) {
        return w && (w.get_gtk_application_id?.() === APP_ID || w.get_wm_class() === APP_ID ||
            w.get_title() === 'Tux Wheel');
    }

    _onWindow(w) {
        if (!this._isWheel(w) || !this._pending)
            return;
        const actor = w.get_compositor_private();
        if (actor)
            Main.wm.skipNextEffect(actor);
        this._place(w, false);  // okno jeszcze nie jest w stosie: tylko pozycja
        w.connect('shown', () => GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            this._place(w, true);
            return GLib.SOURCE_REMOVE;
        }));
    }

    _placeExisting() {
        if (Date.now() > this._pending.until) {
            this._pending = null;
            return;
        }
        for (const a of global.get_window_actors()) {
            const w = a.get_meta_window();
            if (this._isWheel(w) && w.showing_on_its_workspace())
                this._place(w, false);
        }
    }

    _place(w, stack) {
        if (!this._pending)
            return;
        const {x, y} = this._pending;
        const r = w.get_frame_rect();
        const cx = Math.round(x - (r.width || SIZE) / 2), cy = Math.round(y - (r.height || SIZE) / 2);
        if (r.x !== cx || r.y !== cy)
            w.move_frame(false, cx, cy);
        if (stack) {
            if (!w.is_above())
                w.make_above();
            w.raise();
        }
        if (stack && r.width && r.x === cx && r.y === cy)
            this._pending = null;
    }
}
