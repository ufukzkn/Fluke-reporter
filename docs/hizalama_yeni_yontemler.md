# Hizalanamayan Çekimler İçin Yeni Hizalama Yöntemleri Deneyi ve Nihai Yama Planı

**Tarih:** 16.12.2026  
**Durum:** Tüm deneyler ve tek tek gözle doğrulama tamamlandı. Üretim koduna henüz uygulanmadı (tek `ANALIZ_SURUM` artışıyla birleştirilmek üzere hazır).  
**Deney betiği:** `tools/hiza_yeni_deney.py` (veritabanı, önbellek ve IS2 arşivi salt okunur)  
**Veri kümesi:** Arşivdeki 636 hizasız çekimin tamamı (`359 belirsiz` + `277 uyumsuz`) + `foto_kalite_deney.py` ile birebir aynı rastgele `150 kabul` gerileme kontrol seti (`tohum = 16122026`, toplam **786 çekim**).

---

## 1. Yönetici Özeti

Önceki oturumda (`docs/devir_notu.md` §16) görünür fotoğrafı aydınlatarak (`L`: LAB-L CLAHE + gamma 0,75) ikinci deneme yapıldığında 636 hizasız çekimde **+42 yeni kabul** (gözle **30 doğru / 9 kararsız / 3 yanlış**) ve çekim başına **~4,0 s** ek süre elde edilmişti.

Bu çalışmada 636 hizasız çekimin istatistiksel kök neden kırılımı ve arşivdeki **1.832 kabul çekimin fiziksel paralaks dağılımı** çıkarıldı; buradan hareketle 6 yeni yöntem (`M1_BLUR`, `M2_LCN`, `M3_PRIOR`, `M4_WITNESS`, `M5_WIDE_ECC`, `M6_CASCADE`) ve güvenli aydınlatma (`L_SAFE`) tasarlanıp 786 çekimin tamamında ölçüldü. Yeni kabul edilen tüm çekimlerin bindirme görselleri üretilip **tek tek gözle kontrol edildi**:

- **En yüksek doğruluk/hız oranını veren yöntem (`M4_WITNESS`, `netlik >= 0,13` ile ikinci deneme):**
  - 636 hizasız çekimde **+124 yeni kabul** (`+124 belirsiz→kabul`, `0 uyumsuz→kabul`).
  - Gözle tek tek doğrulama: **119 doğru (%96,0) / 4 düz-kararsız (%3,2) / yalnız 1 yanlış (%0,8)**.
  - Önceki `L` baz çizgisine (`30 doğru / 9 kararsız / 3 yanlış`) kıyasla **4,0 kat fazla doğru kabul** sağlarken **yanlış kabul sayısını 3'ten 1'e** (oranı `%7,1`'den `%0,8`'e) düşürür; `L`'nin bilinen 3 yanlış kabulünün (`IR_00611`, `IR_02465`, `IR_00705`) **üçünü de eler**.
  - 150 kabul kontrol setinde kayıp: **0 / 150** (`0,0 px` konum farkı).
  - Ek süre: İlk denemedeki (`O`) `fit_preview` ve `direct_to_ir` sonuçlarını yeniden kullandığı için ikinci bir önizleme araması çalıştırmaz; `kabul` (%74,2) ve `uyumsuz` (%11,2) çekimlerde **0 ms**, `belirsiz` (%14,5) çekimlerde çekim başına ortalama **+207 ms (~0,21 s)** ek süre getirir (arşiv genelinde ortalama **+30 ms/çekim**).
  - Arşiv genelinde kabul oranını **%74,2** (`1.832 / 2.468`)'den **%79,3** (`1.956 / 2.468`)'e taşır.
- **Geniş pencereli tam birleşik yöntem (`M6_CASCADE`):**
  - **+151 yeni kabul** (**138 doğru [%91,4] / 6 kararsız [%4,0] / 7 yanlış [%4,6]**).
  - Ek +19 doğru çekime karşılık yanlış kabul 1'den 7'ye çıkmaktadır; 7 yanlışın **6'sı arama penceresini standart fiziksel sınırların (`cx 580–700, cy 330–590`) dışına genişleten `M5_WIDE_ECC` bileşeninden** kaynaklanmıştır. Bu nedenle üretim yamasında **pencere genişletme önerilmemektedir**.

---

## 2. Mevcut Durumun İstatistiksel Kök Neden Kırılımı

### 2.1. Arşivdeki 1.832 Kabul Çekimin Fiziksel Öncül (Prior) Dağılımı
`ciktilar/index.sqlite` ve `ciktilar/onbellek/*/analiz.json` üzerinden 1.832 kabul çekimin 1280×960 görünür fotoğraftaki IR ayak izi `(W, cx, cy)` dağılımı çıkarıldı:

| Parametre | Min | %5 | %10 | Medyan | %90 | %95 | Maks | Yorum |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `W` (ayak izi genişliği, px) | 800,0 | 810,0 | 820,0 | **850,0** | 880,0 | 900,0 | 920,0 | %89'u `820–880` bandında (sabit optik oran) |
| `cx` (merkez X, px) | 580,0 | 609,5 | 620,3 | **645,7** | 670,7 | 682,2 | 700,0 | Yatay eksen sıkı (`646 ± 36 px` içinde %90) |
| `cy` (merkez Y, px) | 330,0 | 378,5 | 398,8 | **444,1** | 471,2 | 479,3 | 589,4 | Mesafeye bağlı dikey paralaks (`378–479` içinde %90) |
| `direct` skoru | 0,09 | 0,15 | 0,17 | **0,26** | 0,35 | 0,38 | 0,58 | — |
| `onizleme` (`fit_preview`) | 0,05 | 0,17 | 0,21 | **0,50** | 0,70 | 0,73 | 0,84 | IR-Fusion ekran olan çekimlerde `0,40–0,75` |

Kabul gerekçeleri (`n = 1.832`): `1.638` (%89,4) *"iki yöntem merkezde uyuştu"*, `147` (%8,0) *"doğrudan eşleşme güçlü ve tekil"*, `47` (%2,6) *"sıcak-cihaz teyidi"*.

### 2.2. `belirsiz` Kalan 359 Çekimin Ayrık Kök Neden Kırılımı
359 `belirsiz` çekimin **299'unda (%83,3) fotoğraf nettir (`netlik >= 0,20`)** ve **149'unda (%41,5) kamera önizleme benzerliği çok güçlüdür (`onizleme >= 0,35`; `>= 0,20` olan 257 çekim = %71,6)**. Yani bu çekimlerin büyük çoğunluğu aynı sahneyi net biçimde göstermekte, ancak algoritmik darboğazlar yüzünden elenmektedir:

