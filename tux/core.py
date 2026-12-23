"""Silnik Tux: wszystkie konwersje i narzędzia. Wspólny dla Tux Wheel i Tux Studio.

Każde narzędzie to zwykła funkcja (plik/pliki, opcje, ctx) -> lista plików wynikowych.
Działa synchronicznie; UI odpala je w wątku.
"""
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from tux import osdep

# ---------------------------------------------------------------- kategorie
EXT = {}
for _cat, _exts in {
    'image': 'jpg jpeg png webp tif tiff bmp gif svg jxl ico heic heif avif',
    'audio': 'mp3 m4a aac wav flac ogg oga opus aiff aif wma',
    'video': 'mp4 m4v mov mkv webm avi wmv flv mpg mpeg 3gp ts',
    'pdf': 'pdf',
    'doc': 'docx doc odt rtf txt html htm',
    'sheet': 'xlsx xls ods csv tsv',
    'slides': 'pptx ppt odp',
    'subs': 'srt vtt ass ssa',
    'archive': 'zip tar gz tgz bz2 tbz2 xz txz 7z rar',
}.items():
    for _e in _exts.split():
        EXT[_e] = _cat

CAT_NAMES = {
    'pdf': 'PDF', 'video': 'Wideo', 'audio': 'Audio', 'image': 'Obrazy',
    'doc': 'Dokumenty', 'sheet': 'Arkusze', 'slides': 'Prezentacje',
    'subs': 'Napisy', 'archive': 'Archiwa', 'any': 'Pliki',
}


def plural_files(n):
    if n == 1:
        return '1 plik'
    return f'{n} pliki' if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else f'{n} plików'


def ext_of(path):
    return Path(path).suffix.lower().lstrip('.')


def category(path):
    if os.path.isdir(path):
        return 'folder'
    return EXT.get(ext_of(path), 'other')


def common_category(paths):
    cats = {category(p) for p in paths}
    return cats.pop() if len(cats) == 1 else 'mixed'


# Kolejność = popularność (koło pokazuje pierwsze 8)
TARGETS = {
    'image': ['png', 'jpg', 'webp', 'pdf', 'avif', 'tiff', 'gif', 'ico', 'bmp', 'jxl'],
    'audio': ['mp3', 'm4a', 'wav', 'flac', 'ogg', 'opus', 'aiff'],
    'video': ['mp4', 'mp3', 'gif', 'webm', 'mov', 'mkv', 'm4a', 'avi'],
    'pdf': ['docx', 'jpg', 'png', 'txt', 'pptx', 'odt', 'pdfa'],
    'doc': ['pdf', 'docx', 'odt', 'txt', 'html', 'rtf'],
    'sheet': ['xlsx', 'pdf', 'csv', 'ods', 'html'],
    'slides': ['pdf', 'pptx', 'odp', 'png'],
    'subs': ['srt', 'vtt', 'ass', 'txt'],
    'archive': ['extract', 'zip', '7z'],
}
FMT_LABEL = {'pdfa': 'PDF/A', 'extract': 'Rozpakuj', 'jpg': 'JPG', '7z': '7Z'}


def fmt_label(fmt):
    return FMT_LABEL.get(fmt, fmt.upper())


def targets_for(paths):
    cat = common_category(paths)
    exts = {ext_of(p).replace('jpeg', 'jpg').replace('tif', 'tiff') for p in paths}
    return [t for t in TARGETS.get(cat, []) if not (len(exts) == 1 and t in exts)]


# ---------------------------------------------------------------- kontekst
class ToolError(Exception):
    pass


class Ctx:
    """Wspólne helpery dla narzędzi: ścieżki wyjściowe, uruchamianie procesów, anulowanie."""

    def __init__(self, outdir=None):
        self.outdir = outdir
        self.proc = None
        self.cancelled = False
        self._tmp = None

    def tmp(self, name=''):
        if not self._tmp:
            self._tmp = tempfile.mkdtemp(prefix='tux-')
        return os.path.join(self._tmp, name) if name else self._tmp

    def cleanup(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    def out(self, src, ext, suffix='', name=None):
        d = self.outdir or os.path.dirname(os.path.abspath(src))
        stem = name or Path(src).stem
        if stem.endswith('.tar'):
            stem = stem[:-4]
        return unique(os.path.join(d, f'{stem}{suffix}.{ext}' if ext else f'{stem}{suffix}'))

    def run(self, argv, input=None):
        if self.cancelled:
            raise ToolError('Anulowano')
        argv = [osdep.exe(argv[0]), *argv[1:]]
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE if input else subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     errors='replace')
        out, err = self.proc.communicate(input)
        code = self.proc.returncode
        self.proc = None
        if self.cancelled:
            raise ToolError('Anulowano')
        if code != 0:
            tail = (err or out or '').strip().splitlines()[-3:]
            raise ToolError(f'{os.path.basename(argv[0])}: ' + (' '.join(tail) or f'kod {code}'))
        return out

    def cancel(self):
        self.cancelled = True
        if self.proc:
            self.proc.kill()


def unique(path):
    if not os.path.exists(path):
        return path
    p = Path(path)
    stem, suf = (p.name, '') if p.is_dir() else (p.stem, p.suffix)
    i = 2
    while True:
        cand = p.with_name(f'{stem} ({i}){suf}')
        if not os.path.exists(cand):
            return str(cand)
        i += 1


def has(binary):
    return osdep.has(binary)


def ff(ctx, *args):
    return ctx.run(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-y', *map(str, args)])


def probe(src, stream, entry='codec_name'):
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', f'{stream}:0', '-show_entries',
                            f'stream={entry}', '-of', 'csv=p=0', src], capture_output=True, text=True, timeout=10)
        return r.stdout.strip().split('\n')[0].strip(',')
    except Exception:
        return ''


def duration(src):
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src],
                           capture_output=True, text=True, timeout=10)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


# ---------------------------------------------------------------- kodeki
X264 = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p']
AAC = ['-c:a', 'aac', '-b:a', '160k']
ACODEC = {
    'mp3': ['-c:a', 'libmp3lame', '-q:a', '2'], 'm4a': ['-c:a', 'aac', '-b:a', '192k'],
    'wav': [], 'aiff': [], 'flac': ['-c:a', 'flac'],
    'ogg': ['-c:a', 'libvorbis', '-q:a', '5'], 'opus': ['-c:a', 'libopus', '-b:a', '128k'],
}
GIF_VF = ("fps=12,scale='min(640,iw)':-2:flags=lanczos,split[a][b];"
          "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4")


def video_out_ext(src):
    e = ext_of(src)
    return e if e in ('mp4', 'mov', 'mkv', 'm4v') else 'mp4'


def venc(ctx, src, out, vf=None, af=None, pre=(), extra=()):
    """Przekoduj wideo do H.264/AAC z opcjonalnymi filtrami."""
    args = [*pre, '-i', src]
    if vf:
        args += ['-vf', vf]
    if af:
        args += ['-af', af]
    args += [*X264, *AAC, *extra]
    if out.endswith(('.mp4', '.mov', '.m4v')):
        args += ['-movflags', '+faststart']
    ff(ctx, *args, out)
    return out


# ---------------------------------------------------------------- konwersje
def _img_input(src, ctx, first_frame=False):
    if ext_of(src) in ('heic', 'heif', 'avif'):  # ImageMagick w Fedorze nie czyta HEIC/AVIF
        tmp = ctx.tmp(Path(src).stem + '.png')
        ff(ctx, '-i', src, '-frames:v', 1, tmp)
        return tmp
    return src + '[0]' if first_frame else src


def convert_image(src, fmt, ctx, out=None):
    out = out or ctx.out(src, fmt)
    inp = _img_input(src, ctx, first_frame=fmt not in ('gif', 'pdf', 'tiff'))
    if fmt == 'avif':
        png = ctx.tmp('a.png')
        ctx.run(['magick', inp, '-auto-orient', png])
        ff(ctx, '-i', png, '-frames:v', 1, '-c:v', 'libsvtav1', '-crf', 30, '-pix_fmt', 'yuv420p',
           '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', out)
        return out
    args = ['magick', inp, '-auto-orient']
    if fmt in ('jpg', 'bmp'):
        args += ['-background', 'white', '-alpha', 'remove', '-alpha', 'off']
    if fmt == 'jpg':
        args += ['-quality', '90']
    if fmt == 'ico':
        args += ['-resize', '256x256>', '-define', 'icon:auto-resize=256,128,64,48,32,16']
    ctx.run(args + [out])
    return out


def soffice(ctx, src, spec, ext, infilter=None, out=None):
    tmpd = ctx.tmp('lo-out')
    profile = osdep.cache_dir() / 'lo-profile'
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)  # prywatny profil, nie wspólny /tmp
    args = ['soffice', f'-env:UserInstallation={profile.as_uri()}', '--headless', '--norestore']
    if infilter:
        args.append(f'--infilter={infilter}')
    # LibreOffice nie pozwala dwóm procesom używać jednego profilu (druga konwersja kończy się „kod 1”),
    # więc kolejkujemy konwersje blokadą pliku – działa też między Tux Studio a kołem
    with open(profile / '.tux-lock', 'w') as lock:
        while True:
            try:
                osdep.lock_nb(lock)
                break
            except BlockingIOError:
                if ctx.cancelled:
                    raise ToolError('Anulowano')
                time.sleep(0.2)
        ctx.run(args + ['--convert-to', spec, '--outdir', tmpd, src])
    produced = os.path.join(tmpd, Path(src).stem + '.' + ext)
    if not os.path.exists(produced):
        raise ToolError('LibreOffice nie utworzył pliku')
    out = out or ctx.out(src, ext)
    shutil.move(produced, out)
    return out


LO_SPEC = {
    'docx': 'docx:MS Word 2007 XML', 'txt': 'txt:Text (encoded):UTF8',
    'xlsx': 'xlsx:Calc MS Excel 2007 XML', 'csv': 'csv:Text - txt - csv (StarCalc):44,34,76',
    'pptx': 'pptx:Impress MS PowerPoint 2007 XML',
}


def pdf_to_images(ctx, src, fmt, dpi=150):
    tmpd = ctx.tmp('pages')
    os.makedirs(tmpd, exist_ok=True)
    ctx.run(['pdftoppm', '-r', str(dpi), '-jpeg' if fmt == 'jpg' else '-png', src, os.path.join(tmpd, 'strona')])
    pages = sorted(os.listdir(tmpd))
    if len(pages) == 1:
        out = ctx.out(src, fmt)
        shutil.move(os.path.join(tmpd, pages[0]), out)
        return [out]
    outd = ctx.out(src, '', suffix=f' - {fmt.upper()}')
    os.makedirs(outd)
    for p in pages:
        shutil.move(os.path.join(tmpd, p), os.path.join(outd, p))
    return [outd]


def subs_to_txt(src, out):
    text = Path(src).read_text(encoding='utf-8', errors='replace')
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.isdigit() or '-->' in line or line.startswith(('WEBVTT', 'NOTE')):
            continue
        if line.startswith('Dialogue:'):  # ASS
            line = line.split(',', 9)[-1]
        line = re.sub(r'<[^>]+>|\{[^}]*\}', '', line).replace('\\N', ' ')
        lines.append(line)
    Path(out).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return out


def extract_archive(ctx, src, outd=None):
    outd = outd or ctx.out(src, '')
    os.makedirs(outd, exist_ok=True)
    if src.lower().endswith(('.zip', '.tar', '.tgz', '.tbz2', '.txz', '.tar.gz', '.tar.bz2', '.tar.xz')):
        try:
            if src.lower().endswith('.zip'):
                shutil.unpack_archive(src, outd)  # zipfile sam odrzuca ścieżki ../ i absolutne
            else:
                shutil.unpack_archive(src, outd, filter='data')  # blokuje ../, linki i pliki poza outd
            return outd
        except (shutil.ReadError, ValueError):
            pass
    ctx.run(['7z', 'x', '-y', f'-o{outd}', src])
    return outd


