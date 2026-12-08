"""Self-check silnika: generuje próbki i uruchamia każde narzędzie + każdą konwersję.
Uruchom: python3 tests/test_core.py   (ok. 1-2 min, LibreOffice jest wolny)"""
import os, sys, shutil, subprocess, tempfile, time, traceback
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from tux import core

assert core.parse_ranges('1-3, 5, 8-', 9) == [1, 2, 3, 5, 8, 9]
assert core.parse_ranges('', 3) == [1, 2, 3]
assert core._atempo(4) == 'atempo=2.0,atempo=2.0'
assert core._ranges([1, 2, 3, 7, 9, 10]) == '1-3, 7, 9-10' and core._ranges([]) == ''
assert [len(g[2]) for g in core.color_tiers([0, 0.001, 0.3, 5, 24.9, 25, 90])] == [2, 1, 2, 2]
assert core.category('a.JPG') == 'image' and core.common_category(['a.png', 'b.mp3']) == 'mixed'

D = tempfile.mkdtemp(prefix='tux-test-')
# osobny profil LibreOffice: nie zaczepiaj okna LibreOffice otwartego przez użytkownika
LO_ENV = f'-env:UserInstallation=file://{D}/lo-profil'
def sh(*a): subprocess.run(a, check=True, capture_output=True)
S = {}
def mk(name, *cmd):
    S[name] = os.path.join(D, name); sh(*[x.replace('OUT', S[name]) for x in cmd])
