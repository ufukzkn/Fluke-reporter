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