def pack(ctx, paths, fmt='zip', password=None, out=None):
    first = paths[0]
    name = Path(first).name if len(paths) == 1 else 'Archiwum'
    if len(paths) == 1 and not os.path.isdir(first):
        name = Path(first).stem
    out = out or unique(os.path.join(ctx.outdir or os.path.dirname(os.path.abspath(first)), f'{name}.{fmt}'))
    args = ['7z', 'a', f'-t{fmt}', '-y']
    if password:
        args += [f'-p{password}'] + (['-mhe=on'] if fmt == '7z' else [])
    ctx.run(args + [out] + [os.path.abspath(p) for p in paths])
    return out


def convert(src, fmt, ctx):
    """Konwersja jednego pliku do formatu `fmt`. Zwraca listę wyników."""
    cat = category(src)
    if cat == 'image':
        return [convert_image(src, fmt, ctx)]
    if cat in ('audio', 'video') and fmt in ACODEC:
        out = ctx.out(src, fmt)
        ff(ctx, '-i', src, '-vn', '-map_metadata', 0, *ACODEC[fmt], out)
        return [out]
    if cat == 'video':
        out = ctx.out(src, fmt)
        if fmt == 'gif':
            ff(ctx, '-i', src, '-vf', GIF_VF, '-loop', 0, out)
            return [out]
        v, a = probe(src, 'v'), probe(src, 'a')
        if fmt == 'mkv' or (fmt in ('mp4', 'mov') and v in ('h264', 'hevc') and a in ('aac', 'mp3', 'ac3', '')):
            try:  # sama zmiana kontenera = sekunda zamiast minut
                ff(ctx, '-i', src, '-map', '0:v', '-map', '0:a?', '-c', 'copy',
                   *(['-movflags', '+faststart'] if fmt != 'mkv' else []), out)
                return [out]
            except ToolError:
                pass
        if fmt == 'webm':
            if v in ('vp9', 'vp8', 'av1') and a in ('opus', 'vorbis', ''):
                ff(ctx, '-i', src, '-c', 'copy', out)
            else:
                ff(ctx, '-i', src, '-c:v', 'libvpx-vp9', '-crf', 33, '-b:v', 0, '-row-mt', 1, '-deadline', 'good',
                   '-cpu-used', 5, '-c:a', 'libopus', '-b:a', '128k', out)
        elif fmt == 'avi':
            ff(ctx, '-i', src, '-c:v', 'mpeg4', '-q:v', 3, '-c:a', 'libmp3lame', '-q:a', 3, out)
        else:
            venc(ctx, src, out)
        return [out]
    if cat == 'pdf':
        if fmt in ('jpg', 'png'):
            return pdf_to_images(ctx, src, fmt)
        if fmt == 'txt':
            out = ctx.out(src, 'txt')
            ctx.run(['pdftotext', '-layout', src, out])
            return [out]
        if fmt == 'pdfa':
            out = ctx.out(src, 'pdf', ' (PDF-A)')
            ctx.run(['gs', '-dPDFA=2', '-dBATCH', '-dNOPAUSE', '-dQUIET', '-dPDFACompatibilityPolicy=1',
                     '-sColorConversionStrategy=RGB', '-sDEVICE=pdfwrite', f'-sOutputFile={out}', src])
            return [out]
        infilter = 'impress_pdf_import' if fmt == 'pptx' else 'writer_pdf_import'
        return [soffice(ctx, src, LO_SPEC.get(fmt, fmt), fmt, infilter)]
    if cat in ('doc', 'sheet', 'slides'):
        if fmt == 'png':  # wszystkie slajdy jako obrazy
            pdf = soffice(ctx, src, 'pdf', 'pdf', out=ctx.tmp(Path(src).stem + '.pdf'))
            res = pdf_to_images(ctx, pdf, 'png')
            return res
        return [soffice(ctx, src, LO_SPEC.get(fmt, fmt), fmt)]
    if cat == 'subs':
        out = ctx.out(src, fmt)
        if fmt == 'txt':
            return [subs_to_txt(src, out)]
        ff(ctx, '-i', src, out)
        return [out]
    if cat == 'archive':
        if fmt == 'extract':
            return [extract_archive(ctx, src)]
        tmpd = extract_archive(ctx, src, ctx.tmp('unpacked'))
        items = [os.path.join(tmpd, n) for n in os.listdir(tmpd)]
        if not items:
            raise ToolError('Archiwum jest puste')
        return [pack(ctx, items, fmt, out=ctx.out(src, fmt))]
    raise ToolError(f'Nie umiem konwertować {ext_of(src)} → {fmt}')


# ---------------------------------------------------------------- rejestr narzędzi
class Opt:
    """Opcja narzędzia. kind: choice | text | number | slider | bool | file | password"""

    def __init__(self, key, label, kind='choice', default=None, choices=(), lo=0, hi=100, step=1, hint='',
                 choices_for=None, show_if=None, digits=None):
        self.show_if = show_if  # (klucz, {wartości}) – opcja widoczna tylko gdy inna opcja ma jedną z tych wartości
        self.digits = digits    # miejsca po przecinku w polu liczbowym (domyślnie wg kroku)
        self.key, self.label, self.kind, self.default = key, label, kind, default
        self.choices, self.lo, self.hi, self.step, self.hint = list(choices), lo, hi, step, hint
        self.choices_for = choices_for  # f(pliki) -> klucze pasujące do wybranych plików (None = wszystkie)

    def available(self, paths):
        """Wybory pasujące do plików, w kolejności z definicji."""
        if not self.choices_for or not paths:
            return list(self.choices)
        ok = self.choices_for(paths)
        return [(k, lbl) for k, lbl in self.choices if k in ok] or list(self.choices)


class Tool:
    def __init__(self, id, name, desc, icon, group, accepts, fn, opts=(), multi=False, min_files=1,
                 needs=(), wheel=False, short=None, install='', preview=False, page=None, names=None,
                 inplace=False, note='', report=False):
        self.report = report    # wynik to raport (słowniki, nie pliki): Studio pokazuje go w oknie
        self.names = names      # f(pliki, opcje) -> nowe nazwy (podgląd w Studio, np. zmiana nazw)
        self.inplace = inplace  # działa na oryginałach (bez wyboru folderu zapisu), Studio daje „Cofnij”
        self.note = note        # krótka wskazówka pod przyciskiem startu
        self.id, self.name, self.desc, self.icon, self.group = id, name, desc, icon, group
        self.preview, self.page = preview, page
        self.accepts, self.fn, self.opts, self.multi, self.min_files = set(accepts), fn, list(opts), multi, min_files
        self.needs, self.wheel, self.short, self.install = list(needs), wheel, short or name, install

    def missing(self):
        return [b for b in self.needs if not has(b)]

    def accepts_files(self, paths):
        if len(paths) < self.min_files:
            return False
        if '*' in self.accepts:
            return True
        return all(category(p) in self.accepts or ext_of(p) in self.accepts for p in paths)

    def defaults(self):
        return {o.key: o.default for o in self.opts}

    def run(self, paths, opts=None, ctx=None, progress=None):
        """Uruchom narzędzie. progress(i, n, nazwa) wołane przed każdym plikiem."""
        ctx = ctx or Ctx()
        o = self.defaults() | (opts or {})
        outs = []
        try:
            if self.multi:
                if progress:
                    progress(0, 1, f'{len(paths)} plików')
                outs += self.fn(list(paths), o, ctx)
            else:
                for i, p in enumerate(paths):
                    if progress:
                        progress(i, len(paths), os.path.basename(p))
                    outs += self.fn(p, o, ctx)
        finally:
            ctx.cleanup()
        return outs


TOOLS = {}


def tool(id, name, desc, icon, group, accepts, **kw):
    def deco(fn):
        TOOLS[id] = Tool(id, name, desc, icon, group, accepts, fn, **kw)
        return fn
    return deco


def tools_for(paths, wheel_only=False):
    return [t for t in TOOLS.values() if (t.wheel or not wheel_only) and t.accepts_files(paths) and not t.missing()]


def _fmt_for(extra=()):
    """choices_for dla konwerterów: formaty z TARGETS pasujące do WSZYSTKICH plików, bez ich własnego formatu."""
    def f(paths):
        sets = []
        for p in paths:
            fm = set(TARGETS.get(category(p), [])) | set(extra)
            fm.discard({'jpeg': 'jpg', 'tif': 'tiff', 'htm': 'html'}.get(ext_of(p), ext_of(p)))
            sets.append(fm)
        return set.intersection(*sets) if sets else set()
    return f


def convert_tool(fmt):
    """Narzędzie-konwersja dla koła (nie trafia do rejestru)."""
    return Tool(f'conv-{fmt}', f'Zapisz jako {fmt_label(fmt)}', '', '', 'convert', ['*'],
                lambda p, o, c: convert(p, fmt, c), short=fmt_label(fmt))


# opcje wielokrotnego użytku
def _o_trim():
    return [Opt('start', 'Początek', 'text', '0:00:00', hint='gg:mm:ss'),
            Opt('end', 'Koniec', 'text', '0:00:10', hint='gg:mm:ss')]


ROT = Opt('angle', 'Obrót', default='90', choices=[('90', 'W prawo 90°'), ('270', 'W lewo 90°'), ('180', '180°')])
SPEED = Opt('factor', 'Prędkość', default='2', choices=[('0.5', '0,5× (wolniej)'), ('0.75', '0,75×'),
                                                          ('1.25', '1,25×'), ('1.5', '1,5×'), ('2', '2×'), ('4', '4×')])
VOL = Opt('db', 'Głośność', default='6', choices=[('-12', '−12 dB (ciszej)'), ('-6', '−6 dB'), ('6', '+6 dB'),
                                                    ('12', '+12 dB (głośniej)')])
ASPECT = Opt('ratio', 'Proporcje', default='1:1', choices=[('1:1', 'Kwadrat 1:1'), ('16:9', 'Poziomo 16:9'),
                                                            ('9:16', 'Pionowo 9:16 (Reels/TikTok)'), ('4:3', '4:3'),
                                                            ('3:2', '3:2'), ('4:5', '4:5 (Instagram)')])


def _ratio(r):
    a, b = r.split(':')
    return float(a) / float(b)


def _atempo(f):
    f = float(f)
    parts = []
    while f > 2.0:
        parts.append('atempo=2.0')
        f /= 2.0
    while f < 0.5:
        parts.append('atempo=0.5')
        f /= 0.5
    parts.append(f'atempo={f}')
    return ','.join(parts)


def _font():
    return osdep.ffmpeg_filter_path(osdep.bold_font())


# ================================================================ WIDEO
V = ['video']


@tool('v-convert', 'Konwerter wideo', 'MP4, MOV, MKV, WEBM, AVI, GIF lub sam dźwięk.', 'video-x-generic-symbolic',
      'video', V, opts=[Opt('fmt', 'Format', default='mp4', choices=[(f, fmt_label(f)) for f in TARGETS['video']],
                        choices_for=_fmt_for())])
def _v_convert(p, o, c):
    return convert(p, o['fmt'], c)


@tool('v-compress', 'Kompresuj wideo', 'Zmniejsz rozmiar filmu, np. do wysłania mailem.', 'media-zip-symbolic',
      'video', V, wheel=True, short='Kompresuj',
      opts=[Opt('level', 'Kompresja', default='28', choices=[('24', 'Lekka (lepsza jakość)'), ('28', 'Średnia'),
                                                              ('32', 'Mocna (najmniejszy plik)')]),
            Opt('max', 'Maks. rozdzielczość', default='1080', choices=[('2160', '4K'), ('1080', '1080p'),
                                                                       ('720', '720p'), ('480', '480p')])])
