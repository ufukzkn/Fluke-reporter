# Yardımcı etiketleme oturumu için talimat (02.12.2026)

Bu dosyayı okuyan ikinci bir Claude Code oturumusun. Görevin **yalnızca etiketleme**: model ön-etiketlerini fotoğrafa bakarak tek tek düzeltmek. Kod, eğitim, rapor ya da yöntem değiştirme yok. Ana oturumun kurduğu araçlara ve kurallara harfiyen uy, yeni yöntem icat etme.

Önce `CLAUDE.md`'yi oku. Sonra bu dosyanın tamamını oku. `docs/etiketleme.md`'nin "Sınıf rehberi" bölümüne de bak.

## Nerede kaldık

| Parti | Dosya | Durum |
|---|---|---|
| train-v1 … v4 | `labels/train-v{1..4}/split_labels.json` | bitti (grup satırları tek tek bölündü) |
| train-v5 | `labels/train-v5/claude_labels.json` | bitti (98 done / 16 skip) |
| train-v6 | `labels/train-v6/claude_labels.json` | bitti (59 done / 1 skip) |
| train-v7 | `labels/train-v7/claude_labels.json` | bitti (143 done / 7 skip) |

**İlerleme kaydı:** etiket dosyasının kendisi. `status` alanı `pending` / `done` / `skip` olarak tutulur. Kalanları görmek için:

```
.venv-ml/Scripts/python.exe -X utf8 -c "import json;d=json.load(open('labels/train-v7/claude_labels.json',encoding='utf-8'));p=[k for k,v in d.items() if v['status']=='pending'];print(len(p),'bekliyor; ilk:',p[:4])"
```

Her 10–20 görüntüde bir commit at. Böylece oturum kesilirse kalan yer kaybolmaz.

**Kalan veri:**
- Arşivde etiketlenmemiş yaklaşık 1.380 çekim var.
- Çoğu bulanık ya da etiketli panoların ikinci çekimi. Örnekleme oranına göre kullanılabilir net olanlar ancak 300–400 kadar.
- train-v7 bitince sıradaki partiyi `tools/select_extra.py` ile üret (aşağıda).

## Akış (bir görüntü)

Komutları repo klasöründe (`Fluke-reporter`) Bash ile çalıştır. `S` senin scratchpad klasörün olsun.

1. **Çiz:** `.venv-ml/Scripts/python.exe -X utf8 tools/render_labels.py labels/train-v7/claude_labels.json prelabels/train-v7/images 012_ $S/012.jpg`
   - Görüntüyü Read ile aç. Kutular numaralı: yeşil kesin, gri belirsiz.
   - Koordinat gerekiyorsa kutu listesini yazdır. Yakın kesit ve ızgara için: `tools/grid_crop.py <img> x0,y0,x1,y1 out.jpg 20 <labels>`. Koordinatlar orijinal 1280×960 pikseldir.
2. **Düzelt:** `tools/edit_labels.py`'ye stdin'den JSON ver. Numaralar mevcut sıraya göredir, işlem sırası `set` → `del` → `add`:
   ```
   echo '{"012_":{"status":"done","note":"Claude kontrol etti","set":{"3":{"cls":"mpcb"},"5":{"uncertain":true}},"del":[7],"add":[{"cls":"relay","xyxy":[700,400,740,500]}]}}' | .venv-ml/Scripts/python.exe -X utf8 tools/edit_labels.py labels/train-v7/claude_labels.json
   ```
   - Ön-etiket doğruysa: `{"012_":{"status":"done","note":"Claude kontrol etti (ön-etiket doğru)"}}`
   - Kullanılamıyorsa: `{"012_":{"status":"skip","note":"Claude: bulanık"}}`
3. Hızlanmak için iki görüntüyü aynı anda çiz ve aç.

## Kurallar (öğrenilmiş dersler dahil)

- **Sınıf listesi (21 + `device_row` + `unknown`):**
  `mcb rcd mccb acb contactor mpcb relay special_relay plc vfd psu transformer fuse switch_disconnector terminal_block busbar capacitor reactive_relay fan socket current_transformer`
- **Bir kutu = bir cihaz.** Bir kutuda birden fazla cihaz varsa iki yol var:
  - Ayırabiliyorsan tek tek kutula.
  - Ayıramıyorsan (uzak çekim, bitişik otomat sırası) bütün sırayı tek kutu yap ve `cls: device_row` ver.
  - Eşit bölme yapma; kutular cihazlar arasına kayıyor.
