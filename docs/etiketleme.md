# Etiketleme (Label Studio, yerel)

## Kurulum durumu (30.11.2026)
- `.venv-ls`: Label Studio 1.23.2. `sentry-sdk` 3.x ile açılmadığı için `<3` sürümüne sabitlendi.
- `.venv-ml`: PyTorch 2.11 + CUDA 12.8 (RTX 5060 algılanıyor), transformers 5.x, Grounding DINO base (`models/hf/`, ~0,9 GB).
- Ortamlar, model ağırlıkları, `labelstudio_data/` ve `prelabels/` Git dışında tutulur.

## Başlatma
`Etiketle.cmd` dosyasını çift tıkla, sonra tarayıcıda http://localhost:8080 adresini aç. İlk açılışta yerel bir hesap oluştur. Bu hesap sadece bu bilgisayardaki veritabanında tutulur.

## İlk proje: test seti (24 çekim)
1. **Create Project** → ad: `Pano elemanları - test v1`.
2. **Labeling Setup** → **Custom template** → `prelabels/test-v1/label_config.xml` dosyasının içeriğini yapıştır → **Save**.
3. **Settings → Cloud Storage → Add Source Storage** adımları:
   - Tür: **Local files**
   - Yol: `C:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\prelabels\test-v1\images`
   - **Treat every bucket object as a source file** seçeneğini **kapat**.
   - **Add**. Senkronize etme; görevler JSON'dan gelecek.
4. **Import** → `prelabels/test-v1/labelstudio_tasks_claude.json` dosyasını seç.
5. Görevler önceki oturumun kutularıyla açılır. Her kutunun notunda kaynak Türkçe ad ve onay durumu yazar. Kutuyu düzelt veya sil, eksikleri ekle, **Submit**.

## Etiketleme kuralları
- **Tek tek etiketle.** Bir sıra otomat sigorta varsa her biri ayrı bir `mcb` kutusu olmalı. Önceki işaretlerde "grup" kutuları var; bunları böl.
- Kutu cihaz gövdesini ve üst/alt bağlantı vidalarını kapsasın. Termal ölçüm bu bağlantı şeritlerinden yapılacak.
- `unknown` sınıfı "ne olduğundan emin değilim" demek. Bunlara birlikte bakarız. Fotoğrafı ve kutuyu bana göster, adını beraber koyalım.
- Kablo kanalı, DIN rayı ve kapak etiketlenmez.
- Çok bulanık veya karanlık karelerde sadece emin olduğun kutuları bırak.

## Grounding DINO denemesi — sonuç
`tools/prelabel_gdino.py` ile 24 çekimde eğitimsiz tespit denendi (`prelabels/test-v1`, `prelabels/exp1`). Sonuç ön-etiket olarak **kullanılamaz**:
- Kontaktör, otomat ve klemens sıralarının çoğunu hiç bulmadı.
- Sınıfları karıştırdı: sürücüye "trafo", yangın tüpüne "kompakt şalter" dedi, bütün panoyu "klemens" diye işaretledi.
- Sınıfları ayrı ayrı sorgulayıp eşiği düşürünce kutu sayısı arttı (3 çekimde 23 kutu), ama etiketlerin çoğu yanlış kaldı.

Bu yüzden ilk tur, önceki oturumun görsel işaretleri (`tools/annotations_to_ls.py`) ile başlıyor. Grounding DINO en fazla "burada bir cihaz var" diyen sınıfsız bir kutu önerici olarak tekrar denenebilir.

## Eğitim seti: train-v1 (320 fotoğraf)
- Arşivin bu bilgisayardaki kopyası `C:\Users\ufuk_\Downloads\fluke-report\2026 KAYITLARI` konumunda. 2.948 IS2 var; kopyalar ayıklanınca 2.474 benzersiz çekim kalıyor ve bunlar 1.218 panoya ait.
- `tools/select_train.py` aşağıdaki kotalarla seçim yapar:
  - ADP 60, Ü2 100, Ü3 80, Ü4 80.
  - Her panodan en fazla 1 çekim alınır; alanlara sırayla dağıtılır; seed 20261130.
  - Test setindeki 24 panonun **hiçbir çekimi** alınmaz.