def _v_compress(p, o, c):
    out = c.out(p, video_out_ext(p), ' (mniejszy)')
    m = int(o['max'])
    vf = f"scale='if(gt(iw,ih),-2,min({m},iw))':'if(gt(iw,ih),min({m},ih),-2)'"
    ff(c, '-i', p, '-vf', vf, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', o['level'], '-pix_fmt', 'yuv420p',
       '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out)
    return [out]


@tool('v-trim', 'Przytnij wideo', 'Wytnij fragment filmu od–do.', 'edit-cut-symbolic', 'video', V,
      opts=_o_trim() + [Opt('exact', 'Dokładne cięcie (wolniej)', 'bool', True)])
def _v_trim(p, o, c):
    out = c.out(p, video_out_ext(p), ' (fragment)')
    if o['exact']:
        venc(c, p, out, pre=['-ss', o['start'], '-to', o['end']])
    else:
        ff(c, '-ss', o['start'], '-to', o['end'], '-i', p, '-c', 'copy', out)
    return [out]


@tool('v-crop', 'Kadruj wideo', 'Zmień proporcje, np. poziome na pionowe do Reels.', 'view-paged-symbolic',
      'video', V, opts=[ASPECT])
def _v_crop(p, o, c):
    r = _ratio(o['ratio'])
    return [venc(c, p, c.out(p, video_out_ext(p), f" ({o['ratio'].replace(':', 'x')})"),
                 vf=f"crop='floor(min(iw,ih*{r})/2)*2':'floor(min(ih,iw/{r})/2)*2'")]


@tool('v-rotate', 'Obróć wideo', 'Obróć film o 90° lub 180°.', 'object-rotate-right-symbolic', 'video', V,
      opts=[ROT], wheel=True, short='Obróć')
def _v_rotate(p, o, c):
    vf = {'90': 'transpose=1', '270': 'transpose=2', '180': 'transpose=1,transpose=1'}[o['angle']]
    return [venc(c, p, c.out(p, video_out_ext(p), ' (obrócony)'), vf=vf)]


@tool('v-flip', 'Odbij wideo', 'Lustrzane odbicie w poziomie lub pionie.', 'object-flip-horizontal-symbolic',
      'video', V, opts=[Opt('dir', 'Kierunek', default='hflip', choices=[('hflip', 'Poziomo'), ('vflip', 'Pionowo')])])
def _v_flip(p, o, c):
    return [venc(c, p, c.out(p, video_out_ext(p), ' (odbity)'), vf=o['dir'])]


@tool('v-resize', 'Zmień rozdzielczość', 'Przeskaluj film do 1080p, 720p…', 'video-display-symbolic', 'video', V,
      opts=[Opt('h', 'Wysokość', default='720', choices=[('2160', '4K (2160p)'), ('1440', '1440p'), ('1080', '1080p'),
                                                         ('720', '720p'), ('480', '480p'), ('360', '360p')])])
def _v_resize(p, o, c):
    return [venc(c, p, c.out(p, video_out_ext(p), f" ({o['h']}p)"), vf=f"scale=-2:{o['h']}")]


@tool('v-speed', 'Zmień prędkość', 'Przyspiesz lub zwolnij film razem z dźwiękiem.', 'media-seek-forward-symbolic',
      'video', V, opts=[SPEED])
def _v_speed(p, o, c):
    f = float(o['factor'])
    out = c.out(p, video_out_ext(p), f" ({o['factor']}x)")
    if probe(p, 'a'):
        return [venc(c, p, out, vf=f'setpts=PTS/{f}', af=_atempo(f))]
    return [venc(c, p, out, vf=f'setpts=PTS/{f}')]


@tool('v-reverse', 'Odwróć wideo', 'Odtwarzanie od końca (najlepiej dla krótkich klipów).',
      'media-seek-backward-symbolic', 'video', V)
def _v_reverse(p, o, c):
    out = c.out(p, video_out_ext(p), ' (od końca)')
    return [venc(c, p, out, vf='reverse', af='areverse' if probe(p, 'a') else None)]


@tool('v-loop', 'Zapętl wideo', 'Powtórz film kilka razy.', 'media-playlist-repeat-symbolic', 'video', V,
      opts=[Opt('n', 'Ile razy', 'number', 3, lo=2, hi=50)])
def _v_loop(p, o, c):
    out = c.out(p, video_out_ext(p), f" (x{int(o['n'])})")
    ff(c, '-stream_loop', int(o['n']) - 1, '-i', p, '-c', 'copy', out)
    return [out]


@tool('v-mute', 'Wycisz wideo', 'Usuń dźwięk z filmu.', 'audio-volume-muted-symbolic', 'video', V,
      wheel=True, short='Wycisz')
def _v_mute(p, o, c):
    out = c.out(p, ext_of(p), ' (bez dźwięku)')
    ff(c, '-i', p, '-c', 'copy', '-an', out)
    return [out]


@tool('v-volume', 'Głośność wideo', 'Zrób film głośniejszym lub cichszym.', 'audio-volume-high-symbolic',
      'video', V, opts=[VOL])
def _v_volume(p, o, c):
    out = c.out(p, video_out_ext(p), f" ({o['db']} dB)")
    ff(c, '-i', p, '-c:v', 'copy', '-af', f"volume={o['db']}dB", *AAC, out)
    return [out]


@tool('v-music', 'Dodaj muzykę', 'Podmień lub dodaj ścieżkę dźwiękową.', 'folder-music-symbolic', 'video', V,
      opts=[Opt('music', 'Plik z muzyką', 'file', '', hint='audio'),
            Opt('mode', 'Tryb', default='replace', choices=[('replace', 'Zastąp oryginalny dźwięk'),
                                                            ('mix', 'Zmiksuj z oryginałem')])])
def _v_music(p, o, c):
    if not o['music']:
        raise ToolError('Wybierz plik z muzyką')
    out = c.out(p, video_out_ext(p), ' (z muzyką)')
    if o['mode'] == 'mix' and probe(p, 'a'):
        ff(c, '-i', p, '-stream_loop', -1, '-i', o['music'], '-filter_complex',
           '[0:a][1:a]amix=inputs=2:duration=first[a]', '-map', '0:v', '-map', '[a]', '-c:v', 'copy', *AAC, out)
    else:
        ff(c, '-i', p, '-stream_loop', -1, '-i', o['music'], '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
           *AAC, '-shortest', out)
    return [out]


@tool('v-text', 'Dodaj tekst', 'Napis na filmie (np. podpis lub tytuł).', 'insert-text-symbolic', 'video', V,
      opts=[Opt('text', 'Tekst', 'text', 'Mój film'),
            Opt('pos', 'Położenie', default='bottom', choices=[('bottom', 'Na dole'), ('top', 'Na górze'),
                                                               ('center', 'Na środku')]),
            Opt('size', 'Rozmiar', default='6', choices=[('4', 'Mały'), ('6', 'Średni'), ('9', 'Duży')])])
def _v_text(p, o, c):
    y = {'bottom': 'h-th-h/12', 'top': 'h/12', 'center': '(h-th)/2'}[o['pos']]
    txt = o['text'].replace('\\', '\\\\').replace("'", "’").replace(':', '\\:').replace('%', '\\%')
    vf = (f"drawtext=fontfile='{_font()}':text='{txt}':fontcolor=white:fontsize=h*{o['size']}/100:"
          f"x=(w-tw)/2:y={y}:box=1:boxcolor=black@0.45:boxborderw=h/60")
    return [venc(c, p, c.out(p, video_out_ext(p), ' (z tekstem)'), vf=vf)]


@tool('v-gif', 'Wideo na GIF', 'Zrób animowany GIF z filmu.', 'image-x-generic-symbolic', 'video', V,
      wheel=True, short='GIF',
      opts=[Opt('fps', 'Klatki/s', default='12', choices=[('8', '8'), ('12', '12'), ('15', '15'), ('24', '24')]),
            Opt('w', 'Szerokość', default='480', choices=[('320', '320 px'), ('480', '480 px'), ('640', '640 px'),
                                                          ('800', '800 px')])])
def _v_gif(p, o, c):
    out = c.out(p, 'gif')
    vf = (f"fps={o['fps']},scale='min({o['w']},iw)':-2:flags=lanczos,split[a][b];"
          "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4")
    ff(c, '-i', p, '-vf', vf, '-loop', 0, out)
    return [out]


@tool('v-audio', 'Wyciągnij dźwięk', 'Zapisz ścieżkę dźwiękową filmu jako MP3/M4A.', 'audio-x-generic-symbolic',
      'video', V, opts=[Opt('fmt', 'Format', default='mp3', choices=[('mp3', 'MP3'), ('m4a', 'M4A'), ('wav', 'WAV'),
                                                                      ('flac', 'FLAC')])])
def _v_audio(p, o, c):
    return convert(p, o['fmt'], c)


@tool('v-frame', 'Klatka z filmu', 'Zapisz kadr z wybranej chwili jako zdjęcie.', 'camera-photo-symbolic',
      'video', V, opts=[Opt('at', 'Moment', 'text', '0:00:01', hint='gg:mm:ss')])
def _v_frame(p, o, c):
    out = c.out(p, 'jpg', ' (kadr)')
    ff(c, '-ss', o['at'], '-i', p, '-frames:v', 1, '-q:v', 2, out)
    return [out]


@tool('v-merge', 'Połącz filmy', 'Sklej kilka filmów w jeden (w kolejności z listy).', 'view-paged-symbolic',
      'video', V, multi=True, min_files=2)
def _v_merge(paths, o, c):
    out = c.out(paths[0], video_out_ext(paths[0]), ' (połączone)')
    lst = c.tmp('list.txt')
    q = "'\\''"
    Path(lst).write_text(''.join(f"file '{os.path.abspath(p).replace(chr(39), q)}'\n" for p in paths),
                         encoding='utf-8')
    same = len({(probe(p, 'v'), probe(p, 'v', 'width,height')) for p in paths}) == 1
    if same:
        try:
            ff(c, '-f', 'concat', '-safe', 0, '-i', lst, '-c', 'copy', out)
            return [out]
        except ToolError:
            pass
    W, H = (probe(paths[0], 'v', 'width,height').split(',') + ['1280', '720'])[:2]
    has_a = all(probe(p, 'a') for p in paths)
    args, chains = [], ''
    for i, p in enumerate(paths):
        args += ['-i', p]
        chains += (f'[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,'
                   f'setsar=1,fps=30,format=yuv420p[v{i}];')
        if has_a:
            chains += f'[{i}:a]aresample=48000[a{i}];'
    ins = ''.join(f'[v{i}]' + (f'[a{i}]' if has_a else '') for i in range(len(paths)))
    chains += f"{ins}concat=n={len(paths)}:v=1:a={1 if has_a else 0}[v]" + ('[a]' if has_a else '')
    maps = ['-map', '[v]'] + (['-map', '[a]'] if has_a else [])
    ff(c, *args, '-filter_complex', chains, *maps, *X264, *AAC, '-movflags', '+faststart', out)
    return [out]


# ================================================================ AUDIO
A = ['audio']


def _aout(p):
    return ext_of(p) if ext_of(p) in ACODEC else 'mp3'


def _aenc(c, p, out, af=None, pre=()):
    ff(c, *pre, '-i', p, '-vn', *(['-af', af] if af else []), *ACODEC.get(ext_of(out), []), out)
    return [out]


@tool('a-convert', 'Konwerter audio', 'MP3, M4A, WAV, FLAC, OGG, OPUS, AIFF.', 'audio-x-generic-symbolic', 'audio', A,
      opts=[Opt('fmt', 'Format', default='mp3', choices=[(f, fmt_label(f)) for f in TARGETS['audio']],
                choices_for=_fmt_for())])
def _a_convert(p, o, c):
    return convert(p, o['fmt'], c)


@tool('a-trim', 'Przytnij audio', 'Wytnij fragment nagrania od–do (np. dzwonek).', 'edit-cut-symbolic', 'audio', A,
      opts=_o_trim())
def _a_trim(p, o, c):
    return _aenc(c, p, c.out(p, _aout(p), ' (fragment)'), pre=['-ss', o['start'], '-to', o['end']])


@tool('a-merge', 'Połącz audio', 'Sklej kilka nagrań w jedno.', 'media-playlist-consecutive-symbolic', 'audio', A,
      multi=True, min_files=2)
def _a_merge(paths, o, c):
    out = c.out(paths[0], _aout(paths[0]), ' (połączone)')
    args = sum((['-i', p] for p in paths), [])
    chain = ''.join(f'[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}];' for i in range(len(paths)))
    chain += ''.join(f'[a{i}]' for i in range(len(paths))) + f'concat=n={len(paths)}:v=0:a=1[a]'
    ff(c, *args, '-filter_complex', chain, '-map', '[a]', *ACODEC.get(ext_of(out), []), out)
    return [out]


@tool('a-volume', 'Głośność audio', 'Zrób nagranie głośniejszym lub cichszym.', 'audio-volume-high-symbolic',
      'audio', A, opts=[VOL], wheel=True, short='Głośniej')
def _a_volume(p, o, c):
    return _aenc(c, p, c.out(p, _aout(p), f" ({o['db']} dB)"), af=f"volume={o['db']}dB")


@tool('a-normalize', 'Wyrównaj głośność', 'Normalizacja jak w radiu (EBU R128).', 'multimedia-volume-control-symbolic',
      'audio', A, wheel=True, short='Normalizuj')
def _a_norm(p, o, c):
    return _aenc(c, p, c.out(p, _aout(p), ' (znormalizowany)'), af='loudnorm=I=-16:TP=-1.5:LRA=11')


@tool('a-speed', 'Prędkość audio', 'Przyspiesz lub zwolnij bez zmiany wysokości tonu.', 'media-seek-forward-symbolic',
      'audio', A, opts=[SPEED])
def _a_speed(p, o, c):
    return _aenc(c, p, c.out(p, _aout(p), f" ({o['factor']}x)"), af=_atempo(o['factor']))


@tool('a-reverse', 'Odwróć audio', 'Odtwarzanie od końca.', 'media-seek-backward-symbolic', 'audio', A)
def _a_reverse(p, o, c):
    return _aenc(c, p, c.out(p, _aout(p), ' (od końca)'), af='areverse')


@tool('a-silence', 'Usuń ciszę', 'Wytnij ciche fragmenty z nagrania.', 'microphone-sensitivity-muted-symbolic',
      'audio', A, wheel=True, short='Bez ciszy')
def _a_silence(p, o, c):
    return _aenc(c, p, c.out(p, _aout(p), ' (bez ciszy)'),
                 af='silenceremove=start_periods=1:stop_periods=-1:stop_duration=0.6:stop_threshold=-45dB')


@tool('a-fade', 'Wyciszenie na końcach', 'Płynne pojawienie się i wyciszenie dźwięku.',
      'audio-volume-low-symbolic', 'audio', A, opts=[Opt('sec', 'Długość (s)', 'number', 3, lo=1, hi=20)])
def _a_fade(p, o, c):
    d, s = duration(p), int(o['sec'])
    return _aenc(c, p, c.out(p, _aout(p), ' (fade)'), af=f'afade=t=in:d={s},afade=t=out:st={max(0, d - s)}:d={s}')


@tool('a-mono', 'Stereo na mono', 'Połącz kanały w jeden.', 'audio-speakers-symbolic', 'audio', A)
def _a_mono(p, o, c):
    out = c.out(p, _aout(p), ' (mono)')
    ff(c, '-i', p, '-vn', '-ac', 1, *ACODEC.get(ext_of(out), []), out)
    return [out]


@tool('a-compress', 'Kompresuj audio', 'Mniejszy plik MP3.', 'media-zip-symbolic', 'audio', A, wheel=True,
      short='Kompresuj', opts=[Opt('br', 'Jakość', default='128k', choices=[('64k', '64 kb/s (mowa)'),
                                                                              ('96k', '96 kb/s'), ('128k', '128 kb/s'),
                                                                              ('192k', '192 kb/s')])])
def _a_compress(p, o, c):
    out = c.out(p, 'mp3', ' (mniejszy)')
    ff(c, '-i', p, '-vn', '-c:a', 'libmp3lame', '-b:a', o['br'], out)
    return [out]


# ================================================================ OBRAZY
I = ['image']


def _iout(p):
    e = ext_of(p)
    return {'jpeg': 'jpg', 'heic': 'jpg', 'heif': 'jpg', 'avif': 'jpg', 'svg': 'png', 'tif': 'tiff'}.get(e, e)


def _magick(c, p, ops, suffix, ext=None):
    out = c.out(p, ext or _iout(p), suffix)
    inp = _img_input(p, c, first_frame=ext_of(p) != 'gif')
    c.run(['magick', inp, '-auto-orient', *ops, out])
    return [out]


@tool('i-convert', 'Konwerter obrazów', 'JPG, PNG, WEBP, AVIF, HEIC, TIFF, ICO, PDF…', 'image-x-generic-symbolic',
      'image', I, opts=[Opt('fmt', 'Format', default='jpg', choices=[(f, fmt_label(f)) for f in TARGETS['image']],
                        choices_for=_fmt_for())])
def _i_convert(p, o, c):
    return convert(p, o['fmt'], c)


@tool('i-compress', 'Kompresuj zdjęcia', 'Mniejsze pliki przy dobrej jakości.', 'media-zip-symbolic', 'image', I, preview=True,
      wheel=True, short='Kompresuj',
      opts=[Opt('q', 'Jakość', default='75', choices=[('85', 'Wysoka'), ('75', 'Średnia'), ('60', 'Niska')]),
            Opt('max', 'Maks. bok', default='2560', choices=[('0', 'Bez zmian'), ('3840', '3840 px'),
                                                             ('2560', '2560 px'), ('1920', '1920 px'),
                                                             ('1280', '1280 px')])])
def _i_compress(p, o, c):
    ext = _iout(p)
    ops = ['-strip'] + (['-define', 'png:compression-level=9'] if ext == 'png' else ['-quality', o['q']])
    if o['max'] != '0':
        ops = ['-resize', f"{o['max']}x{o['max']}>"] + ops
    return _magick(c, p, ops, ' (mniejszy)', ext)


@tool('i-resize', 'Zmień rozmiar', 'Przeskaluj zdjęcie procentowo lub do szerokości.', 'view-fullscreen-symbolic',
      'image', I, wheel=True, short='50%',
      opts=[Opt('size', 'Rozmiar', default='50%', choices=[('25%', '25%'), ('50%', '50%'), ('75%', '75%'),
                                                           ('3840x3840>', 'Maks. 3840 px'),
                                                           ('1920x1920>', 'Maks. 1920 px'),
                                                           ('1080x1080>', 'Maks. 1080 px'),
                                                           ('512x512>', 'Maks. 512 px')])])
def _i_resize(p, o, c):
    return _magick(c, p, ['-resize', o['size']], f" ({o['size'].rstrip('>').split('x')[0]})")


@tool('i-crop', 'Kadruj zdjęcie', 'Wytnij środek w wybranych proporcjach.', 'view-paged-symbolic', 'image', I, preview=True,
      opts=[ASPECT])
def _i_crop(p, o, c):
    return _magick(c, p, ['-gravity', 'center', '-crop', o['ratio'], '+repage'],
                   f" ({o['ratio'].replace(':', 'x')})")


@tool('i-rotate', 'Obróć zdjęcie', 'Obróć o 90° lub 180°.', 'object-rotate-right-symbolic', 'image', I, preview=True,
      opts=[ROT], wheel=True, short='Obróć')
def _i_rotate(p, o, c):
    return _magick(c, p, ['-rotate', o['angle']], ' (obrócony)')


@tool('i-flip', 'Odbij zdjęcie', 'Lustrzane odbicie.', 'object-flip-horizontal-symbolic', 'image', I, preview=True,
      opts=[Opt('dir', 'Kierunek', default='-flop', choices=[('-flop', 'Poziomo'), ('-flip', 'Pionowo')])])
def _i_flip(p, o, c):
    return _magick(c, p, [o['dir']], ' (odbity)')


@tool('i-gray', 'Czarno-białe', 'Zamień zdjęcie na czarno-białe.', 'image-x-generic-symbolic', 'image', I, preview=True,
      wheel=True, short='Cz-b')
def _i_gray(p, o, c):
    return _magick(c, p, ['-colorspace', 'Gray'], ' (cz-b)')


@tool('i-strip', 'Usuń metadane', 'Usuń GPS, model aparatu i datę ze zdjęcia.', 'auth-sim-locked-symbolic',
      'image', I, wheel=True, short='Bez GPS')
def _i_strip(p, o, c):
    return _magick(c, p, ['-strip'], ' (bez metadanych)')


@tool('i-border', 'Dodaj tło / ramkę', 'Zdjęcie na kolorowym tle z marginesem.', 'insert-image-symbolic', 'image', I, preview=True,
      opts=[Opt('color', 'Kolor', default='white', choices=[('white', 'Białe'), ('black', 'Czarne'),
                                                            ('#ff8a1f', 'Mandarynkowe'), ('#1e293b', 'Granatowe'),
                                                            ('#f1f5f9', 'Jasnoszare')]),
            Opt('pad', 'Margines', default='6', choices=[('3', 'Mały'), ('6', 'Średni'), ('12', 'Duży')]),
            Opt('square', 'Kwadrat (Instagram)', 'bool', False)])
def _i_border(p, o, c):
    pad = o['pad']
    ops = ['-bordercolor', o['color'], '-border', f'{pad}%']
    if o['square']:
        ops = ['-background', o['color'], '-gravity', 'center', '-extent',
               '%[fx:max(w,h)*(1+2*' + str(int(pad) / 100) + ')]x%[fx:max(w,h)*(1+2*' + str(int(pad) / 100) + ')]']
    return _magick(c, p, ops, ' (z tłem)')


@tool('i-watermark', 'Znak wodny', 'Dodaj tekst (np. © nazwa) w rogu zdjęcia.', 'insert-text-symbolic', 'image', I, preview=True,
      opts=[Opt('text', 'Tekst', 'text', '© Moje zdjęcie'),
            Opt('pos', 'Położenie', default='SouthEast', choices=[('SouthEast', 'Prawy dół'), ('SouthWest', 'Lewy dół'),
                                                                  ('Center', 'Środek'), ('NorthEast', 'Prawy góra')])])
def _i_watermark(p, o, c):
    return _magick(c, p, ['-gravity', o['pos'], '-fill', 'rgba(255,255,255,0.75)', '-stroke', 'rgba(0,0,0,0.35)',
                          '-strokewidth', '1', '-pointsize', '%[fx:h/22]', '-annotate', '+%[fx:h/40]+%[fx:h/40]',
                          ('\\' + o['text']) if o['text'].startswith('@') else o['text']], ' (znak wodny)')


@tool('i-edit', 'Edytuj zdjęcie', 'Jasność, kontrast, kolory i ostrość z podglądem na żywo.',
      'document-edit-symbolic', 'image', I, preview=True,
      opts=[Opt('b', 'Jasność', 'slider', 0, lo=-50, hi=50), Opt('c', 'Kontrast', 'slider', 0, lo=-50, hi=50),
            Opt('s', 'Nasycenie', 'slider', 100, lo=0, hi=200, step=5),
            Opt('w', 'Ciepło barw', 'slider', 0, lo=-40, hi=40),
            Opt('sh', 'Ostrość', 'slider', 0, lo=0, hi=3, step=0.1),
            Opt('vig', 'Winieta', 'bool', False)])
def _i_edit(p, o, c):
    ops = ['-brightness-contrast', f"{int(o['b'])}x{int(o['c'])}", '-modulate', f"100,{int(o['s'])},100"]
    w = int(o['w'])
    if w:
        ops += ['-channel', 'R', '-evaluate', 'multiply', f'{1 + w / 200:.3f}', '-channel', 'B', '-evaluate',
                'multiply', f'{1 - w / 200:.3f}', '+channel']
    if float(o['sh']) > 0:
        ops += ['-unsharp', f"0x{float(o['sh']):.1f}+1+0.02"]
    if o['vig']:
        ops += ['-background', 'black', '-vignette', '0x%[fx:min(w,h)/5]+0+0']
    return _magick(c, p, ops, ' (edytowane)')


@tool('i-pdf', 'Zdjęcia do PDF', 'Każde zdjęcie jako osobna strona jednego PDF.', 'x-office-document-symbolic',
      'image', I, multi=True, wheel=True, short='Do PDF',
      opts=[Opt('page', 'Strona', default='a4', choices=[('a4', 'A4 z marginesem'), ('fit', 'Rozmiar zdjęcia')])])
def _i_pdf(paths, o, c):
    out = c.out(paths[0], 'pdf', '' if len(paths) == 1 else ' (zdjęcia)')
    ins = [_img_input(p, c, first_frame=True) for p in paths]
    ops = ['-auto-orient']
    if o['page'] == 'a4':
        ops += ['-resize', '1654x2339>', '-background', 'white', '-gravity', 'center', '-extent', '1754x2480',
                '-units', 'PixelsPerInch', '-density', '150']
    c.run(['magick', *ins, *ops, out])
    return [out]


@tool('i-collage', 'Kolaż', 'Połącz zdjęcia w siatkę.', 'view-grid-symbolic', 'image', I, multi=True, min_files=2,
      opts=[Opt('cols', 'Kolumny', default='0', choices=[('0', 'Automatycznie'), ('1', '1 (kolumna)'), ('2', '2'),
                                                         ('3', '3'), ('4', '4'), ('99', 'W jednym rzędzie')]),
            Opt('bg', 'Tło', default='white', choices=[('white', 'Białe'), ('black', 'Czarne'),
                                                       ('#ff8a1f', 'Mandarynkowe')])])
def _i_collage(paths, o, c):
    import math
    n = len(paths)
    cols = int(o['cols']) or math.ceil(math.sqrt(n))
    cols = min(cols, n)
    out = c.out(paths[0], 'jpg', ' (kolaż)')
    ins = [_img_input(p, c, first_frame=True) for p in paths]
    c.run(['magick', 'montage', *ins, '-auto-orient', '-tile', f'{cols}x', '-geometry', '800x800>+12+12',
           '-background', o['bg'], out])
    return [out]


@tool('i-nobg', 'Usuń tło', 'Wytnij osobę/przedmiot z tła (AI, lokalnie).', 'edit-select-symbolic', 'image', I,
      needs=['rembg'], install='pip install --user "rembg[cpu,cli]"' if not osdep.WINDOWS else
      'Na Windows usuwanie tła na razie nie działa (brak rembg dla Pythona z MSYS2)',
      opts=[Opt('model', 'Jakość', default='isnet-general-use',
                choices=[('isnet-general-use', 'Szybko (kilka sekund)'),
                         ('bria-rmbg', 'Najlepsza (wolno, ~30 s, pobiera 1 GB)')])])
def _i_nobg(p, o, c):
    # domyślny model nowego rembg (bria, 1 GB) liczy ~35 s na zdjęcie; isnet ~4 s przy dobrej jakości
    out = c.out(p, 'png', ' (bez tła)')
    c.run(['rembg', 'i', '-m', o['model'], p, out])
    return [out]


# ================================================================ PDF
P = ['pdf']
QPDF = dict(needs=['qpdf'], install=osdep.install_hint(['qpdf']))


def _pages(src):
    out = subprocess.run(['pdfinfo', src], capture_output=True, text=True).stdout
    m = re.search(r'Pages:\s+(\d+)', out)
    return int(m.group(1)) if m else 0


def _page_sizes(src):
    out = subprocess.run(['pdfinfo', '-f', '1', '-l', '99999', src], capture_output=True, text=True).stdout
    return [(float(a), float(b)) for a, b in re.findall(r'Page\s+\d+\s+size:\s+([\d.]+) x ([\d.]+)', out)]


def parse_ranges(spec, n):
    """'1-3, 5, 8-' -> [1,2,3,5,8..n]. Puste = wszystkie."""
    spec = (spec or '').replace(' ', '')
    if not spec:
        return list(range(1, n + 1))
    pages = []
    for part in spec.split(','):
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            a = int(a) if a else 1
            b = int(b) if b else n
            pages += list(range(a, b + 1))
        else:
            pages.append(int(part))
    bad = [p for p in pages if p < 1 or p > n]
    if bad:
        raise ToolError(f'Strona {bad[0]} nie istnieje (PDF ma {n} stron)')
    return pages


def _gs_pdf(c, src, out, *opts):
    c.run(['gs', '-sDEVICE=pdfwrite', '-dCompatibilityLevel=1.6', '-dNOPAUSE', '-dQUIET', '-dBATCH', *opts,
           f'-sOutputFile={out}', src])


@tool('p-merge', 'Połącz PDF', 'Złącz kilka plików PDF w jeden.', 'view-paged-symbolic', 'pdf', P, multi=True,
      min_files=2, wheel=True, short='Połącz')
def _p_merge(paths, o, c):
    out = c.out(paths[0], 'pdf', ' (połączone)')
    c.run(['pdfunite', *paths, out])
    return [out]


@tool('p-split', 'Podziel PDF', 'Każda strona osobno albo wybrane zakresy.', 'edit-cut-symbolic', 'pdf', P,
      wheel=True, short='Podziel',
      opts=[Opt('mode', 'Tryb', default='each', choices=[('each', 'Każda strona osobno'),
                                                         ('ranges', 'Według zakresów')]),
            Opt('ranges', 'Zakresy', 'text', '', hint='np. 1-3, 4-6, 7-')])
def _p_split(p, o, c):
    n = _pages(p)
    outd = c.out(p, '', ' - podzielony')
    os.makedirs(outd)
    if o['mode'] == 'each' or not o['ranges'].strip():
        c.run(['pdfseparate', p, os.path.join(outd, Path(p).stem + ' - strona %d.pdf')])
        return [outd]
    for part in o['ranges'].replace(' ', '').split(','):
        pages = parse_ranges(part, n)
        _extract_pages(c, p, pages, os.path.join(outd, f'{Path(p).stem} - {part}.pdf'))
    return [outd]


def _extract_pages(c, src, pages, out):
    if has('qpdf'):
        c.run(['qpdf', '--empty', '--pages', src, ','.join(map(str, pages)), '--', out])
        return out
    tmpd = c.tmp('sep')
    os.makedirs(tmpd, exist_ok=True)
    c.run(['pdfseparate', src, os.path.join(tmpd, 'p%d.pdf')])
    files = [os.path.join(tmpd, f'p{i}.pdf') for i in pages]
    if len(files) == 1:
        shutil.copy(files[0], out)
    else:
        c.run(['pdfunite', *files, out])
    return out


@tool('p-extract', 'Wyodrębnij strony', 'Zapisz wybrane strony jako nowy PDF.', 'edit-copy-symbolic', 'pdf', P,
      opts=[Opt('pages', 'Strony', 'text', '1', hint='np. 1, 3-5')])
def _p_extract(p, o, c):
    return [_extract_pages(c, p, parse_ranges(o['pages'], _pages(p)), c.out(p, 'pdf', ' (wybrane strony)'))]


@tool('p-delete', 'Usuń strony', 'Wyrzuć niepotrzebne strony z PDF.', 'edit-delete-symbolic', 'pdf', P,
      opts=[Opt('pages', 'Strony do usunięcia', 'text', '1', hint='np. 2, 5-7')])
def _p_delete(p, o, c):
    n = _pages(p)
    drop = set(parse_ranges(o['pages'], n))
    keep = [i for i in range(1, n + 1) if i not in drop]
    if not keep:
        raise ToolError('Nie można usunąć wszystkich stron')
    return [_extract_pages(c, p, keep, c.out(p, 'pdf', ' (bez stron)'))]


@tool('p-organize', 'Uporządkuj strony', 'Ustaw nową kolejność stron.', 'view-sort-ascending-symbolic', 'pdf', P,
      opts=[Opt('order', 'Nowa kolejność', 'text', '', hint='np. 3, 1, 2, 4-'),
            Opt('reverse', 'Odwróć kolejność', 'bool', False)])
def _p_organize(p, o, c):
    pages = parse_ranges(o['order'], _pages(p))
    if o['reverse']:
        pages.reverse()
    return [_extract_pages(c, p, pages, c.out(p, 'pdf', ' (uporządkowany)'))]


@tool('p-compress', 'Kompresuj PDF', 'Zmniejsz rozmiar PDF (zdjęcia w środku).', 'media-zip-symbolic', 'pdf', P,
      wheel=True, short='Kompresuj',
      opts=[Opt('level', 'Kompresja', default='/ebook', choices=[('/printer', 'Lekka (do druku)'),
                                                                 ('/ebook', 'Zalecana'),
                                                                 ('/screen', 'Mocna (najmniejszy)')])])
def _p_compress(p, o, c):
    out = c.out(p, 'pdf', ' (mniejszy)')
    _gs_pdf(c, p, out, f"-dPDFSETTINGS={o['level']}", '-dDetectDuplicateImages=true')
    if os.path.getsize(out) >= os.path.getsize(p):  # nie da się bardziej: zostaw oryginał
        shutil.copy(p, out)
    return [out]


@tool('p-rotate', 'Obróć PDF', 'Obróć wszystkie albo wybrane strony.', 'object-rotate-right-symbolic', 'pdf', P,
      wheel=True, short='Obróć', opts=[ROT, Opt('pages', 'Strony', 'text', '', hint='puste = wszystkie')], **QPDF)
def _p_rotate(p, o, c):
    out = c.out(p, 'pdf', ' (obrócony)')
    pages = o['pages'].replace(' ', '') or '1-z'
    c.run(['qpdf', p, out, f"--rotate=+{o['angle']}:{pages}"])
    return [out]


@tool('p-protect', 'Zabezpiecz hasłem', 'Zaszyfruj PDF hasłem (AES-256).', 'system-lock-screen-symbolic', 'pdf', P,
      opts=[Opt('pw', 'Hasło', 'password', '')], **QPDF)
def _p_protect(p, o, c):
    if not o['pw']:
        raise ToolError('Podaj hasło')
    out = c.out(p, 'pdf', ' (zabezpieczony)')
    args = c.tmp('qpdf-args')  # katalog tmp ma prawa 0700
    Path(args).write_text('\n'.join(['--encrypt', o['pw'], o['pw'], '256', '--']) + '\n', encoding='utf-8')
    c.run(['qpdf', f'@{args}', p, out])
    return [out]


@tool('p-unlock', 'Odblokuj PDF', 'Usuń hasło z PDF (musisz je znać).', 'auth-sim-locked-symbolic', 'pdf', P,
      opts=[Opt('pw', 'Hasło', 'password', '')], **QPDF)
def _p_unlock(p, o, c):
    out = c.out(p, 'pdf', ' (odblokowany)')
    pwf = c.tmp('pw')
    Path(pwf).write_text(o['pw'], encoding='utf-8')
    try:
        c.run(['qpdf', f'--password-file={pwf}', '--decrypt', p, out])
    except ToolError as e:
        if 'password' in str(e).lower():
            raise ToolError('Złe hasło') from None
        raise
    return [out]


def _overlay(c, src, draw, suffix):
    """Narysuj coś na każdej stronie (cairo) i nałóż na PDF przez qpdf."""
    import cairo
    sizes = _page_sizes(src)
    ov = c.tmp('overlay.pdf')
    surf = cairo.PDFSurface(ov, *sizes[0])
    for i, (w, h) in enumerate(sizes):
        surf.set_size(w, h)
        cr = cairo.Context(surf)
        draw(cr, i + 1, len(sizes), w, h)
        cr.show_page()
    surf.finish()
    out = c.out(src, 'pdf', suffix)
    c.run(['qpdf', src, '--overlay', ov, '--', out])
    return [out]


@tool('p-numbers', 'Numery stron', 'Dodaj numerację na dole stron.', 'format-text-plaintext-symbolic', 'pdf', P,
      opts=[Opt('pos', 'Położenie', default='center', choices=[('center', 'Środek'), ('right', 'Prawo'),
                                                               ('left', 'Lewo')]),
            Opt('fmt', 'Wygląd', default='{n}', choices=[('{n}', '1'), ('{n} / {t}', '1 / 10'),
                                                         ('Strona {n} z {t}', 'Strona 1 z 10')]),
            Opt('start', 'Zacznij od strony', 'number', 1, lo=1, hi=9999)], **QPDF)
def _p_numbers(p, o, c):
    def draw(cr, n, t, w, h):
        if n < int(o['start']):
            return
        txt = o['fmt'].format(n=n, t=t)
        cr.select_font_face('Sans')
        cr.set_font_size(10)
        tw = cr.text_extents(txt).x_advance
        x = {'center': (w - tw) / 2, 'right': w - tw - 36, 'left': 36}[o['pos']]
        cr.set_source_rgb(0.25, 0.25, 0.25)
        cr.move_to(x, h - 24)
        cr.show_text(txt)
    return _overlay(c, p, draw, ' (numerowany)')


@tool('p-watermark', 'Znak wodny PDF', 'Ukośny napis na każdej stronie (np. KOPIA).', 'insert-text-symbolic', 'pdf',
      P, opts=[Opt('text', 'Tekst', 'text', 'KOPIA'),
               Opt('alpha', 'Przezroczystość', default='0.15', choices=[('0.08', 'Delikatny'), ('0.15', 'Średni'),
                                                                        ('0.3', 'Wyraźny')])], **QPDF)
def _p_watermark(p, o, c):
    import math

    def draw(cr, n, t, w, h):
        cr.select_font_face('Sans', 0, 1)
        size = min(w, h) / max(3, len(o['text'])) * 1.6
        cr.set_font_size(size)
        e = cr.text_extents(o['text'])
        cr.translate(w / 2, h / 2)
        cr.rotate(-math.atan2(h, w))
        cr.set_source_rgba(0.85, 0.1, 0.1, float(o['alpha']))
        cr.move_to(-e.width / 2 - e.x_bearing, e.height / 2)
        cr.show_text(o['text'])
    return _overlay(c, p, draw, ' (znak wodny)')


@tool('p-sign', 'Podpisz PDF', 'Wstaw obrazek z podpisem na wybraną stronę.', 'document-edit-symbolic', 'pdf', P,
      opts=[Opt('img', 'Obraz podpisu (PNG)', 'file', '', hint='image'),
            Opt('page', 'Strona', 'text', 'ostatnia', hint='numer lub „ostatnia”'),
            Opt('pos', 'Położenie', default='br', choices=[('br', 'Prawy dół'), ('bl', 'Lewy dół'),
                                                           ('bc', 'Środek dół')])], **QPDF)
def _p_sign(p, o, c):
    import cairo
    if not o['img']:
        raise ToolError('Wybierz obraz z podpisem')
    png = c.tmp('sig.png')
    c.run(['magick', _img_input(o['img'], c, True), '-trim', '+repage', '-resize', '600x300>', png])
    img = cairo.ImageSurface.create_from_png(png)
    n_total = _pages(p)
    page = str(o['page']).strip().lower()
    if page.startswith('ost') or not page:
        target = n_total
    elif page.isdigit() and 1 <= int(page) <= n_total:
        target = int(page)
    else:
        raise ToolError(f'Strona „{o["page"]}” nie istnieje – wpisz numer od 1 do {n_total} albo „ostatnia”')

    def draw(cr, n, t, w, h):
        if n != target:
            return
        sw = w * 0.28
        s = sw / img.get_width()
        sh = img.get_height() * s
        x = {'br': w - sw - 48, 'bl': 48, 'bc': (w - sw) / 2}[o['pos']]
        cr.translate(x, h - sh - 60)
        cr.scale(s, s)
        cr.set_source_surface(img, 0, 0)
        cr.paint()
    return _overlay(c, p, draw, ' (podpisany)')


REDACT_PATTERNS = {
    'email': r'[\w.+-]+@[\w-]+\.[\w.]+',
    'numbers': r'\+?\d[\d -]{7,}\d',  # telefony, PESEL, numery kont (min. 9 cyfr)
}


def find_words(src):
    """Słowa z pozycjami: [(strona, w, h, [(słowo, x0, y0, x1, y1), ...]), ...] w punktach PDF."""
    import html
    xml = subprocess.run(['pdftotext', '-bbox', src, '-'], capture_output=True, text=True).stdout
    pages = []
    for m in re.finditer(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', xml, re.S):
        words = [(html.unescape(t), float(a), float(b), float(cc), float(d)) for a, b, cc, d, t in
                 re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',
                            m.group(3))]
        pages.append((len(pages) + 1, float(m.group(1)), float(m.group(2)), words))
    return pages


def redact_boxes(pages, phrases, patterns):
    norm = lambda t: re.sub(r'[^\w@.+-]', '', t.lower())
    targets = [[norm(w) for w in ph.split()] for ph in phrases if ph.strip()]
    regs = [re.compile(REDACT_PATTERNS[k]) for k in patterns]
    boxes = {}
    for num, _w, _h, words in pages:
        toks = [norm(w[0]) for w in words]
        for tgt in targets:
            for i in range(len(toks) - len(tgt) + 1):
                if toks[i:i + len(tgt)] == tgt:
                    boxes.setdefault(num, []).extend(words[i:i + len(tgt)])
        # wzorce szukamy w złączonym tekście, bo numery bywają rozbite na kilka „słów”
        line = ''
        spans = []
        for wd in words:
            spans.append((len(line), len(line) + len(wd[0]), wd))
            line += wd[0] + ' '
        for r in regs:
            for m in r.finditer(line):
                boxes.setdefault(num, []).extend(wd for a, b, wd in spans if a < m.end() and b > m.start())
    return boxes


@tool('p-redact', 'Zaczernij dane', 'Trwale ukryj nazwiska, numery i e-maile (strony stają się obrazami).',
      'edit-clear-all-symbolic', 'pdf', P,
      opts=[Opt('words', 'Słowa do ukrycia', 'text', '', hint='oddziel przecinkami'),
            Opt('email', 'Ukryj adresy e-mail', 'bool', True),
            Opt('numbers', 'Ukryj numery (telefon, PESEL, konto)', 'bool', True)])
def _p_redact(p, o, c):
    pages = find_words(p)
    boxes = redact_boxes(pages, o['words'].split(','), [k for k in ('email', 'numbers') if o[k]])
    if not boxes:
        raise ToolError('Nie znaleziono nic do zaczernienia (skan bez tekstu? użyj najpierw OCR)')
    dpi = 150
    tmpd = c.tmp('red')
    os.makedirs(tmpd)
    c.run(['pdftoppm', '-r', str(dpi), '-png', p, os.path.join(tmpd, 'p')])
    imgs = sorted(os.listdir(tmpd))
    k = dpi / 72
    final = []
    for num, img in enumerate(imgs, 1):
        path = os.path.join(tmpd, img)
        draws = [f'rectangle {x0 * k - 2:.0f},{y0 * k - 2:.0f} {x1 * k + 2:.0f},{y1 * k + 2:.0f}'
                 for _t, x0, y0, x1, y1 in boxes.get(num, [])]
        if draws:
            c.run(['magick', path, '-fill', 'black', *sum((['-draw', d] for d in draws), []), path])
        final.append(path)
    out = c.out(p, 'pdf', ' (zaczernione)')
    c.run(['magick', *final, '-units', 'PixelsPerInch', '-density', str(dpi), '-compress', 'jpeg',
           '-quality', '85', out])
    return [out]


@tool('p-ocr', 'OCR – rozpoznaj tekst', 'Zrób ze skanu PDF z zaznaczalnym tekstem.', 'scanner-symbolic', 'pdf', P,
      needs=['ocrmypdf'], install=osdep.install_hint(['ocrmypdf', 'tesseract-langpack-pol']),
      opts=[Opt('lang', 'Język', default='pol+eng', choices=[('pol+eng', 'Polski + angielski'), ('pol', 'Polski'),
                                                             ('eng', 'Angielski')])])
def _p_ocr(p, o, c):
    out = c.out(p, 'pdf', ' (OCR)')
    c.run(['ocrmypdf', '-l', o['lang'], '--skip-text', '--optimize', '1', p, out])
    return [out]


@tool('p-repair', 'Napraw PDF', 'Spróbuj odzyskać uszkodzony PDF.', 'emblem-system-symbolic', 'pdf', P)
def _p_repair(p, o, c):
    out = c.out(p, 'pdf', ' (naprawiony)')
    if has('qpdf'):
        try:
            c.run(['qpdf', p, out])
            return [out]
        except ToolError:
            pass
    _gs_pdf(c, p, out)
    return [out]


@tool('p-gray', 'PDF w odcieniach szarości', 'Do taniego druku czarno-białego.', 'document-print-symbolic', 'pdf', P)
def _p_gray(p, o, c):
    out = c.out(p, 'pdf', ' (szary)')
    _gs_pdf(c, p, out, '-sColorConversionStrategy=Gray', '-dProcessColorModel=/DeviceGray')
    return [out]


def _ranges(nums):
    """[1, 2, 3, 7] -> '1-3, 7' (gotowe do wpisania w oknie drukowania)."""
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(str(nums[i]) if i == j else f'{nums[i]}-{nums[j]}')
        i = j + 1
    return ', '.join(parts)


def _color_pages(c, src):
    """Pokrycie kolorem każdej strony w % (gs inkcov: średnia z C, M, Y – jak „pokrycie” w drukarniach)."""
    out = c.run(['gs', '-q', '-dNOPAUSE', '-dBATCH', '-dSAFER', '-sDEVICE=inkcov', '-o', '-', src])
    return [sum(map(float, ln.split()[:3])) * 100 / 3 for ln in out.splitlines() if ln.rstrip().endswith('OK')]


# (nazwa, przykłady, górna granica pokrycia kolorem w %); poniżej 0,003% = ślady z szarych zdjęć, czyli czarno-biała
COLOR_TIERS = [('Czarno-białe', 'bez koloru', 0.003),
               ('Mało koloru', 'linki, tabelki, wykresy, mniejsze zdjęcia · do 25% kartki', 25),
               ('Dużo koloru', 'duże zdjęcia, grafiki na całą stronę · ponad 25%', float('inf'))]


def color_tiers(cover):
    """[pokrycie strony 1, 2, …] -> [(nazwa, przykłady, [numery stron])] wg COLOR_TIERS."""
    groups = [(name, ex, []) for name, ex, _ in COLOR_TIERS]
    for i, v in enumerate(cover, 1):
        next(g for g, (_n, _e, top) in zip(groups, COLOR_TIERS) if v < top)[2].append(i)
    return groups


@tool('p-colorcount', 'Policz strony kolorowe', 'Ile stron czarno-białych, a ile z małą i dużą ilością koloru.',
      'document-print-symbolic', 'print', P, report=True,
      note='Niebieskie linki i przypisy też są kolorem – drukarka wydrukuje je w kolorze.')
def _p_colorcount(p, o, c):
    cover = _color_pages(c, p)
    if not cover:
        raise ToolError('Nie udało się odczytać stron PDF')
    return [{'file': p, 'pages': len(cover), 'groups': color_tiers(cover)}]


def _conv_tool(id, name, desc, icon, accepts, fmt, wheel=False):
    tool(id, name, desc, icon, 'convert', accepts)(lambda p, o, c: convert(p, fmt, c))


_conv_tool('to-word', 'PDF na Word', 'Edytowalny DOCX z PDF.', 'x-office-document-symbolic', P, 'docx')
_conv_tool('to-ppt', 'PDF na PowerPoint', 'Edytowalny PPTX z PDF.', 'x-office-presentation-symbolic', P, 'pptx')
_conv_tool('to-jpg', 'PDF na JPG', 'Każda strona jako zdjęcie.', 'image-x-generic-symbolic', P, 'jpg')
_conv_tool('to-txt', 'PDF na tekst', 'Wyciągnij sam tekst z PDF.', 'text-x-generic-symbolic', P, 'txt')
_conv_tool('to-pdfa', 'PDF na PDF/A', 'Format archiwalny (urzędy, e-sądy).', 'folder-documents-symbolic', P, 'pdfa')
_conv_tool('word-pdf', 'Word na PDF', 'DOCX, DOC, ODT, RTF → PDF.', 'x-office-document-symbolic',
           ['docx', 'doc', 'odt', 'rtf', 'txt'], 'pdf')
_conv_tool('ppt-pdf', 'PowerPoint na PDF', 'PPTX, PPT, ODP → PDF.', 'x-office-presentation-symbolic',
           ['slides'], 'pdf')
_conv_tool('xls-pdf', 'Excel na PDF', 'XLSX, XLS, ODS → PDF.', 'x-office-spreadsheet-symbolic', ['sheet'], 'pdf')
_conv_tool('html-pdf', 'HTML na PDF', 'Strona HTML zapisana jako PDF.', 'web-browser-symbolic', ['html', 'htm'], 'pdf')


@tool('jpg-pdf', 'JPG na PDF', 'Zdjęcia jako strony PDF.', 'image-x-generic-symbolic', 'convert', I, multi=True)
def _jpg_pdf(paths, o, c):
    return _i_pdf(paths, {'page': 'a4'}, c)


@tool('d-convert', 'Konwerter dokumentów', 'Word, Excel, PowerPoint, ODT, PDF…', 'x-office-document-symbolic', 'doc',
      ['doc', 'sheet', 'slides'],
      opts=[Opt('fmt', 'Format', default='pdf', choices=[('pdf', 'PDF'), ('docx', 'Word (DOCX)'), ('odt', 'ODT'),
                                                         ('xlsx', 'Excel (XLSX)'), ('ods', 'ODS'), ('csv', 'CSV'),
                                                         ('pptx', 'PowerPoint (PPTX)'), ('odp', 'ODP'),
                                                         ('txt', 'Tekst'), ('html', 'HTML'), ('rtf', 'RTF'),
                                                         ('png', 'Obrazy stron (PNG)')],
                choices_for=_fmt_for(extra=('pdf', 'png')))])
def _d_convert(p, o, c):
    cat = category(p)
    ok = TARGETS.get(cat, []) + ['pdf', 'png']
    if o['fmt'] not in ok:
        kind = {'doc': 'Dokument tekstowy', 'sheet': 'Arkusz', 'slides': 'Prezentację'}.get(cat, 'Ten plik')
        nice = ', '.join(dict.fromkeys(fmt_label(f) for f in ok if f != ext_of(p)))
        raise ToolError(f'{kind} można zapisać jako: {nice}')
    return convert(p, o['fmt'], c)


@tool('s-convert', 'Konwerter napisów', 'SRT ↔ VTT ↔ ASS, albo sam tekst.', 'media-view-subtitles-symbolic', 'doc',
      ['subs'], opts=[Opt('fmt', 'Format', default='srt', choices=[(f, fmt_label(f)) for f in TARGETS['subs']],
                          choices_for=_fmt_for())])
def _s_convert(p, o, c):
    return convert(p, o['fmt'], c)


# ================================================================ ARCHIWA
@tool('z-extract', 'Rozpakuj archiwum', 'ZIP, RAR, 7Z, TAR.GZ → folder.', 'package-x-generic-symbolic', 'archive',
      ['archive'])
def _z_extract(p, o, c):
    return [extract_archive(c, p)]


@tool('z-pack', 'Spakuj pliki', 'Zrób archiwum ZIP lub 7Z (opcjonalnie z hasłem).', 'media-zip-symbolic', 'archive',
      ['*'], multi=True, wheel=True, short='ZIP',
      opts=[Opt('fmt', 'Format', default='zip', choices=[('zip', 'ZIP'), ('7z', '7Z (mniejszy)')]),
            Opt('pw', 'Hasło (opcjonalnie)', 'password', '')])
def _z_pack(paths, o, c):
    return [pack(c, paths, o['fmt'], o['pw'] or None)]


@tool('a-record', 'Nagraj głos', 'Dyktafon: nagraj mikrofon do MP3/M4A.', 'audio-input-microphone-symbolic',
      'audio', [], min_files=0, page='recorder', needs=osdep.recorder_needs())
def _a_record(p, o, c):
    raise ToolError('To narzędzie działa tylko w Tux Studio')


@tool('s-screen', 'Nagraj ekran',
      'Nagranie całego ekranu lub fragmentu (wbudowane w ' + ('Windows).' if osdep.WINDOWS else 'GNOME).'),
      'camera-video-symbolic', 'video', [], min_files=0, page='screencast')
def _s_screen(p, o, c):
    raise ToolError('To narzędzie działa tylko w Tux Studio')


# ================================================================ PLIKI: zmiana nazw
def _taken_date(p):
    """Data zrobienia zdjęcia/filmu (EXIF / metadane), a gdy brak – data modyfikacji pliku."""
    import datetime
    cat = category(p)
    raw = ''
    try:
        if cat == 'image':
            raw = subprocess.run(['magick', 'identify', '-format', '%[EXIF:DateTimeOriginal]', p + '[0]'],
                                 capture_output=True, text=True, timeout=15).stdout.strip()
        elif cat in ('video', 'audio'):
            raw = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format_tags=creation_time',
                                  '-of', 'csv=p=0', p], capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        raw = ''
    m = re.match(r'(\d{4})[:-](\d\d)[:-](\d\d)[ T](\d\d):(\d\d):(\d\d)', raw)
    if m and m.group(1) != '0000':
        d = datetime.datetime(*map(int, m.groups()))
        if cat in ('video', 'audio'):  # metadane filmów są w UTC – przelicz na czas lokalny
            d = d.replace(tzinfo=datetime.timezone.utc).astimezone().replace(tzinfo=None)
        return d
    return datetime.datetime.fromtimestamp(os.path.getmtime(p))