mk('foto.jpg', 'magick', '-size', '640x480', 'plasma:', 'OUT')
mk('logo.png', 'magick', '-size', '300x200', 'xc:none', '-fill', 'orange', '-draw', 'circle 150,100 150,10', 'OUT')
mk('klip.mp4', 'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=320x240:rate=25:duration=3', '-f', 'lavfi',
   '-i', 'sine=frequency=440:duration=3', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', 'OUT')
mk('klip2.mov', 'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30:duration=2', '-f', 'lavfi',
   '-i', 'sine=frequency=880:duration=2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', 'OUT')
mk('dzwiek.wav', 'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=300:duration=4', 'OUT')
mk('dok.txt', 'sh', '-c', 'printf "Zażółć gęślą jaźń\\nDruga linia\\n" > OUT')
mk('tab.csv', 'sh', '-c', 'printf "a,b\\n1,2\\n3,4\\n" > OUT')
mk('napisy.srt', 'sh', '-c', 'printf "1\\n00:00:01,000 --> 00:00:02,000\\n<i>Cześć</i>\\n\\n" > OUT')
mk('dok.pdf', 'magick', S['foto.jpg'], S['logo.png'], S['foto.jpg'], 'OUT')
mk('dok2.pdf', 'magick', S['logo.png'], 'OUT')
mk('paczka.zip', 'sh', '-c', f'cd {D} && 7z a -tzip OUT dok.txt tab.csv >/dev/null')
mk('slajdy.pptx', 'sh', '-c', f'cp {S["dok.txt"]} {D}/s.txt && cd {D} && soffice "{LO_ENV}" --headless --convert-to pptx:"Impress MS PowerPoint 2007 XML" --infilter=impress_pdf_import {S["dok2.pdf"]} >/dev/null && mv dok2.pptx OUT')
mk('strona.html', 'sh', '-c', 'printf "<h1>Tux</h1><p>Test</p>" > OUT')
mk('dzwiek2.mp3', 'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=600:duration=2', 'OUT')
mk('podpis.png', 'magick', '-size', '400x120', 'xc:white', '-fill', 'navy', '-pointsize', '60', '-annotate', '+20+80', 'Kowal', 'OUT')
mk('dane.txt', 'sh', '-c', 'printf "Umowa: Jan Kowalski\\ntel. 600 123 456\\nmail jan.kowalski@example.com\\nZostaje ten tekst.\\n" > OUT')
mk('dane.pdf', 'sh', '-c', f'cd {D} && soffice "{LO_ENV}" --headless --convert-to pdf {S["dane.txt"]} >/dev/null && test -f OUT')
S['heic'] = None

OPTS = {'v-music': {'music': S['dzwiek.wav']}, 'v-trim': {'start': '0:00:00.5', 'end': '0:00:02'},
        'a-trim': {'start': '0:00:01', 'end': '0:00:02'}, 'p-protect': {'pw': 'x'}, 'p-sign': {'img': S['podpis.png']},
        'p-extract': {'pages': '2-3'}, 'p-delete': {'pages': '1'}, 'p-organize': {'order': '3,1,2'},
        'p-split': {'mode': 'ranges', 'ranges': '1, 2-3'}, 'v-frame': {'at': '0:00:01'}}
INPUT = {'image': ['foto.jpg', 'logo.png'], 'video': ['klip.mp4', 'klip2.mov'], 'audio': ['dzwiek.wav', 'dzwiek2.mp3'], 'slides': ['slajdy.pptx'], 'html': ['strona.html'],
         'pdf': ['dok.pdf', 'dok2.pdf'], 'doc': ['dok.txt'], 'sheet': ['tab.csv'], 'subs': ['napisy.srt'],
         'archive': ['paczka.zip']}
fails, skipped, n = [], [], 0
def check(label, fn):
    global n
    n += 1; t = time.time()
    try:
        outs = fn()
        assert outs and all(os.path.exists(o) and (os.path.isdir(o) or os.path.getsize(o) > 0) for o in outs), outs
        print(f'  ok  {label:28s} {time.time()-t:5.1f}s  {os.path.basename(outs[0])}')
    except Exception as e:
        fails.append(label); print(f'  BŁĄD {label}: {e}')

print('== konwersje')
for cat, files in INPUT.items():
    for fmt in core.TARGETS.get(cat, []):
        src = S[files[0]]
        if fmt == core.ext_of(src): continue
        check(f'{files[0]} → {fmt}', lambda: core.convert(src, fmt, core.Ctx()))
print('== narzędzia')
for t in core.TOOLS.values():
    if t.missing():
        skipped.append(f'{t.id} ({t.install})'); continue
    cand = next((fs for fs in INPUT.values() if fs and t.accepts_files([S[f] for f in fs] if t.multi else [S[fs[0]]])), None)
    if t.id == 'p-unlock':  # potrzebuje zaszyfrowanego
        enc = core.TOOLS['p-protect'].run([S['dok2.pdf']], {'pw': 'x'})[0]
        check(t.id, lambda: t.run([enc], {'pw': 'x'})); continue
    if t.page: continue
    if t.report:
        def rep():
            r = t.run([S['dok.pdf']])[0]  # foto (kolor), logo (kolor), foto
            assert r['pages'] == 3 and sum(len(g[2]) for g in r['groups']) == 3, r
            assert not r['groups'][0][2], r  # żadna strona nie jest czarno-biała
            return [r['file']]
        check(t.id, rep); continue  # strony interaktywne (dyktafon, ekran) – tylko w Studio
    if t.id == 'p-redact':
        def red():
            outs = t.run([S['dane.pdf']], {'words': 'Jan Kowalski'})
            txt = subprocess.run(['pdftotext', outs[0], '-'], capture_output=True, text=True).stdout
            assert 'Kowalski' not in txt and '600' not in txt and 'example' not in txt, txt
            ocr_like = subprocess.run(['pdfimages', '-list', outs[0]], capture_output=True, text=True).stdout
            assert 'image' in ocr_like
            return outs
        check(t.id, red); continue
    if t.id == 'i-edit':
        check(t.id, lambda: t.run([S['foto.jpg']], {'b': 10, 'c': 10, 's': 140, 'w': 20, 'sh': 1, 'vig': True})); continue
    if not cand: print('  ?? brak próbki dla', t.id); continue
    files = [S[f] for f in cand] if t.multi else [S[cand[0]]]
    if t.inplace:  # np. zmiana nazw działa na oryginałach – testuj na kopiach
        cp = tempfile.mkdtemp(dir=D)
        files = [shutil.copy(f, cp) for f in files]
    check(t.id, lambda: t.run(files, OPTS.get(t.id)))
print(f'\n{n - len(fails)}/{n} ok, pominięte (brak programu): {len(skipped)}')
for s in skipped: print('   -', s)
print('pliki testowe:', D)
sys.exit(1 if fails else 0)