- Çıktılar: `prelabels/train-v1/images/`, `labelstudio_tasks.json` (ön-etiketsiz), `train_manifest.json` (SHA-256 listesi).

**Proje kurulumu:** Adımlar test setiyle aynı.
- Proje adı: `Pano elemanları - train v1`
- Local files yolu: `C:\Users\ufuk_\Downloads\fluke-report\Fluke-reporter\prelabels\train-v1\images`
- Import edilecek dosya: `prelabels/train-v1/labelstudio_tasks.json`

**Bulanık kareler:** Bazı kareler hareketten dolayı tamamen bulanık (ör. `029_U2-TR22ADP11`). Bunları **Skip** ile geç. Eğitime alınmazlar.

**Sıra:**
1. İlk 40–50 fotoğrafı etiketle. Mümkünse ADP ve üretimden karışık olsun.
2. Bu fotoğraflarla ilk model (v0) eğitilir.
3. v0 kalan fotoğrafları ön-etiketler; sen sadece düzeltirsin.

## Claude etiketlemesi: batch 1 (30.11.2026)
- Kullanıcı pano elemanlarını tanımadığı için ilk 50 fotoğrafı (`labels/train-v1/batch1_list.txt`) Claude dosya üzerinden etiketledi:
  - Her fotoğraf 80 px ızgarayla incelendi (`tools/label_helper.py grid`); gerekirse büyütüldü (`crop`).
  - Kutular piksel koordinatıyla `labels/train-v1/claude_labels.json` dosyasına yazıldı (`tools/lab_add.py`).
  - Örnekler fotoğraf üzerine çizilerek kontrol edildi (`check`).
- **Sonuç:** 47 fotoğraf etiketli, 3 fotoğraf atlandı (tamamen bulanık). Toplam 376 kutu: 186'sı düşük güvenli (`conf: low`), 47'si grup kutusu (`group: true`).
  - Sınıf dağılımı: sürücü 80, kontaktör 49, otomat 39, klemens 35, bilinmeyen 27, kompakt şalter 23, motor koruma 22, sigorta 18, PLC 15, güç kaynağı 14, röle 13, trafo 10, bara 8, diğerleri ≤5.
- **Grup kutuları:** Bir sıradaki elemanlar fotoğrafta tek tek ayrılamadığında hepsi tek kutuya alındı. Eğitimde bu kutular **yok sayılacak bölge** olarak işlenecek; model bunları tek bir eleman olarak öğrenmemeli.
- **Label Studio'ya aktarım:** `label_helper.py export` ile `prelabels/train-v1/labelstudio_tasks_claude_batch1.json` üretildi ve API üzerinden projeye aktarıldı (50 görev + 50 tahmin). Her kutunun notunda Claude'un açıklaması var. Düşük güvenli kutuların notu "DOĞRULANMADI" ile başlıyor.
- **Kodlama tuzağı:** Windows'ta stdin'den gelen JSON'u UTF-8 okumayınca dosya adlarındaki "Ü" bozuldu. `lab_add.py` artık stdin'i bayt olarak okuyup UTF-8 çözüyor.

## Claude etiketlemesi: tamamı (01.12.2026)
- 320 fotoğrafın tamamı etiketlendi. 287'si etiketli, 33'ü atlandı (bulanık/karanlık; çoğu Ü4).
- Toplam 2.681 kutu: 1.250'si düşük güvenli, 550'si grup kutusu.
- Sınıf dağılımı: sürücü 480, kontaktör 368, otomat 321, bilinmeyen 273, klemens 218, motor koruma 164, röle 146, PLC 111, kompakt şalter 99, güç kaynağı 82, sigorta 79, trafo 68, bara 54, kondansatör 54, fan 42, kaçak akım 36, özel röle 29, döner şalter 28, enerji analizörü 20, hava devre kesici 9.
- Label Studio projesinde 320 görev var: batch 1 (50) + batch 2 (270); hepsi tahmin (prediction) olarak yüklendi. Dosyalar: `prelabels/train-v1/labelstudio_tasks_claude_all.json`, `..._batch2.json`.
- **Açık konular:**
  - `unknown` kutularının çoğu endüstriyel priz ve akım trafosu. Bu ikisi için ayrı sınıf açılması önerilir.
  - Ü4'te kullanılamayan kare oranı yüksek (~25/80). Arşivden yerine yeni fotoğraf seçilmeli.
  - Eğitimde grup kutuları yok sayılacak bölge olarak işlenecek.