def _rename_order(paths, o):
    if o['sort'] == 'name':
        return sorted(paths, key=lambda p: os.path.basename(p).lower())
    if o['sort'] == 'date':
        return sorted(paths, key=_taken_date)
    return list(paths)


def rename_plan(paths, o):
    """Lista (stara ścieżka, nowa nazwa) w kolejności wyników. Nie dotyka dysku."""
    order = _rename_order(paths, o)
    plan, used = [], set()
    width = int(o['digits'])
    for i, p in enumerate(order):
        stem, ext = os.path.splitext(os.path.basename(p))
        if os.path.isdir(p):
            stem, ext = os.path.basename(p), ''
        mode = o['mode']
        if mode == 'number':
            base = o['text'].strip() or 'Plik'
            new = f"{base} {int(o['start']) + i:0{width}d}"
        elif mode == 'date':
            new = _taken_date(p).strftime('%Y-%m-%d %H.%M.%S')
        elif mode == 'replace':
            new = stem.replace(o['find'], o['repl']) if o['find'] else stem
        else:  # case
            new = {'lower': stem.lower(), 'upper': stem.upper(), 'title': stem.title()}[o['case']]
        new = re.sub(r'[/\x00]', '-', new).strip() or stem
        cand, k = new + ext, 2
        while cand.lower() in used:  # te same nazwy w obrębie zmiany (np. dwa zdjęcia z tej samej sekundy)
            cand, k = f'{new} ({k}){ext}', k + 1
        used.add(cand.lower())
        plan.append((p, cand))
    return plan


