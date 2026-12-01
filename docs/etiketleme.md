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
