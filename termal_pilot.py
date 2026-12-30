"""Yerel Fluke IS2 pilotu. Kaynak kayıtları salt okunur olarak işler."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import re
import struct
import sys
import tempfile
import time
import unicodedata
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from PIL import Image, ImageFile, ImageOps
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


sys.path.append(str(Path(__file__).resolve().parent / 'tools'))   # is2_temp
VERSION = '0.4.0'
GROUPS = {
    '02': 'ADP–Kompanzasyon', '03': 'Üretim 1', '04': 'Üretim 2',
    '05': 'Üretim 3', '06': 'Üretim 4',
}
CATALOGUES = {
    '02': 'ADPKOMPANSAZYON', '03': 'U1PANOKODLARI', '04': 'U2PANOKODLARI',
    '05': 'U3PANOKODLARI', '06': 'U4PANOKODLARI',
}
PANEL_CODE = re.compile(r'(?<![A-Z0-9])(?:OCT|[UÜ][1-4])[- +]*\d{2}[- +]*\d{3}(?!\d)', re.I)
UNCLASSIFIED = 'Bölge eşleşmedi'
ImageFile.LOAD_TRUNCATED_IMAGES = True   # fotoğrafının son birkaç baytı eksik IS2 (IR_02121, IR_02547) sessizce atlanıyordu; sıcaklık verisi sağlam


@dataclass(frozen=True)
class Capture:
    path: Path
    group: str
    stratum: str
    panel: str


def token(value):
    plain = unicodedata.normalize('NFKD', str(value).upper()).encode('ascii', 'ignore').decode()
    return re.sub('[^A-Z0-9]', '', plain)


def short_code(value, group):
    value = str(value).strip()
    if group == '02':
        return value.upper() if re.fullmatch(r'[A-Za-z0-9Üü-]+', value) else ''
    match = PANEL_CODE.match(value)
    if not match:
        return ''
    prefix, digits = re.fullmatch(r'(OCT|[UÜ][1-4])([- +]*\d{2}[- +]*\d{3})', match[0], re.I).groups()
    return prefix.upper() + '-' + re.sub(r'[^0-9]', '', digits)


def liste_klasoru_mu(ad):
    """Klasör adı pano listesi klasörü mü: "01-PANO LİSTELERİ"; boşluk, tire, büyük/küçük harf ve baştaki numara fark etmez."""
    t = token(ad)
    return 'PANO' in t and (t.startswith('01') or 'LISTE' in t)


def liste_adi(stem):
    """Excel adı → CATALOGUES'taki adı ya da None. Birebir tutmazsa sonundaki ek ("(2)", yıl) ve KOMPANZASYON yazımı hoş görülür."""
    t = token(stem)
    if t in CATALOGUES.values():
        return t
    if 'ADPKOMPAN' in t:
        return CATALOGUES['02']
    m = re.match(r'U([1-4])PANOKOD', t)
    return f'U{m[1]}PANOKODLARI' if m else None


def elle_liste():
    """Ayarlar'da elle seçilen pano listesi klasörü; seçilmediyse ya da şu an ulaşılamıyorsa None (arşivdeki kullanılır)."""
    from rapor_index import AYAR, json_oku
    try:
        y = (json_oku(AYAR) or {}).get('liste_klasor')
        return Path(y) if y and Path(y).is_dir() else None
    except OSError:
        return None


def liste_koku(root, derinlik=3):
    """Pano listesi klasörünü (01-…PANO…) içeren klasör: seçilen klasör daha üstteyse (ör. İndirilenler) asıl arşiv kökü.
    Bulunamazsa seçilen klasörün kendisi."""
    root = Path(root); katman = [root]
    for _ in range(derinlik + 1):
        for d in katman:
            try:
                if any(x.is_dir() and liste_klasoru_mu(x.name) for x in d.iterdir()):
                    return d
            except OSError:
                pass
        katman = [x for d in katman for x in (d.iterdir() if d.is_dir() else []) if x.is_dir() and not x.name.startswith(('.', '_'))]
        if len(katman) > 200:
            break
    return root


def _yuru(starts, onerror):
    gorulen = set()
    for st in starts:
        for current, folders, files in os.walk(st, onerror=onerror):
            if current in gorulen:
                folders[:] = []; continue
            gorulen.add(current)
            yield current, folders, files