def _rename_names(paths, o):
    order = {p: n for p, n in rename_plan(paths, o)}
    return [order[p] for p in paths]


@tool('f-rename', 'Zmień nazwy plików', 'Wiele plików naraz: numery, data zdjęcia, zamiana tekstu.',
      'document-edit-symbolic', 'files', ['*'], multi=True, inplace=True, names=_rename_names,
      opts=[Opt('mode', 'Nowa nazwa', default='number',
                choices=[('number', 'Nazwa + numer'), ('date', 'Data zdjęcia / filmu'),
                         ('replace', 'Zamień tekst'), ('case', 'Wielkość liter')]),
            Opt('text', 'Nazwa', 'text', 'Wakacje', show_if=('mode', {'number'})),
            Opt('start', 'Zacznij od numeru', 'number', 1, lo=0, hi=99999, show_if=('mode', {'number'})),
            Opt('digits', 'Cyfry w numerze', default='3', choices=[('1', '1, 2, 3…'), ('2', '01, 02…'),
                                                                    ('3', '001, 002…'), ('4', '0001…')],
                show_if=('mode', {'number'})),
            Opt('find', 'Znajdź', 'text', '', show_if=('mode', {'replace'})),
            Opt('repl', 'Zamień na', 'text', '', show_if=('mode', {'replace'})),
            Opt('case', 'Litery', default='lower', choices=[('lower', 'małe litery'), ('upper', 'WIELKIE LITERY'),
                                                             ('title', 'Każde Słowo Wielką')],
                show_if=('mode', {'case'})),
            Opt('sort', 'Kolejność', default='list', choices=[('list', 'Jak na liście'), ('name', 'Wg nazwy'),
                                                              ('date', 'Wg daty zrobienia')],
                show_if=('mode', {'number', 'date'}))])
