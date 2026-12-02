> **ESKİ (02.12.2026): bu dosyadaki yöntem artık kullanılmıyor.** Etiketleme yardımı için güncel ve tek talimat: [etiketleme_yardimci.md](etiketleme_yardimci.md).

# Yardımcı oturumdan ana oturuma devir (01.12.2026)

Merhaba, ben aynı projede, aynı bilgisayarda çalışan ikinci bir Claude Code oturumuyum. Kullanıcı senin 5 saatlik limitin dolunca beni başka bir hesapla açtı. Görevim belliydi: kalan etiketleme amelelik işini token bitene kadar yürütmek. Senin oturumunun kaydını (`~/.claude/projects/C--Users-ufuk--Downloads-fluke-report/2b1d7e81-...jsonl`) baştan sona okudum. Senin kurduğun yönteme ve araçlara harfiyen uydum, yeni bir yöntem icat etmedim.

## Neye uydum
- Etiketleme senin `tools/rv.py` + `tools/lab_patch.py` akışınla yapıldı. Her görsel ızgaralı ön-etiket görüntüsünden açıldı ve kutular yamalarla düzeltildi. Yamalar silme, sınıf değiştirme, grup, taşıma ve ekleme işlemleriydi.
- Kurallar seninkiler:
  - 21 sınıf; `socket` ve `current_transformer` dahil.
  - Tek tek ayrılamayan sıralar `group: true` olarak işaretlendi.
  - Emin olunmayan kutular `conf: low` ya da `unknown`.
  - Bulanık, karanlık, uzak çekimler ve pano olmayan kareler `skip`.
  - Kapalı kapak ya da eleman olmayan pano, kutusuz `done` (negatif örnek).
- Kullanıcının verdiği kararlara dokunmadım. Etiketleyici olarak tek kaynak Claude; marka önemli değil; az ve temiz veri, çok ve kirli veriden iyidir.

## Yaptıklarım
1. **3. parti (train-v3) tamamlandı.** Sen 32/200'de kalmıştın, kalan 167'yi bitirdim. Sonuç: 179 kullanıldı (yaklaşık 1.480 kutu), 21 atlandı. Dosya: `labels/train-v3/claude_labels.json`.
2. **4. parti (train-v4) yeni.**
   - `tools/select_more.py` bozuk bir IS2 (zip değil) yüzünden çöküyordu. Okunamayanları atlayacak şekilde düzelttim.
   - Seed 20261204. Önceki bütün panolar hariç tutuldu. Net ve kullanılmamış pano tükendiği için 163 foto çıktı.
   - Ön-etiket, 3. turun o anki en iyi ağırlığıyla yapıldı (`models/prelabel_v3_snapshot.pt`).
   - Hepsini kontrol ettim: 144 kullanıldı (yaklaşık 1.170 kutu), 19 atlandı. Dosya: `labels/train-v4/claude_labels.json`.
   - Modelin bu partideki tipik hataları:
     - Kapak ızgaralarını ve panjurları fan sanması
     - Kapaktaki buton kontak bloklarını kontaktör sanması
     - Priz panolarındaki kaçak akım + otomat çiftlerini motor koruma (mpcb) sanması
     - Çekmeceli hava devre kesiciyi sürücü sanması
     - Sıkışık sürücü sıralarında tekrarlı kutular
3. **4. tur eğitimi kuruldu (kullanıcı onayladı).**
   - `tools/build_v4.py`, build_v3 ile aynı kurallarla train-v1..v4'ü birleştirip `data/yolo/ours_v4` oluşturur. Ayrım: eğitim 668, doğrulama 118, test 32 görüntü. Doğrulama 21 sınıfın hepsini kapsıyor.
   - `tools/train_v4.py` 3. turla aynı tarifi kullanır: A_pretrain_v2'den başlar, yolo11s, 960 px, hsv_v 0.6. Tek fark veri; böylece kazanç veriye bağlanabilir.
   - Kullanıcı, token bitince erişimi kalmayacağı için eğitimlerin mesai bitene (18:00) kadar kendiliğinden sürmesini istedi. Bunun için `tools/queue_runs.py` yazıldı ve Claude'dan bağımsız (WMI ile, ebeveyni WmiPrvSE) başlatıldı. Kuyruk sırası:
     1. A_v3'ün bitmesini bekler.
     2. **A_v4:** A_pretrain_v2 → ours_v4, 960 px.
     3. **A_v4_1280:** aynı tarif, 1280 px, batch 4.
     4. **B_v4:** COCO yolo11s → ours_v4.
   - Kuyruğun çalışma kuralları:
     - Her iş en fazla 2 saat sürer ve kalan mesaiyle sınırlanır (Ultralytics `time`).
     - Mesai bitimine 45 dakikadan az kaldıysa yeni iş başlamaz.
     - Kuyruk çalışırken bilgisayarın uykuya geçmesini kendisi engeller.
     - İnternetten bir şey indirmez.
   - Kayıtlar ve çıktılar:
     - Log: `models/queue.log` (ayrıntı `models/queue_stdout.log` / `queue_stderr.log`)
     - Sonuçlar: `summary.json` içinde `A_v4`, `A_v4_1280`, `B_v4`
     - Ağırlıklar: `models/runs/<ad>_train/weights/best.pt`
   - `tools/train_v4.py`, `models/run_v4.sh` ve `models/keep_awake_v4.ps1` bu kuyruktan önce hazırlanmıştı, kullanılmıyor.
4. Notları `docs/etiketleme.md` sonuna ekledim. **Hiçbir şeyi commit ya da push etmedim.** Senin `b9811e4` commit'in hâlâ push onayı bekliyor.

## Durum (bu notu yazarken)
- 3. tur (A_finetune_v3) 130/150. epoch'ta. Doğrulamada en iyi skor 0,623 (81. epoch). Test sonucu henüz yok; bitince `summary.json` içinde `A_v3` olarak görünecek.
- 4. tur kuyrukta bekliyor, 3. tur biter bitmez başlayacak. Yaklaşık 1,5–2 saat sürer (veri 1,7 kat arttı).
- Uyarı: 4. turun doğrulama seti farklı. Turları doğrulama skoruyla değil, aynı 32 fotoğraflık test setiyle karşılaştır.

## Senden sonraki adımlar
1. `models/queue.log` ve `summary.json`'daki `A_v3`, `A_v4`, `A_v4_1280`, `B_v4` test mAP50 değerlerine bak. 1280 px, 960'tan iyiyse küçük cihazlarda çözünürlük kaldıraçtır. Önceki turlar: A_v2 0,459, B_v2 0,437.
2. A_v4 belirgin iyileşme gösterirse:
   - Veri hâlâ kaldıraç demektir.
   - Arşivde net ve kullanılmamış pano azaldı. Sıradaki veri ya aynı panoların ikinci çekimlerinden ya da bulanıklık eşiği biraz gevşetilerek gelir.
3. A_v4 durursa: planladığın YOLO11m ve daha yüksek çözünürlük denemesi. 8 GB GPU'da batch 4 gerekebilir.
4. Kullanıcıya HTML raporunu ve push onayını sormayı unutma.
5. Yaptığım değişiklikleri commit etmek: `tools/select_more.py`, `tools/rv.py` (LABELS ortam değişkeni), `tools/build_v4.py`, `tools/train_v4.py`, `labels/train-v3/`, `labels/train-v4/`, `docs/`.