## Sınıf ve test seti güncellemesi (01.12.2026)
- **Yeni sınıflar:** `socket` (endüstriyel ve servis prizi) ile `current_transformer` (akım trafosu). Eğitim setinde 47 `unknown` kutu `socket`'e, 16 kutu `current_transformer`'a taşındı. Label Studio proje ayarı 25 sınıfa güncellendi.
- **Belirsiz kutular:** `docs/kontrol_listesi.md` içindeki 17 kutuya `uncertain: true` işareti kondu. YOLO kutu başına ağırlık desteklemediği için bu kutular eğitimde grup kutuları gibi işlenecek: kutu alanı nötr griyle örtülecek, model ne ödül ne ceza alacak. Kullanıcı sınıfını onaylarsa işaret kaldırılıp normal kutu olur.
- **Test seti revizyonu:** Önceki oturumun 24 çekimlik işaretlemesi `labels/test-v1/claude_labels.json` dosyasına alındı ve Claude tek tek kontrol etti (`tools/lab_patch.py`).
  - 20 fotoğrafta düzeltme yapıldı. 26 kutu eklendi, 25 kutunun sınıfı ya da konumu düzeltildi, 2 hatalı kutu silindi.
  - Toplam 281 kutu var.
  - Öne çıkan düzeltmeler:
    - U3-09007: ABB sürücüyü ve sıraları tek "kontaktör" kutusu içine alan hatalı kutu silindi.
    - Ü2-13003: "bilinmeyen" denen 4 cihaz aslında otomat.
    - U3-10002: "sürücü" diye işaretlenen cihaz aslında güç kaynağı.
    - Birçok Mean Well modül "özel röle" diye işaretlenmişti, güç kaynağı olarak düzeltildi.
  - U3-02010 ve OCT-04041 çok karanlık; kutuları grup olarak işaretlendi. Testte sınırlı değer taşırlar.
  - U3-15004'teki 12 yuvarlak eleman "sigorta" olarak bırakıldı ama emin değilim; kontrol edilmeli.
  - Label Studio için hazır dosya: `prelabels/test-v1/labelstudio_tasks_claude_rev3.json`. Ayrı bir "test v1" projesi açılınca yüklenecek.

## İlk eğitim (01.12.2026)
- `tools/build_dataset.py` → `data/yolo/` (Git dışında).
  - **Bizim set:** 244 eğitim / 43 doğrulama fotoğrafı. Doğrulama seti pano koduna göre ayrıldı (%15), aynı pano iki tarafa düşmüyor. 1.940 kutu kullanılıyor, 740 kutu (grup, belirsiz, unknown) griyle örtüldü.
  - **Test seti:** 24 çekim, ayrı bölüm.
  - **Açık setler:** 6.034 görüntü, 12.321 kutu. `ignore` kutuları örtüldü.
  - Sınıf sayısı 24 (`unknown` eğitime girmiyor).
- `tools/train.py`, YOLO11s (Ultralytics 8.4, AGPL-3.0), RTX 5060.
  - **B:** COCO ağırlıklarıyla başlayıp sadece bizim veriyle eğitim (960 px, 150 epoch, erken durdurma 40).
  - **A:** Önce açık setlerle ön-eğitim (640 px, 25 epoch), sonra bizim veriyle ince ayar (B ile aynı ayarlar).
  - İki model de test setinde ölçülüyor. Özet: `models/runs/summary.json`, log: `models/train.log`.

