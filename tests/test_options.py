"""Audyt opcji: każde narzędzie z KAŻDĄ wartością każdej opcji + trudne nazwy plików.
Uruchom: python3 tests/test_options.py [--szybko]   (kilka minut; --szybko pomija wideo)"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from tux import core  # noqa: E402

FAST = '--szybko' in sys.argv
D = tempfile.mkdtemp(prefix='tux-opcje-')
# osobny profil LibreOffice: nie zaczepiaj okna LibreOffice otwartego przez użytkownika
LO_ENV = f'-env:UserInstallation=file://{D}/lo-profil'
# celowo „złośliwe” nazwy: spacje, polskie znaki, apostrof, myślnik na początku, kropki
NAMES = {'image': "-zdjęcie z wakacji's.jpg", 'image2': 'logo.v2 final.png', 'video': 'film ąę (1).mp4',
         'video2': "-klip 'b'.mov", 'audio': 'nagranie żółw.wav', 'audio2': '-utwór 2.mp3',
         'pdf': "umowa Zażółć 'x'.pdf", 'pdf2': '-aneks.pdf', 'doc': 'notatka łódź.txt',
         'sheet': 'tabela ść.csv', 'subs': 'napisy ż.srt', 'archive': "-paczka 'z'.zip", 'html': 'strona ó.html',
         'sig': 'podpis.png', 'slides': 'slajdy ę.pptx'}
P = {k: os.path.join(D, v) for k, v in NAMES.items()}


def sh(*a):
    subprocess.run(a, check=True, capture_output=True)


sh('magick', '-size', '640x480', 'plasma:', P['image'])
sh('magick', '-size', '300x200', 'xc:none', '-fill', 'orange', '-draw', 'circle 150,100 150,10', P['image2'])
sh('magick', '-size', '400x120', 'xc:white', '-fill', 'navy', '-pointsize', '60', '-annotate', '+20+80', 'Kowal', P['sig'])
sh('ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=320x240:rate=25:duration=3', '-f', 'lavfi', '-i',
   'sine=frequency=440:duration=3', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', P['video'])
sh('ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30:duration=2', '-f', 'lavfi', '-i',
   'sine=frequency=880:duration=2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest',
   'file:' + P['video2'])  # file: – nazwa zaczyna się od myślnika
sh('ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=300:duration=4', P['audio'])
sh('ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=600:duration=2', 'file:' + P['audio2'])
with open(P['doc'], 'w') as f:
    f.write('Zażółć gęślą jaźń\nJan Kowalski tel. 600 123 456\n')
with open(P['sheet'], 'w') as f:
    f.write('a,b\n1,2\n3,4\n')
with open(P['subs'], 'w') as f:
    f.write('1\n00:00:01,000 --> 00:00:02,000\n<i>Cześć</i>\n\n')
with open(P['html'], 'w') as f:
    f.write('<h1>Tux</h1><p>Test ąę</p>')
sh('magick', P['image'], P['image2'], P['image'], P['pdf'])
sh('magick', P['image2'], 'pdf:' + P['pdf2'])
sh('7z', 'a', '-tzip', P['archive'], P['doc'], P['sheet'])
subprocess.run(['soffice', LO_ENV, '--headless', '--convert-to', 'pptx:Impress MS PowerPoint 2007 XML',
                '--infilter=impress_pdf_import', '--outdir', D, P['pdf2']], capture_output=True)
os.replace(os.path.join(D, '-aneks.pptx'), P['slides'])
# PDF z prawdziwym tekstem (do zaczerniania): z dokumentu przez LibreOffice
P['textpdf'] = os.path.join(D, 'dane osobowe.pdf')
subprocess.run(['soffice', LO_ENV, '--headless', '--convert-to', 'pdf', '--outdir', D, P['doc']], capture_output=True)
os.replace(os.path.join(D, 'notatka łódź.pdf'), P['textpdf'])

# wartości, których nie da się zgadnąć z definicji opcji
TEXT = {'start': '0:00:00.5', 'end': '0:00:02', 'pw': 'tajne', 'pages': '1-2', 'order': '2,1,3', 'ranges': '1, 2-3',
        'at': '0:00:01', 'words': 'Kowalski', 'text': 'Tux ąę', 'music': P['audio'], 'img': P['sig']}
INPUT = {'image': [P['image'], P['image2']], 'video': [P['video'], P['video2']],
         'audio': [P['audio'], P['audio2']], 'pdf': [P['pdf'], P['pdf2']], 'doc': [P['doc']],
         'sheet': [P['sheet']], 'subs': [P['subs']], 'archive': [P['archive']], 'html': [P['html']],
         'slides': [P['slides']]}


def variants(t):
    """Opcje domyślne + po kolei każda inna wartość każdej opcji."""
    base = {o.key: TEXT.get(o.key, o.default) for o in t.opts if o.kind in ('text', 'password', 'file')}
    yield 'domyślne', base
    for o in t.opts:
        vals = []
        if o.kind == 'choice':
            vals = [k for k, _ in o.choices if k != o.default]
        elif o.kind == 'bool':
            vals = [not o.default]
        elif o.kind in ('slider', 'number'):
            vals = [v for v in (o.lo, o.hi) if v != o.default]
        for v in vals:
            yield f'{o.key}={v}', base | {o.key: v}


fails, n, t0 = [], 0, time.time()
for t in core.TOOLS.values():
    if t.page or t.report or t.missing():  # raport (bez pliku) sprawdza test_core
        continue
    if FAST and t.group == 'video':
        continue
    cand = next((fs for fs in INPUT.values() if t.accepts_files(fs if t.multi else fs[:1])), None)
    if not cand:
        print('  ?? brak próbki dla', t.id)
        continue
    files = cand if t.multi else cand[:1]
    if t.id == 'p-unlock':
        files = core.TOOLS['p-protect'].run([P['pdf2']], {'pw': 'tajne'})
    if t.id == 'p-redact':
        files = [P['textpdf']]
    for label, opts in variants(t):
        n += 1
        outd = tempfile.mkdtemp(dir=D, prefix='wynik-')
        if t.inplace:  # zmiana nazw działa na oryginałach – każdy wariant na świeżych kopiach w outd
            files = [shutil.copy(f, outd) for f in (cand if t.multi else cand[:1])]
        ts = time.time()
        # konwerter dokumentów: format niepasujący do typu pliku ma dać czytelny komunikat, nie błąd LibreOffice
        expect_err = t.id == 'd-convert' and opts.get('fmt', 'pdf') not in core.TARGETS['doc'] + ['pdf', 'png']
        # skrajne wartości, które mają dać czytelny komunikat zamiast pliku
        EXPECT = {('i-print', 'w=0'): 'Podaj', ('i-print', 'w=60'): 'nie zmieści', ('i-print', 'h=60'): 'nie zmieści'}
        if (t.id, label) in EXPECT:
            try:
                t.run(files, opts, core.Ctx(outd))
                fails.append(f'{t.id} [{label}]: powinno odrzucić')
            except core.ToolError as e:
                ok = EXPECT[(t.id, label)] in str(e)
                print(f'  ok  {t.id:14s} {label:24s} (poprawnie odrzucone)' if ok else f'  BŁĄD {t.id} [{label}]: {e}')
                if not ok:
                    fails.append(f'{t.id} [{label}]: {e}')
            continue
        if t.id == 'p-redact' and not opts.get('email', True) and not opts.get('numbers', True):
            expect_err = False
        try:
            if expect_err:
                try:
                    t.run(files, opts, core.Ctx(outd))
                except core.ToolError as e:
                    assert 'można zapisać' in str(e), e
                    print(f'  ok  {t.id:14s} {label:24s} (poprawnie odrzucone)')
                    continue
                raise AssertionError('powinno odrzucić niepasujący format')
            outs = t.run(files, opts, core.Ctx(outd))
            assert outs, 'brak plików wynikowych'
            for o in outs:
                assert os.path.exists(o), f'nie istnieje: {o}'
                assert os.path.isdir(o) or os.path.getsize(o) > 0, f'pusty: {o}'
                assert os.path.dirname(os.path.abspath(o)) == outd or os.path.isdir(o), f'zły katalog: {o}'
            print(f'  ok  {t.id:14s} {label:24s} {time.time() - ts:5.1f}s  {os.path.basename(outs[0])}')
        except Exception as e:
            fails.append(f'{t.id} [{label}]: {e}')
            print(f'  BŁĄD {t.id} [{label}]: {e}')

# konwersje z drugiej (trudnej) próbki każdego typu
for cat, files in INPUT.items():
    src = files[-1]
    for fmt in core.TARGETS.get(cat, []):
        if fmt == core.ext_of(src) or (FAST and cat == 'video'):
            continue
        n += 1
        try:
            outs = core.convert(src, fmt, core.Ctx(tempfile.mkdtemp(dir=D)))
            assert outs and all(os.path.exists(o) for o in outs)
            print(f'  ok  konwersja {os.path.basename(src)} → {fmt}')
        except Exception as e:
            fails.append(f'konwersja {cat} {os.path.basename(src)} → {fmt}: {e}')
            print(f'  BŁĄD konwersja {os.path.basename(src)} → {fmt}: {e}')

print(f'\n{n - len(fails)}/{n} ok w {time.time() - t0:.0f}s')
for f in fails:
    print('  -', f)
print('pliki:', D)
sys.exit(1 if fails else 0)