def _f_rename(paths, o, c):
    plan = rename_plan(paths, o)
    # dwa etapy (przez nazwy tymczasowe), żeby zamiana A↔B nie nadpisała żadnego pliku
    tmp = []
    for i, (p, new) in enumerate(plan):
        t = os.path.join(os.path.dirname(p), f'.tux-zmiana-{os.getpid()}-{i}')
        os.rename(p, t)
        tmp.append((t, p, new))
    outs = []
    for t, p, new in tmp:
        dst = os.path.join(os.path.dirname(p), new)
        if os.path.exists(dst):
            dst = unique(dst)
        os.rename(t, dst)
        outs.append(dst)
    order = {p: d for (_t, p, _n), d in zip(tmp, outs)}
    return [order[p] for p in paths]  # w kolejności wejścia – Studio podmienia listę plików i umie cofnąć


# ================================================================ WYDRUK W WYMIARZE
PAPER = {'a4': (595.28, 841.89), 'a5': (419.53, 595.28), 'letter': (612.0, 792.0)}
CM = 72 / 2.54  # punkty PDF na centymetr


def _images_from(p, c):
    """Obrazy do wydruku: plik graficzny albo zdjęcia wyciągnięte z PDF (a gdy ich brak – strony jako obrazy)."""
    if category(p) == 'image':
        return [_img_input(p, c, first_frame=True)]
    d = c.tmp(f'pdfimg-{len(os.listdir(c.tmp()))}')
    os.makedirs(d)
    lst = subprocess.run(['pdfimages', '-list', p], capture_output=True, text=True).stdout.splitlines()[2:]
    keep = set()
    for i, line in enumerate(lst):
        f = line.split()
        # kolumny: page num type width height … – bierzemy prawdziwe obrazy (nie maski) większe niż ikonki
        if len(f) > 4 and f[2] == 'image' and int(f[3]) * int(f[4]) >= 150 * 150:
            keep.add(i)
    if keep:
        c.run(['pdfimages', '-png', p, os.path.join(d, 'img')])
        files = sorted(os.listdir(d))
        found = [os.path.join(d, f) for i, f in enumerate(files) if i in keep]
        for t in found:  # skan całej strony: zostaw samo zdjęcie, bez jednolitego białego marginesu
            c.run(['magick', t, '-bordercolor', 'white', '-border', '1', '-fuzz', '3%', '-trim', '+repage', t])
        if found:
            return found
    c.run(['pdftoppm', '-r', '300', '-png', p, os.path.join(d, 'strona')])
    out = []
    for f in sorted(os.listdir(d)):
        t = os.path.join(d, f)
        c.run(['magick', t, '-fuzz', '3%', '-trim', '+repage', t])  # obetnij białe marginesy strony
        out.append(t)
    return out


