# Şirket bilgisayarında çalıştırılan araçlar

Hepsi program klasöründeki `tools\` içinde, çift tıklayınca çalışır. Kaynak çekimlere ve Excel'lere hiçbiri yazmaz. "Gönderir" yazanlar, yalnız ölçüm günlüğünü GitHub'daki ayrı `teshis` dalına yollar.

## Ölçme ve deneme
| Dosya | Ne yapar | Süre | Sonuç |
|---|---|---|---|
| `Yeni_Surumu_Dene.cmd` | `dev` dalındaki yeni sürümü, kurulu programa dokunmadan geçici klasörde dener | 5-15 dk | `teshis\surum_deneme_<PC>_<tarih>.txt` |
| `Torchsuz_Olc.cmd` | Eleman tanımanın süresini bugünkü ve hafif yolla ölçer. "Fotoğraf başına" satırı, ek bir modelin süreye katacağını da gösterir | 3-8 dk | `teshis\torchsuz_<PC>_<tarih>.txt` |
| `Teshis.cmd` | Ağ ve disk hızı, arşiv taraması, paketlerin yüklenmesi, program açılışı. Sonda göndermek ister misiniz diye sorar | ağa göre değişir | `teshis\teshis_<PC>_<tarih>.txt` |
| `Teshis2.cmd` | İlk teşhiste ölçülemeyenler: GitHub ve paket erişimi, yerel kurulumla açılış. **Sonucu sormadan gönderir** | ağa göre değişir | `teshis\teshis2_<PC>_<tarih>.txt` |
| `Teshis3.cmd` | Arşivi yerel diske kopyalama ve eşitleme süresi. **Sonucu sormadan gönderir** | ağa göre değişir | `teshis\teshis3_<PC>_<tarih>.txt` |
| `Teshis4.cmd` | Aynı klasörü ağdan ve yerel kopyadan üretip kıyaslar. **Sonucu sormadan gönderir** | ağa göre değişir | `teshis\teshis4_<PC>_<tarih>.txt` |
| `Hiz_Karsilastir.cmd` | Bugünkü sürümle hızlandırma denemesini kıyaslar. **Bitince sonucu sormadan GitHub'daki `teshis` dalına gönderir** | 15-40 dk | `teshis\` |
| `OpenVINO_Olc.cmd` | Bu bilgisayarda tanıma modelinin hızını ölçer: işlemci ile Intel ekran kartı. Ayar değişmez, sonuç hiçbir yere gönderilmez; paket yoksa kurar (76 MB) | 2-8 dk | `teshis\openvino_<tarih>.txt` |
| `OpenVINO_Kaldir.cmd` | Intel ekran kartı desteğini (Ayarlar › Üretim) kaldırır | kısa | |
| `TeshisGonder.cmd` | En son teşhis günlüğünü GitHub'daki `teshis` dalına gönderir | kısa | |

## Bakım
| Dosya | Ne yapar |
|---|---|
| `Guncelle.cmd` | Programı `main`'deki en güncel sürüme getirir |
| `Surecleri_Goster.cmd` | Çalışan ThermalReporter işlerini listeler, hiçbirini kapatmaz |
| `Toplu_Uretimi_Durdur.cmd` | Süren toplu üretimi durdurur, önce sorar |
| `Kalan_Edge_Kapat.cmd` | Programdan geride kalan görünmez Edge'leri kapatır |
| `Surum_Paketi_Olustur.cmd` | Programın o anki sürümünden kurulum zip'i yapar |