| Ayrık Kategori (`belirsiz`, toplam 359) | Çekim | Oran | Teknik Açıklama |
|---|---:|---:|---|
| 1. Düz veya bulanık termal (`sharp_termal < 0,020`, net foto) | **114** | %31,8 | Termalde ince kenar az; `direct` skoru `< 0,20` kalıyor ve eski `refine_to_ir` bozulduğu için merkez farkı `> 25 px` çıkıyor (toplamda `sharp_T < 0,020` olan çekim 165). |
| 2. Tekrarlı yapı / dar marj (`direct >= 0,20` ama `marj < 0,04`) | **75** | %20,9 | Panodaki yatay DIN rayları/kablo kanalları ikincil tepe üretiyor (toplamda `skor >= 0,20` olup marjdan elenen 83 çekim; medyan marj `0,021`). |
| 3. Önizleme güçlü ama merkez uyuşmazlığı (`oniz >= 0,30`, `fark > 25 px`) | **51** | %14,2 | Fotoğraf ile ekran aynı kare, ancak (a) `direct` 1. tepesi yan raya atlamış (doğru tepe `cands` içinde 2. sırada) veya (b) `refine_to_ir` eski `ptp` normalizasyonu ve %50 kırpma yüzünden sapmış. |
| 4. Orta skor + zayıf/saf-termal önizleme (`skor 0,15–0,20`, `oniz 0,20–0,30`) | **58** | %16,2 | Kamera ekranı saf termal kipte veya düşük kontrastlı; tekil marj `>= 0,04` olsa da `strong = 0,20` sınırının altında kalıyor. |
| 5. Düşük benzerlik / olası kayık kadraj (`oniz < 0,20` ve `skor < 0,15`) | **39** | %10,9 | Kısmi kapak örtmesi (ör. `IR_02465`), farklı hücre çekimi veya kadraj kayması; **reddedilmesi gereken** gerçek sınır grubu. |
| 6. Bulanık görünür fotoğraf (`netlik < 0,13`) | **22** | %6,1 | El titremesi / odak dışı fotoğraf. |

