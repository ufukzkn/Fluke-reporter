# Pano elemanı envanteri ve tanıma modeli — 30.11.2026

## Neden gerekli
Çekimler el tipi Fluke TiS75+ ile yapılıyor. Kadraj, açı ve uzaklık her çekimde değişiyor. Bu yüzden pano koduna bağlı sabit ROI şablonu işe yaramaz. Her çekimde elemanların **görüntüden tespit edilmesi** gerekiyor.

24 çekimlik test setinden gözlemler:
- Görünür fotoğraf (1280×960) termal kareden daha geniş açılı. Termal kare (768×576) bu fotoğrafın ortasında, daha dar bir bölgeye denk geliyor. Bu yüzden tespit görünür fotoğrafta yapılır, kutular `thermal_alignment.py` ile termal kareye taşınır.
- Bazı görünür fotoğraflar karanlık veya bulanık. Örneğin OCT-04041'de görünür kare ile termal kare farklı yerleri gösteriyor. Hizalama tutmazsa sonuç "incelemeye" düşmeli.
- Sıcak noktaların çoğu cihaz gövdesinde değil, **bağlantı uçlarında** (kablo pabucu, klemens vidası) çıkıyor. Bu yüzden her cihaz kutusunun üst ve alt bağlantı şeridi ayrıca ölçülmeli.

## Sınıf listesi (taslak v1)
"Test seti" sütunu, önceki oturumda 24 çekim için elle yapılan işaretlemelerin (`tests/fixtures/thermal/v1/annotations.json`, onay bekliyor) yaklaşık sayısıdır.

