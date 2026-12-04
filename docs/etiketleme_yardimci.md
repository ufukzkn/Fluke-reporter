# Etiketleme yardımcısı: tek ve güncel talimat (02.12.2026)

Kullanıcı "docs'u oku, etiketlemeye yardım edeceksin" dediyse bu dosya senin içindir. Başka bir hesaptan açılmış ikinci bir Claude Code oturumu olabilirsin.

**Görevin yalnızca etiketleme:** model ön-etiketlerini fotoğrafa bakarak tek tek düzeltmek. Kod, eğitim, rapor ya da yöntem değiştirmek yok. Ana oturumun kurduğu araçlara ve kurallara harfiyen uy, yeni yöntem icat etme.

> `docs/devir_yardimci_oturum.md` ve `docs/devam_promptu.md` **eskidir**. Oradaki `group: true`, `rv.py` ve `lab_patch.py` akışını kullanma.

Kullanıcıyla Türkçe konuş. Kullanıcı pano cihazlarını iyi tanımıyor, karar sende. Emin değilsen `uncertain` ver; tahminini kesinmiş gibi yazma.

## 0. Başlarken (her oturumda)

1. `CLAUDE.md` dosyasını oku, sonra bu dosyanın tamamını oku.
2. Komutları repo klasöründe (`Fluke-reporter`) Bash ile çalıştır. Python her zaman `.venv-ml/Scripts/python.exe -X utf8` ile çalışır. Aşağıda kısaca `PY` yazıldı.
3. **Ortamı kontrol et.**
   - `prelabels/` klasörü git dışındadır ve yalnız kullanıcının bu bilgisayarında durur.
   - `prelabels/train-vN/images` yoksa görüntüler yoktur. Etiketlemeye başlama, kullanıcıya söyle.
4. **Durumu gör.** Bu komut hangi partide kaç görüntünün beklediğini yazar:
   ```
   PY -c "import json,glob,collections;[print(f, dict(collections.Counter(v['status'] for v in json.load(open(f,encoding='utf-8')).values()))) for f in sorted(glob.glob('labels/train-v*/claude_labels.json'))]"
   ```
   - `pending` görüntüsü olan en küçük numaralı partiden devam et.
   - Hiç `pending` kalmadıysa yeni parti üret (bkz. 4. bölüm).
5. `git pull` gerekmez; aynı klasörde ana oturumla birlikte çalışıyorsunuz. Commit'e yalnız kendi etiket dosyanı ekle (bkz. 5. bölüm).

## 1. Akış (bir görüntü)

`S` senin scratchpad klasörün olsun. Görüntü adları `NNN_<pano>_IR_xxxxx.jpg` biçimindedir. Komutlarda önek olarak `NNN_` yeterlidir. Aynı numara iki görüntüde varsa önek pano adını da içermelidir.

1. **Çiz:**
   ```
   PY tools/render_labels.py labels/train-v8/claude_labels.json prelabels/train-v8/images 012_ $S/012.jpg
   ```
   - Çıktıyı Read ile aç. Kutular numaralı: yeşil kesin, gri belirsiz.
   - Yakın kesit ve koordinat ızgarası için:
     ```
     PY tools/grid_crop.py <img> x0,y0,x1,y1 out.jpg 20 <labels>
     ```
   - Koordinatlar orijinal 1280×960 pikseldir.
   - Hızlanmak için iki görüntüyü aynı anda çiz ve aç.
2. **Düzelt:** `tools/edit_labels.py` aracına stdin'den JSON ver.
   - Numaralar mevcut sıraya göredir, 1'den başlar.
   - İşlem sırası `set` → `del` → `add`.
   - Araç her yazmadan önce `.bak` yedeği alır.
   ```
   echo '{"012_":{"status":"done","note":"Claude kontrol etti","set":{"3":{"cls":"mpcb"},"5":{"uncertain":true}},"del":[7],"add":[{"cls":"relay","xyxy":[700,400,740,500]}]}}' | PY tools/edit_labels.py labels/train-v8/claude_labels.json
   ```
   - Ön-etiket doğruysa: `{"012_":{"status":"done","note":"Claude kontrol etti (ön-etiket doğru)"}}`
   - Kullanılamıyorsa: `{"012_":{"status":"skip","note":"Claude: bulanık"}}`
3. **Kaydet:** 15–20 görüntüde bir commit at ve push et (bkz. 5. bölüm). Oturum kesilirse ilerleme kaybolmaz, çünkü kayıt etiket dosyasındaki `status` alanının kendisidir.

## 2. Kurallar

**Sınıflar.** Tekil cihaz sınıfları:
`mcb rcd mccb acb contactor mpcb relay special_relay plc vfd psu transformer fuse switch_disconnector terminal_block busbar capacitor reactive_relay fan socket current_transformer`

Bunlara ek olarak `unknown` ve sıra sınıfları vardır (aşağıda).

