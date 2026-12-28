# Devir notu — 30.11.2026

Bu not, claude.ai'deki bir oturumda (bulut) yapılan incelemenin özetidir. Yerel Claude Code buradan devam eder.

## 1. Kullanıcının başlangıç promptları (aynen)

> tamamdır. bazı şeyler daha netleşti. şimdi ilk adım için şunu söyleyebilirim: 4 tane üretim fabrikası var ve hepsinin kendi içinde yer olarak kategorileştirilmiş is2 görüntüleri var. biz bunları toplu şekilde raporlamak istiyoruz. bunun yöntemini beraber seçebiliriz, lighweight hızlı bir yöntem olursa hoş olur tabi ki. elimde 2026 kayıtlarını içeren bir klasör var fakat boyutu yüksek bu yüzden tree komutu ile içeriğini içeriğindeki dosyaları uzantılarını görmeni isteyeceğim. ve rapor script/uygulamamızı buna göre yazacağız. 01 pano listeleri'ndeki tüm excelleri attım sana. fakat bana önce uygun tree komutunu ver ki tüm alt klasörleri vs de gör ve gerekirse txt word excel dosyalarını da atayım sana. bundan sonra da istersen tüm is2 dosyalarını yerini koruyarak zipleyip sana atabilirim de. bunun nedeni de şu: kategorik isme göre raporlama işin kolay kısmı. RAPORLAR klasörü ekleyip unun içine pdf veya excel hangisi daha uygun olursa koyacağız. hatta iki çıktıyı da üretme seçeneğimiz de olabilir. raporlar görselleri de içereceği için duruma göre sayfa sınırı ve part1 part2 muhabbeti ekleyebiliriz. raporların içeriği kabaaca şöyle: başlık, altında bölge ve alan gibi pano ismi gibi bilgiler, bunları tree üzerinden alabilirsin emin olamadığın olursa sor. alan kısmı mesela pres - paket vs gibi. ondan sonra da görüntü/görüntüleri sunup sonra da anomalileri sunacağız. anomali kısmı için araştırma da yapmamız gerekecek şimdilik şablonu oturtsak yeter. hatta bu zipi halledebilirsen senden şunu isteyeceğim: bu is2 görselleri yanlış değilsem infrared, bunların bir de normal görüntüleri de var kendi içlerinde flukeconnect görebiliyor ama is2 dosyası üzerinden görebiliyor musun sen bilmiyorum. eğer görebiliyorsan normal görüntüleri ileriki adımlardan birinde tek tek bakıp yorumlamanı isteyeceğim çünkü pano içi elemanları ben çok iyi tanımıyorum. bunun için model de kullanabiliriz ama pano içi çoğunlukla sabit olduğu için placeholder roi daha mantıklı olabilir gibi de geldi bana. bundan sonra da o eleman için atıyorum kontaktör, o bölgedeki sıcaklığı da yorumlayacağız, rapordaki görüntünün altında da anomalileri sunacağız böylece. bunu aynı görüntüyü highlight ederek ve alt kısmına kritikliğe göre sınıflandırıp ona göre bir renkle yazmayı açıklamayı elemanın adını söylemeyi mantıklı buluyorum. senin fikirlerine de açığım. şimdi ilk adım için gerekli tree komutunu ver ilerleyelim. bu yazdıklarımdan edinebileceğin bilgileri de md'ler halinde kaydet lütfen ki sonra unutma

> al yorumla sonraki adımı düşünelim. görüntülü pdf + filtrelenebilir excel mantıklı aslında. benim kafamda full fonksiyonel html de iş görür gibi canlandı ama paylaşım açısından çok ergonomik mantıklı olmayabilir html kısmı. neyse bu yanda dursun belki fikri olarak.

## 2. Bu oturumun kısa geçmişi
1. `2026_tree.txt` (arşivin `tree /f` çıktısı) ve 5 pano Excel'i incelendi.
2. Repo (`termal_pilot.py` v0.3.0) okundu; pano eşleştirmesi gerçek Excel'lerle test edildi.
3. Kullanıcı 18 IS2'lik örnek seti gönderdi (`is2_ornekler.zip`, aşağıdaki listede) — IS2 iç yapısı incelendi.
4. Rapor tasarımı önerildi (bölüm 6). Çalışmanın yerel Claude Code'a taşınmasına karar verildi.