| # | Sınıf kodu | Türkçe ad | Nasıl tanınır | Termal önemi | Test seti |
|---|---|---|---|---|---|
| 1 | `mcb` | Otomatik sigorta (W otomat) | 17,5 mm modüler, ray üstünde sıra halinde, kollu | Bağlantı vidaları, aşırı yük | ~32 |
| 2 | `rcd` | Kaçak akım koruma şalteri (RCCB/RCBO) | MCB'ye benzer, 2–4 modül genişliğinde, "T" test butonu var | Bağlantı | 1 |
| 3 | `mccb` | Kompakt şalter (MCCB) | Büyük kalıp gövde, 3–4 kutup, kol veya döner tutamak | Ana bağlantılar, pabuçlar | ~14 |
| 4 | `acb` | Hava devre kesici (ACB) | Çok büyük, çekmeceli, ön panelde mekanizma | Bara bağlantıları | 0 (ADP'de beklenir) |
| 5 | `contactor` | Kontaktör | Kare gövde, üstte 3 güç ucu, önde etiket penceresi, bobin uçları A1/A2 | Kontak aşınması, bağlantı | ~47 |
| 6 | `overload_relay` | Termik röle | Kontaktörün hemen altına takılı, küçük ayar kadranı ve reset butonu | Bağlantı, aşırı yük | ayrı işaretlenmemiş |
| 7 | `mpcb` | Motor koruma şalteri | Döner tutamaklı veya I/O butonlu, ayar kadranı, kontaktörün yanında | Bağlantı | ~29 |
| 8 | `relay` | Arayüz / tak-çıkar röle | İnce soketli röle sıraları, şeffaf kapak, LED | Bobin ısınması | ~20 |
| 9 | `special_relay` | Zaman / emniyet / faz koruma rölesi | Modüler, ön yüzde kadranlar ve LED'ler | Düşük | ~5 |
| 10 | `plc` | PLC CPU / I/O modülü | Sıralı modüller, LED dizileri, ön konnektörler | İç ısınma, havalandırma | ~2 |
| 11 | `vfd` | Sürücü (frekans konvertörü) | Büyük dikey kutu, tuş takımı veya ekran, marka logosu (ABB, Siemens…) | Soğutucu, fan arızası, güç uçları | ~24 |
| 12 | `soft_starter` | Yumuşak yolverici | VFD'den küçük, ekransız, potansiyometreli | Güç uçları | ? |
| 13 | `psu` | Güç kaynağı (24 V DC) | Modüler metal/plastik kutu, "24V DC" etiketi, ayar potu | İç ısınma | 1 |
| 14 | `transformer` | Kontrol trafosu | Sargılı demir nüveli blok, vida klemensli | Doğal olarak ılık; aşırısı arıza | 4 |
| 15 | `fuse` | Sigorta (vidalı D tipi, silindirik, NH bıçaklı) / sigortalı ayırıcı | Vidalı kapak veya bıçaklı sigorta tabanı | Kontak direnci | ~14 |
| 16 | `switch_disconnector` | Yük ayırıcı / döner ayırıcı | Büyük döner kol, 0-1 işaretli | Ana bağlantılar | 2 |
| 17 | `terminal_block` | Klemens grubu | İnce, sık dizilmiş, renkli (gri/mavi/sarı-yeşil) bloklar | **En sık sıcak nokta** (gevşek vida) | ~53 |
| 18 | `busbar` | Bara | Bakır/alüminyum yassı iletken, izolatörlü | Bağlantı cıvataları | 0 (ADP'de beklenir) |
| 19 | `capacitor` | Kompanzasyon kondansatörü | Silindirik veya kutu, sıra halinde | Aşırı ısınma, ömür | 0 (ADP'de beklenir) |
| 20 | `reactive_relay` | Reaktif güç rölesi / enerji analizörü / gösterge | Ekranlı pano tipi ölçü cihazı | Düşük | ~2 |
| 21 | `fan` | Pano fanı / filtre ızgarası | Izgaralı kare panel | Fan çalışmıyorsa pano ısınır | 2 |
| 22 | `brake_resistor` | Fren direnci | Delikli metal kutu veya kanatlı direnç | Doğal olarak sıcak | 1 |

**Arka plan sınıfı (tespit edilmez, hesaba katılmaz):** kablo kanalı, DIN rayı, pano kapağı, etiketler, kablolar.

**Kapsam açığı:** Test setinde ADP/Kompanzasyon panosu ve Ü1 çekimi yok (Ü1 klasörleri zaten boş). Sınıf 4, 18 ve 19 için ADP örnekleri eklenmeli. `is2_ornekler.zip` içindeki 3 ADP çekimi başlangıç için kullanılabilir.

## Hazır model durumu (araştırma özeti)
- **Bu 22 sınıfı birlikte kapsayan hazır bir model ya da veri seti bulunamadı.** Literatür de aynı şeyi söylüyor: pano için kamuya açık uygun veri seti yok, çalışmalar kendi verisini topluyor ([DLCH-YOLO](https://doi.org/10.3390/electronics13193949)).
- **Kısmi hazır kaynaklar** (lisans ve sınıf listesi tek tek kontrol edilmeli):
  - [Autodetect-Electrical](https://github.com/tahafarshbaf/Autodetect-Electrical): YOLOv8 tabanlı; MCB, kontaktör ve röle sınıfları var.
  - Roboflow Universe projeleri: [Electrical Components](https://universe.roboflow.com/khaledrakhisis-workspace/electrical-components-8v8ak) (kesici, kontaktör; CC BY 4.0), [Electrical Devices](https://universe.roboflow.com/insulators-break-fault/electrical-devices-gvpsa) (MCB, sigorta, kontaktör), [panel 3](https://universe.roboflow.com/yolov8-ggh2w/panel-3) (kesici, klemens), [terminal blocks](https://universe.roboflow.com/daniel-varela-menndez/terminal-blocks), [ControlCabinet](https://universe.roboflow.com/przemyslaw-niedziela/controlcabinet), [Low Voltage Cabinet](https://universe.roboflow.com/frank-storming/low-voltage-cabinet), [switchgear_components](https://universe.roboflow.com/potholes-ytdve/switchgear_components).
- **Açık sözlüklü (eğitimsiz) modeller:** Grounding DINO, OWLv2, YOLO-World ve Florence-2 metinle sorgulanabiliyor ("contactor", "terminal block" gibi). Ancak saha çalışmalarında özel endüstriyel parçalarda ince ayarlı YOLO'nun gerisinde kalıyorlar ([MEP karşılaştırması](https://arxiv.org/html/2501.09267v1)). Bu yüzden asıl model olarak değil, **etiketleme hızlandırıcısı** olarak kullanılmaları daha mantıklı.

## Önerilen yol
1. **Ön etiketleme:** Arşivden fabrika ve alana göre tabakalı ~300 görünür fotoğraf seç (ADP dahil). Bunları açık sözlüklü bir modelle (Grounding DINO veya OWLv2) ve kısmi hazır modellerle ön-etiketle.
2. **Düzeltme:** Ön-etiketleri CVAT veya Label Studio'da düzelt. Sınıf adlandırmasında Claude yardım eder, son onay kullanıcıda.
3. **İnce ayar:** Düzeltilmiş verilerle bir tespit modeli eğit. Adaylar:
   - RF-DETR (Apache-2.0)
   - YOLO11 (Ultralytics, AGPL-3.0; şirket içi kullanım için uygun, dağıtılacaksa lisans kontrol edilmeli)
   
   İlk eğitimde kısmi Roboflow veri setleri, sınıfları bizim listeye eşlenerek ön-eğitim olarak eklenebilir.
4. **Döngü:** Modelin emin olmadığı tespitleri incelemeye düşür, onaylananları veri setine ekle (aktif öğrenme).
5. **Rapora bağlama:** Görünür fotoğrafta tespit → hizalama ile termal kareye taşıma → kutu ve bağlantı şeritlerinde Tmax → aynı sınıftaki komşularla ΔT → kritiklik.

## Donanım (kişisel dizüstü, 30.11.2026)
- NVIDIA GeForce RTX 5060 Laptop GPU, 8 GB VRAM, sürücü 610.60; C: diskinde ~185 GB boş.
- Bu kart Blackwell nesli (sm_120). PyTorch'un **CUDA 12.8 veya üstü** için derlenmiş sürümü (`cu128` wheel) gerekir; eski CUDA sürümleriyle derlenmiş wheel'ler bu kartta çalışmaz.
- 8 GB VRAM şunlar için yeterli: YOLO11 s/m ve RF-DETR base modellerinin 640 px'te küçük batch ile ince ayarı, Grounding DINO / OWLv2 ile çıkarım.
- Saha arşivi şirket bilgisayarında. Eğitim burada yapılacaksa, seçilen fotoğrafların bu bilgisayara taşınması gerekir.

## Kararlar
- **Etiketleme yerelde, Label Studio ile yapılacak** (30.11.2026). CVAT Docker gerektirdiği için tercih edilmedi. Roboflow'un ücretsiz planında projeler herkese açık olduğu için de tercih edilmedi.
- Saha fotoğrafları çok gizli sayılmaz. Eğitim amacıyla bilgisayar dışına çıkabilir (ör. Colab), ama varsayılan yol yerel eğitim.

## Veri stratejisi
- **Asıl veri bizim arşivimiz.** Aynı kamera, aynı fabrikalar ve aynı panolar; modelin görüp tanıyacağı şeyler tam olarak bunlar.
- **Hazır veri setleri yardımcı olarak kullanılacak.** Önce örtüşen sınıflar (MCB, kontaktör, klemens, kesici, röle) bizim sınıf listesine eşlenecek. Tanımı uymayanlar atılacak; örneğin MCB ile MCCB'yi tek "breaker" sınıfında toplayan setler. Lisansa bakılacak: CC BY 4.0 olanlar atıfla kullanılabilir, lisansı belirsiz olanlar kullanılmayacak.
- **Eğitim sırası:** COCO ile önceden eğitilmiş ağırlıklarla başla → (isteğe bağlı) eşlenmiş hazır setlerle ön-eğit → bizim etiketli verimizle ince ayar yap.
- **Karşılaştırma:** Aynı test setinde hazır veriyle ve hazır veri olmadan eğitilen modeller ayrı ayrı ölçülecek. Hazır veri kalite artırmıyorsa bırakılacak.
- **Test seti:** `tests/fixtures/thermal/v1` (24 çekim) **eğitimde hiç kullanılmayacak**, sadece ölçüm için. ADP örnekleri eklenince test seti v2'ye çıkacak.
- **Nadir sınıflar** (ACB, kondansatör, yumuşak yolverici, PLC, fren direnci): Arşivden bu sınıflar hedeflenerek ek fotoğraf seçilecek. Yeterli örnek çıkmazsa ilk sürümde "diğer cihaz" sınıfında toplanacak.

## Açık veri seti taraması — ayrıntılı (01.12.2026)
Roboflow sayfaları otomatik okumaya kapalı (403). Bilgiler tarayıcı paneliyle sayfalara tek tek bakılarak toplandı. Görüntü sayıları Roboflow arama listesinden alındı.

| Veri seti | Görüntü | Lisans | Bizimle örtüşen sınıflar | Değerlendirme |
|---|---|---|---|---|
| [tableros-dataset-v3](https://universe.roboflow.com/usach-hvvt7/tableros-dataset-v3) (usach) | 1.204 | CC BY 4.0 | contactor, borne (klemens), fusible, proteccion-termomagnetica (MCB), proteccion-diferencial (RCD), seccionador, analizador-red, fuente (PSU) | **Uygun değil** (23.12.2026 indirilip bakıldı): pano fotoğrafı değil, elektrik şeması çizimi; silindi |
| [Electrical Devices](https://universe.roboflow.com/insulators-break-fault/electrical-devices-gvpsa) | 1.163 | CC BY 4.0 | ACB, busbar, capacitors, contactors, fuses, MCB, panel fans | **ADP/kompanzasyon için çok uygun**; hazır YOLOv11n modeli mAP50 %60 |
| [lions](https://universe.roboflow.com/evanintern/lions-ejru0) | 1.553 | CC BY 4.0 | MCB, MCCB, ACB, RCCB, isolator, busbar, fuse, kontaktör model kodları | Dağıtım panoları; kutup sayısıyla ayrılmış sınıflar birleştirilecek; model mAP50 %83,5 |
| [Switgear-leftoverpart](https://universe.roboflow.com/navyas-workspace-b6pwh/switgear-leftoverpart-detection) | 1.25k | CC BY 4.0 | ACB, MCCB, contactor, capacitor bank, fuse, cooling fan, relays, selector switch, gerilim trafosu | Şalt panoları; bir kısmı OG |
| [Control Panels](https://universe.roboflow.com/control-panel-azure/control-panels) | 320 | CC BY 4.0 | **CEE-socket (endüstriyel priz)**, otomat 1/2/3 kutup, contactor, NH sigorta, RCBO, sayaç | Priz sınıfı için en iyi kaynak |
| [mergeElectricalComponents](https://universe.roboflow.com/przemyslaw-niedziela/mergeelectricalcomponents) | 1.424 | CC BY 4.0 | Ürün kodlu: Merlin Gerin Multi9 (MCB), Siemens Sirius (kontaktör), Telemecanique GZ1 (motor koruma), acil stop | Ürün adı → bizim sınıfa eşleme gerekir |
| [thermique](https://universe.roboflow.com/mohamed-hannat/thermique) | 140 | CC BY 4.0 | transformer, circuit_breaker, contactor, thermal_relay, motor_starter | Küçük; termal görüntü olabilir, kontrol edilmeli |
| Elenenler | — | — | ControlCabinet (8 görüntü), Low Voltage Cabinet (2), electrical-cabinet (Çince sınıflı, farklı alan), switch-gear-cabinet-parts (sac/braket) | Kullanılmayacak |

**Hazır model / yöntem:**
- Bu 20 sınıfı birlikte tanıyan hazır model yok. Electrical Devices ve lions setlerinin Roboflow'da eğitilmiş modelleri var, ama sadece kendi sınıfları için ve Roboflow API'sine bağlı. Ağırlıklar indirilemiyor.
- [Autodetect-Electrical](https://github.com/tahafarshbaf/Autodetect-Electrical): Ağırlık yayınlanmamış. Sadece MCB, kontaktör ve röle; uygulama iskeleti olarak fikir verebilir.
- Yöntem için en yakın örnek, iletim hattı termal çalışmasındaki iki aşamalı yaklaşım ([Thermal defect detection…](https://www.researchgate.net/publication/381429511_Thermal_defect_detection_of_electrical_components_in_transmission_lines_based_on_infrared_images_and_deep_learning)): önce elemanı tespit et, sonra eleman kutusunda sıcaklık analizi yap. Bizim planımız da bu. Bizde tespit görünür fotoğrafta yapılıp termal kareye taşınıyor.

**Kullanım planı:**
1. Setleri bizim sınıflara eşleyip birleştir.
2. Önce bu birleşik setle ön-eğit, sonra bizim 287 fotoğrafla ince ayar yap.
3. Açık veri olmadan eğitilen modelle 24 çekimlik test setinde karşılaştır.

İndirmek için ücretsiz bir Roboflow hesabı ve API anahtarı gerekiyor. Hesabı kullanıcı açmalı.

## İndirilen açık veri setleri (01.12.2026)
`tools/fetch_public.py` (Roboflow API, anahtar `.env`'de) → `data/public/` (Git dışında). Sınıf eşlemesi: `tools/class_map.py`.

| Set | Durum | Görüntü | Not |
|---|---|---|---|
| electrical_devices | indirildi | 3.061 (augmentasyonlu) | Çoğu **katalog/internet ürün görseli**, pano sahnesi az. Kondansatör, ACB, bara, sigorta için yararlı; ağırlığı düşük tutulmalı |
| lions | indirildi | 1.549 | **Gerçek dağıtım panoları**; en değerli set. MCB 3.315, bara 1.048, MCCB 510, kaçak akım 343 |
| merge_components | indirildi | 1.424 | DIN rayda tek ürün, laboratuvar çekimi. RITTAL SK3110 termostat → ignore; Moeller Z-SCH → kontaktör |
| tableros, control_panels, switchgear_leftover | **inmedi** | — | Yayınlanmış sürüm yok. Kullanıcı Roboflow'da "Fork Dataset" yapıp sürüm oluşturursa indirilebilir |

Eşleme sonrası toplam kutu: mcb 3.900 · bara 2.261 · kontaktör 1.332 · sigorta 1.199 · kondansatör 737 · MCCB 510 · fan ~400 · ACB 470 · kaçak akım 343 · enerji analizörü 335 · klemens 316 · ayırıcı 250 · motor koruma 101 · ignore 1.590.
**Hiç gelmeyen sınıflar:** sürücü, PLC, güç kaynağı, röle, trafo, priz, akım trafosu. Bunlar yalnızca kendi etiketlerimize dayanacak.