def inventory(root, diagnostics, output_dir, sadece=None):
    """sadece: yalnız bu klasör/dosyaların altı taranır (ağdaki arşivde tek birim için tüm ağacı gezmemek için)."""
    strata = defaultdict(lambda: defaultdict(list))
    groups_found = set()
    ad_koku = liste_koku(root)   # adlandırma (grup/alan) bu kökten; tarama seçilen klasörün tamamı
    starts = [str(root)] if not sadece else sorted({str(Path(x) if Path(x).is_dir() else Path(x).parent) for x in sadece})
    for current, folders, files in _yuru(starts, lambda exc: diagnostics.append(
            {'durum': 'Klasör okunamadı', 'yol': Path(exc.filename).name, 'ayrıntı': exc.strerror,
             **({} if isinstance(exc, FileNotFoundError) and getattr(exc, 'winerror', None) in (None, 2, 3) else {'gecici': True})})):   # yok değil, açılamıyor: rapor eksik sayılsın
        folder = Path(current)
        folders[:] = sorted(name for name in folders if token(name) != 'RAPORLAR'
                            and (folder / name) != output_dir)
        if not any(n.lower().endswith('.is2') for n in files):
            continue
        parts = folder.relative_to(ad_koku if folder.is_relative_to(ad_koku) else root).parts
        # Yapı klasör adlarından değil ağaçtan: en üst klasör grup, IS2'nin klasörü pano, onun üst klasörü alan.
        # Adı bilinen bir numarayla başlayan grup (02-…06-) yalnız görünen ad ve pano listesi için eşlenir.
        top = parts[0] if parts else root.name
        prefix = top[:2] if top[:2] in GROUPS and re.match(r'^\d\d[- ]', top) else top
        GROUPS.setdefault(prefix, top)
        groups_found.add(prefix)
        # Alan = panonun üst klasörü. Panolar doğrudan grup klasöründeyse (ADP) alan yoktur ('—'): pano kodundan
        # alan türetilmez (15.12.2026'ya dek ADP'de trafo öneki 'alan' sayılıyordu; pilotun örnekleme kalıntısıydı,
        # rapor adlarında anlamsız "2 alan" yazdırıyordu).
        section = parts[-2] if len(parts) >= 3 else '—'
        for name in sorted(files):
            if not name.lower().endswith('.is2'):
                continue
            path = folder / name
            strata[prefix, section][folder].append(Capture(path, prefix, section, folder.name))
    return strata, groups_found


LISTE_OKUNAMADI, LISTE_EKSIK = 'Pano listesi okunamadı', 'Pano listesi eksik veya boş'


