"""sample_report.py çıktısından (data.json + img/) tek sayfalık HTML örnek rapor üretir.
Kullanım: python tools/render_sample_html.py <out_dir> <model adı>   → <out_dir>/ornek_test_raporu.html"""
import html
import json
import pathlib
import sys

TR = {'mcb': 'Otomat (MCB)', 'rcd': 'Kaçak akım rölesi', 'mccb': 'Kompakt şalter (MCCB)', 'acb': 'Hava devre kesici',
      'contactor': 'Kontaktör', 'mpcb': 'Motor koruma şalteri', 'relay': 'Röle', 'special_relay': 'Özel röle',
      'plc': 'PLC / modül', 'vfd': 'Sürücü', 'psu': 'Güç kaynağı', 'transformer': 'Trafo', 'fuse': 'Sigorta',
      'switch_disconnector': 'Yük ayırıcı', 'terminal_block': 'Klemens', 'busbar': 'Bara', 'capacitor': 'Kondansatör',
      'reactive_relay': 'Reaktif röle', 'fan': 'Fan', 'socket': 'Priz', 'current_transformer': 'Akım trafosu',
      'device_row': 'Cihaz sırası'}
e = html.escape


def main():
    out = pathlib.Path(sys.argv[1]); model = sys.argv[2]
    R = json.loads((out / 'data.json').read_text(encoding='utf-8'))
    tp = sum(r['count']['doğru'] for r in R); fp = sum(r['count']['yanlış'] for r in R); fn = sum(len(r['missed']) for r in R)
    al = sum(r['aligned'] for r in R)
    temp_el = sum(1 for r in R for d in r['dets'] if 'tmax' in d and d['eval'] != 'yok sayılan')
    unk = sum(1 for r in R for s in r['spots'] if s['owner'] is None)
    flagged = sum(1 for r in R if r['notes'])
    P = tp / max(1, tp + fp); Rc = tp / max(1, tp + fn); F1 = 2 * P * Rc / max(1e-9, P + Rc)
    rows, cards = [], []
    mx = max(r['gt'] + r['count']['yanlış'] for r in R) or 1
    for r in R:
        c = r['count']; miss = len(r['missed'])
        tags = ' '.join(t for t, on in (('kural', r['notes'] and any('Sıcak bölge' in n for n in r['notes'])),
                                        ('hizasiz', not r['aligned']), ('kacan', miss >= 4)) if on)
        seg = lambda n, cl: f'<i class="{cl}" style="width:{n / mx * 100:.1f}%"></i>' if n else ''
        rows.append(f'<a class="row" href="#c{r["id"]}" data-t="{tags}"><span class="pn">{e(r["asset"] or r["pano"])}</span>'
                    f'<span class="bar">{seg(c["doğru"], "ok")}{seg(c["yanlış"], "fp")}{seg(miss, "fn")}</span>'
                    f'<span class="num">{c["doğru"]}/{r["gt"]}</span><span class="num t">{r["tmax"]:.0f}°</span>'
                    f'<span class="st">{"" if r["aligned"] else "hizasız"}{" · " if not r["aligned"] and r["notes"] else ""}{"not" if any("Sıcak" in n for n in r["notes"]) else ""}</span></a>')
        trs = []
        for i, d in enumerate(r['dets'], 1):
            if d['eval'] == 'yok sayılan':
                continue
            t = f'{d["tmax"]:.1f}' if 'tmax' in d else '—'
            dt = f'+{d["dt"]:.1f}' if 'dt' in d else '—'
            sev = d.get('sev') or ''
            trs.append(f'<tr><td class="num">{i}</td><td>{e(TR.get(d["cls"], d["cls"]))}</td><td class="num">{d["score"]:.2f}</td>'
                       f'<td><span class="ev {"ok" if d["eval"] == "doğru" else "fp"}">{d["eval"]}</span></td>'
                       f'<td class="num">{t}</td><td class="num">{dt}</td><td>{f"<span class=sev>{sev}</span>" if sev else ""}</td></tr>')
        missed = ', '.join(sorted({TR.get(m["cls"], m["cls"]) for m in r['missed']}))
        spots = ''.join(
            f'<li><b>S{i}</b> {s["tmax"]:.1f} °C <span class="mut">(+{s["dt"]:.1f})</span> → '
            + (f'eleman {s["owner"] + 1}: {e(TR.get(r["dets"][s["owner"]]["cls"], ""))}'
                  + (f' <span class="warn">(komşu eleman {s["alt"] + 1}: {e(TR.get(r["dets"][s["alt"]]["cls"], ""))} de olabilir)</span>'
                     if s.get('alt') is not None else '') if s['owner'] is not None
               else '<span class="warn">eleman belirlenemedi</span>') + '</li>' for i, s in enumerate(r['spots'], 1))
        notes = ''.join(f'<li>{e(n)}</li>' for n in r['notes'])
        align = ('görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareketliyken kaydedilmiş) — yalnız sıcak bölge kuralı'
                 if r.get('align_status') == 'uyumsuz' else (f'hizalandı — {e(r["align_reason"])}' if 'sıcak-cihaz' in r.get('align_reason', '') else f'hizalandı (doğrudan IR eşleşmesi {r["direct"]["score"]:.2f}, önizleme yöntemiyle merkez farkı {r["disagreement"]} px)') if r['aligned']
                 else 'güvenle hizalanamadı — elemanlara sıcaklık atanmadı, yalnız sıcak bölge kuralı')
        cards.append(f'''<section class="card" id="c{r["id"]}" data-t="{tags}">
<header><h3>{e(r["asset"] or r["pano"])}</h3><p>{e(r["file"])} · {e(r["src"])} · kare: en yüksek {r["tmax"]:.1f} °C, medyan {r["tmed"]:.1f} °C{" · <b class=warn>sıcaklık doğrulanmadı</b>" if r["extrap"] else ""}</p>
<p class="{"" if r["aligned"] else "warn"}">{align}</p></header>
<div class="pics"><figure><img loading="lazy" src="img/{r["id"]:02d}_v.jpg" alt="Görünür fotoğraf, model kutuları"><figcaption>Görünür: model kutuları, kesik kırmızı = kaçan</figcaption></figure>
<figure><img loading="lazy" src="img/{r["id"]:02d}_t.jpg" alt="Termal sıcaklık haritası"><figcaption>Termal: elemanlar beyaz, sıcak bölgeler S1…</figcaption></figure></div>
<div class="info"><div class="scroll"><table><thead><tr><th>#</th><th>Eleman</th><th>Güven</th><th>Etikete göre</th><th>Maks °C</th><th>ΔT</th><th>Seviye</th></tr></thead>
<tbody>{"".join(trs) or '<tr><td colspan=7 class=mut>Eleman bulunamadı</td></tr>'}</tbody></table></div>
<div class="side">{f"<p><b>Kaçanlar:</b> {e(missed)}</p>" if missed else "<p class=mut>Etikette olup kaçırılan eleman yok.</p>"}
{f"<p><b>Sıcak bölgeler</b> (medyan +10 °C üstü)</p><ul class=spots>{spots}</ul>" if spots else "<p class=mut>Medyanın 10 °C üstünde sıcak bölge yok.</p>"}
{f"<p><b>Rapor notları</b></p><ul class=notes>{notes}</ul>" if notes else ""}</div></div></section>''')
    page = f'''<title>Örnek Test Raporu</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
/* VOICE work — engineering test report for a colleague
   IDEA a datasheet: cobalt title strip, exact panels, one row per shot like an inspection log
   PICTURE the per-shot result strip (found / wrong / missed) under the finding
   COLOUR white ground, black ink, cobalt #1240e0, green found, orange wrong, coral missed
   TYPE Space Grotesk 600 + Inter
   LAYOUT strip with finding, figure row, shot log; then one panel per shot, images side by side */
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0a0d18);--ink:light-dark(#0b0d12,#e9ecf5);--mut:light-dark(#5b6170,#9aa1b5);--line:light-dark(#dfe3ee,#262c40);--zone:light-dark(#eef2ff,#121833);--co:#1240e0;--ok:light-dark(#1f9d55,#3fd17f);--fp:light-dark(#e07800,#ffa23a);--fn:light-dark(#d63048,#ff6b7d)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip;margin:0}}
.band{{padding-block:clamp(24px,3.5vw,48px);padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}}
.in{{max-width:1240px;margin:0 auto}}
.strip{{background:var(--co);color:#fff;margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + 2.2rem)}}
h1,h2,h3{{font-family:"Space Grotesk",Inter,sans-serif;font-weight:600;letter-spacing:-.02em;line-height:1.08;margin:0}}
h1{{font-size:clamp(32px,4.4vw,48px)}}h2{{font-size:24px;margin-bottom:12px}}h3{{font-size:20px}}
.strip p{{max-width:68ch;margin:.7em 0 0;font-size:17px;color:#dfe6ff}}
.figs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5em,1fr));gap:1px;background:var(--line);border:1px solid var(--line);margin-top:22px}}
.figs div{{background:var(--bg);padding:12px 14px}}.figs b{{display:block;font:600 30px/1.1 "Space Grotesk",sans-serif}}.figs span{{font-size:13px;color:var(--mut)}}
.legend{{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--mut);margin:14px 0 8px}}.legend i{{display:inline-block;width:12px;height:12px;margin-right:5px;vertical-align:-1px}}
.ok{{background:var(--ok)}}.fp{{background:var(--fp)}}.fn{{background:var(--fn)}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 12px}}.chips button{{font:500 14px Inter,sans-serif;padding:8px 14px;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:6px;cursor:pointer;min-height:40px}}
.chips button[aria-pressed=true]{{background:var(--co);border-color:var(--co);color:#fff}}
.log{{border-top:1px solid var(--line);columns:2 520px;column-gap:40px}}
.row{{display:grid;grid-template-columns:8.5em minmax(0,1fr) 3.6em 3em 5.5em;gap:10px;align-items:center;padding:6px 2px;border-bottom:1px solid var(--line);color:inherit;text-decoration:none;font-size:14px;break-inside:avoid}}
.row:hover{{background:var(--zone)}}.pn{{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.bar{{display:flex;height:12px;background:var(--zone)}}.bar i{{display:block;height:100%}}
.num{{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}}.t{{color:var(--mut)}}.st{{font-size:13px;color:var(--fn)}}
.card{{border:1px solid var(--line);margin-top:22px;scroll-margin-top:12px}}
.card header{{background:var(--zone);padding:12px 16px}}.card header p{{margin:4px 0 0;font-size:14px;color:var(--mut)}}
.pics{{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:1px;background:var(--line)}}
figure{{margin:0;background:var(--bg)}}figure img{{display:block;width:100%;height:auto}}figcaption{{font-size:13px;color:var(--mut);padding:6px 10px}}
.info{{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:20px;padding:14px 16px}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}th{{text-align:left;font-weight:600;font-size:13px;color:var(--mut);border-bottom:1px solid var(--line);padding:5px 6px}}td{{padding:5px 6px;border-bottom:1px solid var(--line)}}
.ev{{font-size:13px;padding:1px 7px;border-radius:4px;color:#fff}}.ev.ok{{background:var(--ok)}}.ev.fp{{background:var(--fp)}}
.sev{{font-size:13px;font-weight:600;color:var(--fn)}}.mut{{color:var(--mut)}}.warn{{color:var(--fn)}}
.side p{{margin:0 0 6px;font-size:14px}}.side ul{{margin:0 0 12px;padding-left:18px;font-size:14px}}.notes li{{margin-bottom:4px}}
.prf{{margin:18px 0 4px;display:grid;gap:6px;max-width:720px}}.prf div{{display:grid;grid-template-columns:10.5em minmax(0,1fr) 3em;gap:10px;align-items:center;font-size:14px}}.prf i{{display:block;height:14px;background:var(--co)}}.prf b{{font-variant-numeric:tabular-nums;text-align:right}}
.method{{display:grid;grid-template-columns:repeat(auto-fit,minmax(16em,1fr));gap:20px;font-size:15px}}.method p{{margin:.3em 0 0;color:var(--mut)}}
@media(max-width:760px){{.pics,.info{{grid-template-columns:minmax(0,1fr)}}.row{{grid-template-columns:7em minmax(0,1fr) 3.4em 2.6em}}.st{{display:none}}}}
@media(max-width:600px){{table{{font-size:13px}}th,td{{padding:5px 3px}}}}
</style>
<div class="band strip"><div class="in">
<h1>Model {tp} elemanı doğru buldu, {fp} yanlış, {fn} kaçırdı</h1>
<p>En iyi model ({e(model)}), etiketli {len(R)} test çekiminde ({e(', '.join(sorted({r['src'] for r in R})))}) uçtan uca çalıştırıldı: IS2'den görünür ve termal görüntü, piksel sıcaklığı, kamera etiketi ve eleman tespiti. {al} çekimde elemanlara sıcaklık atandı. Kalan {len(R) - al} çekimde ve tanınamayan sıcak bölgelerde statik sıcaklık kuralı not düştü.</p>
</div></div>
<div class="band"><div class="in">
<div class="figs">
<div><b>{tp / (tp + fp):.0%}</b><span>isabet: bulunanların doğru olanı</span></div>
<div><b>{tp / (tp + fn):.0%}</b><span>bulma oranı: etiketlerden bulunan</span></div>
<div><b>{al}/{len(R)}</b><span>görünür↔termal hizalanan çekim</span></div>
<div><b>{temp_el}</b><span>sıcaklığı okunan eleman</span></div>
<div><b>{unk}</b><span>elemanı belirlenemeyen sıcak bölge</span></div>
<div><b>{flagged}</b><span>rapor notu düşülen çekim</span></div>
</div>
<div class="prf">{"".join(f'<div><span>{n}</span><i style="width:{v * 100:.1f}%"></i><b>{v:.2f}</b></div>' for n, v in (("Precision (isabet)", P), ("Recall (bulma)", Rc), ("F1", F1)))}</div>
<div class="legend"><span><i class="ok"></i>doğru bulundu</span><span><i class="fp"></i>yanlış (etikette yok)</span><span><i class="fn"></i>kaçırıldı</span><span>sayı: doğru/etiket · °: kare maks.</span></div>
<div class="chips" role="group" aria-label="Süz"><button id="f-all" aria-pressed="true" data-f="">Tümü</button><button id="f-kural" aria-pressed="false" data-f="kural">Kural notu olanlar</button><button id="f-hiza" aria-pressed="false" data-f="hizasiz">Hizalanamayanlar</button><button id="f-kacan" aria-pressed="false" data-f="kacan">4+ kaçan</button></div>
<div class="log">{"".join(rows)}</div>
</div></div>
<div class="band" style="padding-top:0"><div class="in">
<h2>Nasıl okunur</h2>
<div class="method">
<div><b>Eleman ve doğruluk</b><p>Kutular modelin tahmini (güven ≥ 0,35). Etiketle aynı sınıf ve %50 örtüşme varsa “doğru” sayılır. Gri kutular, etiketçinin belirsiz bıraktığı bölgelere düşer ve sayılmaz.</p></div>
<div><b>Sıcaklık</b><p>IS2 içindeki ham veriden piksel başına °C okunur (doğrulama: ort. 0,2 °C hata). Elemanın sıcaklığı, kutusunun termal karedeki karşılığındaki en yüksek değerdir. ΔT, karenin medyanına göredir.</p></div>
<div><b>Hizalama</b><p>Önce kameranın ekran görüntüsüyle, sonra doğrudan IR sıcaklık kenarlarıyla eşlenir. El kamerası paralaksı 50–80 piksellik kaymalar yapabiliyor. Güvenilmeyen çekimde elemana sıcaklık yazılmaz.</p></div>
<div><b>Statik kural (taslak)</b><p>Kare medyanının 10 °C üstündeki her sıcak bölge işaretlenir. Bir elemana düşmüyorsa “eleman belirlenemedi, yerinde bakılmalı” notu yazılır. Seviye eşikleri taslaktır: +10 izle, +20 öncelikli, +40 acil.</p></div>
</div>
{"".join(cards)}
<p class="mut" style="margin-top:24px;font-size:13px">Test seti modelin eğitiminde kullanılmadı. Kamera etiketi (Kimlik) IS2 içindeki QR kayıtlı varlık numarasından okunur. Seviye eşikleri onaylanmış bir bakım standardı değildir.</p>
</div></div>
<script>{{
const bs=[...document.querySelectorAll('.chips button')];
const items=[...document.querySelectorAll('.row,.card')];
bs.forEach(b=>b.addEventListener('click',()=>{{bs.forEach(x=>x.setAttribute('aria-pressed',x===b));const f=b.dataset.f;items.forEach(el=>{{el.hidden=!!f&&!(el.dataset.t||'').split(' ').includes(f)}})}}));
}}</script>
'''
    (out / 'ornek_test_raporu.html').write_text(page, encoding='utf-8')
    print(len(page), 'bayt')


if __name__ == '__main__':
    main()