## 3. Arşiv yapısı ve veri tuhaflıkları (tree'den)
- ~1.500 benzersiz IS2. `03-ÜRETİM 1` altındaki tüm alan klasörleri **boş**; diğer fabrikalarda da boş alanlar var → raporda "ölçüm yapılmadı" diye görünmeli.
- `02-ADP-KOMPANZASYON`: pano klasörleri `U1-TR11ADP1`, `OCT-TR23ADP16`, `U2-TR21ADP24`, `U3-TR27ADP6` … Çoğu dosyanın `IR_xxxxx (2).IS2` kopyası var → **örnekte bayt bayt aynı çıktı (SHA-256 eşit)**; SHA ile ayıklama yeterli.
- Alan klasörü önekleri tutarsız: `06-` / `6-`, `PAKETLEMELER` / `PAKETLEME`, `TOZEMMELLER` / `TOZEMME PANOLARI`.
- Büyük/küçük harf: `oct-` / `OCT-`, `u4-` / `U4-`.
- `06-ÜRETİM 4` içinde hem `OCT-` hem `U4-` önekli panolar var (OCT = Ü4 tesisindeki ayrı kod serisi; Ü4 Excel'i ikisini de içeriyor).
- Klasör adı olarak QR içeriği girilmiş:
  - URL-kodlu JSON (`EQUNR 109617`) → bölge bilgisi yok; IS2 içi `metadata.json` assetID'ye bakılmalı.
  - Google Drive linki klasörü (3 dosya) → kod şimdilik erteliyor.
  - `u4-10002+firin+cikis+vakum+pano`, `oct-+04073+kaynak+atolyesi+kombinasyon`, `oct-04035+eski+36+aydinlatma+panosu`, `oct-04037+k2+dijital+dagitim+pano`.

## 4. Pano Excel'leri (`01-PANO LİSTELERİ`)
Sütunlar: `PANO ADI`, `PANO KISA KOD(U)`, `QR KOD` (#VALUE!).
- ADP-KOMPANSAZYON: 172 kod (U1/U2/U3-TR..ADP, OCT-TR23ADP, FRIT/GES ADP)
- Ü1: 355, Ü2: 600 (`Ü2-07001` biçimi), Ü4: 358 (OCT- ve U4-)
- Ü3 dosyası: asıl veri `Ü3. PANOLARI` sayfası (314 kod). Dosyada ayrıca **Ü2 sayfaları** var, kodları boşluklu (`Ü2 08 000`) ve `TOZ EMME` sayfası Taşlama kodlarıyla çakışıyor (`Ü2 12 001`). Kod bu sayfaları atlıyor; Excel'in kendisi düzeltilmeli.
- **Veri hataları:**
  - `U3-09028` Ü3 Excel'inde iki adla: "2. FIRIN ÇIKIŞ VAKUMLU ROBOT PANO" ve "5. HAT TAŞLAMA PALETDİZER PANO".
  - `U4-10002` iki farklı klasöre gidiyor: `U4-10002` (Excel: "10*10 FIRIN ÇIKIŞI YÜKLEME PANOSU") ve `u4-10002+firin+cikis+vakum+pano` → ikincisi muhtemelen başka pano; kod bunu yakalamıyor. Kullanıcıya sorulmalı.
- `termal_pilot.py` eşleştirme testi: denenen ~50 örnek kodun tamamı doğru pano adına bağlandı (ADP, Ü2 `Ü`, oct/OCT, `+`'lı klasörler dahil).

## 5. IS2 dosya yapısı (örnek IR_00376.IS2)
IS2 = ZIP. İçerik:
```
CalTempDataRex.gpbenc        886149  ← büyük olasılıkla piksel sıcaklık verisi (protobuf)
CalibrationData.gpbenc           75
CameraInfo.gpbenc               123
Images/Main/050003C0.jpg     137296  ← görünür ışık fotoğrafı
Images/Main/IRImageInfo.gpbenc  110
Images/Main/VLImageInfo.gpbenc   47
Thumbnails/014000F0.jpg      239544  ← kamera ekran önizlemesi (üzerinde yazılar)
Markers/Standard/{Hotpoint,Coldpoint,Centerpoint}.gpbenc
metadata.json                    ← {"assetInfo":{"assetID":"U1-TR11ADP1"}, ...}
logo.png
```
- `.gpbenc` = protobuf (ilk baytlar `08 ..`, `0a ..` alan etiketleri).
- `IRImageInfo` içinde `0x300=768` ve `0x240=576` görülüyor → IR çözünürlüğü muhtemelen 768×576 (doğrulanmadı).
- `Centerpoint` koordinatı (384, 288) = görüntü merkezi → koordinat sistemi tutarlı. Hotpoint (436, 512), Coldpoint (136, 570) gibi.
- `CalibrationData` içinde `00 00 80 bf` (= -1.0 float) dolguları.
- **Henüz çözülmedi.** Hedef: `CalTempDataRex` → 768×576 sıcaklık matrisi (°C).
- **Doğrulama referansı:** kullanıcı Fluke Connect'te IR_00376 için max/min/merkez sıcaklığını ve ekran görüntüsünü verecek. Çözülen matristen Hotpoint/Coldpoint/Centerpoint koordinatlarındaki değerler bunlarla eşleşmeli.
- Çözülemezse yedek: Fluke Connect'ten sıcaklık CSV / temiz termal görüntü dışa aktarımı (`--thermal-exports` genişletilir).

Örnek set (`is2_ornekler.zip`, 18 dosya):
| Dosya | Neden |
|---|---|
| IR_00376 + (2), IR_00539 + (2) | ADP "(2)" kopya çiftleri |
| IR_00624 | ADP U3, kopyasız |
| IR_00028, IR_00029 | Ü2-07001 pres ana pano, aynı panoda ardışık |
| IR_00755 | Ü2-08000 sırlama ana pano |
| IR_01839, IR_01961 | Ü3 taşlama, fırın |
| IR_01790 | U3-09028 (Excel'de çift ad) |
| IR_02087, IR_02315 | Ü4 OCT değirmen, pres |
| IR_02372, IR_02517 | U4-10002 çakışması |
| IR_01753 | JSON/QR adlı klasör |
| IR_02071 | Google Drive adlı klasör |

## 6. Mevcut kodun değerlendirmesi
**İyi:** pano kodu çıkarma ve Excel eşleştirmesi; SHA-256 ile kopya ayıklama; Drive klasörünü ayırma; `metadata.json` assetID yedeği; Kontrol sayfalı filtrelenebilir Excel.

**Eksik / değişmeli:**
1. **Radyometrik veri çözülmüyor** → anomali, ΔT, eleman sıcaklığı yok. En öncelikli iş.
2. ROI'ler dosya özetine (digest) bağlı → her yeni çekimde kaybolur. **Pano koduna bağlı şablon** olmalı (pano içi sabit; 2027'de de kullanılır).
3. Pilot `--limit` ≤ 40 → tam arşiv modu yok. Tam mod + fabrika/alan bazında bölünmüş PDF (Part 1/2) + taranan verinin önbelleği (manifest JSON/SQLite) gerekli.
4. PDF'te notlar tek satıra kesiliyor ("…") → sarılmalı.
5. Aynı kodun iki klasöre gitmesi (U4-10002) ve Excel'de çift ad tespiti Kontrol sayfasına eklenmeli.

## 7. Önerilen rapor tasarımı
Okuyucunun sorusu: "nereye, ne zaman müdahale etmeliyim?" → özet önce, detay sonra.
1. **Özet sayfası:** fabrika bazında taranan pano / çekim / kritikliğe göre bulgu sayısı; ölçüm yapılmayan alanlar.
2. **Aksiyon listesi:** tüm bulgular kritiklik sırasıyla (pano kodu, ad, eleman, ΔT, sınıf, öneri); her satır pano sayfasına bağlantılı.
3. **Pano sayfaları (panoya göre gruplu):**
   - Üst bant: Fabrika › Alan › Pano kodu + adı, tarih
   - Termal + görünür yan yana, eşit boy, ikisinde de aynı numaralı ROI kutuları, termal yanında sıcaklık skalası. Ekran yazılı önizleme sadece temiz termal yoksa.
   - Ölçüm tablosu: No, eleman, Tmax, referans, ΔT, sınıf (satır ve kutu rengi sınıfa göre)
   - Kısa yorum + öneri (sarılan metin)
4. **Sayfa ekonomisi:** bulgusuz pano yarım sayfa (sayfa başına 2), bulgulu tam sayfa; fabrika bazında ayrı PDF; içindekiler + PDF yer imleri.
5. **Kritiklik:** gri Normal / sarı İzle / turuncu Planla / kırmızı Acil. Eşik adayı NETA MTS ΔT tablosu (benzer elemanlar arası 1–3 °C olası, 4–15 °C muhtemel eksiklik, >15 °C acil — **kaynaktan doğrulanacak**). Ek sayfa: kriterler + ölçüm koşulları (emisivite, ortam sıcaklığı, yük durumu; ΔT yük altında anlamlı).
6. **Excel:** çekim başına ve bulgu başına iki sayfa; PDF dosya/sayfa sütunu; kritiklik renkleri PDF ile aynı.

## 8. Sıradaki adımlar
1. `CalTempDataRex.gpbenc` protobuf'unu çöz → sıcaklık matrisi; Hotpoint/Coldpoint/Centerpoint ve kullanıcının Fluke Connect değerleriyle doğrula.
2. Bir pano sayfası + özet sayfası örnek görünümü (gerçek örnek verisiyle).
3. Pano kodu bazlı ROI şablonu biçimi (JSON/YAML: pano kodu → [{id, eleman, kutu, referans grubu}]).
4. Tam arşiv modu, önbellek, bölünmüş PDF.
5. Kullanıcıya sorulacaklar: U4-10002 vakum pano gerçek kodu; U3-09028 doğru adı; OCT vs U4 önek anlamı; Drive ve JSON klasörlerinin gerçek pano kodları.

## 9. CalTempDataRex çözümü — ÇÖZÜLDÜ (01.12.2026)
Kod: `tools/is2_temp.py` (`temperature(path)` → °C matrisi 768×576 + bilgi), model `tools/temp_model.json`, uydurma/doğrulama `tools/fit_temp.py`, şemasız protobuf dökümü `tools/pb_dump.py`.

**Yapı (TiS75+):**
- Üst alan 4 içinde: `1:1`, `3:16384`, sonra **16.384 × alan 4** = sıcaklık LUT'u (0,1 °C; -300…1550, monoton, tüm dosyalarda aynı), **110.592 × alan 11** = ham piksel (384×288 sensör, satır sıralı; IR kare 768×576 bunun 2× büyütmesi), **256 × alan 12** = renk paleti (ARGB).
- Üst alan 1 `{1:95 emisivite %, 4:19 BG °C, 5:100 iletim %}`; üst alan 7 = kalibrasyon/iç sıcaklıklar. Alan 7.23 ve 7.26 her çekimde değişiyor (×100 °C, iç/sensör sıcaklığı sanılıyor) ve ham değerin kaymasını belirliyor.
- Uzamsal doğrulama: Hotpoint/Coldpoint işaretleri 24/24 dosyada ham verinin maks/min pikseli × 2 ile birebir aynı.

**Sıcaklık modeli:** `idx = w0·px + w1·s + w2·u + w3·px·s + w4`, `T = LUT[idx]/10` (s = 7.23/1000, u = 7.26/1000).
- Referans: 24 test çekiminin kamera ekran görüntüsündeki (Thumbnails/*.jpg) MAKS/MİN/merkez değerleri elle okundu (`fit_temp.py` içindeki REF).
- Doğrulama: ilk 12 ile uydur → son 12'de maks 0,80 / ort 0,24 °C; dosya bazında birini-dışarıda-bırak: maks 0,70 / ort 0,20 °C (70 nokta). Kamera doğruluğu ±2 °C olduğundan yeterli.
- 1 nokta dışarıda: IR_02019 maks. Ekrandaki HI işareti kaydedilen sıcak noktadan farklı yerde → küçük resim (canlı ekran) radyometrik kareyle aynı an değil (el kamerası). Bu yüzden küçük resim referansı yaklaşık kabul edilmeli.
- Arşivde yalnız 1 dosyada `ImageProperties.json` var (SmartView ile kaydedilmiş, IR_00777): min 18,5 / maks 49,7 / merkez 30,6 / ort 29,9 → model 18,5 / 49,7 / 30,7 / 29,97.
- Sınırlar: model emisivite 0,95 / BG 19 °C ayarlı çekimlerden uyduruldu (arşiv taraması 01.12.2026: 2.947/2.948 dosya okundu, hepsi emisivite 0,95; 1 dosya bozuk zip (Ü2-08211/IR_01095)). s aralığı 2,46–5,21 dışındaki çekimler `extrapolated=True` döner, raporda "doğrulanmadı" işaretlenmeli. Arşivde 45 çekim böyle (s 2,09–2,46, soğuk kamera); 4 çekimde LUT sınırına dayanan (doymuş) piksel var.

## 10. Yeni bilgi: kameralar el tipi (30.11.2026)
Termal kameralar sabit değil, el tipi. Aynı panonun her çekimi farklı kadraj/açıdan olur → pano koduna bağlı sabit ROI şablonu (bölüm 6/2, 8/3) **yeterli değil**. Pano elemanlarını görünür fotoğraftan tanıyan bir nesne tespit modeli gerekiyor. Araştırma ve envanter: `docs/eleman_envanteri.md`.

## 11. İstenen uygulama davranışları ve 02.12.2026 bulguları

### 11.1 Ara uygulama gerekmiyor; kamera etiketi IS2'nin içinde
- Rapor hattı doğrudan `.IS2` dosyasını okur, Fluke Connect ya da başka bir ara uygulama gerekmez. IS2'den alınanlar:
  - görünür fotoğraf (`Images/Main/*.jpg`, 1280×960)
  - kamera ekranının kopyası (`Thumbnails/*.jpg`, 640×480)
  - piksel başına sıcaklık (`CalTempDataRex.gpbenc` → `tools/is2_temp.py`)
  - sıcak/soğuk/merkez işaretleri
  - QR ile okunan pano kimliği
- **Ekranın sol altındaki "Kimlik: Ü2-06001" etiketi**, QR okutulunca kameranın IS2 içine yazdığı `metadata.json → assetInfo.assetID` alanıdır. Arşiv taraması (02.12.2026):
  - 2.473/2.473 okunabilir dosyada var.
  - 2.452'sinde klasör adıyla aynı.
  - 21'inde QR farklı biçimde: SAP JSON'u `{"EQUNR":"109617",...}`; klasör adı da bu JSON'un URL kodlu hali.
  - `termal_pilot.py` bu alanı zaten yedek eşleştirme olarak okuyor. Rapordaki pano kimliği bu alandan alınmalı; klasör adı yedek kalmalı.

### 11.2 Statik sıcaklık kuralı (kullanıcı isteği, 02.12.2026)
Görüntü çok karanlıksa, pano/eleman tanınamıyorsa ya da hizalama başarısızsa rapor sessiz kalmamalı. Sıcaklığa dayalı genel bir kural not düşmeli: "Şu bölgede şu sıcaklık aşıldı; elemanı bilmiyoruz / göremiyoruz / ayırt edemedik; yerinde bakılması gerekebilir."

Uygulandığı yer: `tools/sample_report.py`, taslak.
- **Sıcak bölge:** kare medyanının **+10 °C** üstündeki bağlı pikseller (≥ 24 IR pikseli). En sıcak 6 bölge alınır.
- **Elemana bağlama:** bölgenin en sıcak noktası hizalanmış bir eleman kutusunun içindeyse bölge o elemana bağlanır. Değilse not şu olur: "Sıcak bölge N: X °C (medyan +ΔT). Bu bölgedeki eleman tanınamadı (ya da hizalama olmadığı için belirlenemedi); sıcaklığa yerinde bakılması önerilir."
- **Ek notlar:**
  - Görünür fotoğraf karanlıksa (ortalama parlaklık < 45/255): "eleman tanıma güvenilmez".
  - Hizalama başarısızsa: "elemanlara sıcaklık atanmadı, yalnız sıcak bölge kuralı".
  - Kamera iç sıcaklığı doğrulama aralığı dışındaysa: "sıcaklıklar DOĞRULANMADI".
- **Seviye eşikleri:** ΔT +10 izle, +20 öncelikli, +40 acil. **Taslaktır, onaylanmış bakım standardı değildir.** Kullanıcı ya da bakım ekibi onaylamalı. ΔT ortam havasına değil, kare medyanına göredir.

### 11.3 Hizalama: kamera ekranı yetmiyor, IR kenar eşleme eklendi
- Kamera ekranındaki birleşik görüntüde (fusion) görünür katman, IR'ye göre paralaks kadar kayık olabiliyor. Ekranda 50–80 piksel ölçüldü; el kamerası, değişen mesafe.
- Yalnız ekrana hizalamak (`fit_preview`), kutuları görünür katmana oturtuyor ama ısıyı kaçırıyordu. Örnek: U4-10001'de 41 °C'lik röle ısısı kutunun 50 px altında kalıyordu.
- `thermal_alignment.refine_to_ir()` ikinci aşamadır: görünür kenarları doğrudan sıcaklık matrisinin kenarlarıyla eşler (±80 px). Test setinde hizalanan çekim 18'den 20/32'ye çıktı. Sürücü, ADP ve kompakt şalter çekimlerinde kutuların ısıya oturduğu gözle doğrulandı.
- **Kalan iş:** hizalanamayan 12 çekim (çoğu ADP ve uzak çekim) ve kalite eşiğinin 100+ çekimde kalibre edilmesi. Hizalama yoksa elemana sıcaklık yazılmaz, yalnız 11.2 kuralı çalışır.

### 11.5 Hizalama v2: doğrudan IR eşlemesi (02.12.2026, öğleden sonra)
- **IS2'deki kamera geometrisi:** `Images/Main/VLImageInfo.gpbenc` içinde 17–18 numaralı alanlar 800×600. Bu, IR karesinin 1280×960 görünür fotoğraftaki ayak izi; 15–16 numaralı alanlar sol üst köşesi (x hep 246, y 48–228). Kamera önizlemeyi bu değerle çiziyor. `PrivateProperties.xml` içindeki OriginalFusionOffset "123@41" aynı değerin yarı ölçekli hâli.
- **Kamera değeri gerçek paralaksla uyuşmuyor:**
  - 200 rastgele arşiv çekiminde doğrudan arama yapıldı, 99'u güvenilir eşleşti. Bu eşleşmelerde ayak izi genişliği medyan **850** (830–860), merkez x 643±8, merkez y 387–469 (yakın çekimde 548) çıktı.
  - Kameranın y değeriyle korelasyon −0,13; yani ilişkisiz.
  - Önizleme yöntemi kameranın 800'ünü taşıdığı için kenarlarda yaklaşık %6, yani ±23 px (768 düzlemi) sistematik ölçek hatası yapıyor. Astra'nın elle işaretlediği noktalarda görünür/IR oranı 0,68 çıktı; bu 850–870 ile uyumlu.
- **`thermal_alignment.direct_to_ir`:**
  - Önizlemeye bakmadan, görünür kenar yönlerini sıcaklık kenarlarına eşler.
  - Aranan parametreler: W 800–920, merkez x 580–700, merkez y 330–590.
- **`thermal_alignment.align`:**
  - Dönüşüm doğrudan yöntemden alınır.
  - Önizleme yöntemi bağımsız tanıktır ve yalnız kare merkezinde karşılaştırılır (merkez ölçekten etkilenmez).
  - **Kabul:** merkez farkı ≤ 25 px ve skor ≥ 0,10; ya da skor ≥ 0,25 ve ikinci tepeden ≥ 0,05 yüksek. Aksi hâlde "belirsiz": sıcaklık elemana yazılmaz, statik kural çalışır.
- **Sonuç (32 test çekimi):**
  - Hizalanan çekim 20'den 24'e çıktı.
  - Sıcaklık okunan eleman 161'den 210'a çıktı.
  - Bindirme görselleriyle 12 çekim kontrol edildi:
    - Kabul edilenlerde kenarlar pano çerçevesine ve sıcak cihazlara oturuyor.
    - Reddedilen 8 çekimin 4'ü bulanık, karanlık ya da termal açıdan düz; reddetmeleri doğru.
- **Denenip bırakılanlar:**
  - Sabit W/x ile tek eksenli arama: x çekimden çekime ±30 px değişiyor, hata 9–10 px'e çıktı.
  - SIFT köşe eşleme (Astra): 0/32.
  - YOLO öznitelikleri (Astra): kazanç yok.
- **Doğruluk sınırı:** Astra'nın 12 noktasında tüm yöntemler 320 düzleminde yaklaşık 7 px'te. Noktaların kendi hatası yaklaşık 5 px. Daha ince ölçüm için daha iyi referans noktaları gerekli.

### 11.4 Örnek çıktı
- `tools/sample_report.py` + `tools/render_sample_html.py`, en iyi modelle (A_v6) 32 test çekiminde uçtan uca rapor üretir.
- Yerel kopya: `RAPORLAR/ornek_test_2026-12-02/`.
- Sonuç:
  - 206 bulunan elemandan 170'i doğru (isabet %83).
  - Etiketlenmiş 245 elemanın 170'i bulundu (%69).
  - 119 elemana sıcaklık okundu.
  - 34 sıcak bölge elemana bağlanamadı ve kural notu aldı.

## 12. test-v3: temiz test seti tamamlandı (02.12.2026)
- **Etiketler:** `labels/test-v3/claude_labels.json`, 58 görüntü: 57 `done`, 1 `skip` (044, bulanık). 034 setten çıkarıldı (manifest `dropped`); panosu yine de yalıtılır. 59 görüntünün hepsi tek tek incelendi, kararlar `labels/test-v3/review_progress.json` içinde.
  - Toplam düzeltme: 101 kutu değişti, 129 silindi, 91 eklendi.
  - **Kaçan cihazlar eklendi:** MCB sıraları, klemens sıraları, priz, röle.
  - **Sınıf düzeltmeleri:** 3RV döner kollu cihazlar `mpcb`; kontaktör etiketli K1–K9 sırası `contactor`; Legrand dağıtım bloğu `terminal_block`.
  - **Silinenler:** kapı arkası buton blokları, kapak ızgarası "fan"ları, aynı cihaza konmuş çift kutular.
  - **Ayrılamayan yoğun sıralar `device_row` yapıldı:** küçük röle sıraları, 085'in mpcb ve kontaktör sıraları. Eşit bölünmüş ve iç içe kutular da bu yolla temizlendi. Değerlendirmede bunlar yok sayılan bölge olur.
  - **Emin olunmayan cihazlar:** `unknown` + `uncertain` verildi.
- **Eğitimden yalıtma:** `tools/build_v5.py`, `labels/test-v3/manifest.json`'daki 59 panonun hiçbir çekimini train/val'e almıyor. `tools/select_extra.py` bu panoları yeni partiye seçmiyor.
  - Bugünkü durumda **62 `done` görüntü** çıkıyor: train-v1 16, v2 11, v3 19, v4 6, v5 3, v6 2, v7 5. Sayı `build_report.json` → `excluded_test_v3` içine de yazılır.
  - train-v7'de bu panolardan 13 görüntü var. Etiketlense de eğitime girmez.
- **Değerlendirme:** `EVAL_SET=v3 python tools/eval_unmasked.py <best.pt> 960` test-v3'ü ayrı ölçer. Çıktı `*_unmasked_960_v3.json` olur. Varsayılan (`v12`) eski testtir ve değişmedi.
- **A_v6 test-v3 kontrolü: mAP50 0,934** (P 0,918, R 0,920; 917 GT; en zayıf sınıflar relay 0,69 ve current_transformer 0,74). **Bu bir sızıntı ölçümüdür, gerçek başarı değil.** A_v6 bu panoları, hatta görüntülerin çoğunu eğitimde gördü. A_v6'nın 0,743'üyle karşılaştırılmaz.
- **Gerçek ölçüm için A_v10 (başlatılmadı):**
  - Önce veri kurulur: `DATA_OUT=data/yolo/ours_v10 .venv-ml/Scripts/python.exe -X utf8 tools/build_v5.py`
  - Sonra `train_v9.py`'deki A_v9 tarifiyle eğitilir. `data` = `data/yolo/ours_v10/data.yaml` olur. Taban **`A_pretrain_v2`** olmalı.
  - **A_v6'dan ince ayar yapılmamalı.** A_v6 test-v3 panolarını gördü, bu yüzden ölçüm yine sızar.
  - Sonra `EVAL_SET=v3 … tools/eval_unmasked.py models/runs/A_v10/weights/best.pt 960` çalıştırılır.
  - Karşılaştırma bazı da ölçülmeli: A_v6'nın yalıtılmış veriyle yeniden eğitilmiş bir eşi olmadığından taban çizgisi A_v10'un kendisidir. Eski test (v12) de raporlanmalı.


### 11.6 Fotoğraf–termal uyumsuzluğu, yerel ince ayar ve atama güveni (02.12.2026 akşam)
- **Fotoğraf başka an olabiliyor (kullanıcı gözlemi doğrulandı):**
  - IS2 içindeki görünür fotoğraf, termal kareden önce ya da sonra, kamera hareket hâlindeyken kaydedilebiliyor. Fotoğraf bulanık ya da bambaşka bir kadraj gösteriyor.
  - Kameranın ekran görüntüsü (`Thumbnails/`) ise doğru sahneyi net gösteriyor.
  - 200 rastgele çekimde 18'inde (%9) açık uyumsuzluk var; 8 tanesine gözle bakıldı, 8/8 doğrulandı.
  - `align()` bu durumu `status='uyumsuz'` ile işaretliyor. Koşul: ekran benzerliği < 0,2 ve doğrudan IR skoru < 0,12.
  - **Sonuç:** Arşivde "bulanık" diye elenen çekimlerin bir kısmı aslında sağlam termal ölçümler. Raporda bu çekimlerde yalnız sıcak bölge kuralı çalışır ve kamera ekran görüntüsü gösterilmelidir.
  - **Olası gelecek iş:** Eleman tespitini kamera ekran görüntüsü üzerinde yapmak. Bunun için eğitim verisi, iyi hizalanan çekimlerdeki etiketlerin ekran koordinatlarına taşınmasıyla üretilebilir. Henüz denenmedi.
- **Yerel ince ayar (cihaz çevresinde ±16 px kayma araması):**
  - Astra'nın 12 noktasında ortanca hata 7,0 px'ten 6,3 px'e indi (320 düzlemi). Bu fark referansların kendi hatası (yaklaşık 5 px) içinde kalıyor.
  - 12 noktanın 4'ünde hata arttı. Arama alanı ±24 px yapılınca sonuç kötüleşti.
  - **Uygulanmadı.** Daha iyi referans noktaları olmadan kazanç ölçülemiyor.
- **Atama güveni:**
  - Sıcak nokta, hizalama hata payı içinde (`BAND`: 17 px, IR 768 düzlemi) başka bir cihaz kutusuna da düşüyorsa raporda "komşu eleman da olabilir" yazılıyor (`spots[].alt`).
  - 32 testte 18 atamanın 1'inde bu durum çıktı.
- **Ölçek:** Her çekimde ayrıca aranıyor (W 800–920). İki eksende aynı ölçek kullanılıyor; iki sensör aynı gövdede olduğu için fiziksel olarak doğrusu bu. Eşit olmayan kaymanın tek kaynağı derinlik farkı: kapak önü ile montaj plakası farklı kayar.

### 11.7 İkincil hizalama (aday) ve A_v10 (02.12.2026 akşam)
- **Sorun:** "belirsiz" karelerin bir kısmı karanlık değil; pano yüzündeki tekrar eden yatay yapılar (ray, kanal) iki tepeyi neredeyse berabere bırakıyor (IR_02310: yanlış 0.163, doğru 0.155). CLAHE kontrast düzeltmesi etkisiz (yönelim özellikleri zaten kontrastı normalize ediyor).
- **Çözüm:** `direct_to_ir(cands=…)` merkez y'nin 30 px'lik dilimlerinde en iyi tepeyi toplar; `fallback_pick` tipik geometriden (78 güvenilir eşleşme: cy medyan 432 ±40, cx 645 ±25) taşan px başına 0.002 ceza verir. Yalnız 'belirsiz' karede çalışır (uyumsuzda değil); `align()` çıktısına `fallback` + `fallback_affine` ekler. Otomatik eleman ataması yapılmaz; raporda "aday hizalama" olarak sunulmalı (henüz rapora bağlanmadı).
- **Ölçüm (aynı 200 rastgele çekim):** kabul 125 / belirsiz 54 / uyumsuz 21. Belirsizlerin 27'sine aday verdi; gözle ~20 doğru, 6 karar verilemedi (termal düz/bulanık), 1 yanlış (062). Güvenlik: kabul edilen 125 çekimin 121'inde ceza aynı tepeyi seçiyor (yakın çekimde, cy≈560, yanılabilir — bu yüzden yalnız aday).
- **MI / MIND (denendi, alınmadı):** aday tepeler arasında seçici olarak. Güvenilir 40 çekimde doğru tepe: MIND 40, geometri 37, MI 20. Ama asıl iş olan belirsiz 27 adayda MIND geometriyle 19'unda uyuştu; ayrıştığı 8'in en az 6'sında gözle geometri doğru, yanlış 062'de ikisi de aynı yanlış. Yani MIND kolay karede doğru, zor karede yardımcı değil. Sıradaki aday: çapraz modalite için eğitilmiş eşleştiriciler (MINIMA, MatchAnything).
- **A_v10:** test-v3 (temiz, 57 çekim, uçtan uca örnek rapor) P 0.88 R 0.77 F1 0.82; eğitim sonu değerlendirmesinde mAP50 0.745; eski test (v12) P 0.82 R 0.67 mAP50 0.647 (A_v6: 0.77 / 0.72 / 0.743). A_v10 test-v3 panoları çıkarıldığı için 69 görüntü eksik eğitildi. Ön etiket modeli şimdilik A_v6.
- **Veri bölme düzeltmesi:** build_v5 train/val ayrımı artık normalize pano kimliğiyle (Ü2/U2; 21 pano iki tarafa düşüyordu). Rare sıra türleri (rcd/mpcb/fuse/capacitor_row) eğitimde device_row'a birleşir (`MERGE_ROWS=0` ile kapatılır).
- `tools/sample_report.py`: `TEST_SET=v3` ile test-v3'ün 57 çekimi (önek numarasız ve "(2)" kopya adları dahil). HTML'de P/R/F1 çubukları.
- **Sıcak-cihaz teyidi (kullanıcı fikri):** `ta.hot_device_surface` sıcak kütlenin (medyan+4 °C üstü) tespit edilen cihaz kutularına (sıra/bara/klemens hariç) en çok düştüğü dönüşümü arar. Tek başına zayıf: kabul edilmiş 110 çekimin yalnız 27'sinde ana yöntemle uyuşuyor; aday hakemi olarak güvenilir 36'da 10 doğru (geometri 33). Isı çoğunlukla kablo/bara/klemenste, kutular geniş. Ama bağımsız tanık olarak: 'belirsiz' karede ana tepe ya da ikincil adayla ≤25 px uyuşursa `hot_device_confirm` kabul eder (200 çekimde 5/54, gözle 5/5 doğru; Ü2-12011 de böyle). `sample_report.py` tespitten sonra çağırıyor.
- **MIND ince ayarı:** görünür/termal bulanıklık ve yarıçap varyantları (r2–r4) zor 7 karede 0–1/7. Neden: MIND ortak yerel yapı arar; keskin fotoğraf ile bulanık termalde ortak yapı az, tekrar eden ray/kanal kazanıyor. Bırakıldı.
- **Bulanık termal notu:** `thermal_sharpness` (Laplace 99. yüzdelik / sıcaklık aralığı) < 0,02 ise rapora "termal bulanık/odak dışı olabilir, elle bakın" notu.
- **Eğitimde kullanım:** YOLO etiketleri görünür fotoğrafta; hizalama kararı (kabul/belirsiz/uyumsuz) fotoğrafın eğitimde kullanılmasını etkilemez. Hizalama referansı/ince ayarı için yalnız iki bağımsız işaretin uyuştuğu ya da gözle teyitli kareler alınmalı.

## 13. 03.12.2026 durum ve devam talimatı (ana oturum)
**En iyi model:** `models/runs/A_v12/weights/best.pt` (test-v3 mAP50 0,810; geniş test v3+v4 0,824).
**4 model topluluğu** (A_v12 + `models/runs/kaggle/f{0,1,2}/runs/A_v12_f{i}/weights/best.pt`, WBF): v3 0,852 / v4 0,854.
Değerlendirme: `EVAL_SET=v3|v4 PY tools/eval_unmasked.py <ağırlık[,ağırlık,...]> 960 0.25` (virgüllü liste = topluluk, `EVAL_AUGMENT=1` = TTA, işe yaramadı).

**Önemli bulgu:** Kaggle'da (T4) eğitilen modeller aynı veri/tarif/sürümle laptoptakinden ~0,04 düşük
(A_v13t 0,751 vs A_v13L 0,796 test-v3). Final modeller laptopta eğitilmeli; Kaggle yalnız göreli deneyler için.
Kaggle kurulumu: `.venv-kaggle`, kernel klasörleri scratchpad'de (kaybolabilir), veri setleri `ufukzkn/fluke-final-v13/v14` (özel).

**Test seti:** test-v4 (116 kare, ana oturum etiketledi) eklendi → `EVAL_SET=v4` = test-v3 + test-v4 (1.812 kesin kutu).
**Etiket düzeltmeleri (f1f87c9):** 4 model taramasıyla 291 eksik cihaz `uncertain` eklendi (`src: tarama-03.12`), 20 sınıf düzeltildi.
Kör denetimde ön-etiketli karelerin 5/8'inde eksik vardı → ön-etiket yanlılığı gerçek.

**Koşan / yarım iş (oturum yeniden başlarsa):**
- A_v15 (final aday): `data/yolo/ours_v15` (v1–v47 + düzeltmeler), A_v12 tarifi, laptop. Bittiyse `models/runs/A_v15/weights/best.pt`
  var ve `results.csv` ~80+ satır. Yarım kaldıysa yeniden başlat:
  `PY -c "from ultralytics import YOLO; YOLO('models/runs/A_pretrain_v2/weights/best.pt').train(data='data/yolo/ours_v15/data.yaml', project='models/runs', name='A_v15', exist_ok=True, imgsz=960, batch=8, epochs=150, patience=40, workers=4, cache='ram', cos_lr=True, close_mosaic=0, degrees=5, fliplr=0.5, hsv_v=0.6, time=1.25, seed=20261204, plots=False)"`
  (Windows'ta `if __name__=='__main__':` gerekir; script olarak çalıştır.) Sonra v3/v4 değerlendir, A_v12 + A_v13L + A_v15 topluluğunu ölç.
- Hizalama iyileştirmeleri (kenar penceresi + kenar vetosu, melez RoMa) rapor: `codex/eslestirici/iyilestirme_raporu.html`; koda alınmadı.
- Sıradaki: kalan eksik oranını ölçmek için 20 rastgele eğitim karesinde kör denetim; düşükse tam tarama gereksiz.

### 13.1 Güncelleme 04.12.2026
- **A_v15** (laptop, v1–v47 + tarama düzeltmeleri) bitti: v3 0,746 / v4 0,777 — A_v13L'den (0,796/0,802) düşük. Neden belirsiz
  (v46/v47'nin ağır maskelenmesi ya da koşudan koşuya oynama). **Rapor/ön-etiket modeli A_v12 kalıyor.**
  Laptop 3'lü topluluk A_v12+A_v13L+A_v15: v4 **0,860** (P 0,931 R 0,859) — şu ana kadarki en iyi.
- **Kör denetim 100 kare** (5 katman × 20): ana cihazlarda etiket eksiği **%7,1** (57/804); en çok arka sıra kondansatör (16),
  mcb sırası, kontaktör. Çevre (bilinmeyen/fan/klemens) 85/245. Eksikler `uncertain` eklendi (982237a). İlk 20 karelik
  "eksik yok" sonucu yanlıştı (örnek azdı). Ham veri: scratchpad blind2/ (kaybolabilir).
- Açık karar: tüm veri setini gözden geçirme (kullanıcıya soruldu). Öneri: önce kondansatörlü (ADP/kompanzasyon) ve
  kalabalık (≥12 kutu) karelerden başlamak.

## 14. Uçtan uca rapor prototipi (05.12.2026)
- `fluke_rapor.py`: arşivdeki bir klasör (fabrika/alan/pano) → pano eşleştirme (termal_pilot) + sıcaklık (is2_temp) + tespit (A_v12 ya da `--ensemble` ile A_v12+A_v13L+A_v15 WBF) + hizalama (thermal_alignment.align + sıcak-cihaz teyidi) + sıcak bölge kuralı → `rapor.html` (görseller gömülü, tek dosya), `rapor.xlsx` (Bulgular/Çekimler, filtreli), `rapor.json`. `--yeniden <klasör>` HTML'i json'dan yeniden üretir.
- `Rapor.cmd`: klasörü üzerine sürükle-bırak → `ciktilar/rapor_<ad>/`, bitince raporu açar.
- PDF: `msedge --headless=new --no-pdf-header-footer --print-to-pdf=<pdf> file:///<rapor.html>` (her pano yeni sayfada).
- Demo: Ü4 "7- PRES VE KURUTMALAR" 68 çekim / 45 pano, 152 s (3 model); hizalama kabul 45, belirsiz 11, uyumsuz 12; bulgu acil 5, öncelikli 17, izle 142 (izle katlanır). Pano adlarının hepsi Excel'le eşleşti. Çıktı `ciktilar/prototip_U4_pres/`.
- Açık: ΔT eşikleri taslak (kare medyanına göre); "izle" çok kalabalık → benzer-eleman ΔT'sine geçiş ya da eşik onayı; fuse/terminal ısıları çoğu zaman "eleman tanınamadı" kalıyor.
- **05.12 akşam güncellemesi:**
  - **Cihaz bazlı kritiklik:** `config/esik_tablosu.json`. Seviye üç ölçütün en kötüsüdür:
    - mutlak sıcaklık (türe göre)
    - pano içi ortama fark (NETA; ortam = karenin %10 yüzdeliği)
    - benzer eleman ya da faz farkı (NETA'dan uyarlandı)
  - **Eleman yoksa** `_genel` satırı kullanılır. Genel yorumlayıcı artık bağlı bölgeler yerine termal tepe noktalarını kullanıyor; bunlar `peaks` (ayrı sigortalar ayrı nokta olur) ve `phase_ref` (aynı hizada ≥2 komşu tepe ile faz karşılaştırması).
  - **Kaynaklar:** NETA ve NEC ikincil kaynaktan okundu. Cihaz eşiklerinin çoğu "UZMAN" varsayımı; bakım ekibi onayı gerekli.
  - **Makullük kontrolü:** karenin en soğuk noktası 50 °C'nin üstündeyse çözüm şüpheli sayılır, kritiklik verilmez. IR_02454'te kamera kalibrasyon anında kaydetmiş: kamera 17,6–66,7 °C, çözüm 100–130 °C.
    - Bu kameranın IS2'lerinde `ImageProperties.json` yok, yani referans min/max ile doğrulama yapılamıyor.
  - **`--yeniden <klasör>`:** kritiklikleri güncel eşik tablosuyla yeniden hesaplar, ardından HTML, Excel ve PDF'i (Edge başsız) üretir.
  - **Demo sonucu:** acil 5, öncelikli 53, izle 159. PDF 134 sayfa; her pano yeni sayfada başlıyor.
- **05.12 gece: indeks + arayüz.**
  - **Bir kez analiz et, çok kez raporla** (`rapor_index.py`):
    - Her IS2 `(boyut, mtime)` ile tanınır, SHA-256'sı `ciktilar/index.sqlite → dosya` tablosundadır.
    - Analiz SHA başına bir kez yapılır (`ANALIZ_SURUM` + model anahtarı) ve `ciktilar/onbellek/<sha[:2]>/<sha>/` altına yazılır:
      - `analiz.json` (eşikten bağımsız: tespitler, IR kutuları, tüm tepe noktaları, hizalama ölçütleri)
      - `v.jpg`, `k.jpg`, `t.jpg`
    - Kritiklik rapor anında `classify()` ile hesaplanır. Eşik değişince `--yeniden` IS2 okumadan saniyeler içinde yeniden üretir.
    - Tablolar: `olcum` (arama), `rapor` / `rapor_oge` (durum), `notlar` (inceleme).
  - **`fluke_rapor.py`:**
    - Çoklu kaynak alır: `kaynak...`, `--liste dosya.txt`, `--kapsam "ad"`. Birden çok kaynak tek bir birleşik PDF + Excel olur.
    - 6 çekimlik test: ilk çalıştırma 25 s, önbellekten 10 s (PDF dahil).
  - **`arayuz.py` + `arayuz.html`** (`Arayuz.cmd`, http://127.0.0.1:8770, yalnız yerel). Sekmeler:
    - Durum: liste ↔ arşiv ↔ rapor
    - Arama: SQL; grup, alan, eleman türü, kritiklik, Tmax süzgeci; sonuçlardan rapor üretme
    - İnceleme: çekim bazlı hata ayıklama ve not kuyruğu. Görünümde:
      - tüm tespitler ve güven değerleri
      - tüm tepe noktaları
      - kamera ekranı
      - hizalama bindirmesi (fotoğraf Canny kenarları termal üstüne çizilir; yeşil kabul edilen, sarı aday hizalama)
      - ölçütler
      - sorun etiketi + not
    - Rapor üret: ağaçtan çoklu seçim → tek rapor
    - Raporlar: PDF, Excel, HTML, zip paylaşım paketi
    - Eşikler: düzenle → tüm raporlar yeniden sınıflanır
  - **Görseller sadeleşti:** rapor fotoğrafında yalnız bulgu veren elemanlar numaralı. Sahipsiz noktanın 50 px yakınında eleman varsa yorumda adıyla anılıyor ("ısı, hemen yanındaki Kontaktör (#5) ya da bağlantı ucundan…").
  - **Kalibrasyon anı taraması** (`tools/scan_tmin.py`, 2.947 dosya):
    - Sağlam çekimlerde Tmin en çok 49,2 °C (Ü2 pres bölgesi).
    - Yalnız 3 çekimde (IR_01575, IR_02454, IR_02069) Tmin 83–135 °C. Üçünde de kamera ekranı çok farklı değer gösteriyor, ikisinde "Kalibre ediliyor" yazıyor.
    - Fark sabit bir kayma değil, yani düzeltilemiyor; bu çekimler işaretleniyor. Eşik 65 °C (`TMIN_PLAUSIBLE`).

**05.12.2026 gece (2):** Rapor imzası (`rapor_index.imza`: kaynak IS2 yol/boyut/zaman + eşik tablosu + `fluke_rapor.py` + model). `rapor.json` imzası tutuyorsa rapor yeniden üretilmez: arayüzde süreç başlamaz, mevcut PDF hemen açılır (~0,1 s; CLI ~5 s). Zorlamak için `--zorla` / arayüzde "güncel olsa da yeniden üret". Birleşik rapor klasör adı artık seçimin özetinden (aynı seçim → aynı klasör). İnceleme modunda tespit ve tepe noktası satırlarına tek tıkla işaret düğmeleri (yanlış / sıcaklık? / yanlış alarm / eleman eksik) eklendi; notlar `notlar` tablosuna, İnceleme listesinde "açık not" süzgeciyle bulunur.

**05.12.2026 gece (3) — rapor ve arayüz düzeni:** PDF/HTML: 1. sayfa özet (sayılar, kritiklik → yapılacak iş açıklaması, en fazla 15 acil bulgu, pano tablosu; satırlar pano/çekime iç bağlantı, pano sayfalarında "↑ özet"). Uzun aksiyon listesi PDF'ten çıktı (HTML'de katlanır, tam liste Excel'de). Gerekçe metinleri kısaltıldı ("91 °C ≥ 90 °C sınırı; ortamın +68 °C üstü"). U4 pres: 134 → 63 sayfa, yeniden üretim 47 → 19 s. Excel: Özet · Bulgular · Görseller (çekim başına fotoğraf + termal) · Çekimler · Eşik tablosu; satırlardan Görseller'e kitap içi bağlantı. Kamera ekranı "doymuş" algısı (`kamera_doymus`): kamera Manuel aralıkta kalıp sahne aralık dışındaysa ekran tek renk (92 çekimin 13'ü); bu durumda raporda fotoğraf gösterilir, incelemede açıklama yazar — ölçüm etkilenmez. Arayüz: açık/koyu/otomatik tema, tüm listelerde sayfalama, Durum'da sayı kartları ve grup satırları süzgeç, pano görünümü (`#pano/<grup>/<kod>`: rapor üretmeden bulgular + sade görseller, `/api/pano`, `/api/rimg`).

**05.12.2026 gece (4):** (a) Doymuş kamera ekranı artık analizde düzeltiliyor: kamera ekranı IR karesini birebir gösterdiği için (6 çekimde ölçek 1,00, kayma 0 px) doymuş ekran yerine ölçümden çizilen termal konuyor; hizalamanın önizleme tanığı da bununla çalışıyor. Önbellekteki 13 doymuş çekim `tools/doymus_onar.py` ile yenilendi: 5'i belirsiz → kabul (bindirme gözle doğru). (b) `fark_dusur` (eşik dosyası, varsayılan açık): sıcaklık türün İzle sınırının altındaysa ortam ve benzer/faz farkı ölçütleri bir seviye düşer. U4 pres: İzle 159 → 50, Öncelikli 53 → 3, Acil 5 → 5; PDF 57 sayfa. Eşikler sekmesinde açılıp kapatılabilir.

**05.12.2026 gece (5) — yer imleri ve adlandırma:** PDF'ler Edge `--generate-pdf-document-outline` ile başlıklardan yer imi (kenar çubuğu) taşıyor: Özet (Acil bulgular, Panolar) → alan → pano (+ en kötü kritiklik) → çekim → Ek: ölçütler. Klasör ve dosya adları konumdan (`rapor_index.konum_adi`): `ciktilar/Üretim 4 - Pres ve Kurutmalar Bölgesi - OCT-07005/Üretim 4 - Pres ve Kurutmalar Bölgesi - OCT-07005 - Termal rapor 2026-11-18.pdf|.xlsx|.html`; zip aynı adla. Aynı ad başka bir seçimden geliyorsa klasöre seçimin kısa özeti eklenir. Eski `rapor.pdf` bağlantıları sunucuda yeni dosyaya yönlenir; indirmede dosya adı konum adıdır. Mevcut raporlar yeniden adlandırıldı; test_guncel (rapor_Ü2_07001'in kopyası) silindi. Rapor.cmd artık klasör adı vermiyor, açılacak HTML'i `ciktilar/_son_rapor.txt`'den okuyor.

**05.12.2026 gece (6):** (a) Genel kural (eleman bulunamayan noktalar) artık ortam farkı kullanmıyor (`_genel.ortam=false`): yalnız ≥60/75/90 °C mutlak ya da faz farkı. U4 pres: İzle 50 → 23, Öncelikli 3 → 4, Acil 5 → 3 (iki "acil" yalnız ortam farkından geliyordu; 80,4 ve 78 °C artık mutlak sınırdan Öncelikli). (b) PDF sayfa düzeni: pano sayfaları sabit A4 (276 mm, taşma gizli), sayfa başına en çok 2 çekim, her sayfada üst bant (fabrika › alan, ↑ özet) + pano künyesi (devam sayfasında "sayfa 2/3"), altta rapor adı; görseller sabit 70 mm yükseklik; çekim başına en çok 5 bulgu satırı (fazlası Excel'de). Baskı ölçüsünde tarayıcıda denetlendi: 52 pano sayfasının hiçbirinde taşma yok. (c) Uygulama penceresi: `arayuz.py` Edge'i `--app` kipinde ayrı profille açar (adres çubuğu/sekme yok, kendi görev çubuğu simgesi `assets/fluke_reporter.ico`); pencere kapanınca sunucu da kapanır; sunucu zaten açıksa yalnız pencereyi açar. Konsolsuz başlatma: `Fluke Reporter.lnk` (pythonw; yerel, git dışı). `--tarayici` eski davranış.

**05.12.2026 gece (7) — sıcak nokta ↔ eleman ilişkisi (analiz a3):** Kullanıcı şikâyeti: IR_02329 S1 (55,8 °C) Trafo #2 gövdesinin hemen üstünde olduğu hâlde "eleman tanınamadı" denip alakasız noktalarla faz karşılaştırmasından Öncelikli almıştı. Neden: trafonun sıcak gövdesi IR kutusunun ~40 px üstüne taşıyor, S1 kutuya 69 px (yakınlık yarıçapı 50 px). Çözüm (`tepeler()`): tepe kutunun ±6 px içindeyse sahip o; değilse tepenin sıcak bölgesi (bulanık T ≥ ortam + 0,5·(tepe − ortam) bağlı bileşeni) bir kutuyla örtüşüyorsa (bölgenin ≥%20'si ya da kutunun ≥%30'u, bölge ≤ 4× kutu, boşluk ≤ 120 px) sahip o kutu (`bolge=True`, bulgu metnine "sıcak bölge kutunun dışına taşıyor"); yoksa 50 px içindeki en yakın kutu "yanı". Tek gövdeli türlerde (`"faz": false`: trafo, sürücü, PLC, güç kaynağı, fan, priz, kondansatör, reaktif röle) faz karşılaştırması yapılmaz. `tools/tepe_yenile.py` önbellekteki analizleri YOLO çalıştırmadan IS2 sıcaklığından yeniden ilişkilendirir (92 analiz, 24 çekimde ilişki değişti). Sonuç: IR_02329 bulgusuz (55,8 °C < trafo İzle 85 °C); U4 pres İzle 23 → 16, Öncelikli 4 → 3, Acil 3.

**10.12.2026 (8) — Antigravity denetimi, iş yönetimi, İnceleme ekranı:** (a) `../antigravity/` (Gemini) çalışması denetlendi: kod bulguları doğru (`thermal_alignment.py` ptp normalizasyonu, `abs(ys-j)>12` omuz maskesi; `*_row` içindeki tepelerin "eleman tanınamadı"ya düşmesi) — henüz uygulanmadı. 9 partilik etiket yamaları (407 eklenen kutu) `labels/`a uygulanmadı; nadir sınıf kesin işaretleri güvenilmez (P9_02: kadraj kenarından kesik kutuya kesin `current_transformer`). Kör kıyas referansı Claude etiketleridir (gerçek doğru değil), 16 kare. v2 "salt okunur" dese de 07.12'de kullanıcının başlattığı ADP işi gerçek `fluke_rapor.py` ile asıl önbelleğe 341 analiz yazdı (zararsız). Ortak kurallar: `AGENTS.md` (Codex/Antigravity da okur). Codex CLI: `%LOCALAPPDATA%\OpenAI\Codex\bin\codex.exe exec`. (b) `fluke_rapor.py`: `--cihaz oto|gpu|cpu`, günlükte `CIHAZ`, `TOPLAM`, `ASAMA`, çekim satırında `kaynak=önbellek|yeni`; `<rapor>/_duraklat` dosyası varsa o anki çekim bitince `DURAKLATILDI` yazıp çıkış kodu 3. (c) `arayuz.py`: işler `ciktilar/_isler.json`'da kalıcı (uygulama kapanıp açılınca PID'den çalışıyor/bitti/yarıda kaldı anlaşılır); Duraklat (güvenli, süreç dondurma yok) / Devam et (önbellekten sürer) / Kaldır; GPU denetimi (`/api/sistem`: torch CUDA + nvidia-smi) ve NVIDIA kart varken CPU torch kuruluysa tek tıkla CUDA 12.8 torch kurulumu. (d) Rapor üret: yeni iş kartı (iki tonlu çubuk: önbellek/yeni, gerçek sayılar, kalan süre, cihaz, hizalama sayaçları; akan animasyon yok). (e) İnceleme ekranı (v2'den seçilenler): fotoğraf + termal yan yana vektör kutular, tablo↔görsel vurgu, canlı °C (termalde; hizalama kabulse fotoğrafta da), perde kaydırıcı, "Fotoğrafı aydınlat" (yalnız gösterim, CLAHE+gamma), "Görünüm" menüsü (kutu no, tüm sıcak noktalar, palet: Rapor/Fluke benzeri/Gri), büyütme+yakınlaştırma, ←/→ gezinme; listede uzun uyarılar yerine kısa rozet. Dikkat: termal koordinatlar (tepeler, `ir` kutuları, `affine` hedefi) 768×576'dır. Test: U3-04001 (duraklat→devam, 4 önbellek + 4 yeni, GPU ~2 s/çekim), U3-09018, Ü4'te adı QR metninden gelen bir pano klasörü (`06-ÜRETİM 4/%7B%0A%22CODE_TYPE…`, veri tuhaflığı).

**10.12.2026 (9) — hizalama varyant D, sıra kutuları, paralel hizalama (analiz a5):** (a) Antigravity'nin hizalama önerileri parça parça ölçüldü (`tools/hiza_deney.py`, önbellekteki 122 belirsiz/uyumsuz + 250 rastgele kabul = 372 çekim; gözle denetim `tools/hiza_bak.py`: termal üstüne fotoğraf kenarları). Varyantlar: M = 2B ikinci-tepe maskesi (2 yeni kabul), B = M + termal %2–%98 + CLAHE (7), C = B + karanlık fotoğrafta gamma + CLAHE (10), D = C + tekil-tepe eşiği .20 / fark .04 (20). D'nin 20 yeni kabulü tek tek bakıldı: 16 açıkça doğru, 3 belirsiz (bulanık termal, tekrarlı dikey kablolar, ~15 px şüpheli), 0 yanlış. 250 kabulden 2'si kaybedildi (biri muhtemelen doğruydu, biri bulanık); kalanların konumu medyan 1,5 px değişti, 25 px'ten fazla kayan tek çekimde (IR_00315 (2)) D daha doğru. D varsayılan oldu (`thermal_alignment.VARSAYILAN`; `align(opt={}, strong=.25, margin=.05)` eskisi). Hız aynı (~4 s/çekim işlemci). (b) Sıra kutuları (`*_row`): sıcaklığı ölçülmez ama termal karşılığı (`ir_sira`) tutulur; sahibi olmayan tepe sıranın içindeyse ona bağlanır, sıranın temel türünün eşiği uygulanır (`ROW_BASE`; device_row → genel), bulgu "S1 · Kontaktör sırası #4 içinde", aynı sıradaki noktalar tek satır ("sırada 3 sıcak nokta"). 80 kabul çekiminde bulgu satırı 173 → 156. (c) `fluke_rapor.py --isci N` (varsayılan min(6, çekirdek/2)): IS2 okuma + sıcaklık + hizalama işçi süreçlerde önden yürür (`hazirla()`), YOLO ana süreçte; sonuç tek süreçle birebir aynı (3 çekimde karşılaştırıldı), U3-09006 35 çekim 108 s (önce ~5–8 s/çekim). Duraklat işçileri iptal edip ~13 s içinde çıkar. (d) `rapor_index.klasor_sec`: kaynak yolu kaydı olmayan eski raporlar artık aynı klasöre yazılır (önce "(da39a3)" gibi ekli kopya açılıyordu; da39a3 = boş metnin SHA-1'i — Ü2-07001'in kopya klasörü bundan). (e) Yeniden üretilen raporlar (a5): Ü4 pres 68 çekim kabul 45 → 47, bulgu Acil 3 / Öncelikli 3 → 5 / İzle 16 → 14 (yeni Öncelikli'ler OCT-07007 IR_02331/02332 motor koruma şalteri: benzerlerine göre +16/+17 °C, 55 °C İzle sınırının altında olduğu için Acil'den bir düşük; küçük hizalama düzeltmesi kutu sıcaklığını değiştirdi); ADP 582 çekim kabul 370 → 394, belirsiz 146 → 126, bulgu satırı 914 → 907, "eleman tanınamadı" 176 → 153. ADP yeniden analizi 11.762 s sürdü (~20 s/çekim; sonra ölçülen 5–8 s; nedeni doğrulanmadı, paralellikten önceydi). Test raporları: U3-09006, Ü2-07003, Ü2-07004. `tools/tepe_yenile.py` a5 öncesi analizleri artık taşımaz (hizalama değişti, yeniden analiz gerekir).

**10.12.2026 (10) — Fluke paleti doğrulandı, tablo sıralama, profil şişmesi:** (a) Kamera paleti: IS2 `CalTempDataRex.gpbenc` alan 4 / alt alan 12 = 256 ARGB (Antigravity'nin bulduğu yer; bağımsız çıkarıldı). 120 rastgele çekimde birebir aynı; Antigravity'nin 17 noktası tablonun her 16. girdisi (fark 0); 8 çekimin kamera ekranındaki renk çubuğu tabloya medyan 8,7/255 yakın ve sıra birebir — yani kameranın kendi ölçeği. Ekranların çoğu termal+fotoğraf karışımı (IR-Fusion) olduğu için ekranın tamamıyla karşılaştırma işe yaramaz (saf termal tek ekranda fark 23,5, Inferno 87). Arayüzde 256 girdilik tablo "Fluke (kamera paleti)" adıyla. (b) Tablolar: başlığa tık → artan / azalan / varsayılan, ok gösterilir; sıralama dizinin kendisinde (satır indeksli tıklamalar doğru kayda gider); İnceleme'de ←/→ görünen sırayı izler. Açılır listeler özel oklu, filtre onay kutuları hap düğme, Arama ve İnceleme'de "Süzgeçleri temizle". `[hidden]` artık `.btn` gibi display kurallarına yenilmiyor. (c) Uygulama penceresinin Edge profili (`ciktilar/_uygulama_profil`) 907 MB olmuştu (Edge bileşen eklentileri 404 MB, bileşen önbelleği 184 MB, ProvenanceData 169 MB); pencere artık `--disable-extensions --disable-component-update --disable-background-networking --disk-cache-size=50MB` vb. ile açılıyor. Var olan klasör silinmedi (kullanıcı kararı). İş günlüğü dosya tanıtıcısı artık kapanıyor; kaldırılan işin süreç kaydı da temizleniyor. (d) Ölçüm: hazırlık+hizalama ~2 s/çekim (işlemci), 3 modelle tespit ~0,05 s/çekim (GPU) — darboğaz hizalama.

**11.12.2026 (11) — elle analiz, ikonlar, Raporlar taşması, pywebview:** (a) Analiz edilmemiş çekimler: pano görünümünde "Analiz et ve incele" → `POST /api/analiz {yol}` → `fluke_rapor.py <IS2> --ensemble --yalniz-analiz --isci 1` (rapor üretmez, `ANALIZ <sha>` yazar) → İnceleme açılır (~15 s). `find_root` artık tek dosya yolunu kabul ediyor. (b) Tek tip çizgi SVG ikon seti (`IC` sözlüğü, arayuz.html): yenile, tema, sayfalama, duraklat/devam/kaldır, PDF/Excel/HTML/Paket, kaydet, işaretle, analiz ediliyor. (c) Raporlar: ad/kapsam 3 satıra kırpılır (`.kis`, `td.k` nowrap'i ezilir), tarih tek satır, bağlantılar 2×2; diskte klasörü olmayan raporlar listelenmez (İnceleme'deki "raporlar" bağlantıları da). (d) İnceleme'de "°C okumak için imleci gezdir" yazısı hiç güncellenmiyordu (`#ft .cap` seçicisi yanlıştı, hata Fluke paletini de engelliyordu) — düzeltildi. (e) Pencere: varsayılan artık pywebview (WebView2; 6.2.1 + pythonnet, ~6 MB; profil `ciktilar/_webview` ~12 MB); `--edge` eski Edge uygulama penceresi, pywebview yoksa ona düşer. İndirme açık (`ALLOW_DOWNLOADS`), yeni sekme bağlantıları varsayılan tarayıcıda. Otomatik test geçti; indirme elle denenmedi. (f) Kullanıcı Antigravity v2'nin 3 kipli füzyonunu (Karışım / görsel üstünde sürüklenen Perde / Kutu içi) bizim tek kaydırıcıdan daha çok beğendi; 12 maddelik karşılaştırma `ciktilar/ozet_2026-12-11/index.html`'de, kullanıcının yorumu bekleniyor — o gelmeden İnceleme yerleşimi değiştirilmeyecek.

**11.12.2026 (12) — v2'den taşınanlar, Antigravity ile ortak dosya:** (a) İnceleme: soldan sağa perde kaldırıldı; yerine "Termali fotoğrafta göster" tiki + saydamlık (termal, `affine` tersiyle fotoğraf koordinatına `#fcan` olarak oturur; o anki paleti kullanır), "Hizalama kenarları" (fotoğrafta tarayıcıda Sobel, 640×480, üst %8), "Eksik kutu çiz" (fotoğrafta sürükle → not metnine `kutu [x1, y1, x2, y2]` fotoğraf pikseli, etiket "Eksik eleman"), belirsiz hizalamada `ir_aday` ile tahmini kesikli kutular (Görünüm menüsü) ve `aday_affine` ile bindirme. Tercihler `localStorage.gor` içinde (`fuz`, `fuzo`, `ken`, `aday`). Kutu içi (PiP) bilerek alınmadı. (b) Rapor üret: hızlı seçim (Raporlanmadı / Kısmen / temizle), ağaçta arama, pano+çekim sayacı. Pano görünümünde "İncele" düğmesi. (c) Antigravity'nin 07.12 etiketleme işi 11.12 14:53'te uygulama açılınca kendiliğinden sürdü (parti 8–10 bitti, 12–13 sürüyordu; yalnız `antigravity/etiketleme/`). Ortak yazışma dosyası: `../antigravity/claude_antigravity_tartisma.md` (agent-discussion biçimi; Antigravity'nin kayıtları `~/.gemini/antigravity/brain/<id>/.system_generated/logs/chunks/transcript/` altında okunabilir).
(d) pywebview penceresine `assets/fluke_reporter.ico` ve `SetCurrentProcessExplicitAppUserModelID('FlukeReporter.Uygulama')` verildi (görev çubuğunda Python simgesi çıkıyordu). (e) `../antigravity/arayuz_v2/arayuz_v2.py` (Antigravity'nin dosyası, kullanıcı karşılaştırma için açarken): aynı Edge profili zaten açıkken `msedge` işi hemen dönüyor, v2 sunucusunu kapatıyordu → açık pencere ERR_CONNECTION_REFUSED. Artık o profille Edge kaldıkça sunucu sürüyor (psutil). Yedek yok; değişiklik dosyada "Claude düzeltmesi" yorumuyla işaretli.

**14.12.2026 (13) — pano değerlendirmesi, hızlı tarama, açılış süresi:** (a) `pano_yorum(ss)`: pano başına tek cümle (HTML özet tablosunda pano adının altında, pano sayfasında "Değerlendirme:" kutusu, Excel Özet'te "Değerlendirme" sütunu; KPI'ya "normal pano"). Yeni uyarı üretmez: seviye bulguların en kötüsü; cümle = seviye karşılığı + en kötü bulgunun yeri ve ilk gerekçesi + bulgu sayısı. Pano içi ortam ≥ 40 °C ise (IEC 61439-1 çevre havası en çok +40 °C) bilgi cümlesi "havalandırma/fan kontrol edilmeli". (b) `--hizli` (arayüzde Rapor üret → "Hızlı genel tarama (modelsiz)"): hizalama ve YOLO yok (`align='atlandi'`), termal tepe noktaları genel kural + faz komşusu farkıyla değerlendirilir. Analiz `<önbellek>/analiz_hizli.json`'a yazılır — tam analizin (DB satırı, İnceleme, arama ölçümleri) yerini ALMAZ (ilk denemede alıyordu; U3-09006 ve Ü2-07004'ün tam analizleri yeniden üretilerek düzeltildi). Klasör ve dosya adında "hızlı tarama". Ölçüm: hesap 0,4 s/çekim (IS2+sıcaklık 0,3) vs hizalama 3,2 s; Ü2-07004 30 çekim 20 s. Tam modda aynı panoda bulgu 35, hızlı modda 55 (her sıcak nokta ayrı; eleman gruplaması yok). (c) `tools/sample_report.py` ve `tools/eval_unmasked.py` ultralytics'i modül başında içe aktarıyordu; `fluke_rapor` içe aktarması 16,4 s → 1,3 s (her paralel işçi de bunu ödüyordu). Önbellekten rapor üretimi (35 çekim) ~17–20 s; bunun çoğu görsel + PDF.
(d) Hızlı tarama (aynı gün, kullanıcı: "her sıcaklığa aman aman demesin"): yalnız mutlak sınır (genel 60/75/90 °C; faz komşusu farkı kullanılmaz) ve `BIRLESTIR_PX = 80` içindeki noktalar tek bulgu ("yakınında N sıcak nokta daha"). U3-09006: 55 → 35 bulgu, Acil yok. (e) Sunum örnekleri: 12 çekim (hizalama kabul, çok eleman, elemana bağlı bulgu) → `ciktilar/Sunum örnekleri - 12 çekim/`; `ciktilar/_one_cikan.txt` (sha listesi) İnceleme listesinde en üstte "★ öne çıkan". (f) İnceleme: imleç rozetinde ortama fark (v2'deki gibi); pano içi (görüntü ortası) parlaklığı < 45 ise de "Aydınlat" kendiliğinden açık (`/api/incele` → `bright_merkez`; arşivde 62 çekim). Eşikler'e salt okunur "Benzer farkı" / "Faz farkı" sütunları. Rapor dosya yolu `.png` da sunuyor. (g) Bekleyen karar (`ciktilar/karar_2026-12-14/index.html`): göreli ölçütler (ortama fark, benzer/faz) tek başına Acil verebiliyor; ör. ADP OCT-TR23ADP10 IR_00594 kontaktör sırasında 71 °C (mutlak yalnız İzle) ortamın +43 °C üstü diye Acil. Simülasyon (tüm raporlar): şimdiki Acil bulgu 262 / ADP Acil pano 39; B (göreli ölçüt mutlak seviyeyi en çok 1 basamak yükseltir) 195 / 29; C (Acil yalnız mutlaktan) 135 / 24. Ayrıca fotoğraf kutularına "tür · sıcaklık" etiketi (v2) kararı bekleniyor.
(h) Karar (kullanıcı, 14.12): **seçenek C** — Acil yalnız mutlak sınırdan; ortama fark ve benzer/faz farkı tek başına en çok Öncelikli (`judge`; `esikler.json` `"acil_yalniz_mutlak": false` eski davranış). Tüm raporlar yeniden üretildi. İnceleme'de "En yüksek" süzgeci (yalnız Acil / Öncelikli ve üstü / bulgusu olan; `olcum` tablosundan). Kutu hover: kutunun içi de hover alır (önceden fill:none → yalnız kenar), küçük kutu üstte çizilir. pywebview'de rapor PDF/HTML bağlantıları uygulama içi ayrı pencerede.
(i) İnceleme sadeleşti (14.12): "Görünüm" menüsü kalktı; tikler tek sırada: Tespitler (kutular), Numaralar, Sıcak noktalar, Tüm tepeler, Tahmini kutular (yalnız belirsiz hizalamada), Aydınlat, Termali fotoğrafta göster (+ saydamlık, "tüm fotoğraf / yalnız termal alanı" = fotoğraf termal kameranın gördüğü alana yakınlaşır), Hizalama kenarları, Palet. Varsayılan açık: Tespitler, Numaralar, Sıcak noktalar; Aydınlat karanlık çekimde kendiliğinden. Sağ üstte Acil/Öncelikli/İzle kısa açıklaması. Sol: Bulgular + Sıcak noktalar; sağ: Sorun işaretle + Elemanlar. Yeni `hat()`: sahipsiz sıcak nokta aynı sütundaki elemanın altında/üstünde (dikeyde ≤ 2 kutu boyu) ise "Kontaktör #18 altında · aynı hatta bağlantı/kablo olabilir" (ör. U3-TR27ADP4 IR_00710 S5/S6); raporlar yeniden üretildi.
(j) Bulgusu olan elemanın hattındaki (altı/üstü) sıcak kablo ayrı bulgu yazılmaz; elemanın bulgusuna "altındaki kablo/bağlantı da N °C" diye eklenir (kablo elemandan kritikse ayrı kalır). Örnek U3-TR27ADP4 IR_00710: 6 → 4 bulgu.
(k) İnceleme seçim: görseldeki kutuya/noktaya tıklayınca tablodaki satır (tablo kendi içinde kaydırılır) mavi vurgulanır ve kalıcı seçili kalır; satıra tıklayınca görselde işaretlenir; Esc ya da aynı öğeye tekrar tıklama seçimi kaldırır. Elemana bağlı sıcak nokta → elemanın satırı; satırı yoksa tepe noktaları tablosu.
(l) PDF okunabilirlik (14.12): özet sonrası tek başına kalan veri kalitesi çubuğu boş sayfa açıyordu → paragrafla birlikte bölünmez; alan kodları büyük harf kalır (OCT-TR23, "Oct-tr23" değil); özet Acil tablosunda aynı çekimin tanınmayan noktaları tek satır ("S1–S4 · 4 sıcak nokta"); tek çekimli sayfada 12 bulguya kadar; "yanı" noktaları da elemanın bulgusuna eklenir. `pano_disi()`: sahipsiz nokta tanınan elemanların (≥4) kapsama kutusunun 40 px dışındaysa "eleman alanı dışında"; ayrıca termal karenin üst/yan kenarına 60 px yakınsa en çok İzle (U3-10011'de panonun üstündeki 105–111 °C arka plan Acil çıkıyordu; arşivde 30 nokta, gözle ~%85 doğru). Sunum setinden U3-10011 çıktı, U3-TR26ADP6 girdi. Elle kutu/notta "Eleman türü" seçimi (nota "tür: Kontaktör (contactor)"). Arama: "yalnız eleman bulunamayan noktalar" yerine "Konum" (elemanın kendisi / elemana bağlı nokta / bağlanamayan nokta / eleman alanı dışında / hizalama yok / hızlı tarama) ve "ΔT ortam ≥".
(m) Analiz / rapor ayrımı (14.12): Durum'a "Analiz edildi" durumu (tüm çekimleri önbellekte, hiçbiri raporda değil) ve "Analiz kapsamı: X / Y çekim"; 0 değerli kutular soluk/tıklanamaz; grup süzgeci başlıkta yazılı. Toplu analiz: Durum'da "Listelenenleri analiz et" ve Rapor üret'te "Yalnız analiz et (rapor üretme)" → `start(..., analiz=True)` `fluke_rapor --yalniz-analiz` çalıştırır, günlük `ciktilar/_analiz/<iş>`; iş kartında "yalnız analiz". İnceleme'de "Eleman tanıma" süzgeci (hiç tanınmadı = eleman 0 ya da hizalama kabul değil / hepsi bağlı / karışık / hiçbiri bağlı değil; `BAGLANAMADI` olcum eleman metninden). Sayfa başlıkları birimini söyler: İnceleme "çekim listesi", Arama "bulgu listesi". Açılışta siyah pencere yerine "açılıyor" ekranı; ana sayfa Cache-Control: no-cache.
(n) Açılışta siyah pencere (14.12): asıl sebep WebView2'nin otomatik proxy araması (WPAD), bu ağda ~45 sn. webview_pencere WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--no-proxy-server koyuyor; Edge yedek penceresine de --no-proxy-server. Ölçüm: pencere 2,0 sn, sayfa 2,6 sn (önce ~47 sn). Uygulama yalnız 127.0.0.1'e bağlanır; dış bağlantılar varsayılan tarayıcıda.
(o) Sunum hazırlığı (14.12): Durum'un üstünde 'Bulgu özeti' şeridi (/api/ozet: önem başına bulgu/pano sayısı → Arama'ya süzgeçle gider [window._araOn]; en sıcak 5 Acil çekim küçük resimle → İnceleme; fabrikalara göre yığılmış çubuk). İş durumu renkleri nötr (mavi/gri), sıcak renkler yalnız önem için. Sayfa açıklamaları tek satır + ⓘ. Eşikler: Türkçe sınıf adları (api/esik '_tr' ekler, kayda yazılmaz), salt okunur, 'Düzenle' ile açılır. QR adlı klasörler: rapor_index.kod_okunur ('Ekipman 109617', 'QR bağlantısı (drive.google.com)'); eski bozuk adlı rapor scratchpad'e taşındı, yenisi üretildi.
(p) Seçim sepeti (14.12): Durum'da pano, İnceleme'de çekim onay kutuları (sessionStorage 'sep'); seçim çubuğu 'Seçilenleri analiz et / Seçilenlerden rapor / temizle', seçim yokken 'Listelenenleri…' düğmeleri. Rapor üret ağacı sepetteki panoları işaretler, çekimler uretSecili'ye eklenir; 'Analizi hazır olanları seç'. Durum'da özet şeridi düğümü korunur (kutulara tıklayınca titreme yok). Tema düğmesi iki durumlu ay↔güneş (kullanıcının theme-toggle örneği), tercih yoksa sistem teması.
(q) Menü 4 başlık (14.12): Özet (durum) · Bulgular (alt sekmeler Çekimler=inceleme / Bulgu listesi=arama) · Raporlar (Rapor üret / Üretilmiş raporlar) · Eşikler; SAYFA/ALT eşlemesi, #altnav. Eski adresler (#arama, #uret…) çalışır. Arama ve Çekimler süzgeçleri sessionStorage'da (suz_arama, suz_incl): geri dönünce korunur. Bulgu listesinde 'çekime göre grupla' (en kritik bulgu + '+N bulgu daha'); pano adları pano sayfasına bağlantı; pano sayfasında '← Geri'.
(r) Açılıştaki kısa siyah kare (14.12): pencere hidden=True açılır, 'loaded' olayında (en geç 8 sn) gösterilir; arka plan Windows AppsUseLightTheme'e göre. 'açılıyor' ara sayfası kaldırıldı. Ölçüm: pencere 2,7 sn'de içerikle görünür. Not: uygulama zorla kapatılınca profilin msedgewebview2 süreçleri bir süre açık kalabiliyor; açılışı yavaşlatmadı.
(s) Yenile düğmesi animasyonu (üstüne gelince yaylı dönüş, tararken sürekli dönme, bitince yeşil tur); Raporlar'da kapsam yolu kodOku ile okunur; çekim sayfasında '← Geri'; Rapor üret hızlı seçim düğmeleri sayılı ve boşsa gizli; orta genişlikte önem kutuları yan yana.
(t) Tarayıcı confirm/prompt/alert kutuları yerine uygulama içi pencere: dlg({baslik,metin,ozet,not,girdi,etiket,tamam,iptal}) → <dialog>, yaylı açılış, bulanık arka plan; Enter=onay, Esc/dışına tık=vazgeç; analizde pano/yeni analiz/süre (çekim başına ≈4 sn) özet kutuları.
(u) Shift ile aralık seçimi (Durum, Çekimler, Rapor üret ağacı; görünen sayfadaki kutular). Seçim çubuğu ekranın altında yüzer (tablo kaymaz, yanlış satıra tıklanmaz). Hata düzeltmesi: Rapor üret ağacında pano kutusu tüm alanı işaretliyordu (tik); artık yalnız kendisi, üst kutular kısmi (—) gösterir, secili() üst kutusu işaretli olanları tekrar eklemez. Not: 'uyumsuz' çekimlerde (fotoğraf termal kareyle aynı anı göstermiyor) raporda görünür fotoğraf yerine kamera ekranı (k.jpg) gösterilir — ekran_mi().
(v) Kamera hizalama değeri yeniden ölçüldü (14.12, 601 'kabul' çekim; IS2'deki bütün sayısal alanlar: VLImageInfo, IRImageInfo, CameraInfo, CalibrationData, metadata.json). Bizim ayak izimiz: W medyan 850 (800–880), merkez x 644±22, merkez y 445±37. Hiçbir IS2 alanı merkez y ile ilişkili değil (en yüksek |r| 0,13; kameranın y değeri r −0,02); odak/mesafe alanı yok. Bizim hizalamaya göre en büyük köşe kayması: kamera ham medyan 61 px (25 px altı %2); kamera + ölçek düzeltmesi (W 850) 41 px (%27); sabit W 850 + medyan merkez 33 px (%33). Yani 23 px'lik ölçek hatası küçük kısım; asıl hata mesafeye bağlı dikey paralaks (±37 px) ve kamera bunu kaydetmiyor. Kamera x değeri iyi (646 ↔ 644). Betik: scratchpad kamera_hiza.py.
(w) İş başlatma geri bildirimi: isGit() bildirim gösterir, Rapor üret sayfasına gider, yeni işin kartına kaydırıp 5 sn vurgular. isIzle() her sayfada çalışır: menüde 'Raporlar' yanında dönen iş sayısı rozeti, iş bitince sağ altta 12 sn'lik bildirim (Rapor hazır → PDF düğmesi). İş başlıklarında kodOku. Uyumsuz çekim karar sayfası: ciktilar/karar_uyumsuz/index.html.
(x) İş deneyimi: kapatırken çalışan iş varsa Evet/Hayır sorusu (MessageBoxW; iş alt süreçte olduğu için pencere kapanınca da sürer — doğrulandı, yalnız bitiş bildirimi gelmez); iş bitince pencere önde değilse görev çubuğu yanıp söner (FlashWindowEx, izle() iş parçacığı); aynı panoları kapsayan çalışan iş varsa /api/uret {'cakisma'} döner, arayüz sorar (uretPost); Kaldır → 'Geri al' (/api/is/geri, yalnız bu oturum); arşiv yenilenince yeni çekim/pano özeti (farkYaz); 'Rapor hazır' bildiriminden 'Raporlarda gör' → rapor en üstte 'yeni' vurgulu; sunucu yanıt vermezse üstte kırmızı bağlantı şeridi (J içinde); boş iş/rapor listelerinde yönlendirme.

## 15. 14.12.2026: toplu raporlar, A_v12_tum, şirket PC'si kurulumu

- **Varsayılan model A_v12_tum** (`models/runs/A_v12_tum/weights/best.pt`, depoda): A_pretrain_v2'den ours_v12 train+val+test ile 67 tur. Eğitime girmeyen test setlerinde A_v12'ye göre v3 mAP50 0,810→0,832 (P 0,845→0,882, R 0,796→0,799, FP 134→98), v4 0,824→0,828 (P 0,896→0,915, R 0,848→0,838, FP 178→142). Tek model varsayılan; 3 model birleşik ≈3 kat yavaş, seçenek olarak duruyor.
- **Toplu rapor** (`toplu_rapor.py`, arayüzde "Toplu rapor" sekmesi, `Toplu.cmd`): alan klasörü başına PDF+Excel → `<arşiv>/RAPORLAR/{Hızlı tarama, Tam analiz}/<grup>/<alan>/`; 40 MB üstü bölümlenir; güncel olan yeniden üretilmez; `_durdur` bayrağıyla durur, kaldığı yerden sürer; birimler paralel (16 iş parçacığı → 4, 8 → 2). `_dizin.json` + `Dizin.html`.
- **Üretilen (14.12.2026):** hızlı tarama 34 rapor / 2.468 çekim (~20 dk); tam analiz 35 rapor / 2.468 çekim / 166 acil bulgu (57 dk, paralel öncesi). İkisi de OneDrive "Termal Raporlar 2026" klasöründe 9 MB'lık zip parçaları + birleştirme .cmd olarak.
- **Süre ölçümü (41 çekim, yalnız analiz, 4 işçi):** işlemci 40 s, ekran kartı 35 s. Tek modelde YOLO süresi önemsiz; zaman hizalama, görsel çizimi ve Edge PDF'inde. ThinkPad T490s (4 çekirdek, 15 W) tahmini, ölçülmedi: tam analiz tüm arşiv ≈2–3,5 sa, hızlı tarama ≈1 sa.
- **Kurulum:** `Kur.cmd` (.venv-ml; NVIDIA varsa torch cu128, yoksa CPU), `requirements.txt` güncel; arşiv kökü arayüzde seçilir (`ciktilar/_ayarlar.json`).
- **Düzeltmeler:** Duraklat her aşamada çalışır; Edge PDF yazınca öldürülür, günlüğü süreç başına; eğitim betiklerinde Windows için `if __name__ == '__main__'` şart (14.12'de eğitim bu yüzden başlamadan çöktü).
- **Bekleyen:** A_v16_bos_r2 21. turda durduruldu (isteğe bağlı devam); `ciktilar`daki iki eski biçimli rapor (U3-09005 hızlı, 244 MB "4 grup") yeni biçime çevrilmedi.

## 16. 16.12.2026: görünür fotoğraf kalitesi ↔ hizalama (oturum foto-kalite)

Deney: `tools/foto_kalite_deney.py` (IS2 salt okunur; sonuç `ciktilar/_deney/foto_kalite/sonuc.json`). Önbellekte hizalanamayan 636 çekimin hepsi (359 belirsiz + 277 uyumsuz) + gerileme kontrolü için rastgele 150 kabul. Varyantlar hizalamadan önce fotoğrafa uygulanır: O ham, L aydınlatma (arayüzdeki `cimg(ayd=True)` ile aynı: LAB-L CLAHE 2,0/8×8 + gamma 0,75), S hafif keskinleştirme (unsharp σ 1,5, 0,6), LS ikisi. Yalnız hizalama kararı ölçüldü; sıcaklık/bulgu yok. O önbellekle 781/786 aynı (5 fark küçük sapma).

| 636 hizasız çekimde kabul | O | L | S | LS |
|---|---|---|---|---|
| tek başına | 4 | 43 | 7 | 43 |
| ikinci deneme (O kabul değilse) | 4 | **46** | 9 | 46 |
| 150 kabulden kayıp (tek başına kullanılırsa) | 0 | 5 | 3 | 6 |

- **Aydınlatma tek başına varsayılan olmamalı** (kabul örneğinde %3 kayıp ≈ arşivde ~60 çekim); yalnız ikinci deneme olarak işe yarar: +42 çekim, arşivde kabul %74,2 → ~%75,9. Yeni kabullerin 42'si gözle: 30 doğru, 9 termal çok düz (karar verilemiyor), 3 yanlış (üçü de fotoğrafın termal kareden sonra/önce kayık çekildiği kareler: U3-TR24ADP6/IR_00611, U4-07016/IR_02465, U3-TR27ADP2/IR_00705). Kazancın çoğu karanlık değil normal parlaklıktaki fotoğraflardan ve "iki yöntem merkezde uyuştu" gerekçesiyle: aydınlatma fotoğrafı kamera ekranına (önizleme tanığı, ham RGB ile eşleniyor) benzetiyor. Keskinleştirme etkisiz. **Uygulanmadı; kullanıcı onayı bekliyor** (hizalama değişikliği ANALIZ_SURUM artışı = tüm arşivin yeniden analizi; ikinci deneme yalnız ~%26 çekimde, çekim başına ~4 s ek).
- **Örnek çekim OCT-TR23ADP5/IR_00572 (2)**: dört varyantta da belirsiz (skor 0,169 → L 0,176; ikinci tepe 0,139, önizleme farkı 68 px). Aydınlatma gözle eşleştirmeyi kolaylaştırıyor ama algoritmanın kararını değiştirmiyor; kamera ekranı panonun üst bölümünü gösteriyor.
- **Bulanıklık asıl etken, karanlık değil.** Yeni ölçü `fluke_rapor.foto_netlik` (640×480 gride Laplace |yanıt| 99. yüzdelik / %1–%99 parlaklık aralığı). netlik < 0,13: uyumsuzların 144/277'si (%52), belirsizlerin 22/359'u, kabul örneğinin 1/150'si. Gözle: < 0,12 belirgin hareket bulanıklığı, 0,15–0,18 yumuşak, ≥ 0,20 okunur. Karanlık (ortalama < 45) hizasızlarda %12, kabulde %9: zayıf ilişki.
- **Uygulandı:** `FOTO_BULANIK = 0.13`; altında analiz notu "Fotoğraf bulanık; hizalama güvenilmez." (`foto_notu`). Yeni analizde `an['netlik']` yazılır; eski önbellekte rapor/İnceleme/pano görünümünde önbellekteki v.jpg'den hesaplanır (orijinalden %5 içinde), yeniden analiz gerekmez. RAPOR_SURUM r5.
- **Arayüz önerisi (onay bekliyor):** "Termali fotoğrafta göster" düğmesine hizalama kabul değilken kırmızı işaret; üç seçenek (A nokta, B "hizasız" etiketi, C uyarı simgesi + kesikli çerçeve) `ciktilar/_deney/ui_secenek/index.html`'de.
- **Arayüz (uygulandı, 16.12.2026, kullanıcı B'yi seçti):** "Termali fotoğrafta göster"de uyumsuz → kırmızı "hizasız", belirsiz → sarı "belirsiz" etiketi.
- **Bekleyen yama planı (kullanıcı: "patch olarak yapalım, henüz bitirmeyelim"):** `align()` sonucu kabul değilse fotoğrafı aydınlatıp (`foto_kalite_deney.aydinlat`) bir kez daha dene; kabul çıkarsa `reason`'a "aydınlatılmış fotoğrafla" ekle, analizde `hiza_aydinlat=True` işaretle. Önce kullanıcı belirsiz/uyumsuz örneklerde başka iyileştirmeler denemek istiyor; hepsi tek yama + tek ANALIZ_SURUM artışıyla gidecek. Yanlış kabulleri azaltmak için aday fikir: fotoğraf bulanıksa (netlik < 0,13) ikinci denemeyi atla (3 yanlıştan 1'ini keser).

## 17. 17–20.12.2026: şirket PC'si debug dönemi ve 1.3.x
- **Dallar:** geliştirme `dev`'de; `main` yalnız kullanıcının onayladığı PR ile (debug istisnası bitti). Teşhis dalı GitHub'dan silindi (20.12); yerelde `teshis-yerel`. `teshis_gonder.py` dal silinmişse eski yerel kopyadan geri getirmez.
- **Ölçülen süreler (şirket PC, CPU, 2.948 çekim, önbellek boş):** hızlı 27 dk (kopya 7 + üretim 16), tam 65 dk (kopya 3 + üretim 57). Önbellek doluyken tam ≈ 7 dk.
- **Ortak analiz arşivi (1.3.5):** `RAPORLAR/_sistem/analiz_ortak/<anahtar özeti>/<sha>.json`; yalnız JSON, ilk yazan kalır (os.rename, ağda da üzerine yazmaz), 8 iş parçacığıyla paralel okuma/yazma, süreç başına tek listeleme + 20 çekimlik yerel/ortak karşılaştırması; eski yerel sonuçlar ortağa yüklenir. Toplu süreç `FLUKE_ORTAK_ANALIZ` ile açar; arayüz süreci kullanmaz. Bilinen sınır: başka PC'nin "güncel" raporları atlandığında analizler çekilmez → o PC'de Bulgular boş kalabilir.
- **Görseller:** v/k/t.jpg önbellekte; eksikse `fluke_rapor.gorsel_tamamla` IS2'den (modelsiz, analyze ile bayt bayt aynı) üretir. `arayuz._gorsel_hazir` İnceleme/dimg/cimg başında.
- **Önbellek bakımı:** `arayuz.onbellek_bakim` günde bir, iş yokken: arşivde olmayan + 30 gün eski klasörler (JSON yalnız ortakta varsa silinir, yoksa yalnız görüntüler); 4 GB üstünde en eski görüntüler.
- **Ağda tarama (1.3.7):** `rapor_index.klasor_listesi` arayüzde ağ yollarında 120 sn bellek; başlatma kontrolü taze başlar ama arşivi bir kez gezer; `toplu_eksik` üretim sürerken donuk. Şirkette 9 dk'lık kontrolün etkisi henüz ölçülmedi.
- **Günlük satırları:** birim başına "N yeni analiz (X s)" / "analiz zaten vardı, atlandı"; ONAY, BAŞLATMA, TOPARLA planı/uygulandı, ORTAK ANALİZ, BAKIM.
- **Arayüz:** kendiliğinden onay hazırlık süresinden bağımsız; üretim bitince kendiliğinden toparla (ayar); "Nasıl kullanılır" sekmesi (kılavuz).
- **Açık:** 2025 fotoğraflarıyla model testi (örnek kopyası gerekli); sessiz-hata-tarama oturumunun üç şüphesi (rapor bekleniyor).
- **Uçtan uca deneme (1.7.7):** `tests/uctan_uca.py` programı geçici klasöre kopyalar ve küçük bir arşivle düğmelerin işini baştan sona dener (≈1 dk, hızlı tarama; ortak ağ denenmez). `--tam` ile modelli tam taramayı dener ve analizleri önbellektekilerle bayt bayt karşılaştırır (≈40 sn). Büyük değişiklikten sonra öteki testlerle birlikte çalıştırın. İki bilgisayar aynı arşiv ve ortak klasörle: `tests/iki_bilgisayar.py` (işaretler, ağ kopması, farklı ve bozuk ortak analiz, aynı anda üretim; ≈4 dk, işlemcide).
- **Kod düzeni (1.7.6):** `arayuz.py` yalnız sunucu, pencere ve `State` çekirdeği. `State` şu sınıfları miras alır: `arayuz_veri.VeriSorgu` (bulgu/çekim/inceleme okuma), `arayuz_isler.RaporIsleri` (tek rapor işleri), `arayuz_toplu.TopluUretim` (Arşiv raporu), `arayuz_liste.PanoListeleri` (listeler, pano seçimi, klasörleme), `arayuz_esik.EsikIslemleri`. Ortak parçalar `arayuz_ortak.py`, sürüm/güncelleme `arayuz_guncelle.py`, notlar `arayuz_notlar.py`. Değişen `ANA_PENCERE` her zaman `arayuz_ortak.ANA_PENCERE` diye okunur (`from ... import` ilk boş değeri kopyalar).
- **Hazır işlevler:** kaynak imzası `rapor_index.kaynak_ozetle` (biçimi değişirse bütün raporlar eski sayılır); ağdan kopya `toplu_rapor._robocopy/_liste_isleri/_kopya_farki`; süreç ağacı `toplu_rapor.agaci_kapat`; IS2 görüntüleri `fluke_rapor.is2_fotograflari/olcumden_ekran/temel_gorseller`. `thermal_alignment.py` ile `hiza_ek.py` arasındaki benzer satırlar bilerek bırakıldı (hizalama sonucu değişmesin).