def load_catalogues(root, diagnostics, onbellek=None, yedek=None):
    """Pano listeleri (01-… klasöründeki Excel'ler). onbellek: dosya imzası değişmedikçe Excel'ler yeniden açılmaz.
    Bir Excel o an okunamazsa (Excel'de kaydediliyor, ağ koptu) o listenin önbellekteki son hali kullanılır ve önbelleğe yazılmaz.
    yedek: Excel'ler her zaman okunsun, önbellek yalnız bu durum için kullanılsın."""
    import json
    o = {}; imza = None
    if onbellek or yedek:
        try:
            o = json.loads(Path(onbellek or yedek).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
    ac = lambda b: defaultdict(set, {t: set(v) for t, v in b.items()})
    if onbellek:
        try:
            imza = sorted([str(f), f.stat().st_size, f.stat().st_mtime] for f in liste_dosyalari(root))
            if o.get('surum') == 2 and o.get('kok') == str(root) and o.get('imza') == imza:   # surum: 1.7.2 öncesi eksik liste yazabiliyordu
                return {k: ac(b) for k, b in o['books'].items()}
        except Exception:  # noqa: BLE001
            imza = None
    n = len(diagnostics); books = _load_catalogues(root, diagnostics)
    okunamayan = [liste_adi(Path(d['yol']).stem) for d in diagnostics[n:] if d['durum'] == LISTE_OKUNAMADI]
    if okunamayan:
        try:
            if liste_koku(Path(o['kok'])) == liste_koku(root) or _ayni_listeler(o.get('imza'), root, okunamayan):
                books.update({k: ac(o['books'][k]) for k in okunamayan if k not in books and k in o['books']})
        except (KeyError, OSError, TypeError):
            pass
    elif onbellek and imza is not None:
        try:
            from rapor_index import yaz_atomik
            yaz_atomik(onbellek, json.dumps({'surum': 2, 'kok': str(root), 'imza': imza, 'books': {k: {t: sorted(v) for t, v in b.items()} for k, b in books.items()}},
                                             ensure_ascii=False), 5)
        except Exception:  # noqa: BLE001
            pass
    return books


def liste_dosyalari(root):
    """Pano listesi Excel'leri: elle seçilen klasörden, yoksa arşivdeki 01-PANO LİSTELERİ'nden. '~$…': Excel açıkken yanına koyduğu
    geçici dosya, liste değildir. Aynı listeden iki dosya varsa adı birebir tutan önce gelir."""
    e = elle_liste()
    D = [e] if e else [d for d in sorted(liste_koku(root).iterdir()) if d.is_dir() and (d.name.startswith('01') or liste_klasoru_mu(d.name))]
    return [f for d in D for f in sorted(d.glob('*.xlsx'), key=lambda f: (token(f.stem) not in CATALOGUES.values(), f)) if not f.name.startswith('~$')]


def _ayni_listeler(imza, root, haric):
    """Önbellek arşivin yerel kopyasından yazılmış olabilir (yol farklı): okunabilen Excel'lerin ad ve boyutları aynıysa aynı listelerdir."""
    f = {(Path(p).name, b) for p, b, _ in imza or () if liste_adi(Path(p).stem) not in haric}
    g = {(x.name, x.stat().st_size) for x in liste_dosyalari(root) if liste_adi(x.stem) not in haric}
    return bool(f) and f == g


def liste_sayfasi(name, title):
    """Üretim 3 Excel'inde Üretim 2'nin eski listeleri de duruyor; oradan yalnız Ü3 sayfası okunur."""
    return name != CATALOGUES['05'] or token(title) == 'U3PANOLARI'


def liste_basligi(rows):
    """Satır yineleyicisini başlıktan sonrasına ilerletir; (kod sütunu, ad sütunu) ya da None."""
    for n, header in enumerate(rows, start=1):
        h = [token(v or '') for v in header]
        kod = next((i for i, x in enumerate(h) if x.startswith('PANOKISAKOD')), None)
        if kod is not None and 'PANOADI' in h:
            return kod, h.index('PANOADI')
        if n >= 10:
            return None
    return None


def _load_catalogues(root, diagnostics):
    books, neden = {}, {}
    root = liste_koku(root)
    for file in liste_dosyalari(root):
        name = liste_adi(file.stem)
        if not name or name in books:
            continue
        neden[name] = f'{file.name}: ilk 10 satırda "PANO ADI" ve "PANO KISA KOD" başlıkları birlikte bulunamadı'
        try:
            book = load_workbook(file, read_only=True, data_only=True)
            try:
                index = defaultdict(set)
                for sheet in book:
                    if not liste_sayfasi(name, sheet.title):
                        continue
                    rows = iter(sheet.values)
                    sutun = liste_basligi(rows)
                    if not sutun:
                        continue
                    code_index, name_index = sutun
                    neden[name] = f'{file.name}: kodu ve adı birlikte dolu satır yok'
                    for row in rows:
                        if len(row) > max(sutun) and row[code_index] and row[name_index]:
                            index[token(row[code_index])].add(' '.join(str(row[name_index]).split()))
                if index:
                    books[name] = index
            finally:
                book.close()
        except (OSError, BadZipFile, KeyError, ValueError) as exc:
            neden[name] = f'{file.name}: ' + ('başka programda açık ya da ulaşılamıyor' if isinstance(exc, OSError) else 'dosya bozuk ya da yarım kopyalanmış')
            diagnostics.append({'durum': LISTE_OKUNAMADI, 'yol': (file.relative_to(root) if file.is_relative_to(root) else file).as_posix(), 'ayrıntı': type(exc).__name__})
    for name in sorted(set(CATALOGUES.values()) - books.keys()):
        diagnostics.append({'durum': LISTE_EKSIK, 'yol': name, 'ayrıntı': neden.get(name, 'Excel dosyası bulunamadı')})
    return books


def iter_shuffled(values, rng):
    items = sorted(values)
    rng.shuffle(items)
    return items


def sample_order(strata, rng):
    by_group = defaultdict(deque)
    for group, section in iter_shuffled(strata, rng):
        panels = strata[group, section]
        turns = deque()
        for pano in iter_shuffled(panels, rng):
            captures = sorted(panels[pano], key=lambda item: item.path)
            rng.shuffle(captures)
            turns.append(deque(captures))
        by_group[group].append(turns)
    groups = deque(iter_shuffled(by_group, rng))
    while groups:
        group = groups.popleft()
        sections = by_group[group]
        panels = sections.popleft()
        captures = panels.popleft()
        yield captures.popleft()
        if captures:
            panels.append(captures)
        if panels:
            sections.append(panels)
        if sections:
            groups.append(group)


def read_image(archive, member):
    if member is None:
        return None, None
    info = archive.getinfo(member)
    if info.file_size > 20 * 1024 * 1024:
        raise ValueError('Gömülü görüntü boyutu sınırı aşıldı')
    with Image.open(io.BytesIO(archive.read(info))) as image:
        if image.width * image.height > 24_000_000:
            raise ValueError('Gömülü görüntü piksel sınırı aşıldı')
        exif = image.getexif()
        timestamp = exif.get_ifd(34665).get(36867) or exif.get(306)
        view = ImageOps.exif_transpose(image).convert('RGB')
        view.thumbnail((800, 600), Image.Resampling.LANCZOS)
        data = io.BytesIO()
        view.save(data, format='JPEG', quality=87, optimize=True)
        try:
            date = datetime.strptime(timestamp, '%Y:%m:%d %H:%M:%S')
        except (ValueError, TypeError):
            date = None
        return data.getvalue(), date


def read_thermal_export(directory, relative, notes):
    if directory is None:
        return None
    relative = Path(relative)
    for extension in ('.png', '.jpg', '.jpeg'):
        candidate = directory / relative.with_suffix(extension)
        if not candidate.is_file():
            continue
        try:
            with Image.open(candidate) as image:
                if image.width * image.height > 24_000_000:
                    raise ValueError('Görüntü boyutu sınırı aşıldı')
                rendered = ImageOps.exif_transpose(image).convert('RGB')
                rendered.thumbnail((1024, 768), Image.Resampling.LANCZOS)
                data = io.BytesIO()
                rendered.save(data, format='PNG', optimize=True)
                return data.getvalue()
        except (OSError, ValueError, Image.DecompressionBombError):
            notes.append('Haricî termal çıktı okunamadı, varsa kamera önizlemesi kullanıldı')
    return None


def eksik_foto(data):
    """Dosyası yarım kalmış fotoğrafın altındaki düz gri (çözülemeyen) kısmın yüzdesi."""
    with Image.open(io.BytesIO(data)) as im:
        g = im.convert('RGB').resize((64, 200), Image.Resampling.BOX); px = g.tobytes(); n = 0
    for r in range(199, -1, -1):
        s = px[r * 192:r * 192 + 192]
        if min(s) < 122 or max(s) > 134:
            break
        n += 1
    return n / 2


def tarih_supheli(date, mtime=None):
    """Çekim tarihi olamayacak bir gün mü: dosyanın kendi zamanından (yoksa bugünden) bir günden çok ileride ya da 2015'ten önce."""
    return bool(date) and (date.year < 2015 or date.timestamp() > (mtime or time.time()) + 86400)


DENETIM = 'Dosya denetimi: '   # çekimin içindeki bilgiler birbirini tutmuyorsa yazılan notun başı


def read_capture(capture, root, books, seen, exports=None):
    if capture.path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError('IS2 dosya boyutu sınırı aşıldı')
    content = capture.path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if digest in seen:
        return None, seen[digest]
    with ZipFile(io.BytesIO(content)) as archive:
        names = archive.namelist()
        jpeg = [n for n in names if n.lower().endswith(('.jpg', '.jpeg'))]
        main = [n for n in jpeg if n.lower().startswith('images/main/')]
        preview = [n for n in jpeg if n.lower().startswith('thumbnails/')]
        visible, date = read_image(archive, max(main, key=lambda n: archive.getinfo(n).file_size, default=None))
        thumbnail, _ = read_image(archive, max(preview, key=lambda n: archive.getinfo(n).file_size, default=None))
        if not visible and not thumbnail:
            raise ValueError('Bilinen bölümlerde JPEG bulunamadı')
        metadata = {}
        notes = []
        if 'metadata.json' in names:
            try:
                if archive.getinfo('metadata.json').file_size <= 1024 * 1024:
                    metadata = json.loads(archive.read('metadata.json'))
            except (UnicodeError, ValueError):
                notes.append('Pano kimliği üstverisi okunamadı')
        asset_meta = metadata.get('assetInfo') if isinstance(metadata, dict) else None
        asset = str(asset_meta.get('assetID') or '').strip() if isinstance(asset_meta, dict) else ''
        has_radiometry = 'CalTempDataRex.gpbenc' in names or 'Images/Main/IR.data' in names
    if not visible:
        notes.append('Görünür fotoğraf yok')
    elif (ek := eksik_foto(visible)) >= 2:
        notes.append(f'Fotoğraf dosyası yarım: alttaki %{ek:.0f} görünmüyor, oradaki elemanlar tanınamaz')
    source = capture.path.relative_to(root).as_posix()
    clean_thermal = read_thermal_export(exports, source, notes)
    if not thumbnail and not clean_thermal:
        notes.append('Termal görüntü bulunamadı')
    if not date:
        notes.append('EXIF çekim zamanı yok')
    if not has_radiometry:
        notes.append('Bilinen radyometrik veri bulunamadı')
    if not asset:
        notes.append('Gömülü pano kimliği yok')
    folder_code = short_code(capture.panel, capture.group)
    asset_code = short_code(asset, capture.group)
    code = folder_code or asset_code
    entries = sorted(books.get(CATALOGUES.get(capture.group, ''), {}).get(token(code), ()))
    if folder_code and asset_code and token(folder_code) != token(asset_code):
        match = 'Klasör ve dosya kimliği farklı'
        panel_name = ''
    elif len(entries) == 1:
        panel_name = entries[0]
        match = 'Excel eşleşti' if folder_code else 'Gömülü kimlik Excel ile eşleşti'
    else:
        panel_name = ''
        match = 'Birden fazla pano adı' if entries else 'Pano adı eşleşmedi'
        if entries:
            notes.append('Excel adayları / ' + ' | '.join(entries))
    if capture.stratum == UNCLASSIFIED:
        notes.append('Bölge klasörü eşleşmedi')
    import is2_temp   # yalnız yeni okunan dosyada, bir kez
    notes += [DENETIM + n for n in is2_temp.denetim(io.BytesIO(content))]
    if tarih_supheli(date, capture.path.stat().st_mtime):
        notes.append(f'{DENETIM}çekim tarihi yanlış görünüyor ({date:%d.%m.%Y}), kameranın saati yanlış olabilir')
    info = dict(group=GROUPS[capture.group], section=capture.stratum, panel=code or capture.panel,
                title=panel_name, asset=asset, date=date, source=source, filename=capture.path.name,
                match=match, note='; '.join(notes), has_radiometry=has_radiometry,
                visible=visible, thumbnail=thumbnail, thermal_export=clean_thermal, digest=digest)
    seen[digest] = source
    return info, None


def add_visual_review(record, reviewed):
    review = reviewed.get(record['digest'], {})
    notes = []
    if review.get('note'):
        notes.append(review['note'])
    missing = []
    if not record['visible']:
        missing.append('Görünür fotoğraf yok')
    if not (record['thumbnail'] or record['thermal_export']):
        missing.append('Termal görüntü yok')
    if missing:
        notes.append('. '.join(missing) + '.')
    record['visual_note'] = ' '.join(notes)
    record['visible_rois'] = review.get('visible_rois', [])



def make_pdf(path, rows):
    candidates = [
        (Path(__file__).parent / 'fonts', 'DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'),
        (Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts', 'arial.ttf', 'arialbd.ttf'),
        (Path('/usr/share/fonts/truetype/dejavu'), 'DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'),
    ]
    for folder, regular, bold in candidates:
        if (folder / regular).is_file() and (folder / bold).is_file():
            pdfmetrics.registerFont(TTFont('Main', str(folder / regular)))
            pdfmetrics.registerFont(TTFont('Bold', str(folder / bold)))
            break
    else:
        raise SystemExit('PDF için fonts klasörüne DejaVuSans.ttf ve DejaVuSans-Bold.ttf ekleyin.')
    dark, faint = HexColor('#20262C'), HexColor('#545B62')
    width, height = A4
    margin = 35
    image_width, image_height = 328, 246
    deck = canvas.Canvas(str(path), pagesize=A4, pageCompression=1)
    deck.setTitle('Termal pano kontrol raporu')

    def text(x, y, value, size=9, bold=False, color=dark, max_width=None):
        font = 'Bold' if bold else 'Main'
        value = ' '.join(str(value).split())
        limit = width - margin - x if max_width is None else max_width
        while pdfmetrics.stringWidth(value, font, size) > limit and len(value) > 1:
            value = value[:-2].rstrip('…') + '…'
        deck.setFillColor(color)
        deck.setFont(font, size)
        deck.drawString(x, y, value)

    def draw_image(data, top):
        if not data:
            text(margin, top - 28, 'Görüntü bulunamadı', 9, color=faint)
            return None
        reader = ImageReader(io.BytesIO(data))
        original_w, original_h = reader.getSize()
        scale = min(image_width / original_w, image_height / original_h)
        w, h = original_w * scale, original_h * scale
        x, y = margin + (image_width - w) / 2, top - h
        deck.drawImage(reader, x, y, w, h)
        return x, y, w / 640, h / 480

    def marker(frame, geometry, label, thermal):
        x, y, sx, sy = frame
        x1, y1, x2, y2 = geometry
        left, bottom = x + x1 * sx, y + (480 - y2) * sy
        right, top = x + x2 * sx, y + (480 - y1) * sy
        color = HexColor('#FFDC59' if thermal else '#71DBF1')
        deck.setLineWidth(1.45)
        deck.setStrokeColor(color)
        if thermal:
            deck.ellipse(left, bottom, right, top, fill=0)
        else:
            deck.rect(left, bottom, right-left, top-bottom, fill=0)
        text(left + 2, top - 9, label, 7, True, color)

    for page, record in enumerate(rows, 1):
        text(margin, height - 45, 'Termal pano kontrol raporu', 19, True)
        date = record['date'].strftime('%d.%m.%Y %H:%M:%S') if record['date'] else 'Okunamadı'
        fields = [
            ('Fabrika / grup', record['group']), ('Bölge / alan', record['section']),
            ('Pano', f"{record['panel']} / {record['title'] or record['match']}"),
            ('Çekim', f"{date} / {record['filename']}"),
        ]
        for i, (label, value) in enumerate(fields):
            y = height - 69 - i*15
            text(margin, y, label, 8.5, True, faint)
            text(margin + 97, y, value, 9)
        side = margin + image_width + 15
        alignment = record.get('alignment', {})
        regions = alignment.get('regions', [])
        visible_parts = {p['id']: p for r in regions for p in r['candidates']}
        # Mapping coordinates refer to the embedded preview. Clean exports may have a different framing.
        use_preview = bool(regions and record['thumbnail']) or not record['thermal_export']
        text(margin, 707, 'Görünür ışık fotoğrafı', 9, True)
        visible_frame = draw_image(record['visible'], 696)
        if visible_frame:
            for p in visible_parts.values():
                marker(visible_frame, p['xyxy'], p['id'], False)
        text(side, 681, 'Pano elemanları', 9, True)
        for i, region in enumerate(visible_parts.values()):
            text(side, 664-i*13, f"{region['id']}  {region['label']}" +
                 (' (?)' if region['status']=='needs_confirmation' else ''), 7.8)
        if not visible_parts:
            text(side, 664, 'Eşleşme bekliyor', 8, color=faint)
        text(margin, 435, 'Fluke termal önizlemesi' if use_preview else 'Termal görüntü', 9, True)
        thermal_frame = draw_image(record['thumbnail'] if use_preview else record['thermal_export'], 424)
        if thermal_frame:
            for region in regions:
                cx, cy, rx, ry = region['thermal']
                marker(thermal_frame, (cx-rx, cy-ry, cx+rx, cy+ry), region['id'], True)
        text(side, 411, 'Sıcak alan eşleşmeleri', 9, True)
        for i, region in enumerate(regions):
            targets = ', '.join(p['id'] for p in region['candidates']) or 'İnceleme gerekli'
            text(side, 394-i*14, f"{region['id']} → {targets}", 8)
        text(side, 389-14*max(1,len(regions)), alignment.get('status', 'Görsel eşleşme yapılmadı'), 8, color=faint)
        if record.get('visual_note'):
            deck.setFillColor(HexColor('#FFF2C2'))
            deck.roundRect(margin, 130, width-2*margin, 31, 3, fill=1, stroke=0)
            text(margin+8, 148, 'Görüntü notu', 8, True)
            text(margin+8, 136, record['visual_note'], 8, color=faint)
        text(margin, 111, 'Anomaliler ve gözlemler', 10.5, True)
        text(margin, 94, 'Eleman bazında sıcaklık ve anomali doğrulanmadı.', 8.5, color=faint)
        if record['note']:
            text(margin, 76, record['note'], 7.5, color=faint)
        deck.setStrokeColor(HexColor('#CDCFD1'))
        deck.line(margin, 48, width-margin, 48)
        text(margin, 29, 'Pilot örneklem', 8, color=faint)
        text(width - margin - 44, 29, f'{page} / {len(rows)}', 8, color=faint, max_width=44)
        deck.showPage()
    deck.save()


def make_excel(path, rows, strata_summary, issues):
    workbook = Workbook()
    shots = workbook.active
    shots.title = 'Çekimler'

    def add_table(sheet, name, headers, data, widths):
        for row in [headers, *data]:
            sheet.append(row)
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = 's'
        for i, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = width
        sheet.freeze_panes = 'A2'
        sheet.sheet_view.showGridLines = False
        for cell in sheet[1]:
            cell.fill = PatternFill('solid', fgColor='354450')
            cell.font = Font(bold=True, color='FFFFFF')
            cell.alignment = Alignment(vertical='center')
        sheet.row_dimensions[1].height = 23
        if data:
            table = Table(displayName=name, ref=sheet.dimensions)
            table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
            sheet.add_table(table)

    add_table(shots, 'Cekimler', ['Grup', 'Bölge / ADP alt grubu', 'Pano kodu', 'Pano adı', 'Çekim zamanı',
              'Dosya', 'PDF sayfası', 'Pano eşleşmesi', 'Gömülü kimlik', 'Termal görüntü kaynağı', 'Görünür fotoğraf',
              'Piksel sıcaklığı', 'Bulgu durumu', 'Göreli kaynak yolu', 'Kayıt notu', 'Görüntü notu'],
              [[r['group'], r['section'], r['panel'], r['title'], r['date'], r['filename'], i + 1,
                r['match'], r['asset'], 'Haricî çıktı' if r['thermal_export'] else 'Fluke önizlemesi' if r['thumbnail'] else 'Yok',
                'Var' if r['visible'] else 'Yok',
                'Ham veri var, doğrulanmadı' if r['has_radiometry'] else 'Bilinen ham veri bulunamadı',
                'Henüz değerlendirilmedi', r['source'], r['note'], r.get('visual_note', '')] for i, r in enumerate(rows)],
              [23, 44, 25, 53, 23, 22, 15, 35, 34, 26, 19, 31, 27, 83, 75, 75])
    for cell in list(shots['E'])[1:]:
        cell.number_format = 'dd.mm.yyyy hh:mm:ss'
    add_table(workbook.create_sheet('Örneklem'), 'Orneklem', ['Grup', 'Tabaka', 'Aday klasör', 'Aday .is2', 'Seçilen'],
              [[r['grup'], r['tabaka'], r['klasör'], r['aday'], r['seçilen']] for r in strata_summary], [23, 47, 16, 16, 16])
    add_table(workbook.create_sheet('Kontrol'), 'Kontrol', ['Durum', 'Göreli yol', 'Ayrıntı'],
              [[r['durum'], r.get('yol', ''), r.get('ayrıntı', '')] for r in issues], [40, 85, 75])
    matches = []
    for record in rows:
        alignment = record.get('alignment', {})
        for region in alignment.get('regions', []):
            labels = ' / '.join(f"{p['id']} {p['label']}" + (' (?)' if p['status']=='needs_confirmation' else '')
                                for p in region['candidates'])
            matches.append([record['filename'], record['panel'], region['id'], labels, alignment['status']])
    if matches:
        add_table(workbook.create_sheet('Sıcak Alanlar'), 'SicakAlanlar',
                  ['Dosya', 'Pano', 'Sıcak alan', 'Aday elemanlar', 'Hizalama durumu'],
                  matches, [22,23,14,78,36])
    workbook.save(path)


def main():
    parser = argparse.ArgumentParser(description='2026 termal arşivinden tabakalı bir pilot üretir.')
    parser.add_argument('root', nargs='?', type=Path, help='2026 KAYITLARI klasörü')
    parser.add_argument('--limit', type=int, default=16, choices=range(1, 41), metavar='1–40')
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--output', type=Path, help='Çıktı klasörü. Varsayılan kaynak altında RAPORLAR.')
    parser.add_argument('--thermal-exports', type=Path,
                        help='İsteğe bağlı temiz termal görüntüler. IS2 ile aynı göreli yol ve dosya adı.')
    parser.add_argument('--annotations', type=Path, help='İsteğe bağlı sabit test seti görsel işaretleri.')
    args = parser.parse_args()
    annotations = {}
    if args.annotations is not None:
        from thermal_alignment import map_regions
        import cv2
        cv2.setNumThreads(2)
        raw = json.loads(args.annotations.read_text(encoding='utf-8'))
        annotations = {item['sha256']: {**item, 'frame_reference': raw['frame_reference']}
                       for item in raw['captures']}
    if args.thermal_exports is not None:
        args.thermal_exports = args.thermal_exports.resolve()
        if not args.thermal_exports.is_dir():
            parser.error('Haricî termal çıktı klasörü bulunamadı.')
    if args.root is None:
        from tkinter import Tk, filedialog
        window = Tk()
        window.withdraw()
        try:
            selected = filedialog.askdirectory(title='2026 KAYITLARI klasörünü seçin', mustexist=True)
        finally:
            window.destroy()
        if not selected:
            return
        args.root = Path(selected)
    root = args.root.resolve()
    if not root.is_dir():
        parser.error('2026 KAYITLARI klasörü bulunamadı.')
    output_dir = args.output.resolve() if args.output else root / 'RAPORLAR'
    start = time.monotonic()
    issues = []
    strata, groups_found = inventory(root, issues, output_dir)
    if not strata:
        parser.error('02–06 klasörlerinin altında .is2 kaydı bulunamadı. Arşivin kök klasörünü seçin.')
    books = load_catalogues(root, issues)
    review_path = Path(__file__).parent / 'pilot_gorsel_notlari.json'
    reviewed = json.loads(review_path.read_text(encoding='utf-8')) if review_path.is_file() else {}
    per_stratum = Counter()
    rows = []
    seen = {}
    attempted = 0
    duplicate_count = 0
    unreadable_count = 0
    for candidate in sample_order(strata, random.Random(args.seed)):
        attempted += 1
        relative = candidate.path.relative_to(root).as_posix()
        try:
            record, duplicate = read_capture(candidate, root, books, seen, args.thermal_exports)
        except (OSError, BadZipFile, KeyError, ValueError, SyntaxError, struct.error, Image.DecompressionBombError) as exc:
            unreadable_count += 1
            issues.append({'durum': 'IS2 okunamadı', 'yol': relative, 'ayrıntı': str(exc).replace(str(root), '')})
            continue
        if duplicate:
            duplicate_count += 1
            issues.append({'durum': 'Seçimde karşılaşılan bire bir kopya', 'yol': relative, 'ayrıntı': duplicate})
            continue
        add_visual_review(record, reviewed)
        if record['digest'] in annotations:
            annotation = annotations[record['digest']]
            record['visual_note'] = annotation.get('note') or record['visual_note']
            record['alignment'] = map_regions(record['visible'], record['thumbnail'], annotation)
        rows.append(record)
        per_stratum[candidate.group, candidate.stratum] += 1
        if record['match'] != 'Excel eşleşti' or record['note']:
            issues.append({'durum': record['match'], 'yol': relative, 'ayrıntı': record['note']})
        if len(rows) >= args.limit:
            break
    if not rows:
        parser.error('Aday IS2 dosyalarında bilinen biçimde okunabilir görüntü bulunamadı.')
    rows.sort(key=lambda r: (r['group'], r['section'], r['panel'], r['date'] or datetime.min, r['source']))
    coverage = [
        {'grup': GROUPS[group], 'tabaka': section, 'klasör': len(panels),
         'aday': sum(len(files) for files in panels.values()), 'seçilen': per_stratum[group, section]}
        for (group, section), panels in sorted(strata.items())
    ]
    for group, label in GROUPS.items():
        if not any(g == group for g, _ in strata):
            coverage.append({'grup': label, 'tabaka': 'Çekim bulunamadı' if group in groups_found else 'Grup klasörü bulunamadı',
                             'klasör': 0, 'aday': 0, 'seçilen': 0})
    coverage.sort(key=lambda r: (r['grup'], r['tabaka']))
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    target = output_dir / f'Termal_Pilot_{stamp}.zip'
    with tempfile.TemporaryDirectory(prefix='.termal_', dir=output_dir) as temp:
        stage = Path(temp)
        pdf = stage / 'Termal_Pilot_Raporu.pdf'
        excel = stage / 'Termal_Pilot_Listesi.xlsx'
        diag = stage / 'Pilot_Kontrol.json'
        make_pdf(pdf, rows)
        make_excel(excel, rows, coverage, issues)
        serial_rows = [{**{k: v for k, v in r.items() if k not in {'thumbnail', 'visible', 'thermal_export'}},
                        'has_thumbnail': bool(r['thumbnail']), 'has_visible': bool(r['visible']),
                        'has_thermal_export': bool(r['thermal_export']), 'pdf_page': i + 1} for i, r in enumerate(rows)]
        run = dict(version=VERSION, seed=args.seed, target_count=args.limit,
                   inventory_count=sum(r['aday'] for r in coverage),
                   attempted=attempted, selected_count=len(rows),
                   selected_unique_panels=len({(r['group'], r['section'], str(Path(r['source']).parent)) for r in rows}),
                   duplicate_candidates_skipped=duplicate_count, invalid_candidates_skipped=unreadable_count,
                   scope='Kapsama odaklı grup ve bölge örneklemi. Oransal prevalans tahmini için tasarlanmadı.',
                   seconds=round(time.monotonic() - start, 2), strata=coverage, captures=serial_rows, issues=issues)
        diag.write_text(json.dumps(run, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
        zip_temp = stage / 'pilot.zip'
        with ZipFile(zip_temp, 'w', compression=ZIP_DEFLATED) as archive:
            for item in (pdf, excel, diag):
                archive.write(item, item.name)
        zip_temp.replace(target)
    print(f'{len(rows)} / {args.limit} benzersiz çekim | {target.stat().st_size / (1024 * 1024):.2f} MB')
    print(target)


if __name__ == '__main__':
    main()
