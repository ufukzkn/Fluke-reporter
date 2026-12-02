> **ESKİ (02.12.2026): bu dosyadaki yöntem artık kullanılmıyor.** Etiketleme yardımı için güncel ve tek talimat: [etiketleme_yardimci.md](etiketleme_yardimci.md).

# Yerel Claude Code için devam promptu

Repo klasöründe Claude Code'u açıp aşağıdakini yapıştır:

---

Fluke termal pano raporlama projesine claude.ai'deki bir oturumdan devam ediyoruz. Önce `CLAUDE.md` ve `docs/devir_notu.md`'yi baştan sona oku; tüm bağlam, başlangıç promptlarım, veri tuhaflıkları, IS2 yapısı ve rapor tasarımı kararları orada.

Arşiv: `C:\Users\ufuk.ozkan\Downloads\TERMAL KAMERA KONTROLLERİ\2026 KAYITLARI` (pano Excel'leri `01-PANO LİSTELERİ` içinde). 18 dosyalık örnek set: `is2_ornekler.zip` — konumunu sana söyleyeceğim; repo içine kopyalama, `.gitignore` saha verisini dışarıda tutuyor. Kaynak dosyalara asla yazma.

İlk iş: devir notunun 8. bölümündeki 1. adım. Örnek setteki IS2'lerden `CalTempDataRex.gpbenc` protobuf'unu çözüp piksel sıcaklık matrisini çıkarmayı dene. Hotpoint/Coldpoint/Centerpoint işaretçi koordinatlarındaki değerleri ve IR_00376 için sana vereceğim Fluke Connect max/min/merkez değerlerini doğrulama referansı olarak kullan. Doğrulayamadığın hiçbir sıcaklığı doğru varsayma. Sonucu ve kullandığın yöntemi `docs/devir_notu.md`'ye ekle, sonra bana özetle ve bir pano sayfasının örnek görünümüne geçelim.

---
