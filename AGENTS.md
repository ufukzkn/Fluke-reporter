# ThermalReporter — tüm ajanlar için ortak kurallar (Claude, Codex, Antigravity/Gemini)

Bu dosyayı okuyan her ajan önce `CLAUDE.md` ve `docs/devir_notu.md` dosyalarını okur; oradaki kurallar herkes için geçerlidir.
Kullanıcıyla Türkçe konuşulur.

## Roller
- **Claude (bu depo):** ana geliştirici ve **denetçi**. Başka ajanların önerileri ve yamaları ölçülmeden ve gözle örneklenmeden depoya alınmaz.
- **Codex / Antigravity:** deney, ikinci göz, eksik cihaz taraması, prototip. Çıktılar öneridir.

## Nereye yazılır
- Kendi çalışma klasörün: `../antigravity/`, `../codex/` (ya da Claude'un verdiği klasör). Bu depoya yalnız açıkça istenirse yazılır.
- **Dokunulmaz:** `labels/`, `models/`, `config/`, `ciktilar/index.sqlite` ve `ciktilar/onbellek/` (rapor üretimi bunları zaten günceller; elle değiştirme), kaynak IS2/Excel dosyaları (salt okunur).
- Etiket önerisi: `labels/` yerine ayrı bir yama dosyası (`{"train-vN": {"görsel.jpg": {"add": [...], "set": {...}, "del": [...]}}}`).
- Nadir sınıflar (`current_transformer`, `reactive_relay`, `switch_disconnector`, `acb`, `rcd`) yamada **her zaman `"uncertain": true`** girer; kesinleştirmeyi Claude ya da kullanıcı yapar.

## Sürüm numaraları (rapor_index.py)
Rapor ve toplu rapor imzaları kodun kendisini değil sürüm numaralarını içerir:
- Çekim analizini (hizalama, tespit, sıcak nokta) değiştiren her değişiklikte `ANALIZ_SURUM` artırılır.
- Rapor içeriğini ya da görünümünü değiştiren her değişiklikte `RAPOR_SURUM` artırılır: PDF/Excel/HTML düzeni, sınıflama, bulgu metinleri.

Unutulursa eski raporlar "güncel" sayılır ve yeniden üretilmez. Yalnız arayüz, hız ya da toplu üretim değişikliğinde artırılmaz.

## Devir notu
İş bitince kendi klasörüne `DEVIR.md` yaz:
1. Ne yapıldı (dosya yolları).
2. Her sayısal iddia için: örneklem büyüklüğü, referans neydi (gerçek doğru mu, başka bir modelin etiketi mi), nasıl ölçüldü.
3. Doğrulanmayanlar açıkça "doğrulanmadı".
4. "Salt okunur", "regresyon yok" gibi iddiaları yalnız kontrol ettiysen yaz.

Pazarlama dili, emoji ve "kesin karar" ifadeleri kullanma; sonucu ve belirsizliği yaz.