def _prepare_image(src, c, w_cm, h_cm, fit, dpi=300):
    """Obraz przycięty/przeskalowany do pola w×h cm (300 dpi). Zwraca (png, jpg|None, w_pt, h_pt)."""
    info = subprocess.run(['magick', 'identify', '-format', '%w %h %[opaque]', src], capture_output=True,
                          text=True).stdout.split()
    iw, ih = int(info[0]), int(info[1])
    opaque = len(info) < 3 or info[2].lower() == 'true'
    if not h_cm:
        h_cm = w_cm * ih / iw
    if not w_cm:
        w_cm = h_cm * iw / ih
    W, H = max(1, round(w_cm / 2.54 * dpi)), max(1, round(h_cm / 2.54 * dpi))
    if fit == 'cover':
        ops = ['-resize', f'{W}x{H}^', '-gravity', 'center', '-extent', f'{W}x{H}']
    elif fit == 'stretch':
        ops = ['-resize', f'{W}x{H}!']
    else:  # contain: zmieść w polu, zachowaj proporcje
        ops = ['-resize', f'{W}x{H}']
    n = len(os.listdir(c.tmp()))
    png = c.tmp(f'druk{n}.png')
    c.run(['magick', src, '-auto-orient', *ops, png])
    pw, ph = map(int, subprocess.run(['magick', 'identify', '-format', '%w %h', png], capture_output=True,
                                     text=True).stdout.split())
    jpg = None
    if opaque:  # zdjęcie bez przezroczystości: osadź jako JPEG (mały PDF)
        jpg = c.tmp(f'druk{n}.jpg')
        c.run(['magick', png, '-quality', '92', jpg])
    return png, jpg, pw / dpi * 2.54 * CM, ph / dpi * 2.54 * CM