## Açık veri kalite filtresi (01.12.2026)
Her setten 4, toplam 12 örnek görsel incelendi; ardından setlerin tamamı sayısal olarak tarandı.
- **lions:** Gerçek panolar ama etiketler seyrek; görüntülerin %60'ında yalnız 1–2 kutu var. İşaretsiz cihazlar model için "arka plan" olurdu. Bazı görüntüler bara kanalı ya da kablo tavası gösteriyor.
- **electrical_devices:** 3.061 görüntünün tamamı gri tonlu ve augmentasyonlu. Bazı "contactor" kutuları aslında otomat sırası; katalog görselleri de var.
- **merge_components:** Masa ya da ray üstünde tek ürün; pano bağlamı yok.

**Filtre (`build_dataset.py` FILTER):**
- lions: yalnız renkli ve 3+ kutulu görüntüler.
- electrical_devices: yalnız 3+ kutulu görüntüler.
- merge_components: kullanılmıyor.

**Sonuç:** 6.034 → 1.184 görüntü, 9.997 kutu (mcb 2.438, bara 1.746, sigorta 761, kontaktör 719, kondansatör 686, klemens 292, MCCB 217, ACB 205, fan 201, kaçak akım 194). Ön-eğitim 50 epoch, erken durdurma 15.

**Arka planı bulanıklaştırma** düşünüldü ama uygulanmadı. Model "keskin cihaz + bulanık çevre" kısayolunu öğrenebilir; bizim fotoğraflarda böyle bir desen yok.

## Veri riskleri taraması (01.12.2026)
| # | Risk | Kontrol sonucu | Aksiyon |
|---|---|---|---|
| 1 | Açık setle bizim setin kutu tanımı farklı | electrical_devices "Contactors" kutuları sıra halinde gruplanmış: medyan kenar %26, bizde %7. lions MCCB kutuları da bizimkinden büyük (%26 / %14) | electrical_devices Contactors → `ignore` yapıldı; açık set 1.030 görüntüye indi. lions MCCB izleniyor |
| 2 | Test/eğitim sızıntısı | Test panoları eğitimde yok; doğrulama da pano bazında ayrı | Yok |
| 3 | Örneği olmayan sınıflar | Eğitimde 0 örnek: termik röle, yumuşak yolverici, fren direnci | Model bunları öğrenemez; sonraki sürümde sınıf listesinden çıkarılacak ya da birleştirilecek |
| 4 | Test seti ADP'yi ölçmüyor | Testte ACB, bara, kondansatör, enerji analizörü ve akım trafosu sıfır | Test v2'ye 4–6 ADP çekimi eklenmeli |
| 5 | Doğrulamada eksik sınıflar | Doğrulamada röle, sigorta, kondansatör ve akım trafosu sıfır | En iyi ağırlık seçimi bu sınıflara kör; bilerek kabul edildi |
| 6 | Tek etiketleyici yanlılığı | Eğitim ve test etiketlerinin hepsi Claude'dan. Test skoru gerçeğe değil, Claude'la tutarlılığa bakar | Bir elektrikçiye 10 test fotoğrafı kontrol ettirilmeli |
| 7 | Kendi setimizde de seyrek etiket | 16 fotoğrafta yalnız 1–2 kutu var (çoğu karanlık) | İzleniyor; sonuç kötüyse bu fotoğraflar çıkarılacak |
| 8 | Küçük nesne | 960 px'te 24 px'ten küçük MCB/kontaktör kutusu yok | Yok |
| 9 | Marka baskınlığı | Sürücülerin %34'ü Yaskawa; ABB ve Delta az | Hata analizinde marka bazlı bakılacak |
| 10 | Tespit → termal taşıma | Görünür kamera ile termal kamera aynı noktadan bakmıyor (paralaks); hizalama tutmazsa kutu yanlış yere düşer | Hizalama güveni düşük çekimler raporda "incelemeye" işaretlenecek |

## Risk aksiyonları ve 2. tur hazırlığı (01.12.2026)
- **Etiketleyici:** Kullanıcının görev tanımında etiketlemenin bir yapay zekâ modeliyle yapılması öngörülmüş. Tek etiketleyici olarak Claude kabul edildi.
- **Seyrek etiket:** Seyrek etiketli 16 fotoğraf incelendi.
  - 6'sı (karanlık/bulanık; 103, 115, 135, 260, 271, 314) eğitimden çıkarıldı.
  - 282 ve 307'ye eksik priz kutuları eklendi.
  - Kalan 8 fotoğraf gerçekten tek-iki cihazlı sahneler (büyük şalter/ACB yakın çekimi).