**Bir kutu = bir cihaz.** Ayırabiliyorsan cihazları tek tek kutula. Eşit bölme yapma; kutular cihazların arasına kayar ve modeli bozar.

**Sıra sınıfları (02.12.2026 kararı).** Aynı türden bitişik cihazlar tek tek ayrılamıyorsa (uzak çekim, sık dizilmiş sıra) bütün sırayı tek kutu yap ve türünü ver:

| Sıra sınıfı | Ne zaman |
|---|---|
| `mcb_row` | bitişik otomat (sigorta) sırası |
| `rcd_row` | bitişik kaçak akım rölesi sırası |
| `mpcb_row` | bitişik motor koruma şalteri sırası |
| `contactor_row` | bitişik kontaktör sırası |
| `relay_row` | bitişik röle/soket sırası |
| `fuse_row` | bitişik sigorta tabanı/buşonlu sigorta sırası |
| `capacitor_row` | bitişik, tek tek ayrılamayan kondansatör grubu |
| `device_row` | türleri karışık ya da türü seçilemeyen sıra |

- Sıra kutuları **kesin** verilir. `uncertain` yalnız sıranın sınırından emin değilsen kullanılır.
- Sıranın türü belli ama 1–2 eleman farklıysa yine o türün sırasını ver.
- Kabaca yarı yarıya karışıksa `device_row` ver.
- Sıra ile tekil sınır kuralı: kutuları tek tek ayırabiliyorsan tekil kutula, ayıramıyorsan sıra kutusu kullan. Aynı sırada ikisini karıştırma.
- `terminal_block` zaten sıra düzeyinde bir sınıftır: bir klemens dizisi = bir kutu.
- **PLC:** CPU ile yanındaki giriş/çıkış modülleri birlikte **tek bir `plc` kutusudur**.

**Emin değilsen `uncertain: true` ver.** Belirsiz kutu eğitimde gri maskelenir; ne doğru ne yanlış sayılır. Kesin ama yanlış bir etiket, eksik etiketten çok daha zararlıdır.

**Görünen her cihaz kutu alır.** `done` bir karede görünen cihaz ya doğru sınıfla ya da `uncertain` (gerekirse `unknown` + `uncertain`) bir kutuyla etiketlenir. Etiketsiz cihaz eğitime "bu arka plan" diye öğretilir. "Etiketlenmedi" notuyla `done` yapılmaz. Görülmeyen ya da seçilemeyen cihazda `conf: "low"` yetmez; eğitimde yalnız `uncertain` maskelenir. Pleksi/şeffaf kapaklı üniteler (NH tabanı) `fuse` + `uncertain` alır.

**Kutu kapsamı:**
- **Röle:** gövde + altındaki soket; kablolar ve vida başları hariç. Mevcut etiketlerde yükseklik/genişlik medyanı yaklaşık 1,6–1,7. Kutuyu kablo bölgesine taşırma.
- Diğer cihazlar: cihazın görünen gövdesi; kablolar hariç.