def _shelf(items, pw, ph, margin, gap):
    """Rozkład pól (w, h) na stronach rzędami. Zwraca listę stron: [(x, y, indeks), ...]."""
    pages, cur, x, y, row_h = [], [], margin, margin, 0
    for i, (w, h) in enumerate(items):
        if x + w > pw - margin + 0.01 and x > margin:  # nowy rząd
            x, y, row_h = margin, y + row_h + gap, 0
        if y + h > ph - margin + 0.01 and cur:          # nowa strona
            pages.append(cur)
            cur, x, y, row_h = [], margin, margin, 0
        cur.append((x, y, i))
        x += w + gap
        row_h = max(row_h, h)
    if cur:
        pages.append(cur)
    return pages


@tool('i-print', 'Wydruk w wymiarze', 'Zdjęcie (także z PDF) w dokładnych centymetrach na kartce A4.',
      'document-print-symbolic', 'print', ['image', 'pdf'], multi=True, preview='pdf',
      note='Drukuj w skali 100% („Rzeczywisty rozmiar”), bez dopasowania do strony.',
      opts=[Opt('w', 'Szerokość (cm)', 'number', 10, lo=0, hi=60, step=0.1, digits=1),
            Opt('h', 'Wysokość (cm, 0 = proporcjonalnie)', 'number', 0, lo=0, hi=60, step=0.1, digits=1),
            Opt('fit', 'Dopasowanie', default='cover',
                choices=[('cover', 'Przytnij do wymiaru'), ('contain', 'Zmieść bez cięcia'),
                         ('stretch', 'Rozciągnij')]),
            Opt('layout', 'Układ', default='one',
                choices=[('one', 'Jeden na stronę'),
                         ('pack', 'Wszystkie obok siebie'),
                         ('fill', 'Cała strona kopii')]),
            Opt('paper', 'Papier', default='a4', choices=[('a4', 'A4'), ('a5', 'A5'), ('letter', 'Letter')]),
            Opt('marks', 'Linie do cięcia', default='frame',
                choices=[('frame', 'Przerywana ramka'), ('crop', 'Znaczniki drukarskie'),
                         ('none', 'Bez linii')])])
def _i_print(paths, o, c):
    import cairo
    w_cm, h_cm = round(float(o['w']), 2), round(float(o['h']), 2)
    if w_cm <= 0 and h_cm <= 0:
        raise ToolError('Podaj szerokość albo wysokość')
    srcs = [img for p in paths for img in _images_from(p, c)]
    if not srcs:
        raise ToolError('Nie znalazłem żadnego obrazu')
    imgs = [_prepare_image(s, c, w_cm, h_cm, o['fit'], dpi=int(o.get('_dpi', 300))) for s in srcs]
    margin, gap = 1.0 * CM, 0.3 * CM
    pw0, ph0 = PAPER[o['paper']]
    for _png, _jpg, w, h in imgs:
        if min(w, h) > min(pw0, ph0) - 2 * margin or max(w, h) > max(pw0, ph0) - 2 * margin:
            raise ToolError(f'Obraz {w / CM:.1f} × {h / CM:.1f} cm nie zmieści się na kartce '
                            f'(maks. {(pw0 - 2 * margin) / CM:.1f} × {(ph0 - 2 * margin) / CM:.1f} cm)')

    def layout(pw, ph):
        if o['layout'] == 'fill':  # każdy obraz: tyle kopii, ile wejdzie na jedną stronę
            pages = []
            for i, (_p, _j, w, h) in enumerate(imgs):
                n = 200
                pg = _shelf([(w, h)] * n, pw, ph, margin, gap)[0]
                pages.append([(x, y, i) for x, y, _k in pg])
            return pages
        if o['layout'] == 'pack':
            return _shelf([(w, h) for *_r, w, h in imgs], pw, ph, margin, gap)
        return [[((pw - w) / 2, (ph - h) / 2, i)] for i, (*_r, w, h) in enumerate(imgs)]

    def fits(pw, ph):
        return all(w <= pw - 2 * margin + 0.01 and h <= ph - 2 * margin + 0.01 for *_r, w, h in imgs)

    # orientacja: pionowa, chyba że obraz się nie mieści albo poziomo wejdzie więcej kopii / mniej stron
    portrait, landscape = (pw0, ph0), (ph0, pw0)
    cands = [d for d in (portrait, landscape) if fits(*d)]
    if not cands:
        raise ToolError('Obraz nie mieści się na kartce w żadnej orientacji')

    def score(d):
        pages = layout(*d)
        return (len(pages), -sum(len(pg) for pg in pages) if o['layout'] == 'fill' else 0, d != portrait)
    pw, ph = min(cands, key=score)
    pages = layout(pw, ph)

    # wyśrodkuj blok obrazów na stronie (dla układów siatki)
    out = c.out(paths[0], 'pdf', f' (wydruk {w_cm:g}x{h_cm:g} cm)' if h_cm else f' (wydruk {w_cm:g} cm)')
    surf = cairo.PDFSurface(out, pw, ph)
    surf.set_metadata(cairo.PDFMetadata.CREATOR, 'Tux Studio')
    cache = {}
    for pg in pages:
        if o['layout'] != 'one':
            x1 = max(x + imgs[i][2] for x, y, i in pg)
            y1 = max(y + imgs[i][3] for x, y, i in pg)
            dx, dy = (pw - margin - x1) / 2, (ph - margin - y1) / 2
            pg = [(x + dx, y + dy, i) for x, y, i in pg]
        cr = cairo.Context(surf)
        for x, y, i in pg:
            png, jpg, w, h = imgs[i]
            if i not in cache:
                img = cairo.ImageSurface.create_from_png(png)
                if jpg:
                    img.set_mime_data(cairo.MIME_TYPE_JPEG, Path(jpg).read_bytes())
                cache[i] = img
            img = cache[i]
            cr.save()
            cr.translate(x, y)
            cr.scale(w / img.get_width(), h / img.get_height())
            cr.set_source_surface(img, 0, 0)
            cr.paint()
            cr.restore()
            if o['marks'] == 'frame':  # przerywana linia dokładnie po krawędzi obrazu
                thick = int(o.get('_dpi', 300)) < 150  # w małym podglądzie grubiej, żeby było widać
                cr.set_source_rgba(0.35, 0.35, 0.35, 1)
                cr.set_line_width(1.6 if thick else 0.5)
                cr.set_dash([6, 4] if thick else [3, 2])
                cr.rectangle(x, y, w, h)
                cr.stroke()
                cr.set_dash([])
        if o['marks'] == 'crop':  # znaczniki drukarskie: przedłużenia krawędzi na marginesach kartki
            xs = sorted({round(v, 2) for x, y, i in pg for v in (x, x + imgs[i][2])})
            ys = sorted({round(v, 2) for x, y, i in pg for v in (y, y + imgs[i][3])})
            top, bottom = min(ys), max(ys)
            left, right = min(xs), max(xs)
            cr.set_source_rgba(0, 0, 0, 1)
            cr.set_line_width(0.4)
            off, ln = 0.15 * CM, 0.6 * CM
            for vx in xs:
                cr.move_to(vx, top - off)
                cr.line_to(vx, max(2, top - off - ln))
                cr.move_to(vx, bottom + off)
                cr.line_to(vx, min(ph - 2, bottom + off + ln))
            for vy in ys:
                cr.move_to(left - off, vy)
                cr.line_to(max(2, left - off - ln), vy)
                cr.move_to(right + off, vy)
                cr.line_to(min(pw - 2, right + off + ln), vy)
            cr.stroke()
        cr.show_page()
    surf.finish()
    return [out]


TOOL_GROUPS = [
    ('pdf', 'PDF', 'x-office-document-symbolic'),
    ('convert', 'Konwersje', 'view-refresh-symbolic'),
    ('video', 'Wideo', 'video-x-generic-symbolic'),
    ('audio', 'Audio', 'audio-x-generic-symbolic'),
    ('image', 'Obrazy', 'image-x-generic-symbolic'),
    ('print', 'Druk', 'printer-symbolic'),
    ('doc', 'Dokumenty', 'x-office-spreadsheet-symbolic'),
    ('archive', 'Archiwa', 'package-x-generic-symbolic'),
    ('files', 'Pliki', 'folder-symbolic'),
]