- **Test v2 (ADP):** Eğitimde kullanılmayan 12 ADP panosundan bir çekim alındı (`prelabels/test-v2/adp_candidates.json`, SHA-256'lı). 8'i etiketlendi, 4'ü bulanık/karanlık olduğu için atlandı.
  - Kutu sayıları: kondansatör 10, bara 9, MCCB 8, kontaktör 7, sigorta 4, ACB 2, enerji analizörü 1.
  - Dosya: `labels/test-v2/claude_labels.json`.
- **2. tur veri seti (`tools/build_v2.py` → `data/yolo/ours_v2`, `public_v2`):**
  - Sınıf listesi 21'e indi. Termik röle, yumuşak yolverici ve fren direnci çıkarıldı; böyle kutular eğitimde örtülüyor.
  - Doğrulama ayrımı pano bazında ve sınıf dengeli (seed 863). 21 sınıfın hepsi doğrulamada en az 2 örnekle var.
  - Test = test-v1 + test-v2.
- **2. tur eğitimi:** `ROUND=_v2 python tools/train.py B A`. 1. tur bitince otomatik başlar; log `models/train_v2.log`.

## 1. tur sonuçları ve hata analizi (01.12.2026)
| Model | Test mAP50 | mAP50-95 | Precision | Recall |
|---|---|---|---|---|
| B (sadece bizim veri) | 0,342 | 0,177 | 0,461 | 0,305 |
| A (açık ön-eğitim + ince ayar) | 0,336 | 0,150 | 0,459 | 0,362 |

- A ile B arasında anlamlı fark yok. Açık veri recall'ü biraz artırdı, kutu hassasiyetini (mAP50-95) biraz düşürdü.
- `tools/analyze.py` ile B'nin hataları sayıldı (conf 0,25, IoU 0,5). 73 doğru, 127 kaçırılan, 27 arka plan FP, 24 sınıf karışıklığı, 10 konum hatası. **Asıl sorun recall.**
- **Kök nedenler:**
  1. **Klemens tanımı farklıydı.** Test etiketleri klemensleri tek tek çizmiş, eğitim etiketleri sıra halinde. Klemenste 12 FN çıktı. Test-v1'de bitişik klemensler sıra halinde birleştirildi (11 birleştirme); 2. tur test bölümü yeniden yazıldı.
  2. **Grup kutuları.** Eğitimdeki 550 grup kutusu maskelendiği için tek tek röle, otomat ve kontaktör örneği az kaldı. Test bunları tek tek istiyor: röle 15/15 FN, otomat ve kontaktörlerde de yüksek FN.
  3. **Benzer sınıflar karışıyor:** motor koruma ↔ otomat ↔ kontaktör (14 karışıklık).
  4. **Karanlık çekimler** (U4-07018, OCT-15015) neredeyse hiç tespit edilmiyor.
  5. **U3-15004'teki 12 "sigorta"** kutusu da kaçırıldı; bu etiket zaten şüpheliydi.
- **3. tur planı** (2. tur sonucuna göre):
  - (a) Grup kutularını en iyi modelin tahminleriyle tek tek kutulara bölmek (pseudo-label + Claude görsel kontrolü).
  - (b) Karanlık görüntüler için parlaklık augmentasyonunu artırmak.
  - (c) Daha büyük model (YOLO11m) ve 1280 px denemesi.

## 2. tur sonuçları ve 3. tur (01.12.2026)
| Model | Test mAP50 | mAP50-95 | Precision | Recall |
|---|---|---|---|---|
| B_v2 (sadece bizim veri) | 0,437 | 0,241 | 0,452 | 0,478 |
| **A_v2 (açık ön-eğitim + ince ayar)** | **0,459** | 0,237 | **0,616** | 0,440 |

Test seti: test-v1 (24 üretim) + test-v2 (8 ADP). 2. turda açık veri ön-eğitimi az da olsa fark yarattı; özellikle kaçak akım, kompakt şalter ve kondansatörde.

**Ek etiketleme (train-v2):**
- `tools/select_more.py` ile daha önce kullanılmamış panolardan 200 net çekim seçildi. Netlik Laplace varyansı ≥ 60, parlaklık ≥ 35; 61 bulanık çekim elendi.
- `tools/prelabel_model.py` ile B_v2 ön-etiketledi. Aynı yere farklı sınıfta binen kutular agnostik NMS ile tekleştirildi.
- Claude 200 görselin hepsini kontrol etti (`tools/rv.py` → `lab_patch.py`). 182'si etiketlendi, 18'i atlandı. 1.497 kutu, 131'i grup kutusu.
- Modelin sık hataları:
  - Priz kutusu kapaklarını, tabelaları ve dış nesneleri sürücü sanıyor.
  - Motor koruma ↔ kontaktör ↔ otomat karışıyor.
  - Kondansatörleri ve akım trafolarını kaçırıyor.
  - Brülör kontrol cihazlarını sınıflayamıyor; bunlar `unknown` yapıldı.

**3. tur (`tools/build_v3.py`, `tools/train_v3.py`):**
- Veri: train-v1 + train-v2. 394 eğitim / 69 doğrulama görüntüsü (dengeli; 21 sınıfın hepsi doğrulamada en az 3 örnekle var).
- Başlangıç ağırlığı A_pretrain_v2. Karanlık çekimler için hsv_v 0,6.
- Log: `models/train_v3.log`. Sonuç `models/runs/summary.json` içinde `A_v3` anahtarına yazılır.

## 4. parti etiketleme: train-v4 (01.12.2026, yeni oturum)
- `tools/select_more.py` okunamayan (bozuk zip) IS2'leri atlayacak şekilde düzeltildi. Seed 20261204; daha önce kullanılmış tüm panolar (train-v1..v3, test) hariç.
- Net ve kullanılmamış pano kalmadığı için 200 yerine 163 fotoğraf çıktı (ADP 17, Ü2 81, Ü3 46, Ü4 19). 135 bulanık, 4 karanlık, 1 okunamayan kare elendi.
- Ön-etiket: 3. turun o anki en iyi ağırlığı (`models/prelabel_v3_snapshot.pt`, eşik 0,3).
- Claude 163 fotoğrafın hepsini tek tek kontrol edip düzeltti: 144 fotoğraf kullanıldı (~1.170 kutu), 19 atlandı (bulanık/uzak/karanlık/pano yok).
- Modelin bu partideki tipik hataları: kapak ızgaralarını ve havalandırma panjurlarını fan sanması; kapaktaki buton kontak bloklarını kontaktör sanması; priz panolarındaki kaçak akım+otomat çiftlerini motor koruma sanması; çekmeceli hava devre kesiciyi sürücü sanması; sıkışık sürücü sıralarında tekrarlı kutular.
- 3. parti (train-v3) de bu oturumda tamamlandı: 179 kullanıldı (~1.480 kutu), 21 atlandı.

## Durum ve dış öneri değerlendirmesi (01.12.2026 akşam)
**Test sonuçları:**

| Model | Maskeli test mAP50 (Ultralytics) | Maskesiz test mAP50 (`tools/eval_unmasked.py`) | P / R (conf 0,25, maskesiz) |
|---|---|---|---|
| A_v2 | 0,459 | 0,440 | 0,47 / 0,47 |
| A_v3 | 0,481 | 0,484 | 0,63 / 0,51 |
| A_v4 (960) | 0,525 | 0,488 | 0,59 / 0,51 |
| A_v4_1280 (yalnız 17 epoch, kesildi) | — | 0,466 | 0,50 / **0,55** |

- **Maskesiz değerlendirme yöntemi:** Model orijinal fotoğrafta çalışır. Grup, belirsiz ve unknown bölgelere ≥%50 düşen tahminler sayılmaz.
- **Okuma:** Maskeli test v3→v4 arasında artış gösteriyordu, ama maskesizde iki model aynı (0,484 / 0,488). Yani v4 partisinin katkısı küçük; aynı tür veri eklemek doygunluğa yaklaştı.
- **Zayıf sınıflar** (A_v4, maskesiz): röle 0/15, sigorta 4/17, kompakt şalter 3/13, bara 2/9, klemens 0/3 (17 FP; test klemensleri büyük ölçüde grup).
- **Grup kutularının dağılımı** (train-v1..v4, toplam 930): otomat 283, röle 168, klemens 148, kontaktör 146. Zayıf sınıfların tam olarak bunlar olması tesadüf değil.

**Astra önerilerinden alınanlar:**
1. **Saha başarısı maskesiz ölçülecek.** `tools/eval_unmasked.py` ana metrik oldu; eski maskeli puanlar karşılaştırma için tutuluyor.
2. **Grup kutuları yakın kesitte tekrar incelenecek.** Gövdeleri seçilebilen cihazlar tekil kutulara bölünecek; ayrılamıyorsa grup kalacak ve gerekçe kodu yazılacak. Önce test seti (ölçümün doğru olması için), sonra eğitimde zayıf sınıfların grupları. Sonra A/B denemesi: aynı tarif, tek değişken etiketler.
3. Grup ve belirsiz kutulara kısa neden kodu eklenecek: `group_reason` (`sikisik`, `bulanik`, `karanlik`, `kesik`), `uncertain_reason`.

**Ertelenenler:**
- Anoop seti (34 görüntü, çok küçük).
- SDB ve ETC-IRT termal setleri: Lisanslar ticari dışı (NC), bunlar ancak termal tarafta yöntem denemesi için kullanılır.
- Kör uzman denetimi: Uzman kaynağı yok; kullanıcının görev tanımı yapay zekâ etiketini kabul ediyor.
- **Not:** Gri maske kayıp fonksiyonunda gerçek bir "yok say" değildir. Yöntemin bu sınırı kabul edildi; grup bölme bu sınırın etkisini zaten azaltır.

## Gri maskeden çıkış: 5. tur (01.12.2026 gece)
**Gri maske neden kullanılmıştı?** Tek tek ayrılamayan bir cihaz sırası için iki kötü seçenek vardı:
- Sırayı tek bir "kontaktör" olarak etiketlemek → model yanlış tanım öğrenir.
- Etiketsiz bırakmak → model gerçek cihazları "arka plan" sanmayı öğrenir.

Gri maske bu ikisinden kaçınmak için geçici bir çözümdü. Bedeli şu oldu: model gerçek hayatta her panoda göreceği sıraları eğitimde hiç görmedi. Kullanıcının itirazı haklı.

**Yeni kural (`tools/auto_split.py`, çıktı `labels/*/split_labels.json`, orijinaller korunur):**
1. Klemens grubu → normal `terminal_block` (eğitimdeki tanım zaten "klemens sırası").
2. Modelin grup içinde, sırayı kaplamayan ve birbirine binmeyen önerileri sıranın ≥%60'ını kaplıyorsa → tekil kutular.
3. Ayrılamayan sıralar → yeni sınıf `device_row` ("modüler cihaz sırası"). Termal raporda "otomat/kontaktör sırası" olarak kullanılabilir.
4. Gri yalnız unknown ve karanlık/bulanık notlu gruplarda kaldı.

**Sonuç (train-v1..v4, 930 grup):**
- 106 grup bölündü → 494 tekil kutu.
- 563 grup `device_row` oldu.
- 148 grup klemens sırası oldu.
- 113 grup gri kaldı.

Örneklem kontrolünde, sırayı tek kutuyla kaplayan "satır" tahminleri yanlış bölmeye yol açıyordu. Bu öneriler kurala eklenen filtreyle elendi.

**Eğitim ve ölçüm:**
- 5. tur: `tools/build_v5.py` → `data/yolo/ours_v5` (22 sınıf).
- `tools/train_v5.py`: A_v4 ile aynı tarif, tek değişken etiketler. Claude'dan bağımsız süreç olarak çalışıyor. Log: `models/train_v5.log`, `train_v5_stderr.log`.
- Bitince maskesiz testle A_v4'e (0,488) karşılaştırılır. `device_row` ölçümde yok sayılır, böylece sınıf seti A_v4 ile aynı kalır.