**Sık yapılan hatalar:**
- Kırmızı/siyah düğmeli Schneider GV2ME/GV2P ve Siemens 3RV `mpcb` olur, `rcd` değil. Modelin en sık hatası buydu.
- `rcd` test butonlu (T) kaçak akım rölesidir; genelde 2 ya da 4 kutuplu ve beyazdır.
- Kapı arkasındaki buton ve lamba kontak blokları sınıf dışıdır: `unknown` + `uncertain` ver ya da sil. Sigorta, kontaktör ya da priz değildir.
- Röle soketi sıraları `relay` (ya da `relay_row`) olur, klemens değildir.
- DIN raylı ince güç kaynağı (LED'li) `psu` olur, röle değildir.
- Legrand tipi dağıtım blokları `terminal_block` olur, bara değildir.
- Kapak ızgarası ve panjurlar fan değildir.
- Çekmeceli hava devre kesici (Masterpact, 3WL, 3WT) `acb` olur. Compact NS, 3VL ve Tmax `mccb` olur.
- **Sigortalı yük ayırıcı = `fuse`** (eleman_envanteri §15): NH bıçaklı sigorta taşıyıcılı ayırıcılar (Siemens 3NP, ABB XLP/SlimLine, Hager, pleksi kapaklı NH tabanları), kompanzasyon kademe sigortaları dahil. `switch_disconnector` YALNIZ sigortasız, büyük döner kollu (0-1) yük ayırıcıdır. (03.12.2026: train-v8–v11'de bunlar yanlışlıkla `switch_disconnector` yapılmıştı; test setiyle çeliştiği için A_v11'de sigorta recall'u 0,91 → 0,00 oldu.)
- Kutu tipi kondansatör vfd değildir. Sayaçlar fuse ya da psu değildir. Sinyal lambası priz değildir.
- Model aynı cihaza farklı sınıflarla iki kutu koyabiliyor; yanlış olanı sil.

**Skip ve negatif örnekler:**
- Kutusuz `done`: kapalı kapak ya da eleman olmayan pano. Bunlar negatif örnektir, değerlidir.
- `skip`: bulanık, çok karanlık ya da pano olmayan kare.
- Çok karanlık ama bir kısmı seçilen kare: seçilenleri kutula, geri kalanına büyük bir `unknown` + `uncertain` kutu ver.

**Değişmez kurallar:**
- `../2026 KAYITLARI` içindeki IS2 ve Excel dosyaları salt okunurdur; asla yazma.
- Test panolarından görüntü etiketleme. `select_extra.py` bunları zaten dışarıda tutar (test-v1, test-v2 ve `labels/test-v3/manifest.json`).
- `labels/test-v*` dosyalarına dokunma.
- `.env` dosyasını asla commit etme.

## 3. Ön-etiket modeli

Ön-etiket için ağırlıkların en iyisini kullan. Hangisinin en iyi olduğunu `docs/devir_notu.md` dosyasının sonu ve `models/train_v*.log` gösterir. 02.12.2026 itibarıyla en iyi model `models/runs/A_v6_train/weights/best.pt`.

`models/train_v10.log` içinde A_v10 test-v3'te iyi sonuç verdiyse (ana oturum devir notuna yazar) `models/runs/A_v10/weights/best.pt` kullan.

## 4. Yeni parti üretmek (pending kalmadıysa)

N = son partinin numarası + 1. Tohum olarak her parti için farklı bir sayı kullan.
```
PY tools/select_extra.py "../2026 KAYITLARI" --out prelabels/train-vN --n 150 --seed 2026120N
PY tools/prelabel_pending.py labels/train-vN/claude_labels.json prelabels/train-vN/images <ağırlık> 0.3
```
- `select_extra` önce hiç etiketlenmemiş panoları, sonra etiketli panoların kullanılmamış başka çekimlerini seçer. Net olmayan ve karanlık kareleri eler.
- Kalan net kare 150'den azsa daha az görüntü seçer, bu normaldir.
- 0 görüntü seçerse arşiv tükenmiştir. Kullanıcıya bunu bildir.
- **Arşiv sonu partileri (03.12.2026):** normal eşiklerle aday kalmayınca v46 (hafif bulanık, Laplace 25–60, 109 kare) ve v47 (karanlık/çok bulanık, 251 kare) gevşek eşiklerle seçildi (`--min-sharp/--min-bright/--per-pano/--view`). Ön-etiket A_v12. Bu partilerde çizimi `prelabels/train-vN/view` (ışığı açılmış kopya) ile yap; eğitim yine `images` altındaki özgün kareyi kullanır, koordinatlar aynıdır. Seçilebilen cihazı kutula, seçilemeyen bölgeye `unknown` + `uncertain` ver; hiçbir şey seçilemiyorsa `skip`. Bulanık karede tahmine dayalı sınıf verme: sınıf kesin değilse `uncertain`.
- Eğitim başlatma; bunu ana oturum ya da kullanıcı yapar. `tools/build_v5.py` yeni partileri (v6 ve sonrası) kendisi ekler.

## 5. Kayıt, commit ve rapor

- **Commit:**
  - `git add labels/train-vN` (yalnız kendi partin; asla `git add -A`).
  - İleti açıklayıcı olsun ve son satırı `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` olsun.
  - `git push origin claude/devir-notu`. Kullanıcı bu dala push'u onayladı; başka dala push etme.
  - `index.lock` hatası alırsan birkaç saniye bekleyip tekrar dene; başka bir oturum commit ediyor olabilir.
- **Parti bitince:** aşağıdaki tabloyu güncelle ve "Oturum kayıtları"na bir satır ekle. Bu dosyayı da commit et.
- **Kullanıcıya son rapor** şu biçimde olsun:
  1. Hangi parti, kaç `done` / `skip`, kaç görüntü hâlâ bekliyor.
  2. Sınıf sayıları (yeni eklenen kutular): `PY -c "import json,collections;d=json.load(open('labels/train-vN/claude_labels.json',encoding='utf-8'));print(collections.Counter(b['cls'] for v in d.values() if v['status']=='done' for b in v['boxes']))"`
  3. Modelin bu partide en sık yaptığı hatalar (ana oturum bunları sonraki eğitimde kullanır).
  4. Emin olamadığın, kullanıcının ya da ana oturumun bakması gereken görüntüler (önek listesi).
  5. Commit hash'leri.

## Parti tablosu

| Parti | Dosya | Durum |
|---|---|---|
| train-v1 … v4 | `labels/train-v{1..4}/split_labels.json` | bitti (eğitim bu dosyaları kullanır) |
| train-v5 | `labels/train-v5/claude_labels.json` | bitti (98 done / 16 skip) |
| train-v6 | `labels/train-v6/claude_labels.json` | bitti (59 done / 1 skip) |
| train-v7 | `labels/train-v7/claude_labels.json` | bitti (143 done / 7 skip) |
| train-v8 | `labels/train-v8/claude_labels.json` | bitti (144 done / 6 skip) |
| train-v9 | `labels/train-v9/claude_labels.json` | bitti (143 done / 7 skip) |
| train-v10 | `labels/train-v10/claude_labels.json` | bitti (135 done / 11 skip) |
| train-v11 | `labels/train-v11/claude_labels.json` | bitti (76 done / 5 skip) |
| train-v12 | `labels/train-v12/claude_labels.json` | bitti (48 done / 4 skip) |
| train-v13 | `labels/train-v13/claude_labels.json` | bitti (36 done / 2 skip) |
| train-v14 | `labels/train-v14/claude_labels.json` | bitti (26 done / 1 skip) |
| train-v15 | `labels/train-v15/claude_labels.json` | bitti (16 done / 2 skip) |
| train-v16 | `labels/train-v16/claude_labels.json` | bitti (13 done / 1 skip) |
| train-v17 | `labels/train-v17/claude_labels.json` | bitti (8 done / 1 skip) |
| train-v18 | `labels/train-v18/claude_labels.json` | bitti (6 done / 1 skip) |
| train-v19 | `labels/train-v19/claude_labels.json` | bitti (6 done / 0 skip) |
| train-v20 | `labels/train-v20/claude_labels.json` | bitti (5 done / 0 skip) |
| train-v21 | `labels/train-v21/claude_labels.json` | bitti (5 done / 0 skip) |
| train-v22 | `labels/train-v22/claude_labels.json` | bitti (5 done / 0 skip) |
| train-v23 | `labels/train-v23/claude_labels.json` | bitti (5 done / 0 skip) |
| train-v24 | `labels/train-v24/claude_labels.json` | bitti (4 done / 0 skip) |
| train-v25 | `labels/train-v25/claude_labels.json` | bitti (4 done / 0 skip) |
| train-v26 | `labels/train-v26/claude_labels.json` | bitti (4 done / 0 skip) |
| train-v27 | `labels/train-v27/claude_labels.json` | bitti (4 done / 0 skip) |
| train-v28 | `labels/train-v28/claude_labels.json` | bitti (4 done / 0 skip) |
| train-v29 | `labels/train-v29/claude_labels.json` | bitti (3 done / 0 skip) |
| train-v30 | `labels/train-v30/claude_labels.json` | bitti (3 done / 0 skip) |
| train-v31 | `labels/train-v31/claude_labels.json` | bitti (3 done / 0 skip) |
| train-v32 | `labels/train-v32/claude_labels.json` | bitti (2 done / 1 skip) |
| train-v33 | `labels/train-v33/claude_labels.json` | bitti (3 done / 0 skip) |
| train-v34 | `labels/train-v34/claude_labels.json` | bitti (3 done / 0 skip) |
| train-v35 | `labels/train-v35/claude_labels.json` | bitti (3 done / 0 skip) |
| train-v36 | `labels/train-v36/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v37 | `labels/train-v37/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v38 | `labels/train-v38/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v39 | `labels/train-v39/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v40 | `labels/train-v40/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v41 | `labels/train-v41/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v42 | `labels/train-v42/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v43 | `labels/train-v43/claude_labels.json` | bitti (2 done / 0 skip) |
| train-v44 | `labels/train-v44/claude_labels.json` | bitti (1 done / 0 skip) |
| train-v45 | `labels/train-v45/claude_labels.json` | bitti (1 done / 0 skip) |
| train-v46 | `labels/train-v46/claude_labels.json` | bitti (91 done / 18 skip; hafif bulanık, A_v12) |
| train-v47 | `labels/train-v47/claude_labels.json` | bitti (138 done / 113 skip; karanlık/çok bulanık, A_v12) |

**Kalan veri (02.12.2026):**
- Arşivde etiketlenmemiş yaklaşık 1.235 çekim var. Çoğu bulanık, karanlık ya da etiketli panoların ikinci çekimi.
- Net olanlar tahminen 150–250 kadar; bu da 1–2 parti eder.

## Oturum kayıtları

- **02.12.2026, ana oturum:**
  - train-v7 seçildi: 150 görüntü; 8'i yeni pano, 142'si etiketli panoların başka çekimi.
  - A_v6 ile ön-etiketlendi.
- **02.12.2026, yardımcı oturum:** train-v7 bitti, 143 done / 7 skip.
  - Atlananlar bulanık ya da karanlık kareler: 007, 017, 071, 099, 115, 116, 136.
  - A_v6 aynı cihaza sık sık çift kutu koyuyor: mcb/mpcb, mcb/contactor; özellikle kompanzasyon kontaktörlerinde.
  - Model kutu tipi kondansatörü vfd, kapak panjurlarını fan, sinyal lambalarını socket, sayaçları fuse ya da psu, tepe lambasını busbar diyor.
  - Yoğun mcb ve röle sıralarında eşit bölünmüş kutular üretiyor. Bunlar o sırada belirsiz `device_row` ile değiştirildi. Ana oturum bunları sonradan türlü sıra sınıflarına çevirecek.
  - Kompanzasyon reaktörleri belirsiz `transformer` olarak etiketlendi.
- **02.12.2026, ana oturum:**
  - Talimat genelleştirildi.
  - Türlü sıra sınıfları eklendi.
  - Sıra kutularının kesin verilmesi kuralı getirildi.
- **02.12.2026, sıra türü oturumu:** train-v1..v7'deki 662 `device_row` kutusuna tür verildi (`labels/row_types_decisions.json`, `tools/apply_row_types.py --upto 661`).
  - Sonuç (660 kutu): mcb_row 223, relay_row 85, contactor_row 49, mpcb_row 25, fuse_row 12, capacitor_row 5, rcd_row 1, device_row 260 (89'u belirsiz). 3 kutu silindi (kapak/kanal), 1 kutu tekil `mcb` oldu.
  - Belirsizlerin çoğu karanlık/bulanık kırpıntılar; kalan `device_row`'lar gerçekten karışık sıralar (kontaktör+mpcb, PCB, röle+klemens).
  - Emin olunamayan tipler: kompanzasyon reaktörleri (#25), siyah silindir sigorta tabanları (#264–265), PLC I/O + klemens (#333), sarı cihazlar (#37, #603), düğmeli beyaz kontrol röleleri (#627).
- **02.12.2026, yardımcı oturum (train-v8):** 144 done / 6 skip, 1584 kutu (305'i uncertain).
  - Atlananlar: 004, 127, 137 (bulanık), 039, 101, 116 (pano değil).
  - A_v6 hataları: yoğun mcb/mpcb/röle/kontaktör sıralarında eşit bölünmüş ve üst üste binen kutular (sıra sınıflarına çevrildi); aynı cihaza çift sınıf (mcb/contactor, psu/special_relay, mccb/contactor, fuse/contactor).
  - (HATALI KARAR, 03.12'de geri alındı) Sigortalı yük ayırıcılar `switch_disconnector` yapılmıştı; doğrusu `fuse`. Masterpact NT benzeri ana kesicileri `mccb` diyor; `acb` uncertain yapıldı.
  - Siemens LFL brülör kontrol kutularını `acb`, büyük kontaktörleri `transformer`, kapak panjurlarını/kilidini `fan`/`reactive_relay`, bariyeri `vfd` diyor. Servo sürücüleri `vfd` uncertain bıraktım.
  - Bakılması iyi olur: 078, 087, 090, 098, 103, 112, 123, 125, 132, 138, 141 (karanlık/dağınık, çok uncertain).
- **02.12.2026, yardımcı oturum (train-v9):** 143 done / 7 skip, 1224 kutu (325'i uncertain).
  - Atlananlar: 029, 036, 060, 095 (kişi/bulanık), 099, 140, 145 (pano yok ya da bulanık).
  - A_v6 hataları v8'dekiyle aynı: sıraları tekil cihazlara bölüyor, sigortalı yük ayırıcılara (ABB XLP, Siemens 3NP) `fuse` diyor, belge/kapak/panjura `vfd`/`fan`/`acb` diyor, aynı cihaza çift kutu koyuyor.
  - Pleksi kapaklı NH sigorta tabanlarını (135) `acb`/`vfd` dedi; kontrol trafosunu `plc` dedi (100).
  - Bakılması iyi olur: 102, 108, 119, 126, 143, 144 (karanlık), 115, 124, 133 (bulanık).
- **02.12.2026, yardımcı oturum (train-v10):** 135 done / 11 skip, 1003 kutu (239'u uncertain, 100 karede).
- **03.12.2026, yardımcı oturum (train-v11):** 76 done / 5 skip (008, 023, 030, 036, 061), 516 kutu (130'u uncertain, 55 karede). En çok: vfd 125, contactor 36, mccb 33, fuse 29 (bdc679d düzeltmesiyle; ilk hâli switch_disconnector'dı). Commit'ler: 5a755c7, ecd4a75, b6a1f4d, a0ec9c2, 1c10ef9.
- **03.12.2026, yardımcı oturum (switch_disconnector düzeltmesi):** train-v1..v11'deki 254 switch_disconnector kutusu gözden geçirildi; 183'ü fuse oldu (13'ü uncertain), 71'i kaldı. Commit bdc679d.
- **03.12.2026, yardımcı oturum (train-v12):** 52 görüntünün hepsi aynı panonun başka çekimi (yeni pano kalmadı). 48 done / 4 skip (020, 025, 038, 047), 396 kutu (74'ü uncertain, 31 karede). En çok: vfd 106, mcb_row 27, device_row 25, terminal_block 25. Commit'ler: 3d6d357, a46f85d, 56e276a, e622041.
- **03.12.2026, yardımcı oturum (train-v13):** 38 görüntü, hepsi aynı panonun başka çekimi. 36 done / 2 skip (007, 029; yalnız kablo). 260 kutu (106'sı uncertain, 32 karede). En çok: vfd 72, terminal_block 29, special_relay 16, contactor 16, device_row 15. Commit'ler: 52f0639, 1db0d82 ve bu kayıt.
- **03.12.2026, yardımcı oturum (train-v14):** 27 görüntü, hepsi aynı panonun başka çekimi. 26 done / 1 skip (006). 184 kutu (82'si uncertain, 23 karede). En çok: vfd 49, device_row 15, terminal_block 13. Commit'ler: f20eb37 (seçim), 60f9412 ve bu kayıt. Aday havuzu daralıyor: yeni pano 117, aynı pano 135 (çoğu bulanık filtresinde eleniyor: 334 bulanık).
- **03.12.2026, yardımcı oturum (train-v15):** 18 görüntü, hepsi aynı panonun başka çekimi. 16 done / 2 skip (001 dönük, 007 kişi). 86 kutu (31'i uncertain, 14 karede). Commit'ler: 35edec0 (seçim), 12656d3 ve bu kayıt. Seçim sayısı partiden partiye düşüyor (38 → 27 → 18); aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 127.
- **03.12.2026, yardımcı oturum (train-v16):** 14 görüntü, hepsi aynı panonun başka çekimi. 13 done / 1 skip (010; pano dışı). 92 kutu (35'i uncertain, 13 karede). En çok: vfd 31, contactor 6, mccb 6, mcb_row 5, terminal_block 5. Commit'ler: 42f0b46 (seçim), a523c6e ve bu kayıt.
- **03.12.2026, yardımcı oturum (train-v17):** 9 görüntü, hepsi aynı panonun başka çekimi. 8 done / 1 skip (003; karanlık). 69 kutu (19'u uncertain, 5 karede). En çok: vfd 17, contactor 11, capacitor 8, terminal_block 6. Seçim sayısı düşmeye devam ediyor (14 → 9); aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 122; elenen: bulanık 339, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v18):** 7 görüntü, hepsi aynı panonun başka çekimi. 6 done / 1 skip (001; karanlık). 42 kutu (9'u uncertain, 5 karede). En çok: contactor 11, vfd 7, fuse 5, mpcb 4. Seçim 9 → 7; aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 121; elenen: bulanık 340, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v19):** 6 görüntü, hepsi aynı panonun başka çekimi. 6 done / 0 skip. 36 kutu (19'u uncertain, 6 karede). En çok: transformer 13 (çoğu reaktör, uncertain), contactor 6. Seçim 7 → 6; aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 121; elenen: bulanık 342, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v20):** 5 görüntü, hepsi aynı panonun başka çekimi. 5 done / 0 skip. 32 kutu (14'ü uncertain, 5 karede). En çok: terminal_block 6, contactor 6, contactor_row 3. Seçim 6 → 5; aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 121; elenen: bulanık 342, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v21):** 5 görüntü, hepsi aynı panonun başka çekimi. 5 done / 0 skip. 24 kutu (13'ü uncertain, 4 karede). En çok: terminal_block 10. Aday sayıları v20 ile aynı (yeni pano 117 hepsi bulanık/karanlık, aynı pano 121; bulanık 342, karanlık 13); her seçim yalnız ~5 yeni çekim veriyor.
- **03.12.2026, yardımcı oturum (train-v22):** 5 görüntü, hepsi aynı panonun başka çekimi. 5 done / 0 skip. 39 kutu (12'si uncertain, 5 karede). En çok: vfd 8, terminal_block 6. Aday sayıları değişmedi (yeni pano 117 hepsi bulanık/karanlık, aynı pano 121).
- **03.12.2026, yardımcı oturum (train-v23):** 5 görüntü, hepsi aynı panonun başka çekimi. 5 done / 0 skip. 43 kutu (15'i uncertain, 4 karede). En çok: terminal_block 9, device_row 6, relay_row 5. Aday sayıları değişmedi (yeni pano 117 hepsi bulanık/karanlık, aynı pano 121; bulanık 343).
- **03.12.2026, yardımcı oturum (train-v24):** 4 görüntü, hepsi aynı panonun başka çekimi. 4 done / 0 skip. 15 kutu (5'i uncertain, 4 karede). En çok: terminal_block 5, vfd 4. Aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 120; bulanık 343, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v25):** 4 görüntü, hepsi aynı panonun başka çekimi. 4 done / 0 skip. 18 kutu (8'i uncertain, 4 karede). En çok: fuse_row 3, special_relay 3. Aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 120; bulanık 342, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v26):** 4 görüntü, hepsi aynı panonun başka çekimi. 4 done / 0 skip. 19 kutu (13'ü uncertain, 4 karede). En çok: fuse_row 4, unknown 3. Aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 120; bulanık 343, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v27):** 4 görüntü, hepsi aynı panonun başka çekimi. 4 done / 0 skip. 21 kutu (9'u uncertain, 2 karede). En çok: relay_row 5. Aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 120; bulanık 343, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v28):** 4 görüntü, hepsi aynı panonun başka çekimi. 4 done / 0 skip. 17 kutu (7'si uncertain, 4 karede). En çok: terminal_block 4, current_transformer 3, contactor 3. v24'ten beri her seçim aynı 4 panodan (U2-07001, U2-07002, U2-07004, U3-09006) birer çekim veriyor; aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 120.
- **03.12.2026, yardımcı oturum (train-v29):** 3 görüntü (U2-07004, U2-07002, U3-09006), hepsi aynı panonun başka çekimi. 3 done / 0 skip. 14 kutu (6'sı uncertain, 3 karede). Aday: yeni pano 117 (hepsi bulanık/karanlık), aynı pano 120; bulanık 344, karanlık 13.
- **03.12.2026, yardımcı oturum (train-v30)**: 3 görüntü (seed 20261230, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 3 done / 0 skip, 17 kutu (6 uncertain).
- **03.12.2026, yardımcı oturum (train-v31)**: 3 görüntü (seed 20261231, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 3 done / 0 skip, 14 kutu (5 uncertain).
- **03.12.2026, yardımcı oturum (train-v32)**: 3 görüntü (seed 20261232, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 1 skip (ofis masası), 7 kutu (6 uncertain).
- **03.12.2026, yardımcı oturum (train-v33)**: 3 görüntü (seed 20261233, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 3 done / 0 skip, 19 kutu (8 uncertain).
- **03.12.2026, yardımcı oturum (train-v34)**: 3 görüntü (seed 20261234, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 3 done / 0 skip, 45 kutu (34 uncertain).
- **03.12.2026, yardımcı oturum (train-v35)**: 3 görüntü (seed 20261235, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 3 done / 0 skip, 25 kutu (10 uncertain).
- **03.12.2026, yardımcı oturum (train-v36)**: 2 görüntü (seed 20261236, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 20 kutu (4 uncertain).
- **03.12.2026, yardımcı oturum (train-v37)**: 2 görüntü (seed 20261237, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 34 kutu (26 uncertain).
- **03.12.2026, yardımcı oturum (train-v38)**: 2 görüntü (seed 20261238, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 16 kutu (8 uncertain).
- **03.12.2026, yardımcı oturum (train-v39)**: 2 görüntü (seed 20261239, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 15 kutu (9 uncertain).
- **03.12.2026, yardımcı oturum (train-v40)**: 2 görüntü (seed 20261240, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 4 kutu (1 uncertain).
- **03.12.2026, yardımcı oturum (train-v41)**: 2 görüntü (seed 20261241, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 5 kutu (2 uncertain).
- **03.12.2026, yardımcı oturum (train-v42)**: 2 görüntü (seed 20261242, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 14 kutu (7 uncertain).
- **03.12.2026, yardımcı oturum (train-v43)**: 2 görüntü (seed 20261243, hepsi aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 2 done / 0 skip, 36 kutu (2 uncertain).
- **03.12.2026, yardımcı oturum (train-v44)**: 1 görüntü (seed 20261244, aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 1 done / 0 skip, 22 kutu (3 uncertain).
- **03.12.2026, yardımcı oturum (train-v45)**: 1 görüntü (seed 20261245, aynı panonun başka çekimi) A_v6 ile ön-etiketlendi, düzeltildi: 1 done / 0 skip, 10 kutu (5 uncertain).
- **03.12.2026, yardımcı oturum (denetim)**: v10 121_ Masterpact mccb→acb. 'Etiketlenmedi' notlu done kareler düzeltildi: v31 000 (+6), v39 001 (+5), v40 000 (+7 kutu; kapaklı üniteler fuse+uncertain, arka bobinler transformer+uncertain). v8 082 kapı ızgarası cihaz değil (§2), dokunulmadı. §2'ye 'görünen her cihaz kutu alır' kuralı eklendi. v46 seçimi 0 görüntü: arşivde uygun çekim kalmadı.
  - Atlananlar: 008, 019, 020, 052, 074, 082, 084, 099, 103, 109, 142 (kişi/el, yalnız kablo ya da okunamaz).
  - A_v6 hataları öncekilerle aynı: sıraları tekil cihazlara bölüyor, ABB XLP / Siemens 3NP'ye `fuse` diyor, Masterpact'e `mccb` diyor, kompanzasyon reaktörlerine `vfd` diyor, aynı cihaza çift kutu koyuyor.
  - Toroid/kare akım trafoları gözden kaçıyor; elle `current_transformer` eklendi (129, 140).
  - Bakılması iyi olur: 041, 051, 059, 067, 075, 080, 083, 085, 114–116, 120, 123, 126, 138 (karanlık), 061, 065, 068, 073, 090, 102, 108, 128 (bulanık), 132, 144 (tozlu/karmaşık).
- **03.12.2026, yardımcı oturum (train-v46)**: 109 hafif bulanık kare, A_v12 ön-etiketi `view` kopyasıyla düzeltildi: 91 done / 18 skip, 502 kutu (270 uncertain). Negatif (kutusuz done): 029, 031, 050, 052.
  - Atlananlar: 000, 006, 012, 017, 021, 024, 026, 028, 040, 054, 073, 076, 078, 087, 095, 102, 104, 106 (bulanık/pano değil).
  - A_v12 hataları: kapı camı/pencereye `vfd` (048, 049); arka plan/ayağa `busbar` (057); etikete `terminal_block` (081); tabelaya `socket` (051); çift kutu (psu+special_relay, plc+terminal_block, mccb çifti); aynı sırada sıra+tekil kutu karışımı (045, 070, 071, 091, 094, 097); karanlık bölgede priz, kondansatör (kutu tipi ve silindirik, 061, 063, 105), kontaktör ve sıraları sık kaçırıyor; yukarıdan 3WL acb'ye `vfd` (084); baraya bağlı kondansatör kutusuna `terminal_block` (068).
  - Bakılması iyi olur: 019, 030, 033, 055, 060, 077, 084, 085, 092, 097, 101 (karanlık/bulanık, çok uncertain).
- **03.12.2026, yardımcı oturum (train-v47)**: 251 karanlık/çok bulanık kare, A_v12 ön-etiketi `view` kopyasıyla düzeltildi: 138 done / 113 skip, 1074 kutu (671 uncertain). Parti zor; skip oranı yüksek (aşırı bulanık, kapalı kapı, zemin/kişi).
  - A_v12 hataları: mcb gruplarına `rcd` (013); sayaca `psu` (009); filtre kutusuna `plc` (019); röle kartına `plc` (086, 212); PCB'ye ve SSR'ye `transformer` (073, 182); LED'li röle sırasına `plc`, kompakt PLC'ye `transformer` (203); mcb'ye `contactor` (145, 181); ACB'ye `mccb` (221); kapı havalandırma ızgarasına `terminal_block` (231); çift kutu sık (mpcb/contactor, mcb/fuse, mcb/rcd, vfd/psu, vfd/vfd); aynı sırada sıra+tekil kutu karışımı çok yaygın (097, 148, 163, 184, 204, 207, 236); NH/vidalı sigortaya `device_row` (144, 162, 176–178).
  - Karanlık karelerde model çoğu zaman hiçbir şey bulmuyor (070, 075, 240, 247); endüstriyel priz, şalter (rotary), akım trafoları kaçıyor.
  - Bakılması iyi olur: 010, 011, 018, 020, 026, 029, 030, 048, 061, 066, 069, 075, 084, 106, 117, 146, 183, 187, 188, 206, 208, 210, 211, 214, 234, 240, 247 (çok karanlık); 223 (açık kapaklı taşıyıcılar `fuse` mu `mcb` mi?).

## 6. Tam gözden geçirme (04.12.2026, kullanıcı onaylı)
Kör denetimde ana cihazların ~%7'sinin etiketsiz kaldığı görüldü (arka sıra kondansatörler, kalabalık panolar, yarım görünenler).
Bütün done eğitim kareleri tek tek eksik cihaz için gözden geçirilir. İlerleme `labels/review_full.json`'da; oturum kesilirse kaldığı yerden sürer.
1. `PY tools/review_queue.py next 10` → sıradaki kareler (`v<parti> <ad>`). Öncelik kondansatörlü/kalabalık kareler.
2. Her kare için `PY tools/render_labels.py <etiket dosyası> prelabels/train-vN/images <ad> $S/x.jpg` ile çiz ve bak
   (v1–v4 için etiket dosyası `split_labels.json`, sonrası `claude_labels.json`).
3. **Görünen ama kutusu olmayan her cihaza** kutu ekle: sınıfından eminsen sınıfıyla, değilsen `uncertain`. Kenarda yarım görünen,
   arka sırada kalan, karanlıktaki cihazlar dahil. Kapak üstü göstergeler, fanlar, klemensler de unutulmasın.
   Bariz sınıf hatası görürsen düzelt. Var olan doğru kutuları silme.
4. `PY tools/review_queue.py done v<parti> <ad> ...` ile işaretle. 20 karede bir commit + push (etiket dosyaları + `labels/review_full.json`).
5. `PY tools/review_queue.py stat` ilerlemeyi gösterir. Hak bitince durulur, yenilenince devam edilir.
