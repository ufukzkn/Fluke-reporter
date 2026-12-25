# Testler

Testler uydurma veriyle ve geçici klasörde çalışır (`uctan_uca.py` gerçek arşivden küçük bir parçayı geçici klasöre kopyalar); gerçek arşive, `ciktilar/` klasörüne ve ayarlara yazılmaz.

| Ne zaman | Komut | Süre |
|---|---|---|
| Her değişiklikten sonra | `python -m unittest discover -s tests` | ~50 sn; Edge ve ekran kartı istemez |
| PDF, Edge ya da yerel kopya koduna dokununca | `python tests/agir.py` | 6 sn – 2 dk (Windows Edge'i ne hızla kapatıyorsa); gerçek Edge ve robocopy |
| Sürümden önce | `python tests/uctan_uca.py` | ~1 dk, arşiv ister; `--tam` ile modelli tarama |
| `main`'e geçmeden önce | `python tests/guncelleme.py` | ~1 dk; kararlı sürümden bu sürüme "Güncelle": ayar, eşik, not ve rapor korunuyor mu |

Tek dosya: `python -m unittest discover -s tests -p test_sunucu.py`. Python olarak programın sanal ortamı kullanılır (`.venv-ml\Scripts\python.exe -X utf8`). `node` yoksa arayüz işlevlerinin testleri atlanır.

- **FAIL**: bugün çalışan bir davranış değişti. Bilerek değiştirildiyse test de aynı kayıtta güncellenir.
- **expected failure**: bilinen, henüz düzeltilmemiş hata; nedeni testin üstünde yazar. Düzeltilince "unexpected success" çıkar: `@unittest.expectedFailure` satırı silinir.
- Yeni test `ortak.Gecici` sınıfından türetilir; yazılan her şey geçici klasöre gider. Uydurma IS2, arşiv ve model `ortak.py` içindedir.
- Yeni `/api/...` adresi `test_sunucu.py` içindeki listeye eklenmezse test kalır.
