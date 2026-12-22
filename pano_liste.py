"""Pano listesi Excel'lerinin sayfa görünümü (22.12.2026): satırlar Excel'deki sırasıyla ve yanlarındaki karekod resmiyle.

Karekodlar Excel'in RESİM işleviyle konmuş (hücre içi resim); openpyxl bunları okumuyor, dosyanın içinden bağlanır:
hücre vm → metadata.xml → rdrichvalue.xml → rdRichValueWebImage.xml → xl/media. Excel yalnız okunur.
"""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree as ET

from openpyxl import load_workbook

import termal_pilot as tp

_R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def _ad(e):
    return e.tag.rsplit('}', 1)[-1]


def _hepsi(kok, ad):
    return [e for e in kok.iter() if _ad(e) == ad]


def _baglar(z, dosya):
    """{rId: hedef} (iç hedefler zip yolu, dış hedefler olduğu gibi)."""
    d, f = posixpath.split(dosya)
    try:
        kok = ET.fromstring(z.read(f'{d}/_rels/{f}.rels'))
    except KeyError:
        return {}
    return {e.get('Id'): e.get('Target') if e.get('TargetMode') == 'External' or '://' in e.get('Target') else
            posixpath.normpath(posixpath.join(d, e.get('Target'))).lstrip('/') for e in kok}


def karekodlar(veri):
    """{sayfa adı: {satır no: (resim, karekodun içeriği)}}. Excel'de hücre içi resim yoksa boş."""
    z = zipfile.ZipFile(io.BytesIO(veri)); R = 'xl/richData/'
    if R + 'rdRichValueWebImage.xml' not in z.namelist():
        return {}
    b = _baglar(z, R + 'rdRichValueWebImage.xml'); resim = []
    for e in _hepsi(ET.fromstring(z.read(R + 'rdRichValueWebImage.xml')), 'webImageSrd'):
        c = {_ad(x): b.get(x.get(_R + 'id') or x.get(_R + 'embed')) for x in e}
        resim.append((c.get('blip'), (parse_qs(urlparse(c.get('address') or '').query).get('data') or [''])[0]))
    tur = [[k.get('n') for k in s] for s in ET.fromstring(z.read(R + 'rdrichvaluestructure.xml'))]
    deger = [dict(zip(tur[int(e.get('s'))], [v.text for v in e])) for e in ET.fromstring(z.read(R + 'rdrichvalue.xml'))]
    m = ET.fromstring(z.read('xl/metadata.xml'))
    ileri = [int(e.get('i')) for e in _hepsi(m, 'rvb')]
    vm = [int(e.get('v')) for x in _hepsi(m, 'valueMetadata') for e in _hepsi(x, 'rc')]
    kb = _baglar(z, 'xl/workbook.xml'); out = {}
    for s in _hepsi(ET.fromstring(z.read('xl/workbook.xml')), 'sheet'):
        o = out[s.get('name')] = {}
        for c in _hepsi(ET.fromstring(z.read(kb[s.get(_R + 'id')])), 'c'):
            if c.get('vm'):
                try:
                    yol, icerik = resim[int(deger[ileri[vm[int(c.get('vm')) - 1]]]['WebImageIdentifier'])]
                    o[int(re.sub('[^0-9]', '', c.get('r')))] = (z.read(yol), icerik)
                except (KeyError, IndexError, TypeError, ValueError):   # Excel'de resmi inmemiş / hata veren hücre
                    pass
    return out


def oku(dosya):
    """(satırlar, kullanılmayan sayfa sayısı). Satır: {no, ad, kod (Excel'de yazdığı gibi), qr (bayt ya da None), qr_kod}."""
    veri = dosya.read_bytes(); ad = tp.token(dosya.stem)
    try:
        q = karekodlar(veri)
    except (KeyError, ET.ParseError, ValueError):   # liste karekodsuz da gösterilir
        q = {}
    w = load_workbook(io.BytesIO(veri), read_only=True, data_only=True); out, diger = [], 0
    try:
        for s in w:
            if not tp.liste_sayfasi(ad, s.title):
                diger += 1; continue
            it = enumerate(s.values, 1); son = [0]

            def satirlar():
                for n, r in it:
                    son[0] = n; yield r
            g = satirlar(); sutun = tp.liste_basligi(g)
            if not sutun:
                continue
            for r in g:
                kod, pano = (' '.join(str(r[i] or '').split()) if i < len(r) else '' for i in sutun)
                if kod or pano:
                    b, icerik = q.get(s.title, {}).get(son[0], (None, ''))
                    out.append({'no': son[0], 'ad': pano, 'kod': kod, 'qr': b, 'qr_kod': icerik})
    finally:
        w.close()
    return out, diger