**Tespit edilen iki kritik kod darboğazı (`thermal_alignment.py`):**
1. **`refine_to_ir` (satır 158–174) 10.12.2026 güncellemesinde unutulmuş:** `direct_to_ir` `%2–%98 + CLAHE` (`p2p98`) ve `_vis_norm` kullanırken, `refine_to_ir` hâlâ `np.ptp(t)` (min–maks; tek sıcak nokta tüm kenarları bastırıyor), kameranın hatalı `800 px` ölçeğini (`fit['scale']`) ve `radius = 80` kırpmasını (`640×480` alanının **%50'sini ve tüm pano dış çerçevesini** kesip atıyor) kullanıyor.
2. **Tek-tepe tanık kıyası (satır 297):** `align()` içinde dilim adayları (`cands`) zaten hesaplandığı hâlde, önizleme tanığı (`A`) **yalnızca `direct`'in 1. tepesiyle** karşılaştırılıyor. Periyodik raylarda doğru tepe `0,005` farkla 2. sırada kaldığında önizleme tanığı o tepeyi `2 px` içinde doğrulasa bile çekim `belirsiz` sayılıyor.

### 2.3. `uyumsuz` Kalan 277 Çekimin Ayrık Kök Neden Kırılımı
`uyumsuz` çekimlerin (`onizleme < 0,20` ve `direct < 0,12`) neredeyse tamamı gerçekten hizalanmaması gereken (hareket hâlinde / başka kadrajda kaydedilmiş) çekimlerdir:

| Ayrık Kategori (`uyumsuz`, toplam 277) | Çekim | Oran | Teknik Açıklama |
|---|---:|---:|---|
| 1. Ağır hareket bulanıklığı (`netlik < 0,08`) | **71** | %25,6 | Kamera indirilirken/yürürken çekilmiş ağır bulanık kareler. |
| 2. Orta hareket bulanıklığı (`0,08 <= netlik < 0,13`) | **73** | %26,4 | Toplam **144 / 277 (%52,0)** çekimde `netlik < 0,13` (`FOTO_BULANIK`). |
| 3. Net fotoğraf ama tamamen farklı an / başka kadraj (`skor < 0,10, oniz < 0,14`) | **83** | %30,0 | Görünür fotoğraf panonun başka bölümünü, kapağını veya zemini gösteriyor. |
| 4. Karanlık fotoğraf (`netlik >= 0,13` ve `bright < 45`) | **22** | %7,9 | Flaşsız karanlık pano içi; görünür kenar çıkmıyor. |
| 5. Eşik altı zayıf eşleşme (`netlik >= 0,13`, `skor >= 0,10` veya `oniz >= 0,14`) | **28** | %10,1 | Saf termal ekran veya aşırı düz/uzak çekim. |

---

## 3. Tasarlanan Yeni Yöntemler ve Tam Karşılaştırma Tablosu

### 3.1. Denenen Yöntemlerin Tanımı
- **`O` (Mevcut üretim yolu):** `thermal_alignment.align` + `hot_device_confirm`.
- **`L` (Önceki oturum baz çizgisi):** LAB-L CLAHE (2,0; 8×8) + gamma 0,75 uygulanmış fotoğrafla `O`.
- **`L_SAFE` (Bölgesel tutarlılık ve netlik kapılı `L`):** `netlik >= 0,13` şartı + önizleme eşleşmesinde **4-yarı bölgesel tutarlılık kapısı** (`preview_quad_consistency`: `640×480` ekranın sol, sağ, üst ve alt yarılarının dördünde de benzerlik `>= 0,16` ve genel `fit >= 0,22` olmalı). Yarısı pano kapağıyla örtülü veya kayık çekimlerde yarılardan biri `~0`'a düştüğü için (ör. `IR_02465`: sol `0,447`, sağ `0,027`) yanlış kabulleri yakalar.
- **`M1_BLUR` (Çift taraflı bulanıklık/ölçek uyumlu eşleme):** Termal yumuşaksa (`sharp_termal < 0,020`) görünür tarafa `σ = 1,6` ön yumuşatma; fotoğraf yumuşaksa (`netlik < 0,18`) önizleme ve termal tarafa adaptif Gaussian yumuşatma + çift ölçekli (`σ = 1,2` ve `σ = 2,8`) yönelim haritası.
- **`M2_LCN` (Yerel enerji normalizasyonlu kenar haritası):** Global `%90` kuantil yerine `1/4` ölçekli hızlı yerel RMS gradyan zarfına bölünmüş çok ölçekli yönelim haritası + gölgeli panolarda (`bright_merkez < 85`) gamma/CLAHE.
- **`M3_PRIOR` (Fiziksel öncül düzenlilemeli arama):** 1.832 kabul çekimden türetilen ölü-bölgeli Huber cezası: `W₀ = 850 ± 15 (σ = 25)`, `cx₀ = 646 ± 15 (σ = 22)`, `cy₀ = 444 ± 25 (σ = 34)`, `λ = 0,012`. Merkez platoda ceza sıfırdır; uç konumlarda tekrarlı ray ikincil tepelerini bastırır.
- **`M4_WITNESS` (Tamir edilmiş `refine_v2` + Çoklu-Tepe Tanıklığı + 4-Yarı Kapısı + Öncül `λ = 0,008`):**
  1. `refine_v2`: Termalde `p2p98 + CLAHE`, görünürde `_vis_norm`, `800 → 850 px` gerçek ölçek düzeltmesi, `margin = 28` (%79 şablon alanı, pano dış çerçevesi korunur) ve çift ölçekli yönelim.
  2. Çoklu-tepe uzlaşması: 4-yarı tutarlı (`fit >= 0,23`, `quad_min >= 0,16`) önizleme tanığı yalnız 1. tepeyle değil, `cands` içindeki güçlü dilim tepeleriyle (`score >= 0,10` ve en iyi tepenin `0,035` yakınında) karşılaştırılır; `<= 25 px` uzlaşan en yüksek öncüllü tepe seçilir.
  3. Kenar-güvenli `hot_device_confirm`: Pencere sınırına (`±4 px`) yapışık sahte sıcak-cihaz teyitleri reddedilir.
- **`M5_WIDE_ECC` (Kenar pencere genişletme + yerel ince ayar):** Tepe standart pencere (`cx 580–700, cy 330–590`) sınırındaysa pencereyi `cx 525–755, cy 240–650` yapar; kabul sonrası `W ± 6 px` (2 px adım) ve `±4 IR px` pencerede yerel gradyan NCC ince ayarı uygular.
- **`M6_CASCADE` (Geniş pencereli tam birleşik deney):** `O` kabul değilse ve `netlik >= 0,13` ise sırasıyla `M4 + M5` (ham), olmazsa `M1 + M2` piramit füzyonlu `Witness_v2` (ham), olmazsa aydınlatılmış `L` üzerinde `Witness_v2`.
- **`ÖNERİLEN YAMA` (`O` → `belirsiz` ve `netlik >= 0,13` ise dar pencerede `M4_WITNESS`):** Pencere genişletmesiz, tek önizleme geçişli nihai üretim adayı.

### 3.2. Tüm Veri Setinde (636 Hizasız + 150 Kabul = 786 Çekim) Ölçüm ve Gözle Doğrulama Tablosu

| Yöntem | Tek Başına Kabul (/636) | 2. Deneme Kabul (/636) | Net Yeni Kabul (+O üstü) | `belirsiz` → Kabul (/359) | `uyumsuz` → Kabul (/277) | 150 Kabulde Kayıp (Tek / 2.Den) | Gözle Doğru | Gözle Düz / Kararsız | Gözle Yanlış | `belirsiz` Ek Süre (tek çekirdek) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `O` (bugünkü üretim) | 5 | 5 | +0 | +0 | +0 | 0 / 0 | — | — | — | 0 ms (baz: 1,18 s) |
| `L` (önceki oturum aydınlatma) | 44 | 47 | **+42** | +40 | +2 | 6 / 0 | 30 (%71,4) | 9 (%21,4) | 3 (%7,1) | ~1.200–4.000 ms* |
| `L_SAFE` (4-yarı + netlik kapılı `L`) | 28 | 32 | **+27** | +27 | +0 | 13 / 0 | 24 (%88,9) | 0 (%0,0) | 3 (%11,1)** | ~1.250 ms |
| `M1_BLUR` (bulanıklık/çok-ölçekli) | 40 | 43 | **+38** | +38 | +0 | 12 / 0 | 32 (%84,2) | 4 (%10,5) | 2 (%5,3) | ~380 ms |
| `M2_LCN` (yerel enerji norm. + CLAHE) | 39 | 42 | **+37** | +37 | +0 | 15 / 0 | 31 (%83,8) | 3 (%8,1) | 3 (%8,1) | ~410 ms |
| `M3_PRIOR` (1.832 kabul fiziksel öncül) | 42 | 46 | **+41** | +41 | +0 | 10 / 0 | 39 (%95,1) | 1 (%2,4) | 1 (%2,4) | ~5 ms |
| `M4_WITNESS` (tamir `refine_v2` + çoklu tepe) | 127 | 130 | **+125** | +125 | +0 | 10 / 0 | **120 (%96,0)** | **4 (%3,2)** | **1 (%0,8)** | **+207 ms** |
| `M5_WIDE_ECC` (geniş pencere + ince ayar) | 55 | 59 | **+54** | +53 | +1 | 9 / 0 | 44 (%81,5) | 0 (%0,0) | 10 (%18,5) | ~180 ms |
| `M6_CASCADE` (geniş pencereli tam birleşik) | 156 | 156 | **+151** | +150 | +1 | 0 / 0 | 138 (%91,4) | 6 (%4,0) | 7 (%4,6) | ~620–1.800 ms |
| **`ÖNERİLEN YAMA` (`O` + dar `M4_WITNESS`, `netlik>=0,13`)** | — | **129** | **+124** | **+124** | **+0** | **— / 0** | **119 (%96,0)** | **4 (%3,2)** | **1 (%0,8)** | **+207 ms** (arşiv ort. **+30 ms**) |

*\*Not (`L` süresi): Kaba-ince (`COARSE`) önizleme aramasıyla tek çekirdekte ~1,2 s, paralel yük altında / tam aramada ~3–4 s ek süre.*  
*\*\*Not (`L_SAFE`): Önceki oturumdaki 3 yanlış kabulün (`IR_00611`, `IR_02465`, `IR_00705`) üçünü de elemiş, ancak `L` üzerinde tek-taraflı `direct >= 0,20` kapısından geçen `IR_00787` ve `IR_00478` gibi dikey sınır kaymalarında `refine_v2` olmadığı için 3 farklı sınır hatası kalmıştır (`M4_WITNESS` bunları da düzeltmiştir).*

---

## 4. Önemli Bulgular ve Denenip Önerilmeyen Bileşenler

1. **Neden `M4_WITNESS` tek başına dev sıçrama (+120 doğru, %96,0 kesinlik) yaptı?**
   - `belirsiz` kalan 359 çekimin %71,6'sında kamera önizlemesi zaten görünür fotoğrafla eşleşiyordu (`fit >= 0,20`), ancak eski `refine_to_ir` `%50` alan kırpması ve `ptp` yüzünden yanlış kayma buluyor ya da `direct` periyodik DIN raylarında yan raya atlıyordu.
   - `refine_v2` + `cands` çoklu-tepe uzlaşması sayesinde örneğin `devir_notu.md` §11.7'de RoMa haricinde çözülemeyen meşhur tekrarlı ray örneği **`OCT-09006/IR_02310`** bile `0,6 px` farkla milimetrik doğru raya oturdu (`dogrulama_m6/sayfa_23.jpg` #133).
2. **4-Yarı Bölgesel Tutarlılık Kapısı (`preview_quad_consistency`) yanlış kabulleri kesti:**
   - Önceki oturumda `L`'nin yanlış kabul ettiği 3 çekimde dört yarı minimum benzerliği (`quad_raw`): `IR_02465` (yarı kapalı pano kapağı) **`0,027`**, `IR_00705` **`0,047`**, `IR_00611` **`0,116`**. `quad_min >= 0,16` eşiği bu üç yanlış kabulü de %100 engelledi.
   - Kullanıcının örnek çekimi **`OCT-TR23ADP5/IR_00572 (2)`** için `quad_raw = 0,020` (kamera ekranı saf termalde panonun daha üst bölümünü gösteriyor); tüm güvenli yöntemlerde doğru biçimde `belirsiz` kalmaya devam etti.
3. **Denenip üretim yamasına ALINMAMASI gereken bileşenler:**
   - **Arama penceresi kenar genişletme (`M5_WIDE_ECC`, `cx 525–755 / cy 240–650`):** `M6_CASCADE` içindeki 7 yanlış kabulün **6'sı (`#011 IR_00711`, `#027 IR_00584`, `#035 IR_00787`, `#037 IR_00624`, `#079 IR_00478`, `#140 IR_02226`)** pencere genişletmeden geldi (`21` geniş pencere kabulünün `6`'sı yanlış = **%28,6 hata oranı**). Kamera hareket hâlindeyken çekilen kayık fotoğraflar doğal olarak standart pencerenin kenarına çarptığından, pencereyi açmak kayık kadrajı yanlış kabul ettiriyor. Standart pencerede (`[580, 700] × [330, 590]`) kalındığında `IR_00478 (2)` bile yanlış `cy = 275` yerine doğru `cy = 400,3` konumuna (`dogrulama_ek_01.jpg` E#02) oturmaktadır.
   - **`uyumsuz` çekimlerde ikinci deneme:** 277 `uyumsuz` çekimin %52'si ağır hareket bulanıklığına (`netlik < 0,13`), kalanı farklı kadraja sahiptir. `M6_CASCADE`'in `uyumsuz` grubundan kabul ettiği tek çekim (`#140 OCT-04009/IR_02226`) gözle **yanlış (kayık)** çıkmıştır. İkinci deneme **yalnız `status == 'belirsiz'` olan çekimlerde** çalıştırılmalıdır.
   - **İkinci denemede ayrıca aydınlatılmış (`L`) `fit_preview` koşmak:** `M4_WITNESS` hem `direct` hem `refine_v2` içinde `_vis_norm` (karanlıkta gamma+CLAHE) ve `p2p98+CLAHE` kullandığı için aydınlatmanın getireceği kazancın tamamını ham fotoğraf üzerinden zaten almaktadır (`M6_CASCADE`'de 151 kabulün 149'u ham adımda yakalandı, `L` adımı yalnız +2 çekim ekledi ve çekim başı +1,2 s maliyet getirdi). Bu nedenle ayrı `aydinlat()` + ikinci `fit_preview` çağrısına gerek yoktur.
   - **Tek başına yeni yöntemleri varsayılan yapmak:** Tabloda görüldüğü gibi `L`, `M1..M5` yöntemlerinin herhangi biri `O`'nun yerine tek başına konursa 150 kabul kontrol setinde `6–15` çekim (`%4–%10`) kayıp oluşmaktadır. Bunun nedeni `O` içinde `onizleme < 0,20` iken tesadüfen `fark <= 25 px` ile doğru kabul olmuş bazı saf-termal ekranlı çekimlerin yeni sıkı `quad_min >= 0,16` kapısına takılmasıdır. **Yalnız `O` `'belirsiz'` döndüğünde ikinci deneme olarak** çalıştırıldığında kayıp **0 / 150** olmaktadır.

---

## 5. Önerilen Nihai Üretim Yaması Planı (Claude Code İçin Uygulama Rehberi)

> **Uygulandı (18.12.2026, sürüm 1.1.0, ANALIZ_SURUM a6):** `thermal_alignment.witness_retry`, `fluke_rapor.analyze` içinde sıcak-cihaz teyidinden sonra (belirsiz + foto_netlik ≥ 0,13). Tüm arşiv deneyi: 2.468 çekim, kabulden kayıp 0, +125 kabul (gözle 118 doğru / 2 yanlış: U2-TR21ADP15 IR_00152 (2), U1-TR13ADP9 IR_00478 (2) / 4 kararsız / 1 bakılmadı). Üretim kodu deneyle 635 kabul-dışı çekimde birebir aynı karar ve konum (tek fark Ü2-09002 IR_00799: ilk deneme zaten eşikte). Ek süre: ikinci deneme yalnız ~334 çekimde çalışır, çekim başına ~1,5 s (6 işçi yükünde ölçüldü; piramit yeniden hesaplanıyor, deneydeki ~0,2 s paylaşımlı hesaptandı).

Aşağıdaki yama tek bir `ANALIZ_SURUM` artışıyla (`a6-2026-12-...`) devreye alınacak şekilde tasarlanmıştır; mevcut `kabul` ve `uyumsuz` çekimlerin hiçbirinin kararını veya dönüşümünü değiştirmez.

### 5.1. `thermal_alignment.py` Değişiklikleri
1. **`direct_to_ir` içinde öncüllü dilim adayları:**
   - Mevcut `direct_to_ir` imzası ve varsayılan davranışı (`O` yolu) **aynen korunur**.
   - `cands` sözlüğü doldurulurken mevcut `30 px` dilimleme korunabilir veya ikinci deneme için 13 ölçekli skor yüzeyinden fiziksel öncül (`W₀ = 850 ± 15 / 25`, `cx₀ = 646 ± 15 / 22`, `cy₀ = 444 ± 25 / 34`, `λ = 0,008`) ile ağırlıklandırılmış `25 px` dilim adaylarını (`cands_prior`) ve öncüllü en iyi tepeyi (`direct_prior`) hesaplayan hafif bir yardımcı (`_prior_cands`) eklenir. (Ek `matchTemplate` maliyeti **0 ms**; mevcut `direct_to_ir` döngüsünün içindeki `score` matrisinden doğrudan toplanır.)
2. **Yeni yardımcı fonksiyonlar (~65 satır):**
   - `_orient_ms(gray, blurs=(1.3, 2.6), weights=(0.5, 0.5))`: İki ölçekli yönelim haritası (`refine_v2` için).
   - `preview_quad_min(visible, preview, fit)`: `fit_preview` dönüşümüyle hizalanmış `640×480` `gradient_features` üzerinde `SCREEN_GRAPHICS` maskeli sol, sağ, üst, alt yarı korelasyonlarının minimumunu döner (~3 ms).
   - `refine_to_ir_v2(visible, temperature, fit, max_shift=72, margin=28)`: `_vis_norm` görünür + `_t_norm(t, 'p2p98')` termal + `sc = fit['scale'] * (800 / 850)` merkez koruyan ölçek düzeltmesi + `_orient_ms` ile `A` dönüşümünü ve `score` / `boundary` değerlerini döner (~180 ms).
   - `_is_boundary(d, center_x=(580, 700), center_y=(330, 590), tol=4.0)`: Tepe pencere kenarında mı kontrolü.
3. **`align_retry_belirsiz(al, visible, preview, temperature, netlik)` (veya `align(..., netlik=None)` sonunda otomatik ikinci adım):**
   - Koşul: `al['status'] == 'belirsiz'` ve `(netlik is None or netlik >= 0.13)`. (`kabul` ve `uyumsuz` çekimlerde hemen döner.)
   - **Adım 1 (Öncüllü tekil tepe):** `d_p` (`λ = 0,008` öncüllü tepe) için `d_p['score'] >= 0.20` ve `d_p['eff'] - d_p['second_eff'] >= 0.04` ise `status = 'kabul'`, `affine = _affine_768(direct=d_p)`, `reason = 'ikinci deneme: öncüllü doğrudan eşleşme güçlü ve tekil'`.
   - **Adım 2 (Tamir edilmiş önizleme–IR çoklu-tepe uzlaşması):** `fit = al.get('fit')`; eğer `fit` varsa, `fit['similarity'] >= 0.23` ve `preview_quad_min(visible, preview, fit) >= 0.16` ise `rv2 = refine_to_ir_v2(visible, temperature, fit)` çalıştırılır. `not rv2['boundary']` ise `cands_prior` adayları `eff` sırasıyla taranır:
     - `c['score'] >= 0.10` ve `c['score'] >= d_p['score'] - 0.035`,
     - Düşük skorda (`c['score'] < 0.13`) ek güvence: `fit['similarity'] >= 0.35`, `quad_min >= 0.24`, `rv2['score'] >= 0.105`,
     - Orta skorda (`rv2['score'] >= 0.115` veya `fit['similarity'] >= 0.35`),
     - Kenar koruması: `not _is_boundary(c, tol=3.0)` veya `fit['similarity'] >= 0.38`,
     - Merkez farkı `dist(rv2['A'], _affine_768(direct=c)) <= 25.0 px` ise:
       `status = 'kabul'`, `direct = c`, `affine = _affine_768(direct=c)`, `disagreement = round(dist, 1)`, `reason = 'ikinci deneme: iyileştirilmiş önizleme-IR çoklu tepe uzlaşması'`.
   - **Adım 3 (`hot_device_confirm` kenar koruması):** İkinci deneme sonrasında hâlâ `belirsiz` ise mevcut `hot_device_confirm` çalışır (isteğe bağlı olarak ikinci deneme adaylarında `_is_boundary(h, tol=4.0)` kenar vetosu eklenir).

### 5.2. `fluke_rapor.py` ve `rapor_index.py` Değişiklikleri
1. **`fluke_rapor.py → hazirla()` (satır ~310):**
   - `netlik = foto_netlik(vis_b)` zaten `analyze()` içinde hesaplanıyor; `hazirla()` içine taşınıp `ta.align(vis_b, thumb_b, T, hassas=..., netlik=netlik)` olarak verilir (böylece paralel işçi süreçlerde `hazirla()` içinde +0,21 s'lik ikinci deneme de tamamlanır ve `analyze()` içinde tekrar `foto_netlik` hesaplanmaz).
   - `an` sözlüğüne tanılama için `hiza_ikinci_deneme = bool(al.get('retry'))` alanı eklenebilir.
2. **`rapor_index.py → ANALIZ_SURUM` (satır 50):**
   - `ANALIZ_SURUM = 'a6-2026-12-16'` (veya uygulanacağı günün tarihi) olarak tek kez artırılır.

---

## 6. Üretilen Dosyalar ve Yeniden Çalıştırma Komutları

### Dosya Yolları
- **Deney betiği:** `c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\tools\hiza_yeni_deney.py`
- **786 çekim tam deney çıktısı (9 varyant):** `c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\ciktilar\_deney\hiza_yeni\sonuc.json`
- **Yeni kabullerin manifestosu (151 çekim):** `c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\ciktilar\_deney\hiza_yeni\m6_yeni_manifest.json`
- **Tek tek gözle doğrulama kayıtları (`dogru` / `kararsiz` / `yanlis`):** `c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\ciktilar\_deney\hiza_yeni\gozle_dogrulama.json`
- **Gözle doğrulama bindirme sayfaları (contact sheets):**
  - `M6_CASCADE` 151 yeni kabul (26 sayfa, `#001`–`#151`): `c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\ciktilar\_deney\hiza_yeni\dogrulama_m6\sayfa_01.jpg` … `sayfa_26.jpg`
  - Diğer tekil yöntemlerin farklı konum/çekim kabulleri (7 sayfa, `E#01`–`E#40`): `c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\ciktilar\_deney\hiza_yeni\dogrulama_ek_01.jpg` … `dogrulama_ek_07.jpg`

### Yeniden Çalıştırma Komutları
```powershell
cd c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter

# Tek veya seçili çekimlerde hızlı test:
.venv-ml\Scripts\python.exe -X utf8 tools\hiza_yeni_deney.py --cikti ciktilar\_deney\hiza_yeni_test --is 1 --sha e912c5dec120a705561fe44d9dea10d994a1123875b7aad9319070bd6aae2b6c

# Tüm 636 hizasız + 150 kabul (786 çekim) tam ölçüm (kesintide kaldığı yerden devam için --devam ekleyin):
.venv-ml\Scripts\python.exe -X utf8 tools\hiza_yeni_deney.py --cikti ciktilar\_deney\hiza_yeni --is 10 --n 150 --devam
```

---

## 7. İkinci Tur Deneyleri (18.12.2026): `M4_WITNESS` Sonrası Kalanlar, Epipolar Kısıt, Karanlık/Bulanık/Düz-Termal Kurtarma ve Net `uyumsuz` Analizi

Tam arşiv ölçümü (`ciktilar/_deney/hiza_tum/sonuc.json`, **2.468 çekim**: `O` ile `1.833 kabul`, `357 belirsiz`, `278 uyumsuz`) tamamlandıktan sonra `M4_WITNESS`'in (`netlik >= 0,13` ile `+125 kabul`: `120 doğru / 4 kararsız / 1 yanlış`) geride bıraktığı **232 `belirsiz`** ve **278 `uyumsuz`** çekim üzerinde ikinci tur deneyler yapıldı.

- **Deney betiği:** `tools/hiza_kalanlar_deney.py` (salt okunur; üretim koduna dokunulmadı)
- **Çıktılar ve doğrulama görselleri:** `ciktilar/_deney/hiza_kalanlar/` (`sonuc.json` [790 çekim], `r2_yeni_manifest.json`, `gozle_dogrulama_r2.json`, `dogrulama_r2/sayfa_01..09.jpg` [50 yeni/farklı çekim], `dogrulama_uyumsuz_net_01..02.jpg` [18 net `uyumsuz` örneği]).

### 7.1. Fiziksel Keşif: Fluke TiS75+ Dikey Çift-Lens Epipolar Geometrisi
Arşivdeki 160 yüksek güvenli kabul çekiminde (`O.skor >= 0,25`, `onizleme >= 0,45`, `quad >= 0,35`) `fit_preview` ekran dönüşümü ile gerçek `direct_to_ir` IR ayak izi `(W_true, cx_true, cy_true)` karşılaştırıldı:
- **Optik ölçek oranı:** `W_true / (1280 / fit['scale'])` medyanı tam **`1,0625`** (`850 / 800 = 1,0625`; `MAE = 11,0 px`, `p90 = 20,8 px`).
- **Yatay eksen (`cx`):** Görünür ve IR mercekler kamerada **dikey eksende üst üste** dizili olduğu için yatay paralaks neredeyse sıfırdır: `cx_true - cx_fit` medyan **`+0,6 px`**, standart sapma **`5,6 px`** (`%10–%90` aralığı `-6,7 .. +7,2 px`).
- **Dikey eksen (`cy`):** Çalışma mesafesine bağlı paralaks yalnız dikey yöndedir: `cy_true - cy_fit` medyan **`+13,4 px`**, standart sapma **`32,5 px`** (`-22,1 .. +43,7 px`).
- **Sonuç:** `fit_preview` tutarlı olduğunda 3B `(W, cx, cy)` arama uzayını fiziksel **epipolar tüp** (`|W - W_fit| <= 25 px`, `|cx - cx_fit| <= 18 px`, `|cy - cy_fit| <= 62 px`) ve `refine_epipolar` (`max_dx = 14 px`, `max_dy = 58 px`, `640×480` düzleminde) içine kilitlemek, yan şalter sütunlarına/kablo kanallarına yatay sıçramaları ortadan kaldırır ve `refine` süresini **~3 kat hızlandırır (~55 ms)**.

### 7.2. `M4_WITNESS`'in 1 Yanlış Kabulü ve 4 Kararsız Örneğinin İncelemesi (`M4_CORE` Kapısı)
`M4_WITNESS`'in tüm arşivdeki 125 yeni kabulü içinde gözle doğru olmayan 5 kayıt tek tek incelendi:
- **Tek yanlış kabul (`#8 U2-TR21ADP15/IR_00152 (2).IS2`):** Kamera ekranında orta hücrede büyük bir kompakt şalter (MCCB) varken, görünür fotoğrafta kamera bir alt boş kablo hücresine inmiştir. Dış metal pano kasası ve yan dikmeler iki hücrede de aynı olduğu için 4-yarı benzerliği `q4 = 0,229 >= 0,16` çıkmış, ancak dış kasayı dışarıda bırakan **iç cihaz bölgesi benzerliği (`core_sim`, `640×480`'ta `y = 105..385, x = 150..490`) yalnız `0,064`** kalmıştır.
- **120 doğru kabulün tamamında** ise `min(core_sim) = 0,070` olup `117 / 120`'sinde `core_sim >= 0,120`'dir (`< 0,10` olan 3 doğru çekimin üçünde de ya saf-termal ekranda `direct >= 0,24` ya da orta nişangâh örtmesiyle `oniz >= 0,44, q4 >= 0,39` vardır).
- **Çözüm (`core_gate_ok`, +0,2 ms):** `oniz >= 0,23` iken `core_sim >= 0,10` (veya `oniz >= 0,40` ve `q4 >= 0,35`) şartı eklendiğinde (ve öncül desteğiyle geçen `raw_marj < 0,040, skor < 0,24` doğrudan kabullere de uygulandığında), `#8` elenir ve **120 doğru kabulden kayıp `0` olur** (`M4_CORE`: **+124 kabul → 120 doğru [%96,8] / 4 kararsız [%3,2] / 0 yanlış [%0,0]**).
- **4 kararsız çekim (`#21 IR_01236`, `#28 IR_01242`, `#123 IR_02550`, `#135 IR_02295`):** İç-bölge benzerlikleri `core_sim = 0,384 .. 0,762` düzeyindedir; yani görünür fotoğraf ile kamera ekranındaki pano içi gerçekte aynı sahnedir (yalnız termal karede belirgin noktasal sıcak eleman bulunmadığı için gözle doğrulamada muhafazakâr biçimde "düz/kararsız" sayılmıştır; ek bir eşikle elenmeleri gerekmez ve elenirse soğuk doğru panolardan kayıp doğar).

> **Uygulandı (19.12.2026, dev 1.1.4, ANALIZ_SURUM a7):** `core_gate_ok` → `thermal_alignment._core_ok`, `witness_retry` içinde. Claude Code doğrulaması (gerçek üretim akışı, 635 hizasız çekim): 124 yeni kabul; M4_WITNESS'e göre tek fark `IR_00152 (2)`'nin elenmesi; deneyin M4_CORE kaydıyla birebir aynı; diğer kabullerde konum değişmedi. **Not:** `U1-TR13ADP9/IR_00478 (2)` bindirmede ~60–80 px kayık (yanlış) ve M4_CORE onu da tutuyor; yani M4_CORE "0 yanlış" değil, gözle 1 yanlış.
>
> **M4_PLUS uygulandı (19.12.2026, dev 1.2.0, ANALIZ_SURUM a8):** `hiza_ek.ucuncu_deneme` (R1 → R2 → R3 → R4, deneyle aynı kurallar; bu kademede sıcak-cihaz teyidi yok). Üretim akışında ölçüm: 635 hizasız çekimde +32 kabul, deneyle aynı 32 çekim (affine farkı ≤ 2 px); kullanıcının "yanlış" dediği `IR_00624` artık kabul edilmiyor (`IR_00672` da düştü). Kullanıcı gözle: 5 çekim "karar verilemez" (`IR_01422`, `IR_02253`, `IR_00254`, `IR_02138`, `IR_02345`); bu yüzden üçüncü deneme kabullerine raporda "Hizalama şüpheli" notu düşülür. 1.833 kabul çekimi sıfırdan yeniden çalıştırıldı: hepsi kabul, 1.832'si konum olarak birebir (tek fark `Ü2-10016/IR_00967`, üretimde zaten belirsizdi; ikinci deneme kabul ediyor, gözle karar bekliyor). Süre: üçüncü deneme ~510 çekimde, medyan 76 ms, toplam ~16 dk tek çekirdek.
>
> **M4_PLUS değerlendirmesi (Claude Code, 19.12.2026):** M4_CORE'un üstüne eklediği 34 kabulün bindirme görselleri incelendi: 21 açıkça doğru, 10 doğrulanamıyor (düz termal / karanlık fotoğraf / saf termal ekran), 1 yanlış (`U3-TR24ADP11/IR_00624`, sıcak-cihaz teyidi), 1 yazarın kendi etiketiyle yanlış (`U3-TR26ADP1/IR_00672`). Bu hâliyle uygulanmadı. Yalnız `R1_EPIPOLAR` (tüp çoklu-tepe / LCN uzlaşması) yolundan gelen 21 kabulün 17'si doğru, 4'ü doğrulanamıyor, 0 yanlış: sıcak-cihaz teyidi, `R2_DARK` ve saf-termal dalları olmadan yalnız R1 ayrıca değerlendirilebilir.

### 7.3. `M4_WITNESS` Sonrası Kalan 232 `belirsiz` Çekimin Kırılımı ve Yeni Kurtarma Yöntemleri
`M4_WITNESS` sonrasında kalan 232 `belirsiz` çekimin elenme nedenleri:
1. **Karanlık / gölgeli pano içi (`bright < 65` veya `bright_merkez < 65`):** **55 çekim** (`bright_merkez < 75` olan **65 çekim**). `fit_preview` ham karanlık JPEG üzerinde çalıştığı için gölgedeki kenarlar kuantizasyon gürültüsünde kayboluyordu.
2. **Güçlü/orta önizleme + düz/soğuk termal (`oniz >= 0,20`, `sharp_termal < 0,020`):** **39 çekim** (`17`'sinde `oniz >= 0,35`). Sağlıklı soğuk panoda termal kenar olmadığı için `direct < 0,10` veya `rv2` sınır hatası oluşuyordu.
3. **Güçlü/orta önizleme + tekrarlı yapı / 1B dilim tepe kaybı (`oniz >= 0,20`, `sharp_termal >= 0,020`):** **54 çekim**. `cands` her `25 px` yatay şeritte tek tepe tuttuğu ve `refine_v2` yatayda `±72 px` gezebildiği için yan sütuna atlıyordu.
4. **Zayıf/saf-termal önizleme (`oniz < 0,20`):** **62 çekim** (`34`'ünde `direct >= 0,15`, `28`'inde her ikisi de düşük/kısmi kapak örtmesi).
5. **Bulanık görünür fotoğraf (`netlik < 0,13`):** **22 çekim** (`9`'u `0,10–0,13` sınırında).

Bu gruplar için tasarlanan yöntemler ve **790 çekimde (`357 belirsiz` + `278 uyumsuz` + `155 O-kabul`)** tam ölçüm + **%100 gözle doğrulama** sonuçları:

| İkinci Deneme Yöntemi (`O` kabul değilse) | Yeni Kabul (/635) | `belirsiz` → Kabul (/357) | `uyumsuz` → Kabul (/278) | 155 Kabul Kayıp (2.Den) | Gözle Doğru | Gözle Kararsız | Gözle Yanlış | `belirsiz` Ek Süre (1 çekirdek) | Arşiv Ort. Ek Süre (/2.468) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `L` (1. tur aydınlatma bazı) | +42 | +40 | +2 | 0 | 30 (%71,4) | 9 (%21,4) | 3 (%7,1) | ~1.200–4.000 ms | ~200–580 ms |
| `M4_WITNESS` (1. tur önerisi) | +125 | +125 | +0 | 0 | 120 (%96,0) | 4 (%3,2) | 1 (%0,8) | +207 ms | +30 ms |
| **`M4_CORE` (`M4` + `core_sim` kapısı)** | **+124** | **+124** | **+0** | **0** | **120 (%96,8)** | **4 (%3,2)** | **0 (%0,0)** | **+194 ms** | **+28 ms** |
| `R1_EPIPOLAR` (epipolar tüp + 2B-NMS + kaba LCN) | +111 | +111 | +0 | 0 | 106 (%95,5) | 4 (%3,6) | 1* (%0,9) | +584 ms | +84 ms |
| `R2_DARK` (ön-yumuşatmalı adaptif gölge-gamma + CLAHE) | +40 | +39 | +1 | 0 | 36 (%90,0) | 3 (%7,5) | 1* (%2,5) | +722 ms | +155 ms |
| `R3_BLUR` (`0,10<=netlik<0,20` PSF yumuşatma + kaba ölçek) | +6 | +6 | +0 | 0 | 6 (%100,0) | 0 (%0,0) | 0 (%0,0) | +193 ms | +28 ms |
| `R4_FLAT` (soğuk/düz termalde 5-bölge `>=0,32` IR-Fusion) | +41 | +41 | +0 | 0 | 41 (%100,0) | 0 (%0,0) | 0 (%0,0) | +39 ms | +6 ms |
| **`M4_PLUS_FAST` (`M4_CORE` → `R1` → `R4` → koyuda `R2`)** | **+155** | **+155** | **+0** | **0** | **151 (%97,4)** | **4 (%2,6)** | **0 (%0,0)** | **+627 ms** | **+91 ms** *(fit önbellekle **+62 ms**)* |
| **`M4_PLUS` (tam kademeli: `br_mer<72` veya `p25<35` dahil)** | **+156** | **+156** | **+0** | **0** | **152 (%97,4)** | **4 (%2,6)** | **0 (%0,0)** | **+1.035 ms** | **+182 ms** |

*\*Not (`R1`/`R2` içindeki 1 yanlış — `R2#14 U3-TR26ADP1/IR_00672`): `onizleme = 0,12 < 0,20` iken kamera yakın termal çekimden sonra geri çekilmiş ve `hot_device_confirm` ölçek farkını yakalayamamıştır. Kademeli `M4_PLUS` / `M4_PLUS_FAST` içinde ek adımlarda `onizleme < 0,20` iken `hot_device_confirm` devre dışı bırakıldığı için bu hata **elenmiştir (0 yanlış)**.*

**`M4_PLUS`'ın `M4_CORE` üstüne eklediği +32 net yeni kabulün (%100 gözle doğru!) dağılımı ve kurtardığı kritik bulgular:**
- **`+26 doğru` — `R1_EPIPOLAR` (epipolar `(W_fit, cx_fit)` tüpü + 2B-NMS + 3-ölçekli `σ = 1.3, 2.8, 4.4` LCN piramidi):** Tek başına `M4_CORE`'da 1B şerit üzerine yazma veya `refine_v2` yatay sapması yüzünden kaçan çekimleri yakalar. Kurtarılanlar arasında **`Ü2-10005/IR_00723` (`163,5 °C` ACİL sıcak nokta, `dogrulama_r2/sayfa_05.jpg` R2#27)**, **`U2-TR21ADP5/IR_00232 (2)` (`76,5 °C` bara/şalter, R2#20)** ve **`U3-TR24ADP11/IR_00624` (`69,4 °C` bulanık `net=0,15` kontaktör kablosu, R2#10)** bulunmaktadır!
- **`+4 doğru` — `R2_DARK` (gürültü bastırmalı adaptif gölge-gamma + önizleme L-CLAHE):** Çok karanlık kablo/şalter bölmelerini (`U2-TR21ADP8/IR_00254 (2)` [`br_mer=24`], `U4-09001/IR_02386` [`br_mer=24, net=0,14`], `OCT-02072/IR_02138` [`br=34`], `U2-TR22ADP3/IR_00190 (2)` [`br_mer=50`], `U2-TR22ADP11/IR_00209 (2)` [`br_mer=52`]) doğru hizalar. Üstelik 4 çekimin 3'ünde `O_oniz >= 0,23` zaten mevcut olduğundan ikinci `fit_preview` yalnız `O_oniz < 0,23` ve `br_mer < 58` iken (tüm arşivde **yalnız 15 çekimde!**) çağrıldığında süre maliyeti neredeyse sıfırlanır.
- **`+2 doğru` — `R4_FLAT` (5-bölge `>= 0,32` yüksek güvenli düz-termal uzlaşması):** `direct` skoru `0,07` olduğu için `M4`'ün reddettiği **`Ü2-08148/IR_01133` (`70,8 °C` röle/kontaktör ısınması, `oniz=0,72, core=0,73, d=1,2 px`, R2#48)** ve **`Ü2-07004/IR_00846` (`47,7 °C`, `oniz=0,56, core=0,57`, R2#39)** çekimlerini yakalar (`R4_FLAT` tek başına da 41/41 = **%100 doğru** çalışmıştır).
- **`0,10 <= netlik < 0,13` bulanık sınır denemesi:** Sıkı 5-bölge kapısıyla (`oniz >= 0,34, q4 >= 0,22, core >= 0,20, d <= 18 px`) `netlik < 0,13` grubundan **hiçbir çekim geçmemiştir (`0 kabul`)**. Bu sonuç `FOTO_BULANIK = 0,13` sınırının çok doğru yerde durduğunu; `< 0,13` çekimlerin sabit odak bulanıklığı değil kamera hareketi bulanıklığı olduğunu kanıtlar. `0,13 <= netlik < 0,20` yumuşak odaklı çekimlerde ise `R1_EPIPOLAR`'ın kaba ölçekli (`σ = 2.8, 4.4`) LCN piramidi `R3_BLUR`'ün yakaladığı 6 doğru çekimin tamamını ayrı bir `fit_preview` çağrısına gerek kalmadan zaten yakalamaktadır.

**`M4_PLUS` sonrasında hâlâ `belirsiz` kalan 201 çekimin neden zorlanmaması gerektiği:**
1. `netlik < 0,13` hareket bulanıklığı: **22 çekim**
2. Saf termal / çok düşük önizleme (`oniz < 0,20`) ve tekrarlı rayda düşük `direct` marjı: **81 çekim** (bağımsız ikinci tanık yok)
3. Kısmi pano kapağı örtmesi veya komşu hücre kayması (`oniz >= 0,20` ama `q4 < 0,16` veya `core < 0,10`): **36 çekim** (gerçekten kayık/örtülü)
4. Düz termal + orta önizleme (`0,20 <= oniz < 0,45`, `shT < 0,020`): **25 çekim** (dikey paralaks `±33 px` belirsiz)
5. Yüksek yakın-çekim paralaksı veya çelişkili tepe (`fark > 25 px`): **37 çekim**

### 7.4. `uyumsuz` Ama Fotoğrafı Net Çekimler (`n = 134`) ve Kamera Ekranını (`Thumbnails/`) Görünür Kaynak Olarak Kullanma Analizi
`O` sonucunda `uyumsuz` kalan 278 çekimin **144'ü (%51,8)** bulanık (`netlik < 0,13`), **134'ü (%48,2)** ise nettir (`netlik >= 0,13`: 29 karanlık, 27 eşik altı, 78 düşük skorlu).

1. **Gerçekten başka an / başka kadraj mı?**
   - Katmanlı örneklem görselleri (`dogrulama_uyumsuz_net_01..02.jpg`) ve `R2_DARK` sonuçları incelendiğinde **~%95'inin gerçekten farklı an veya farklı ölçek** olduğu doğrulandı:
     - En yaygın örüntü (**yakın termal → geri çekilip görünür fotoğraf**): Teknisyen şaltere 30–40 cm yaklaşıp termal kareyi kaydettikten sonra elini geri çekerken görünür fotoğraf 1–1,5 m uzaktan çekilmiştir (`fit_preview` en çok `1,92` ölçeğe [`W >= 667 px`] baktığı için `W ≈ 350–550 px` kalan uzak görünür kare eşleşmez; örnekler: `IR_02193`, `IR_00273 (2)`, `IR_02161`, `IR_00602 (2)`, `IR_00679`, `IR_00706`, `IR_00281 (2)`, `IR_00310 (2)`).
     - İkinci örüntü: Kamera indirilirken duvar, zemin veya kapalı dış pano kapağı çekilmiştir (`IR_02204`, `IR_00648`, `IR_02062`).
2. **Kamera önizlemesini (`k.jpg` / `Thumbnails/`) görünür kaynak olarak kullanmak mümkün mü?**
   - **Görsel raporlama olarak ("fotoğraf yok, kamera ekranı var"):** `fluke_rapor.py` (`ekran_mi()`, satır 566–588) **`uyumsuz` çekimlerde zaten `v.jpg` yerine `k.jpg`'yi basmakta** ve *"Görünür fotoğraf termal kareyle aynı anı göstermiyor... kamera ekran görüntüsü gösteriliyor"* notunu düşmektedir.
     - 134 net `uyumsuz` çekimde ekran içeriği: **33 zengin IR-Fusion (%24,6)** + **53 zayıf IR-Fusion (%39,6)** = **86 çekimde (%64,2)** `k.jpg` insan okuyucuya sahne/şalter bağlamı sağlamaktadır; **48 çekim (%35,8)** ise saf termal ekrandır (`t.jpg` ile aynı).
   - **Otomatik eleman tespiti (YOLO ile `k.jpg`'den cihaz bulup sıcaklık atamak) için KULLANILMAMALIDIR — 3 somut risk:**
     1. **%42,6 sahte UI kutusu:** `A_v12_tum` modeli 134 `k.jpg` üzerinde çalıştırıldığında bulunan 188 kutunun **80'i (%42,6)** `SCREEN_GRAPHICS` (`FLUKE` logosu, `MAKS/MİN`, `Kimlik` bandı, renk çubuğu — ekran alanının **%27,8'ini** kaplıyor) üstüne sahte eleman olarak düştü; geçerli alanda yalnız 54/134 (%40,3) çekimde kutu çıktı.
     2. **Fabrika IR-Fusion iç paralaks kayması (`p90 = 15,3 px` / maks `44,2 px` @ `640×480`, `1280×960` eşdeğeri `~31–88 px`):** `k.jpg` üzerindeki renkli ısı haritası `T` ile `0 px` hizalıdır; ancak Fluke'un ekrana bindirdiği görünür IR-Fusion konturları sabit fabrika paralaksı kullandığından özellikle yakın çekimlerde (örn. `U4-07001/IR_02452`: `44,2 px`) gerçek sıcak noktadan **1–2 klemens/otomat boyu kayıktır**.
     3. **Sahte renk (ironbow) alan kayması:** Doğal RGB'de eğitilmiş model, parlak sarı/turuncu termal lekeleri cihaz gövdesi sanabilmektedir.
   - **Sonuç:** `uyumsuz` çekimlerde bugünkü tasarım (`k.jpg`'yi görsel referans olarak gösterip genel sıcaklık kuralı uygulamak, elemana otomatik sıcaklık atamamak) korunmalıdır.

### 7.5. Tek `ANALIZ_SURUM` Artışı İçin Karar Tablosu (Kullanıcı / Claude Code Seçimi)

Arşivde kabul oranını tek seferlik `ANALIZ_SURUM` (`a6`) artışıyla yükseltmek için iki temiz seçenek hazırdır:

| Seçenek | Kapsam | Arşiv Kabul Oranı (/2.468) | Net Yeni Kabul | Gözle Doğru / Kararsız / Yanlış | 155 Kabul Kayıp | Arşiv Ort. Ek Süre | Kod Karmaşıklığı ve Yorum |
|---|---|---:|---:|---|---:|---:|---|
| **Seçenek A: `M4_CORE`** *(Sade & Çok Hızlı)* | §5'teki `M4_WITNESS` + 6 satırlık `core_gate_ok` (`y=105..385, x=150..490`, `core>=0,10`) | `%74,3 → %79,3` (`1.957`) | **+124** | **120 (%96,8) / 4 / 0 (%0,0)** | **0** | **+28 ms** (`belirsiz`: +194 ms) | En küçük kod değişikliği (~70 satır); `M4`'ün tek yanlışını sıfır kayıpla temizler. |
| **Seçenek B: `M4_PLUS_FAST`** *(Önerilen — En Yüksek Başarı & Sıfır Yanlış)* | `M4_CORE` + başarısızsa `R1_EPIPOLAR` (epipolar tüp + 2B-NMS + 640p LCN) + düz termalde `R4_FLAT` + çok karanlıkta (`br_mer<58, oniz<0,23`) `R2_DARK` | **`%74,3 → %80,6` (`1.988`)** | **+155** *(+156 tam)* | **151 (%97,4) / 4 / 0 (%0,0)** | **0** | **+62–91 ms** (`belirsiz`: ~450–627 ms) | `M4_CORE` üstüne **+31/+32 net doğru** çekim daha kurtarır (`163,5 °C`, `76,5 °C`, `70,8 °C`, `69,4 °C` sıcak bulgulu panolar ve `br=24` karanlık panolar dahil); yanlış kabul **0**. |

### 7.6. İkinci Tur Yeniden Çalıştırma Komutları
```powershell
cd c:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter

# 635 hizasız + 155 kabul (790 çekim) üzerinde 2. tur deneyini çalıştırma (--devam ile kaldığı yerden sürer):
.venv-ml\Scripts\python.exe -X utf8 tools\hiza_kalanlar_deney.py --cikti ciktilar\_deney\hiza_kalanlar --is 10 --n 150 --devam
```