- **Emin değilsen** `uncertain: true` ver. Bu kutu eğitimde gri maskelenir: ne doğru ne yanlış sayılır. Yanlış ve kesin bir etiket, eksik etiketten çok daha zararlıdır.
- **Sık yapılan hatalar:**
  - **Kırmızı/siyah düğmeli** Schneider GV2ME/GV2P ve Siemens 3RV, `mpcb` (motor koruma şalteri) olur. `rcd` değildir. Modelin en sık hatası buydu.
  - `rcd`, test butonlu (T) kaçak akım rölesidir. Genelde 2/4 kutuplu ve beyazdır.
  - Kapı arkasındaki buton ve lamba kontak blokları sınıf dışıdır. `unknown` + `uncertain` ver ya da sil. Sigorta, kontaktör ya da priz değildir.
  - Röle soketi sıraları (tak-çıkar röleler) `relay` olur. Klemens değildir.
  - **Röle kutusu kapsamı:** her röle için gövde + altındaki soket, kablolar ve vida başları hariç. Mevcut etiketlerde yükseklik/genişlik medyanı yaklaşık 1,6–1,7. Kutuyu tutarlı çiz; dikey olarak kablo bölgesine taşırma (Astra kör pilotunda 10 rölenin 9'u yalnız kapsam farkı yüzünden eşleşmedi).
  - DIN raylı ince güç kaynağı (LED'li) `psu` olur. Röle değildir.
  - Legrand tipi dağıtım blokları `terminal_block` olur. Bara değildir.
  - Kapak ızgarası ve panjurlar fan değildir.
  - Çekmeceli hava devre kesici `acb` olur. Sürücü değildir.
  - Model aynı cihaza iki farklı sınıfla iki kutu koyabiliyor. Yanlış olanı sil.
- **Kutusuz `done` kalabilecek kareler:** kapalı kapak ya da eleman olmayan pano. Bunlar negatif örnektir.
- **`skip`:** bulanık, çok karanlık ya da pano olmayan kare.
- **Çok karanlık ama bir kısmı seçilen kare:** seçilenleri kutula, gerisine `unknown` + `uncertain` büyük kutu ver.
- **Kaynaklar salt okunur.** `../2026 KAYITLARI` içindeki IS2 ve Excel dosyalarına asla yazma.
- **Test panolarından görüntü etiketleme.** `select_extra.py` bunları zaten dışarıda tutar.

## Parti bitince

1. `git add labels/train-v7`. `prelabels/` klasörünün tamamı (görüntüler ve manifest) git dışıdır ve yalnız bu bilgisayarda durur.
2. Commit iletisi açıklayıcı olsun ve sonunda `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` satırı bulunsun.
3. `git push origin claude/devir-notu`. Kullanıcı bu dala push'u onayladı. Başka dala push etme.
4. **Sonraki parti:**
   ```
   .venv-ml/Scripts/python.exe -X utf8 tools/select_extra.py "../2026 KAYITLARI" --out prelabels/train-v8 --n 150 --seed 20261208
   .venv-ml/Scripts/python.exe -X utf8 tools/prelabel_pending.py labels/train-v8/claude_labels.json prelabels/train-v8/images models/runs/A_v6_train/weights/best.pt 0.3
   ```
   A_v9 A_v6'yı geçemedi (0,673 < 0,743), ön-etikette A_v6 kullanılmaya devam.
5. Eğitim başlatma. Ana oturum ya da kullanıcı yapar. `tools/build_v5.py` yeni partileri (v6 ve sonrası) kendisi ekler.
6. Bu dosyadaki tabloyu güncelle ve en alta kısa bir kayıt ekle: tarih, parti, kaç done/skip, gözlem.

## Oturum kayıtları
- 02.12.2026 (ana oturum): train-v7 seçildi. 150 görüntü: 8'i yeni pano, 142'si etiketli panoların başka çekimi. A_v6 ile ön-etiketlendi, etiketleme başlamadı.
- 02.12.2026 (yardımcı oturum): train-v7 bitti, 143 done / 7 skip (007, 099 vb. bulanık/karanlık: 007, 017, 071, 099, 115, 116, 136). Gözlemler: A_v6 aynı cihaza sık sık çift kutu koyuyor (mcb/mpcb, mcb/contactor, özellikle kompanzasyon kontaktörleri); kutu tipi kondansatörü vfd, kapak panjurlarını fan, sinyal lambalarını socket, sayaçları fuse/psu, tepe lambasını busbar diyor. Yoğun mcb/röle sıralarında eşit bölünmüş kutular üretiyor; bunlar device_row (belirsiz) ile değiştirildi. Masterpact/3WL/3WT acb yapıldı; Compact NS, 3VL, Tmax mccb. Kapak deliğinden görünen mccb önleri ve kapaktaki döner şalterler belirsiz işaretlendi. Kompanzasyon reaktörleri transformer (belirsiz) olarak etiketlendi.
