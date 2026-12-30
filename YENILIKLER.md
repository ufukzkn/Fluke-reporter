# ThermalReporter — Yenilikler

Her sürümde kullanıcının fark edeceği değişiklikler. Program, güncelleme sonrasında yeni maddeleri Ayarlar › Program'da gösterir.
Biçim: `## <sürüm> — <gg.aa.yyyy>` başlığı ve altında `- ` ile başlayan kısa maddeler.

## 1.26.1 — 30.12.2026
- Arşivden silinen çekimler Özet, Bulgular ve Çekimler sayılarından düşüyor; dosya geri gelirse bulguları ve notlarıyla geri dönüyor. Ağ koparsa hiçbir şey silinmiş sayılmaz.
- Pano ya da alan klasörünün adı değişince, çekim başka klasöre taşınınca bulgular ve notlar yeni yerinde hemen görünüyor.
- Silinen ya da üstüne yenisi yazılan çekimin notu, panosunun adıyla ve “arşivde artık yok” bilgisiyle duruyor.
- Disk doluysa ya da rapor klasörüne yazma izni yoksa program bunu üretimden önce açıkça söylüyor.
- Arşivden silinmiş klasörün eski raporu için “Eski raporu kenara al” çıkıyor.
- Ağ yokken de pano seçilebiliyor; seçim bağlantı gelince gönderiliyor.

## 1.26.0 — 30.12.2026
- Aynı cihaz, panonun peş peşe çekilmiş iki fotoğrafında da uyarı veriyorsa bir kez sayılıyor. En ağır olanı sayılır; çekim sayfalarında ikisi de durur ve öteki çekimin adı yanında yazar. Emin olunamayan cihazlar ayrı sayılmaya devam eder.
- Raporlar yeniden üretilince sayılar güncellenir; çekimlerin yeniden taranması gerekmez.

## 1.25.0 — 30.12.2026
- Tam tarama ve hızlı tarama: rapor motoru donarsa program bunu fark ediyor, motoru kapatıp klasörü iş sonunda yeniden deniyor. Yavaş ama ilerleyen iş kesilmez.
- Tam tarama: bilgisayarın belleği azsa klasörler geçici olarak teker teker işleniyor; bellek açılınca eski düzene dönüyor.
- İç içe pano klasörlerinde aynı çekim birden çok raporda sayılmıyor. Adı boşlukla biten klasör rapordan düşmüyor.
- Dosya denetimi: bozuk sıcaklık verisi, yanlış tarih, farklı kamera ayarı ve yanlış yere konmuş pano klasörü için uyarı yazılıyor.
- Pano listesi okunamıyorsa nedeni ekranda yazıyor; rapora giremeyen çekimin nesi eksik olduğu raporda yazıyor.
- Duraklat, ortak klasöre o an ulaşılamasa da çalışıyor: istek artık bu bilgisayarda da tutuluyor ve alındığı günlüğe yazılıyor.

## 1.24.1 — 30.12.2026
- Tam tarama hızlandı: aynı hesaplar daha az işlemle yapılıyor. Bulgular, sıcaklıklar ve cihazlar aynı kalıyor; yeniden üretmek gerekmiyor.

## 1.24.0 — 30.12.2026

- Isıya oturmuş ama kaymış fotoğraflar artık kamera ekranına bakılarak doğru yere alınıyor (arşivde 23 çekim); kutular ve sıcak noktalar doğru cihaza denk geliyor.
- PDF'te çekimin bütün notları yazılıyor ve sayfanın altına sığmayan satır artık kesilmiyor.
- Sıcak nokta artık üstünde durduğu cihaza yazılıyor; bazı satırlarda yandaki cihaza yazılıyordu.
- Açık kaldığı için yazılamayan PDF ya da Excel kartta adıyla görünüyor; dosyayı kapatınca program raporu kendiliğinden yeniliyor.
- Klasörünün adı değişen raporlar için uyarı var. "Eski raporu kenara al" ile eski adlı rapor sayılardan çıkıyor, dosyası silinmiyor.
- Aynı çekimin "(2)" adlı kopyası ikinci kez analiz edilmiyor; tam tarama kısalıyor.
- Arşiv raporunun onay penceresinde tahmini PDF sayısı ve toplam boyut yazıyor.
- Yarım kalan toplu üretime devam edince biten birimler baştan üretilmiyor.
- "Panoya göre grupla" açıkken "Sonuçlardan rapor" bütün çekimleri alıyor.
- Eşikler iki pencerede birden değiştirilirse biri öbürünü sessizce silmiyor; elle verilen seviye öteki sıcak noktayı gizlemiyor.
- Panolara yerleştirme yarıda kesilirse taşınanlar geri alınabiliyor; aynı adlı klasörler karışmıyor.
- Kamera ekranında çizilen kutu fotoğrafta doğru yere düşüyor.
- İlk tam taramada fotoğrafı ısıya oturmuş çekimler bir kez yeniden analiz edilir; sonraki üretimler yine hızlıdır.

## 1.22.5 — 30.12.2026
- Arşiv raporunda kopyalama bitip rapor üretimi başladığı hâlde ekran bazen iş bitene kadar "Kopyalanıyor" adımında kalıyordu; artık hemen rapor üretimine geçer, biten klasör sayısı ve kalan süre görünür.

## 1.22.4 — 29.12.2026
- Çekim sayfasında imlecin yeri ve çizdiğiniz "Eksik kutu" aynı anda öteki resimde de görünür. Kutu artık termalde de çizilebilir.
- İşlemci ve ekran kartı yazılarının kendi simgesi var.
- Final sürümde Ayarlar açılınca sürüm bilgisi beklemeden gelir; yeni sürüm yalnız Denetle’ye basınca aranır.

## 1.22.3 — 29.12.2026
- Çekim sayfasında işaretlerin yeri tek bir "yerlerini göster" tikiyle açılıp kapanır; üçten çok işaret kaydırılabilir listede durur.
- PyTorch ve Intel ekran kartı desteği Ayarlar › Üretim › Ekran kartını kullan satırındaki "Kaldır" düğmesiyle kaldırılabilir.

## 1.22.2 — 29.12.2026
- Fotoğrafı ısı görüntüsüyle hiç eşleşmeyen çekimde raporda ve pano sayfasında kamera ekranı yerine gerçek fotoğraf gösterilir; altında sıcak yeri göstermeyebileceği yazar.
- Ayarlar sadeleşti: otomatik başlatma, otomatik toparlama, sıkışık sıralar ve önceki model en alttaki kapalı "Gelişmiş üretim seçenekleri" bölümünde.
- Bulgu listesi ve Çekimler’de seviye artık tiklenerek süzülür: Acil, Öncelikli, İzle istenen birleşimle.
- Düğme renkleri anlamına göre: iş başlatan mavi, vazgeç ve kaldır kırmızı, kaydet yeşil.
- Intel ölçümünün sonucu kendiliğinden gönderilir; "Sonuçları gönder" de onu alır.
- Tam raporda bir cihaza bağlanamayan sıcak nokta (S1, S2…) artık fotoğrafın üstünde de halkayla gösterilir.
- Kamera ekranında kabloya "Bara", düğme ya da şaltere "Priz" denmesi azaltıldı.

## 1.22.1 — 29.12.2026
- Eşik kaydetmek artık raporları kendiliğinden yeniden üretmez. Tek raporları "bu eşiklerle yenile", arşivi "Arşivi buna göre güncelle" düğmesiyle siz yenilersiniz.
- Eşikler sayfasında "Kullanılan eşikler" listesi: program varsayılanı, ortak klasördeki ve bu bilgisayarda adla kaydettikleriniz. "Yalnız bu bilgisayara kaydet" bir ad sorar.
- Çizdiğiniz kutuya seviye de verebilirsiniz (Acil, Öncelikli, İzle).
- Pano listesi Excel'lerinin klasörü Ayarlar'dan, Pano listesi ve IS2 klasörle sayfalarından seçilebilir. Klasör ve dosya adındaki boşluk, büyük/küçük harf farkı sorun çıkarmaz.
- Fotoğrafı oturmayan çekimlerde kablo ya da baraya "Sürücü" denmesi azaltıldı. Yalnız bu çekimler yeniden analiz edilir.
- Intel hız ölçümü (tools\OpenVINO_Olc.cmd) paket kurulu olmayan bilgisayarda hata verip duruyordu; düzeldi.
- Vazgeç, temizle ve sil düğmeleri kırmızı; Eşikler'deki Düzenle düğmesinin simgesi kalem.

## 1.22.0 — 29.12.2026
- Pano dışı ya da yanlış alarm diye kapatılan bulgunun yeri görülebiliyor: çekim sayfasında sarı nottaki "yerini göster" ya da üstteki "Sayılmayanlar" tiki, yeri iki resimde de kesikli çizgiyle gösterir.
- Önceki / Sonraki düğmeleri çekim ve pano sayfasında aynı yerde: başlığın üstünde, en sağda.
- Ayarlar açılınca sürüm kendiliğinden denetlenmez; yalnız Denetle düğmesiyle bakılır. Yenisi yoksa "Final sürüm" yazar ve bir sonraki denetime kadar kalır.
- Raporda "hizalama yok: eleman sıcaklıkları okunmadı" yerine "elemanlar eşleştirilemedi" yazar. Sıcak noktalar ve dereceleri eskisi gibi listelenir.
- Zip ile kurulan program, git ayarı farklı bilgisayarlarda da güncellenir; "Analiz et ve incele" Ayarlar'daki ekran kartı seçimine uyar.

## 1.21.0 — 29.12.2026
- Çok sayıda sıcak nokta olan çekimlerde bütün Acil ve Öncelikli noktalar rapora girer. Önceden yalnız en sıcak 30 noktaya bakılıyordu.
- İsteğe bağlı: cihaz tanıma Intel ekran kartında da çalışabilir (76 MB indirme). Kazancı küçüktür, bulgular aynı kalır.
- Ekran kartı seçenekleri tek yerde: Ayarlar › Üretim. Rapor üret sayfasında yalnız hangi donanımla çalışıldığı yazar.

## 1.20.0 — 29.12.2026
- Fotoğrafı eğik çekilmiş, bu yüzden ısıya oturmayan çekimlerde fotoğraf düzeltilip cihazlar onda da aranıyor; daha çok cihazın derecesi yazılıyor.
- Isıya biraz kayık oturan çekimlerin yeri kameranın kendi ekranıyla denetlenip düzeltiliyor.
- Fotoğrafı ısı görüntüsüyle eşleşmeyen çekimlerde raporda fotoğraf yerine kamera ekranı gösteriliyor; iki resim artık aynı yere bakıyor.
- Kamera ekranı gösterilen çekimin altında nedeni kısaca yazıyor: fotoğraf bulanık ya da ısı görüntüsüyle eşleşmiyor.
- Cihaz sıralarında yazı kısaldı: "sırada" sözü yinelenmiyor, örneğin "yaklaşık 3 cihaz, 2 sıcak nokta".
- Cihaz tanıma varsayılan olarak işlemcide çalışır. NVIDIA ekran kartı isteyen Ayarlar › Üretim'den ya da Rapor üret sayfasından açar.
- Güncellemeden sonra yalnız değişebilecek çekimler (yaklaşık 470) yeniden analiz edilir. 1.18 ve öncesinden gelenlerde hepsi yeniden analiz edilir.

## 1.19.0 — 29.12.2026
- Yeni tanıma modeli: rölelerin, akım trafolarının ve trafoların daha çoğunu buluyor. Sıcak yerin hangi cihaz olduğu daha sık yazıyor.
- Önceki model silinmedi: Ayarlar › Üretim'de "Önceki tanıma modelini kullan" ile açılır.
- Fotoğrafı ısı görüntüsüne kaymış oturan çekimler artık kameranın kendi ekranıyla denetleniyor; kayma düzeltiliyor ya da konum "kesin değil" sayılıyor.
- Yan yana dizili cihazlarda aradaki boş yerler ayrı ayrı tanınıyor, arkada kalan sıra kaybolmuyor.
- Çekim dosyaları daha hızlı okunuyor.
- Zip ile kurulan program da GitHub açıkken Ayarlar › Program'dan güncellenebiliyor. Kurulum, git yoksa onu da kuruyor.
- Güncellemeden sonra ilk tam taramada bütün çekimler yeniden analiz edilir. Hızlı taramanın hazır sonuçları kalır.

## 1.18.1 — 28.12.2026
- Fotoğrafı ısı görüntüsüne oturtulamayan çekimlerde analiz, çekim başına yaklaşık bir saniye daha hızlı. Sonuçlar aynı.

## 1.18.0 — 28.12.2026
- Ayarlar › Bakım ve teşhis'e "PyTorch'u kaldır" eklendi: eski sürümlerden kalan, artık kullanılmayan paketi siler ve yer açar. Yalnız gereksizse görünür.
- Yeni bilgisayara kurulumda eksik kalan bir paket (psutil) eklendi; eksikken kalan Edge'ler kapatılamıyor, toplu iş durdurulamıyordu.
- Üretim sürerken raporu çoktan bitmiş bir klasöre işaret konursa Toparla onu artık sıraya ekliyor; "zaten yenileniyor" deyip atlıyordu.
- Tanıma paketi açılamazsa ya da model dosyası bozuksa program ne yapılacağını yazıyor; ekran kartı paketi bozuksa işlemciyle sürüyor.
- GitHub kapalıyken ya da zip ile kurulunca Ayarlar › Program "final sürüm" olduğunu ve yeni sürümün nasıl kurulacağını yazıyor.
- tools\Pano_Disi_Isaretle.cmd: tek tek bakılmış 10 çekimde panonun arkasındaki fırın ve boru gibi 37 sıcak noktayı ortak notlara "pano dışı" diye ekler. Notlar'dan geri alınır.

## 1.17.0 — 28.12.2026
- Program daha hafif: yeni kurulumda 531 MB yerine 52 MB tanıma paketi iniyor, rapor üretirken bellek yaklaşık yarıya iniyor. Bulunan cihazlar aynı.
- Bu güncellemeden sonra program bir kez küçük bir paket kurmak ister; hazır analizler ve raporlar geçerli kalır.
- Toparla, süren ya da sırada bekleyen işi ikinci kez başlatmıyor; durumu şeritte yazıyor. Rapor dosyası Excel'de açık olduğu için yenilenemediyse bunu da söylüyor.
- İşlemci ayarı tek çubuk oldu: "Maksimum işlemci kullanımı".
- Program kısa süre meşgulken basılan düğmeler boşa gitmiyor.
- Bir analiz dosyası o an açık olsa da arşiv taraması ve rapor üretimi durmuyor.
- Program kaldırılırken "raporlar kalsın" denince klasörlere göre ayrı üretilmiş raporlar da kalıyor.

## 1.16.0 — 28.12.2026
- Fotoğrafı ısıya oturmayan çekimlerin çoğunda cihazlar artık kameranın kendi ekranında bulunuyor ve derecesi ölçülüyor. Bu çekimlerde "yaklaşık konum" notu var.
- Güncellemeden sonra yalnız bu çekimler yeniden analiz edilir; ötekiler hazır kalır.

## 1.15.2 — 28.12.2026
- Bulgu listesinde "Daha fazla" ile "Sonuçlardan rapor" arasındaki boşluk kalktı; arama kutusu genişledi.

## 1.15.1 — 28.12.2026
- Okunamayan çekim olduğunda Excel'in Özet sayfasında başlık satırının kalın yazısı ve sabitlenmesi bir satır yukarıda kalıyordu; düzeltildi.

## 1.15.0 — 28.12.2026
- Pano sayfasında imleç görselin üstünde gezdirilince o noktanın derecesi ve cihazın adı görünüyor; ilgili tablo satırı ve kutular birlikte vurgulanıyor.

## 1.14.0 — 28.12.2026
- Kaldırma artık kurulum gibi bir pencere açıyor: ayarlar, üretilmiş raporlar ve klasördeki arşiv ayrı ayrı seçiliyor. İşaretlenmeyen hiçbir şey silinmiyor.
- Kurulum her bilgisayarda aynı sürümü kuruyor ve daha az indiriyor. Ekran kartı desteği isteğe bağlı: Rapor üret sayfasındaki düğmeyle kuruluyor.
- Program artık kameranın bozuk noktasını düzeltmeye çalışmıyor; ölçüm kameranın kaydettiği gibi kalıyor.
- Hiç kullanılmayan “Yansıma” işareti “Yanlış alarm” ile birleşti. Eski işaretler geçerli.

## 1.13.4 — 28.12.2026
- Açılamayan bir klasör artık boş sayılmıyor: o klasörün eski raporu yerinde kalıyor ve neden günlükte yazıyor.
- Bozuk olduğu için rapora giremeyen çekimler raporun ilk sayfasında ve Excel'de yazıyor.
- Birkaç bilgisayar aynı ortak klasörü kullanırken rapor listesinden kayıt düşmesi, işaretlerin eski hâline dönmesi ve yeni raporun eskisiyle ezilmesi önlendi.
- Rapor klasörlerine elle konan PDF ve Excel dosyaları artık silinmiyor.
- Seviye verilen satırın sıcaklığı değişmiyor.
- Sıcaklığı doğrulanamayan çekimi olan pano “Normal” yerine “Doğrulanamadı” görünüyor.
- Çoğu termal karenin dışında kalan cihazların satırında bu artık yazıyor.
- Rapor üret: doğrudan fabrika klasöründeki panolar seçilince bütün fabrika rapora girmiyor; arka planda tarama bitince seçim silinmiyor.
- Belirsizleri ayıkla: sayfa yenilenince kaldırılan işaretler geri gelmiyor.
- Eşik ya da işaret değişince görseller hemen yeni renkleriyle geliyor.
- Kaldırma ve kurulum yalnız programın kendi dosyalarına dokunuyor; yarım kalan güncelleme yeni sürüm gibi görünmüyor.

## 1.13.3 — 28.12.2026
- Kurulum zip'inde artık tek bir kurulum dosyası ve yanında ThermalReporter klasörü var; program zip'in çıkarıldığı yerde kurulur. Bilgisayarda eski kurulum varsa o güncellenir.
- Kurulum dosyası zip açılmadan çalıştırılırsa ne yapılacağını söyler.

## 1.13.2 — 28.12.2026
- İki bilgisayar aynı çekimi farklı görmüşse artık her fark yakalanıyor; ortak klasördeki sonuç ikisinde de geçerli oluyor.
- Ağ bir an kesilince ortak klasördeki sağlam sonuç artık ezilmiyor.
- Yeni sürüme geçen bilgisayarın sonuçları öbür bilgisayarda da görünüyor.
- Kurulum zip'i küçüldü: içinde yalnız program ve modeller var.

## 1.13.1 — 28.12.2026
- Pano sayfasında üstte kalan çekim şeridi gizlenebiliyor; seçim hatırlanır.
- Bu bilgisayardaki analiz ortak klasördekinden farklıysa bütün farklı çekimler ortaktakiyle değiştirilir ve sayılar yenilenir (önce yalnız 20 örneğe bakılıyordu). Ortaktaki bozuk dosyalar da yenilenir.

## 1.13.0 — 28.12.2026
- Yanındaki kablo ya da bağlantı ucu cihazdan daha sıcaksa derecesi satırda, Tmax'ın altında da yazar (PDF, pano sayfası, Bulgu listesi). Seviyeler ve sayılar değişmedi.

## 1.12.1 — 28.12.2026
- "Yanlış alarm", "Pano dışı" ve elle verilen seviyeler, çekim yeni modelle yeniden analiz edilince de korunuyor; eleman aynı yerde bulunamazsa bulgu yeniden görünür. 1.9.0'dan beri eleman numarası değişince bir bölümü sessizce geçersiz kalıyordu.
- Elemanları kamera ekranında bulunan çekimlerde: fotoğrafın üstünde okunan derece, "Termali fotoğrafta göster" ve eskiden çizilmiş "eksik eleman" kutuları artık doğru yeri gösteriyor. "Fotoğrafı göster" açıkken termal bindirme ve yeşil kenarlar kapanıyor.
- Görsellerde kutunun rengi, tablodaki satırın seviyesiyle aynı. Acil yazan elemanın kutusu bazen sarı ya da turuncu çiziliyordu.
- Git olmayan bilgisayarda kurulum ve güncelleme, tam taramanın modellerini de kuruyor.

## 1.12.0 — 28.12.2026
- Elle işaret raporlara henüz yansımadıysa Arşiv raporu ve pano sayfası bunu söyler. “Değişiklikleri incele” hangi çekimde ne işaretlendiğini gösterir, “Toparla” raporları yeniler.
- Çekimler sayfasında “panoya göre grupla” filtrelerle aynı satırda.
- PDF'te pano dışı işaretlenen yerlerin satırında “(elle işaretlendi)” yazar.

## 1.11.1 — 28.12.2026
- Panoya göre gruplanınca iki listede de “Çekim” sütunu çıkar: panoda kaç çekim var, kaçı listede. Sütuna göre sıralanabilir.
- Pano sayfasında uzun bulgu listesi kendi kutusunda kayar; işaret düğmeleri satırın sağında.
- Pano sayfasındaki çekim numaraları sabit: dosya sırasına göre verilir, işaret konunca değişmez. En ağır seviye, numaranın yanındaki renkte.

## 1.11.0 — 28.12.2026
- Pano sayfasında panonun bütün çekimleri alt alta; yanlış alarm, pano dışı, yansıma ve seviye işaretleri artık orada da konuyor.
- Kaydırırken üstte kalan şerit hangi panoda ve kaçıncı çekimde olduğunuzu gösterir; önceki / sonraki panoya oradan (ya da ← → ile) geçilir.
- Çekimler listesinde “panoya göre grupla”: bir satır bir pano, tıklayınca çekimleri alt alta açılır. Bulgu listesinde de panoya göre gruplanınca satır panoyu açar.
- Pano dışı işaretlediğiniz sıcak yer bulgu aramalarında çıkmaz; PDF’te tek tek yazılmaz, kaç yerin sayılmadığı kısa bir satırda kalır.

## 1.10.0 — 28.12.2026
- Ayarlar'a "Hakkında" bölümü eklendi. "Sürüm kaydı"na tıklayınca bütün sürümlerde nelerin değiştiği okunuyor; internet gerekmiyor.

## 1.9.2 — 28.12.2026
- "İzle" etiketinin yazısı da "Acil" ve "Öncelikli" gibi beyaz; PDF'teki ve arşiv raporundaki başlıklar da öyle.
- Aynı işi yapan eski adlı dosyalar kaldırıldı: "Fluke Reporter.cmd", "Fluke_Reporter_Kurulum.cmd", "Fluke_Reporter_Kaldir.cmd". Yerlerine ThermalReporter adlı olanlar var.

## 1.9.1 — 28.12.2026
- Fotoğrafın termal görüntüye doğru oturduğundan emin olunamayan çekimlerde "hizalama şüpheli" uyarısı çıkıyor. Bu çekimlerin ve konumu yaklaşık olanların bulgularında "yeri kesin değil" yazıyor; Excel'de de görünüyor. Seviyeler değişmiyor.
- Kameranın hep aynı yerde yanlış ölçen tek noktası artık yanlış uyarı üretmiyor. Yalnız o nokta, yalnız bütün komşularından 3 °C'den fazla sıcaksa düzeltiliyor.
- Bütün çekimler bir kez yeniden analiz edilir.

## 1.9.0 — 28.12.2026
- Cihazları tanıyan model yenilendi: yan yana duran cihazları artık tek tek buluyor. Test fotoğraflarında 100 cihazdan 94'ünü görüyor, önceki 85'ini görüyordu.
- Tek tek seçilemeyecek kadar sıkışık sıraları ikinci, küçük bir model arıyor ve sırada yaklaşık kaç cihaz olduğunu yazıyor. Ayarlar › Üretim'den kapatılabilir.
- Fotoğraf termal görüntüye oturmazsa cihazlar kameranın kendi ekranında aranıyor. Bulunursa o görüntü ve kutuları "yaklaşık konum" notuyla gösteriliyor.
- Yan yana ısınan aynı tür cihazlar PDF'te ve pano sayfasında tek satırda toplanıyor; bütün numaralar ve sıcaklık aralığı yazıyor. Excel'de ve İnceleme sayfasında her cihaz ayrı satırda kalıyor.
- Bütün çekimler bir kez yeniden analiz edilir; ilk tam tarama uzun sürer.

## 1.8.15 — 28.12.2026
- Bir elemanın yanında birkaç sıcak kablo noktası varsa aynı not art arda yazılmıyor; tek notta kaç noktada sıcak olduğu ve en yüksek sıcaklık yazıyor. Bulgular, seviyeler ve sıcaklıklar aynı.
- Raporlar bir sonraki üretimde yenilenir, yeniden analiz gerekmez.

## 1.8.14 — 28.12.2026
- Pano içi ortamdan 28 °C ve daha sıcak olan eleman artık Öncelikli yazılıyor (önceden 30 °C). Sınırın hemen altında kaldığı için İzle görünen birkaç bulgu yükselir, listeden düşen bulgu olmaz.
- Eşikler sayfasında kendi değerlerinizi kaydettiyseniz sizin değeriniz geçerli kalır.
- Raporlar bir sonraki üretimde yenilenir, yeniden analiz gerekmez.

## 1.8.13 — 27.12.2026
- Elemanın kendisi Öncelikli derecede sıcakken içindeki daha serin bir nokta yüzünden İzle yazılmıyor. Isı yandaki elemandan ya da kablodan geliyorsa bulgu orada yazılı kalıyor, iki kez yazılmıyor.
- Bulgu listesi: elemanın yanında PDF'teki dereceyle aynı derece yazıyor. "Tmax" süzgeci ve sıralama da bu dereceye bakıyor.
- Eşikler: kondansatör ucu satırı olmayan eski bir tablo yüklenince uç, tablodaki kondansatör sınırını alıyor.
- Raporlar bir sonraki üretimde kendiliğinden yenilenir, yeniden analiz gerekmez.

## 1.8.12 — 25.12.2026
- Bulgu listesi ve Çekimler: tam taraması olmayan çekim varsa sayısı tek satırda yazar ve düğmesi Arşiv raporu sayfasını açar. Hepsi taranmışsa satır görünmez.

## 1.8.11 — 25.12.2026
- Bulgu listesi: "Sıcak noktanın yeri" kutusundan hep boş liste getiren "Hızlı tarama noktası" seçeneği kaldırıldı. Hızlı tarama ve raporları aynı.

## 1.8.10 — 25.12.2026
- Çekimler: "Görüntü sorunu" filtresinin adı "Uyarı" oldu; seçenekleri aynı.
- Elle koyduğunuz işaret artık her yerde "Elle işaret" adıyla geçiyor (çekim sayfası, Bulgu listesi, Notlar).

## 1.8.9 — 25.12.2026
- Bulgu listesi: "Sıcak noktanın yeri" kutusundaki "Hizalama yok" seçeneği kalktı. Aynı bulgular "Fotoğraf hizası" kutusunda "Hizalanamadı" seçenekleriyle bulunur; iki kutu aynı işi yapıyordu.

## 1.8.8 — 25.12.2026
- Bulgu listesi: "Fotoğraf hizası" ayrı bir filtre oldu. "Yaklaşık konum" artık orada; "Sıcak noktanın yeri" ile birlikte seçilebiliyor.
- Çekimler: "Hizalama şüpheli", "Görüntü sorunu"ndan "Fotoğraf hizası"na taşındı. Bu çekimler artık "Fotoğraf ve termal örtüşüyor" seçeneğinde sayılmıyor.
- Çekimler: "Hiç eleman tanınmadı" adı yanıltıcıydı, "Eleman sonucu yok (bulunamadı ya da fotoğraf hizalanamadı)" oldu. Getirdiği çekimler aynı.

## 1.8.7 — 25.12.2026
- Kurulum: sürüm paketi, arşivin yanındaki bir klasördeyse arşivi artık kendisi bulup öneriyor.

## 1.8.6 — 25.12.2026
- Kondansatör: seviyeyi bağlantı ucu belirlediyse notta önce uç yazıyor, gövdenin kendi derecesi ve seviyesi yanında küçük ve parantez içinde. Örnek: "Bağlantı ucu (S2): 87 °C ≥ 65 °C sınırı (gövde 58.7 °C, Öncelikli)".
- Eski raporlar bir kez "güncel değil" görünür; yenilemek yeniden analiz gerektirmez.

## 1.8.5 — 25.12.2026
- Eşikler: "Kondansatör bağlantı ucu" ayrı satır oldu, sınırları gövdeden bağımsız değiştirilebiliyor. Başlangıç değerleri gövdeyle aynı (50 / 55 / 65 °C), yani sonuçlar değişmedi.
- Çekimler: hizalamayla ilgili seçenekler artık yalnız "Fotoğraf hizası" kutusunda ve birden çok seçilebiliyor. Kutu üst satıra alındı. "Görüntü sorunu" kutusunda aynı seçenekler tekrarlanmıyor.

## 1.8.4 — 25.12.2026
- Kondansatör: üstteki bağlantı ucu sıcaksa bu sıcaklık artık kondansatörün kendi satırında ve kendi sınırıyla yazılıyor. Önceden "yanındaki kablo/bağlantı" diye nota düşüyor, seviye gövdenin sıcaklığına göre kalıyordu.
- Eski raporlar bir kez "güncel değil" görünür; yenilemek yeniden analiz gerektirmez.

## 1.8.3 — 25.12.2026
- PDF: hizalanamayan çekimlerin sayfasında altta boş kalan yere daha çok İzle bulgusu yazılıyor. Sayfa sayısı artmaz.
- Eski raporlar bir kez "güncel değil" görünür; yenilemek yeniden analiz gerektirmez.

## 1.8.2 — 25.12.2026
- Pano sayfası: rapor birden çok dosyaya bölünmüşse yirmi düğme yerine tür başına tek düğme var; panonun bulunduğu dosyayı açar.
- Pano sayfası: Üretim 4 panolarında, panoyu içermeyen fabrika raporu artık gösterilmiyor.
- Bulgular ve Çekimler: "Daha fazla" bölümü yumuşak açılıp kapanıyor.

## 1.8.1 — 25.12.2026
- Nasıl kullanılır: kaydırırken üstte kalan çubuk bulunduğunuz bölümü gösterir; oklarla ya da listeden başka bölüme geçilir.
- "Daha fazla" düğmesi açıkken "Daha az" yazar, oku da yön değiştirir.
- Eşikler: "uyarıyı hafiflet" seçeneğinin ne yaptığı sayfada örnekle yazıyor.

## 1.8.0 — 24.12.2026
- Ortam farkında Öncelikli sınırı 21 °C'den 30 °C'ye çıktı. Aradaki bulgular kaybolmaz, İzle olarak listelenir. Kendi eşik tablosunu kaydetmiş bilgisayarlarda o tablo geçerli kalır.
- Bulgu listesi › Daha fazla'da Neden süzgeci: kendi sınırını aşan, yalnız ortamdan sıcak, yalnız benzerinden ya da komşusundan sıcak, ikisi birden.
- PDF'e sığmayan İzle bulguları için yazan not, bunların daha az kritik olduğunu söylüyor.
- Eski raporlar bir kez "güncel değil" görünür; yenilemek yeniden analiz gerektirmez.

## 1.7.28 — 24.12.2026
- Grup / alan süzgecinde birden çok yer birlikte seçilebilir (ör. Üretim 3 spreyler + Üretim 4 havuzlar) ya da seçilenler hariç tutulabilir. Notlar'daki İşaret türü de çoklu oldu.
- Seçilen her filtre ayrı etiket olarak görünür ve tek tek kaldırılır; hepsi için "Filtreleri temizle" var.
- Bulgu listesinde "çekime göre grupla" ve "panoya göre grupla" yanında kaç çekim ve kaç pano olduğu yazar.
- Açılır listeler programın kendi görünümünde.
- Notlar'da tek süzgeç için duran "Daha fazla" düğmesi kalktı; Eleman türü doğrudan satırda.

## 1.7.27 — 24.12.2026
- PDF'te İzle bulguları artık sayfayı uzatmıyor. Sayfada yeri Acil ve Öncelikli bulgular belirliyor; İzle bulguları, en sıcaktan başlayarak kalan boşluğa yazılıyor. Sığmayanların sayısı altta yazıyor, hepsi programda ve üretiliyorsa Excel'de duruyor.
- Eleman envanteri'nde Grup kutusunun yerine, öteki sayfalardaki gibi aranabilen Grup / alan kutusu geldi.
- Eşikler sayfasında ortam ve benzer/faz farkı sınırları tablonun üstüne taşındı.
- Eski raporlar bir kez "güncel değil" görünür; yenilemek yeniden analiz gerektirmez.

## 1.7.26 — 24.12.2026

- **Acil ve Öncelikli sıcak noktaların hepsi raporda görünür.** Önceden çekim başına en çok 8 sıcak nokta gösteriliyordu; artık İzle seviyesi de toplam 24'e kadar yazılır. Sığmazsa sonraki sayfaya devam eder. Raporlar yenilenince geçerli olur; yeni analiz gerekmez.
- **Bulgu listesi, Çekimler ve Notlar'da süzgeçler sadeleşti:** en çok kullanılanlar üstte, gerisi "Daha fazla" düğmesinde. Seçtikleriniz üstte küçük etiket olarak görünür, çarpısına basınca kalkar.
- **Grup, alan ve trafo tek kutuda** ve aranabilir. Çekimler ile Notlar'da da var.
- Çekimler'deki elle konan işaretler (yanlış alarm, pano dışı gibi) süzgeci Notlar › İşaret türü'nde. "Görüntü sorunu" kutusuna hizalanamayan çekimler eklendi.

## 1.7.25 — 24.12.2026

- **Eski işaretleriniz de geçerli olur:** 1.7.17 ve öncesinde konmuş, hâlâ açık duran "yanlış alarm", "pano dışı" ve "yansıma" notları artık bulguyu sayımdan düşürür. İstemediğinizi Notlar'dan geri alabilirsiniz.
- **Rapor klasörüne ulaşılamazken de sıra bekler.**
- Üretim sürerken "RAPORLAR klasörüne dön" düğmesi neden çalışmadığını yazar.

## 1.7.24 — 24.12.2026

- **Çok sıcak noktalı çekimde işaretler karışmıyor:** adı ve sıcaklığı aynı iki nokta ayrı ayrı işaretlenir; "geri al" yalnız o satırın işaretini kaldırır.
- **Arşive ulaşılamazken sıra bekler:** ağ ya da disk kopunca sıradaki üretimler kaybolmaz, bağlantı gelince kendiliğinden başlar.
- **Üretim sürerken çıktı klasörü değiştirilemez** ve aynı rapor iki işte birden üretilemez; nedeni ekranda yazar.
- **Sürdür:** hangi klasörlerle başladığı bilinmeyen bir üretim artık bütün arşivi başlatmaz, klasörleri seçmenizi ister.
- **Toparla:** ortak rapor klasöründe öteki arşivin raporlarını taşımaz.

## 1.7.23 — 24.12.2026

- **Yarım kalan iş kendi arşivinde sürer:** duraklatılan ya da yarım kalan üretim, siz bu arada başka bir arşiv seçtiyseniz yanlış arşivde devam etmez; hangi arşivi seçmeniz gerektiği ekranda yazar.
- **Rapor kopyalanırken arşiv değiştirilemez:** kopyalama bitince değiştirebilirsiniz.

## 1.7.22 — 24.12.2026

- **Elle işaretler hızlı raporda da güncel:** bir bulguyu işaretleyince ya da işareti geri alınca hızlı arşiv raporu da "güncel değil" görünür ve Güncelle ile yenilenir. Önceden işaret geri alınsa bile rapor eski sayıyla kalabiliyordu.
- **Kapatılan bulgu yer tutmuyor:** bir çekimde en çok 8 sıcak nokta gösterilir; birini kapatınca sıradaki görünür. Önceden sıradaki sıcak nokta gizli kalabiliyordu.
- **Ortak rapor klasörü:** ayrı bir rapor klasörü iki arşivle kullanıldığında bir arşivin üretimi ötekinin PDF ve Excel dosyalarını silmez.

## 1.7.21 — 23.12.2026

- **Arşiv değiştirme:** başka bir arşive geçince önceki arşivin raporları, analizleri ve sayıları olduğu gibi kalıyor; geri dönünce yeniden analiz gerekmiyor. Rapor üretimi sürerken arşiv değiştirilemez, nedeni ekranda yazar.
- **Bozuk ölçüm satırı uyarısı** 155 °C'nin neden gerçek sıcaklık olmadığını açıklıyor.

## 1.7.20 — 23.12.2026

- **Elle işaretler artık sonucu değiştiriyor:** bir bulguyu "yanlış alarm", "pano dışı" ya da "yansıma" diye işaretleyince Acil / Öncelikli / İzle sayısından düşer. Arşiv yeniden taransa da öyle kalır; raporda not olarak yazar. Aynı çekimdeki benzer bulgular tek seferde işaretlenebilir.
- **Seviyeyi siz verebilirsiniz:** bulgu, sıcak nokta ve eleman satırlarında "seviye ver" düğmesi.
- **Notlar:** işaretler tek tek ya da seçilerek topluca geri alınır.
- **Çekim sayfası:** bulgu tablosu dar pencereye de sığıyor; işaret düğmelerinin üstüne gelince ne işe yaradığı yazıyor.
- **Görüntü sorunları daha belirgin:** her sorunun kendi simgesi var; hizalanamadı ve sıcaklık şüpheli mor, ötekiler sarı. "Pano dışı olabilir" de listede görünüyor.
- **Yaklaşık konum:** fotoğrafı termale tam oturtulamayan çekimlerin bir bölümünde elemanlar artık yaklaşık yeriyle eşleşiyor, üstünde "yaklaşık konum" yazıyor. Daha önce analiz edilmiş çekimlerde yeniden analiz edilince geçerli olur.
- Rapor üretiminden kalan geçici dosyalar daha çabuk temizleniyor.

## 1.7.19 — 23.12.2026

- Çekimler sayfasındaki "Karanlık fotoğraf" süzgeci düzeltildi: karanlık olmayan bazı çekimleri de getiriyordu.

## 1.7.18 — 23.12.2026

- Nasıl kullanılır sekmesi yenilendi: baştan sona beş adım, "Bir çekimi inceleyin" ve "Program arkada ne yapar" bölümleri eklendi; IS2 klasörleme ve eşik paylaşma da anlatılıyor.

## 1.7.17 — 23.12.2026

- Kurulumun koyduğu kısayolun adı da ThermalReporter oldu.
- Program klasörü › tools › Hiz_Karsilastir.cmd: denenmekte olan hızlandırmayı bu bilgisayarda bugünkü sürümle kıyaslar. Program, arşiv ve raporlar değişmez.

## 1.7.16 — 23.12.2026

- Yakınlaştırmanın azalt ve artır düğmeleri yenilendi: yüzdeyle birlikte tek parça, renkli yuvarlak düğmeler.
- Arşiv raporlarını ne zaman, hangi bilgisayarın ürettiği yazılır: rapor listesinde "Üretildi" sütunu, Arşiv raporu › Son üretilen raporlar ve pano sayfasındaki rapor düğmesinin ipucu. Bilgisayar adı bu sürümden sonra üretilenlerde görünür.

## 1.7.15 — 23.12.2026

- Yakınlaştırma yüzdesine basınca küçük bir pencere açılır: azalt, artır, elle yaz ya da "Zoom'u sıfırla". Ayarlar › Görünüm'de de elle yazılabilir (25–500).
- Eşikler sayfasında kaydetmeden çıkarken sorulur. Sayfa kendiliğinden yenilenince de yazdığınız değerler silinmez.
- Arşiv raporu, güncel olmayan klasörleri nedenine göre ayırır: kaçında çekim yeni ya da değişmiş, kaçı eski eşik ya da sürümle üretilmiş.
- Ortak klasördeki rapor listesi yarım yazılıp bozulursa son sağlam kopyasından kendini onarır; klasörler baştan üretilmez.
- Rapor listesi okunamazsa "hesaplanıyor" ya da "Henüz üretilmedi" yerine hata ve varsa Windows hata kodu yazılır.

## 1.7.14 — 23.12.2026

- Üretim sırasında açılamayan ya da analiz edilemeyen (dosya başka programda açık, ağ koptu, ekran kartı hata verdi) çekim varsa rapor güncel sayılmaz ve hangi çekim olduğu yazılır; sonraki üretim tamamlar. Arşiv raporunda klasör hatalı görünür, eski rapor yerinde kalır. Önceden rapor o çekim olmadan güncel sayılabiliyordu.
- Dosyası bozuk olduğu için rapora giremeyen çekimler de artık yazılır.
- Tek rapor üretilirken klasöre yeni çekim gelirse rapor sonradan "güncel değil" görünür.
- IS2 klasörlemede kopyalama yarıda kesildiyse sonraki kopyalama yarım kalan çekimi atlamaz.
- Elle eklenen eleman, IS2 dosyası o an açılamadığı için rapora giremediyse rapor güncel sayılmaz.
- Analiz sırasında bellek yetmeyip yardımcı süreç kapanırsa kalan çekimler atlanmaz, tek tek analiz edilir.
- Kaydettiğiniz eşikler okunamazsa (dosya bozulmuş) rapor varsayılan eşiklerle çıkmaz, size söylenir.
- Programın veritabanı bozulursa program yine açılır; bozuk dosya silinmez, kenara alınır. Raporlar listesi diskteki raporlardan yeniden dolar; notlar kenara alınan dosyada kalır.

## 1.7.13 — 23.12.2026

- Geri dönünce sayfa kaldığınız yerden açılır: aynı satır, tablonun aynı sayfası. Bütün sayfalarda geçerli (← Geri, Alt + ←, farenin geri tuşu). O sıradaki süzgeçler de geri gelir.
- Çekim sayfasında Önceki / Sonraki ile gezdikten sonra Geri doğrudan listeye döner.
- Bir ayarı değiştirince Ayarlar sayfası başa atlamaz.
- Ekran dar ya da yakınlaştırılmışken üst menü tek satırda kalır.
- Yakınlaştırma %100 değilse üstte yazar, tıklayınca %100 olur. Ayarlar › Görünüm'de de var.
- Güncelle, tek modelle de 3 modelle de üretilmiş raporu güncel sayar. Hepsini seçili modelle baştan üretmek için "güncel olsa da yeniden üret" işaretlenir.
- Eşik değişince eski modellerle üretilmiş tek raporlar da yenilenir (1.7.12'de yenilenmiyordu). Analizi hep hata veren bir çekim de artık yenilemeyi durdurmaz.
- Eşik değişince ağdaki arşivden üretilmiş raporlar da yenilenir. Bir pano taşınmışsa ya da arşive ulaşılamıyorsa rapor hiçbir çekimini kaybetmez; güncel sayılmaz ve bu size yazılır.
- Eşik kaydederken raporun PDF ya da Excel dosyası açıksa rapora dokunulmaz ve size söylenir. Önceden PDF eski eşikle kalıp rapor güncel görünebiliyordu.
- Arşiv raporunda bir PDF yazılamazsa klasör hatalı görünür ve yeniden denenir. Önceden, seyrek de olsa, eski PDF güncel sayılabiliyordu.
- İlk Arşiv raporu üretiminde başlat düğmesine iki kez basılırsa iş ikinci kez başlamaz.
- İş yönetimi'nde “terk edilmiş say” denen bilgisayarın tuttuğu klasörler beklemeden devralınır.
- Notlar'daki süzgeçler ve Pano listeleri'nde açık olan sekme de Geri dönünce korunur.
- Eşik kaydetmek, Rapor.cmd'nin açtığı "son rapor"u değiştirmez.
- Zip'e PDF parçaları yalnız parçalama tamamlandıysa eklenir; seçtiğiniz klasöre kopyalamada da böyle.

## 1.7.12 — 22.12.2026

- Rapor üretimi artık Alt+Tab listesinde görüntüsüz "4 grup - 110 pano…" gibi satırlar bırakmaz. Önceden birikenler de açılışta, her rapor sonunda ve Bakım'daki “Kalan Edge’leri kapat” ile kaldırılır.
- Tablolardaki sayılar başlıklarıyla ortalı.
- Eşik değişince tek raporlar kendi seçimleriyle (hızlı/tam, PDF/Excel, parçalar) yenilenir. Klasöre yeni çekim geldiyse rapor eksik hâliyle "güncel" sayılmaz.
- Arşiv klasörüne ulaşılamıyor uyarısı program açıkken de çıkar, bağlantı gelince kendiliğinden kalkar.
- Paket (zip), PDF parçalara bölündüyse parçaları da içerir.
- Tablolardaki tarihler gün.ay.yıl biçiminde; ters girilen tarih aralığı da çalışır.
- Ağaç satırları klavyeyle açılır, eleman türü kutusu Esc ile kapanır, klasör yolu penceresi şimdiki yolla açılır.

## 1.7.11 — 22.12.2026

- Ana sayfada Pano sütunu bulgusu olan panoların yanında toplamı da gösterir (ör. 140 / 455).

## 1.7.10 — 22.12.2026

- Ayarlar'daki Hizalama (Hızlı / Hassas) seçeneği kaldırıldı; her zaman hızlı yöntem kullanılır. 2.945 çekimin yalnız 8'inde sonuç farklıydı.

## 1.7.9 — 22.12.2026

- Bulgu listesi ve Çekimler'de çekim tarihine göre süzme (başlangıç – bitiş).
- Paket (zip) yalnız o raporda seçilen dosyaları içerir; ör. yalnız PDF seçildiyse yalnız PDF.
- Hizalama ayarını (Hızlı / Hassas) değiştirmek hazır raporları eskimiş saydırmaz.
- Ana sayfada analiz edilmiş çekim sayısının yanında pano sayısı da yazar.
- Klasör yolu soran kutular programın kendi görünümünde.
- Düzeltmeler: Pano listeleri'nde "sonraki bölge" listenin sonunda takılmıyor; ağ kopunca "arşive ulaşılamıyor" uyarısı kaybolmuyor; "Filtreleri temizle" hariç seçimini de sıfırlıyor.

## 1.7.8 — 22.12.2026

- Pano listeleri: bölgeler açılıp kapanır. İlki açık gelir; açık pano sayısı 50'yi geçince sonrakiler kapalı başlar.
- Kaydırırken üstte kalan çubukta bulunduğunuz bölge yazar; oradan başka bölgeye geçilir ve o bölge açılır. ADP–Kompanzasyon da trafolara ayrıldı.
- Pano kodu, pano adı ve çekim sayısı başlığa tıklanınca artan ya da azalan sıralanır. Çekim sayısı artık düğme gibi görünür.
- Eleman türü süzgecinde birden çok eleman işaretlenebilir: yalnız seçilenler ya da seçilenler hariç. Eleman envanteri ve Bulgu listesi'nde.
- Çekimler'deki "Görüntü sorunu" süzgeci de aynı şekilde çoklu seçilir.

## 1.7.7 — 22.12.2026

- Pano listeleri: üstte Tümü, Üretim 1–4 ve ADP sayfaları. Birine tıklayınca liste Excel'deki gibi değişir; arama hepsindeki sayıyı gösterir.
- Eleman envanteri: üstte ağaç (gruba ya da elemana göre), altında fotoğraflı kartlar. İkisi birlikte görünür.
- "Pano seçimi" sayfasının adı "Belirsizleri ayıkla" oldu.
- Çekimler'de aynı sonucu iki kez veren üç süzgeç kaldırıldı.
- Arama Türkçe harfe takılmaz: "U2" ile "Ü2", "oct" ile "ÖÇT" aynı sonucu verir.
- Üretim sürerken eşik değişirse sonraki raporlar yeni eşikle çıkar; eskisiyle çıkıp güncel görünmez.
- Kendi eşiğinizle arşiv raporu başlatırken ortak klasördeki raporların değişeceği söylenir. "Kaydet ve paylaş" başka bilgisayarın yeni kaydını ezmez.
- Ağ kopunca İş yönetimi programı bekletmez; son bilinen liste ve kaç dakikalık olduğu görünür.
- Elle eleman eklenen klasör Arşiv raporu sayfasında da güncel değil görünür. Klasörlere bölünmüş raporun adında ":" ya da "?" olabilir.

## 1.7.6 — 22.12.2026

- Eşikler sayfasında ortak klasörle eşit olup olmadığınız en üstte yazar. Tek tıkla ortaktakileri alabilir ya da kendinizinkileri ortağa gönderebilirsiniz.
- Eşitlemek zorunlu değil: "Kendi eşiğimle devam et" deyince program sizin değerlerinizle çalışır, rapor başlatırken eşit olmadığınızı hatırlatır.
- Eşikler adla saklanabilir ("Kayıtlı tablolar"); istediğiniz zaman birinden ötekine geçebilirsiniz. Ortaktakileri alırken önceki değerleriniz kendiliğinden saklanır.
- Değişen eşikler yalnız bu bilgisayara da kaydedilebilir.

## 1.7.5 — 22.12.2026

- Pano listeleri Excel gibi: her liste ayrı sayfa, satırlar bölgelerine göre, yanlarında karekodları. Karekoda tıklayınca büyür.
- Eşik karşılaştırmasında ve saati yanlış bilgisayarda pano seçiminde yapılan seçim geri dönmez.
- Çekimler'de panosu belirsiz çekimler süzülebilir; "karanlık fotoğraf" rozeti yalnız gerçekten karanlık olanlarda çıkar.
- Rapor üret'te arama açıkken üst kutu yalnız görünen panoları seçer. İşlemci yüzdesi Enter'la kaydedilir.
- Not kaydedince sayfa başa atlamaz; dar pencerede çekim sayfası taşmaz; arşiv raporunun süre tahmini kısa denemelerden etkilenmez.
- Tek panolu büyük rapor her istekte baştan üretilmez.

## 1.7.4 — 22.12.2026
- Eşikler bilgisayarlar arasında karşılaştırılır: başka bir bilgisayar eşikleri değiştirdiyse program haber verir ve yalnız farklı satırlarda hangisinin geçerli olacağını sorar.
- Pano listeleri sayfasından Excel açılabilir ya da Excel'lerin klasörüne gidilebilir.
- Eleman envanteri her açılışta fotoğraflı kartlarla başlar; ağaç görünümleri yanındaki düğmelerdedir. "Toplam" satırı sayfayı sağa taşırmaz.
- Saati yanlış olan bir bilgisayarda yapılan pano seçimi, sonradan yapılan doğru seçimin yerine geçmez.
- Eşik değişince yenilenemeyen raporlar bozulmaz, eski haliyle kalır ve sayısı söylenir. Silinmiş görüntüler gerekirse çekim dosyasından geri çıkarılır.
- Pano listesi Excel'i okunamadığı için adsız çıkan raporlar, liste okunabilince kendiliğinden yenilenecekler arasına girer.

## 1.7.3 — 22.12.2026
- Eleman envanterinde "Görünüm" menüsü geri geldi: fotoğraflı kartlar, gruba göre ağaç, elemana göre ağaç. Ağaç artık kartların altında değil, seçilince sayfanın başında açılır.
- "Klasör denemesi" (Ayarlar › Bakım ve teşhis) kendi kendine çalışır: arşivden 5 çekim seçer, RAPORLAR klasörüne kopyalayıp denetler, geri siler ve sonucu tek satırda söyler.
- "Önbelleği sil" düğmesi eklendi (Ayarlar › Bakım ve teşhis): bu bilgisayarda saklanan görüntüleri siler; analiz sonuçları kalır.

## 1.7.2 — 22.12.2026
- Rapor üretilirken seçilen pano, raporda eski adla kalabiliyordu; artık rapor sonraki üretimde yenilenir.
- Pano listesi Excel'i o an kaydedildiği ya da ağ koptuğu için okunamazsa pano adları boşalmaz; son bilinen liste kullanılır.
- Rapor üretimi başlarken yapılan pano seçimi kaybolmaz. Yavaş ağ Pano seçimi sayfasını bekletmez.
- Fotoğraf dosyası yarım kalmış çekimlere uyarı notu düşülür.
- "Panoyu seç" bağlantısı doğrudan o panonun kartını açar. Kartlarda önerilen pano ile klasörün ve karekodun gösterdiği panolar etiketlidir.
- "Panosu yanlış mı?" penceresinde şu anki kod yazılı gelir; seçimi kaldırmak ayrı bir düğmedir.

## 1.7.1 — 22.12.2026
- Başka bir bilgisayarda analiz edilen çekimler artık ana sayfaya, Bulgular'a ve envantere kendiliğinden gelir. Bunun için iki bilgisayarda da bu sürüm olmalı.
- Yeni sayfa: Pano listeleri › Pano seçimi. Listede aynı kodu paylaşan panolar ve yanlış karekod okutulan çekimler fotoğraflarıyla görünür; doğru panoyu seçersiniz. IS2 dosyaları ve Excel değişmez, seçim öteki bilgisayarda da geçerli olur.
- Yanlış karekod okutulan çekimlerde, çekim sırasına göre olası pano önerilir.
- Çekim sayfasına "panosu yanlış mı?" eklendi: tek bir çekimin panosu da düzeltilebilir.
- "%7B…" gibi garip pano adları artık hiçbir listede ve yeni raporda görünmez.
- Daha önce sessizce atlanan 5 çekim artık okunuyor (3'ünün karekodu bir internet bağlantısıydı, 2'sinin fotoğrafı birkaç bayt eksikti).
- Arşiv raporu, neyin değiştiğini ayrı ayrı yazar: yeni, değişen ve kaldırılan çekimler (dosya adlarıyla), pano listesi, pano seçimi, eşikler, program sürümü.
- Geride kalan görünmez Edge'lerin temizliği bazen hata verip o turu atlıyordu; düzeltildi.
- Excel listesinde bir pano adı değişince yalnız o panonun bulunduğu klasörün raporu yenilenir ve yeni ad kullanılır.

## 1.7.0 — 22.12.2026
- Eleman envanteri'ne fotoğraflı kartlar geldi: her eleman türü için örnek fotoğraflar, sayılar ve bulunduğu bütün alanlar. Ağaç altında olduğu gibi duruyor (gruba ya da elemana göre).
- Panosuna karar verilemeyen çekimler kopyalandıktan sonra da programdan yerleştirilir: IS2 klasörle sayfasında fotoğrafa bakıp panoyu yazın, çekim o panonun klasörüne taşınır. Geri alınabilir.
- Sonuç sayısı artık filtrelerin hemen altında yazar: Bulgu listesi, Çekimler, Eleman envanteri, Notlar, Pano listesi ve klasör aramaları.
- Bulgu listesi'nde "Bulgusu olmayanları da göster" düğmesi eleman türü seçmeden de görünür.
- Aramaya yapıştırılan metnin başındaki, sonundaki ve arasındaki fazla boşluklar sayılmaz (bütün aramalarda).
- IS2 klasörle ağdaki klasörde daha hızlı ve dayanıklı: ağ kısa süre koparsa bekler, daha önce kopyalananları baştan okumaz, çok uzun yollara yazabilir.
- Kameranın bozuk kaydettiği ölçüm satırı düzeltildiyse çekim sayfasında açıkça yazar; Çekimler'de Görüntü sorunu filtresinden bulunur.
- Ayarlar › Bakım ve teşhis'e Klasör denemesi eklendi: seçme pencerelerini ve ağdaki klasöre yazmayı dener.

## 1.6.1 — 22.12.2026
- Bulgu listesi, Çekimler ve Eleman envanteri araması büyük/küçük harfe takılmaz: "fırın" yazınca FIRIN da bulunur; baştaki ve sondaki boşluklar sayılmaz.
- Yavaş bağlantıda geç gelen yanıt başka bir sayfanın ya da yeni aramanın üstüne yazılmaz.
- Arşiv raporu üretim sürerken baştan çizilmez: titreme gitti, işlemci yüzdesi yazılırken kutu kapanmaz, açılan listeler açık kalır.
- Sayfa yüklenemezse boş ekran ya da "bulunamadı" yerine neden ve Yeniden dene düğmesi çıkar.
- Çekimler listesi de artık 3.000 satırda kesilmez; 30.000 satırı aşan liste bunu sayfa sayacında yazar.

## 1.6.0 — 22.12.2026
- Pano listeleri sekmesi eklendi: Excel'lerdeki bütün panolar tek listede; hiç çekimi olmayanlar ve aynı kodu paylaşan panolar süzülebilir.
- IS2 klasörle: dağınık IS2 dosyalarını QR kodlarına göre grup / bölge / pano klasörlerine kopyalar. Klasör, alt klasörleriyle birlikte ya da tek tek dosya seçilebilir; önce önizleme gösterir. Kaynak dosyalara dokunmaz, var olan dosyanın üstüne yazmaz.
- Panosuna karar verilemeyen çekimler "00-KARAR VERİLEMEYENLER" klasöründe toplanır ve nedeniyle birlikte uyarılır; isterseniz kopyalamadan önce pano kodunu elle yazabilirsiniz.

## 1.5.6 — 22.12.2026
- Bulgular'a Eleman envanteri sekmesi eklendi: hangi grupta ve alanda hangi elemandan kaç tane olduğunu ağaç olarak gösterir, sayıya tıklayınca liste açılır.
- Bulgu listesi'nde eleman türü seçilince bulgusu olmayanlar da tek düğmeyle gösterilir; liste artık 3.000 satırda kesilmez.
- Kalan Edge temizliği her rapor üretiminden 1–2 dakika sonra da çalışır.

## 1.5.5 — 22.12.2026
- PDF için açılan görünmez Edge'lerden geride kalanlar açılışta ve 10 dakikada bir kendiliğinden kapatılır. Elle kapatmak için: Ayarlar › Bakım ve teşhis › Kalan Edge'leri kapat ya da tools\Kalan_Edge_Kapat.cmd.
- İşlemci kullanımı: %80 ve %30 eklendi, istediğiniz yüzde elle yazılabilir; Bulgular'dan rapor üretirken de seçilir.
- Önbellek sınırı Ayarlar › Üretim'den değiştirilebilir; şu an ne kadar yer kapladığı da yazar.

## 1.5.4 — 22.12.2026
- Elle eklenen eleman artık gerçekten çekime eklenir: yerini çizip türünü seçin; yakınındaki sıcak nokta hemen ona bağlanır, Bulgu listesi'nde türüyle çıkar. Raporu eskiyen klasör Toparla'da sayılır.
- Pano dışı şüphesi artık yalnız not: hiçbir bulgunun seviyesi düşmez. Ana sayfada kaç Acil'in pano dışı olabileceği ayrıca yazar.

## 1.5.3 — 22.12.2026
- Tanınan elemanların dışında kalan sıcak noktalar raporda ayrı başlıkta: "pano dışı ya da tanınmayan bir eleman olabilir, fotoğrafla kontrol edin". Bulgular'daki Pano dışı olabilir filtresi hepsini bulur.
- Raporlar bu kural için bir kez yeniden üretilir; çekim analizleri korunur.

## 1.5.2 — 22.12.2026
- Ad her yerde ThermalReporter: masaüstü ve Başlat menüsü kısayolları, kurulum ve kaldırma pencereleri, Windows Uygulamalar listesi. Eski kısayollar ilk açılışta kendiliğinden yenilenir; ayarlar, önbellek ve raporlar yerinde kalır.
- Kurulum dosyasının yeni adı ThermalReporter_Kurulum.cmd; ortak klasördeki eski dosya da çalışmaya devam eder.

## 1.5.1 — 22.12.2026
- Not kaydı ağı beklemez: not hemen kaydedilir, ortak klasöre arkada gönderilir; ağ yoksa program açıkken dakikada bir yeniden denenir.
- Bulgu listesi'nde Elle işaret filtresi: yalnız işaretlediğiniz bulgular (ör. yanlış alarmlar). İşaretli satırlarda etiketi görünür.
- Notlar sekmesinde Kategori, Eleman türü ve metin filtresi: ör. eklediğiniz eksik sigortalar.
- "Pano dışı olabilir" denen sıcak noktalar Bulgu listesi ve Çekimler'de filtrelenebilir.
- Nasıl kullanılır: sorun işaretleme, notlar ve nerede aranacakları anlatıldı.
- Programın GitHub adresi ileride değişirse güncelleme yeni adresten kendiliğinden sürer.

## 1.5.0 — 21.12.2026
- Programın adı ThermalReporter. Ana sayfa bulgu özetidir: üstteki ThermalReporter yazısına tıklayınca açılır (ayrı Özet sekmesi kalktı).
- Toplu rapor sekmesinin yeni adı Arşiv raporu; menüde ilk sırada. Bulgular sekmesi Raporlar'ın sağına geçti.
- Arşive yeni çekim gelip raporu güncel olmayan klasör varsa üstte uyarı çıkar ve Arşiv raporu'na yönlendirir: bir tur Hızlı + Tam tarama çalıştırın.
- Notlar ortak rapor klasörüne de yazılır; aynı arşivi kullanan bütün bilgisayarlarda görünür (ağ yoksa ulaşınca gönderilir).
- Çekim incelemede bulgu satırlarına (S1, S2…) hızlı işaret: yanlış alarm, pano dışı, yansıma, sıcaklık şüpheli. Yeni not kategorileri: Pano dışı, Yansıma, Görüntü sorunu, Yanlış pano.
- Bulgular › Çekimler'de Görüntü sorunu filtresine yeni seçenekler (fotoğraf başka anda, hizalanamadı, bulanık fotoğraf…) ve elle işaretlenen not kategorileri.
- Düzeltme: aynı anda iki istek gelince (ör. arama kutusuna yazarken) programın bütünüyle donması; ara sıra gelen veritabanı hataları.
- Notlar'ın kendi sekmesi var (Bulgular › Notlar, açık not sayısıyla). Çekim sayfasında işaretlenen satır belli olur ve not oradan da çözüldü yapılabilir.
- Düzeltme: program açıkken ikinci kez açılınca iki kopya çalışıp iş listesini bozabiliyordu; bir veritabanı kilidinden sonra not kaydedilemeyebiliyordu.
- Ana sayfadaki sayılar üretim, eşik değişikliği ve tek çekim analizinden sonra kendiliğinden yenilenir.
- Sadeleştirme: Raporlar › Üretilmiş raporlar ile ana sayfadaki pano listesi kalktı (işlevleri Arşiv raporu, Raporlar ve Bulgular'da).

## 1.4.0 — 21.12.2026
- Özet: sayfanın başında grup › alan ağacı. Her satırda Acil / Öncelikli / İzle sayıları; satıra tıklayınca açılır, sayıya tıklayınca o kapsam ve seviyedeki bulgular listelenir (ör. Üretim 2 › 07- Pres ve Kurutmalar › Acil). ADP–Kompanzasyon pano kodlarından fabrika (ÖÇT, Ü1, Ü2, Ü3) ve trafoya (TR11…) ayrılır.
- Özet ağacı: Pano sayısına tıklayınca o kapsamın panoları listelenir (pano başına bir satır); çubuğun üstüne gelince renkli sayı, tıklayınca o seviye.
- Aynı alanın farklı yazımları tek alan sayılır (ör. "06- PRES ARKASI…" ile "6- PRES ARKASI…", "10- PAKETLEME" ile "10- PAKETLEMELER").
- Bulgular: "panoya göre grupla" seçeneği; Özet'ten gelince eski filtreler sıfırlanır, sayılar Özet'le aynı çıkar.
- Bulgular: Alan listesi seçilen gruba göre; ADP'de Trafo seçimi; "Yalnız Öncelikli" ve "Yalnız İzle" seviyeleri.
- Özet'teki pano listesi sayfada 10 satır gösterir; sayfa boyu (10–250) seçilebilir ve hatırlanır.
Toplu güncelleme: 1.3.18–1.3.24'teki Rapor üret yenilikleri (İptal et, tahmini süre ve disk, PDF'i parçalara bölme, iki adımlı kopyalama, sade seçenekler, rapor listeleri) ve şu düzeltmeler:
- Rapor üret: yazdığınız Rapor adı artık raporun klasör ve dosya adı olur (boşsa konum adı). Özet ve Bulgular'dan başlatılan raporlarda da.
- Rapor seçtiğiniz klasöre (ör. OneDrive) kopyalanamazsa iş kartında ve bildirimde uyarı çıkar; "Yeniden kopyala" ile tekrar denenir.
- Düzeltme: okunabilir çekim olmayan (bozuk ya da yarım kopyalanmış) iş "Rapor hazır" görünüyordu; artık hata olarak nedeniyle gösterilir.
- Düzeltme: yeniden üretim yarıda iptal edilince önceki raporun PDF'i siliniyordu; eski dosyalar artık yeni rapor yazıldıktan sonra kaldırılır.
- Düzeltme: kopyalama biterken basılan İptal kaybolabiliyordu.
- Aynı Rapor adıyla farklı seçimlerden rapor üretilince ilki sessizce değişiyordu; artık ikincisi ayrı klasöre ve kısa ekli dosya adına yazılır (ör. "Ortak ad (b04600)").
- Seçtiğiniz klasördeki PDF açıkken kopyalama başarılı görünüyordu; artık uyarı çıkar. Kopyalama arka planda yapılır, kart "kopyalanıyor" gösterir, bitiş bildirimi kopyalama bitince gelir.
- Uzun, Windows'a uymayan (ör. NUL) ya da sekme içeren Rapor adlarıyla iş başlamıyor ve hiçbir şey görünmüyordu; düzeltildi, başlatılamayan iş artık nedenini gösterir.
- Duraklatılmış iş de İptal edilebilir. İş listesi dosyası artık yarım yazılamaz.
- İş listesi en yeni 60 işi tutar, süren ya da duraklatılmış işler hiç düşmez; liste yenilenirken kartlar titremez. Eski sekme adları (Durum, Çekimler) Özet ve Bulgular olarak düzeltildi.

## 1.3.24 — 21.12.2026
- Düzeltme: PDF için açılan görünmez Edge'ler, iş iptal edilince ya da program kapanınca açık kalıyordu (zamanla onlarca Edge, GB'larca bellek). Artık her durumda kapanıyor.
- Rapor üret: Duraklat → sonra Devam et ile sürer; İptal et → iş hemen durur ve kapanır (Devam et yok). "Kaldır" düğmesinin adı "Listeden kaldır".
- Rapor üret: arşiv ağdaysa iş kartı iki adım gösterir (1 · çekimleri kopyalama, 2 · rapor üretimi); kopyalama sırasında kart canlı yenilenir, kopyalama hatası bildirilir.
- Rapor üret: seçenekler "Tam tarama (modelli)" ve "Hızlı tarama (modelsiz)"; 3 model birleşik yalnız ek modeller kuruluysa görünür (Toplu raporda da). "Klasörlere göre ayrı raporlar" artık varsayılan kapalı.
- Rapor üret: tahmini süre seçilen cihaza (işlemci / ekran kartı) ve 3 modele göre hesaplanır; diskte yer yetmiyorsa üret düğmesi kapanır.
- Ekran kartı hazırsa Rapor üret ve Toplu raporda büyük kart yerine küçük bir işaret görünür.
- Düzeltmeler: yarıda kalan PDF parçalaması Devam et'te tamamlanır, parça sınırı değişince yeniden bölünür; teslim klasöründe eski parçalar kalmaz; Devam et "güncel olsa da yeniden üret"i unutmaz (biten klasörleri baştan üretmeden); çok erken basılan İptal kaybolmaz; program yeniden açılınca başka bir programın süreci "iş çalışıyor" sanılmaz.

## 1.3.23 — 21.12.2026
- Rapor üret › klasörlere göre ayrı raporlar: "Rapor adı" boş bırakılır ve tek klasör seçilirse iş (ve rapor listesi) o klasörün adını alır, ör. "Rapor listesi - 02-ADP-KOMPANZASYON.html".

## 1.3.22 — 21.12.2026
- Raporlar sekmesi: rapor klasöründe "Raporlar - ana liste.html" ana sayfası. Tek raporlara ve klasörlere bölünmüş her işin rapor listesine tek yerden ulaşılır; her rapor üretilince kendiliğinden güncellenir, klasörle birlikte taşınırsa bağlantılar çalışır.

## 1.3.21 — 21.12.2026
- Rapor üret › klasörlere göre ayrı raporlar: rapor listesi artık işin adıyla yazılır ("Rapor listesi - <ad>.html"). Birkaç işin çıktısı tek klasörde toplanınca listeler birbirinin üstüne yazılmaz. Toplu rapordaki Dizin.html değişmedi.

## 1.3.20 — 21.12.2026
- Git kurulum komutu resmî biçimde: winget install --id Git.Git -e --source winget --scope user (Güncelle mesajı ve kurulum).

## 1.3.19 — 21.12.2026
- Rapor üret: seçim yapınca kaç çekimin yeni analiz edileceği, tahmini süre ve gereken disk yeri yazar. Yer yetmiyorsa iş başlatılmaz.
- Rapor üret: "PDF'i parçalara böl" seçeneği (varsayılan kapalı). Tek PDF 15 MB'ı aşarsa ayrıca pano sınırından "Part 1, Part 2…" dosyalarına bölünür; tam PDF de kalır.
- Git yoksa Güncelle, git'in yönetici izni olmadan nasıl kurulacağını (winget komutu) yazar.
- Nasıl kullanılır'a "Tek rapor: Rapor üret" bölümü (Toplu raporla farkı dahil).

## 1.3.18 — 21.12.2026
- İşlemci kullanım sınırı artık Toplu rapor ve Rapor üret'te, başlatma düğmelerinin yanında da seçilebiliyor.
- Rapor üret'e "İptal et": iş hemen durur (kopyalama sırasında da); biten analizler kaybolmaz, Devam et ile sürer.
- Sürüm paketi (tools\Surum_Paketi_Olustur.cmd): programın tamamını tek zip yapar. Zipin içindeki Fluke_Reporter_Kurulum.cmd GitHub'a hiç bağlanmadan kurar.
- GitHub deposu kapatılırsa Güncelle hata yerine "Açık depo bulunamadı: uygulama final sürümünde" der; şifre penceresi açılmaz.
- Günlükleri gönder, GitHub'a ulaşamazsa günlüğü ortak klasöre (RAPORLAR\_sistem\teshis) bırakır.

## 1.3.17 — 21.12.2026
- Rapor üret'te Excel artık varsayılan olarak seçili değil (yalnız PDF). Daha önce kendiniz seçtiyseniz tercihiniz korunur.

## 1.3.16 — 21.12.2026
- Rapor üret artık ortak analiz deposunu da kullanıyor: başka bilgisayarın analiz ettiği çekimler baştan analiz edilmiyor (örnek: 20 çekim 15 saniyede).
- Ayarlar › Üretim: "İşlemci kullanımı" (Sınırsız / en çok %70 / en çok %50). Rapor üretimi bilgisayarı yormasın diye; çalışan işe de hemen uygulanır.
- Rapor hazır bildiriminde "Konumu aç" düğmesi.
- Kurulum git'i yönetici izni istemeden, yalnız bu kullanıcı için kuruyor; bilgisayarda kurulu git'i komut yolunda olmasa da buluyor.
- Rapor üret › klasörlere böl, PDF parça sınırı ayarına uyuyor.

## 1.3.15 — 21.12.2026
- Özet ve Bulgular, sıcaklığı doğrulanamayan çekimleri (kamera verisi şüpheli) artık Acil saymıyor; raporlarla aynı sayıyı veriyor. Örnek arşivde Acil 156 → 147 (raporlardaki sayı zaten 147'ydi). İlk açılışta kendiliğinden yeniden hesaplanır; raporların yeniden üretilmesi gerekmez.

## 1.3.14 — 21.12.2026
- Ayarlar › Bakım ve teşhis: "Analiz önbelleğini temizle" yerine "Yeniden analiz et". Tüm arşivi, bir fabrikayı ya da tek alanı seçip tam veya hızlı taramayı baştan analiz ettirir ve raporunu yeniden üretir; elle önbellek silmek gerekmez.
- Eski düğme ortak analiz deposunu silmediği için sonuçlar oradan geri geliyor, aslında baştan analiz olmuyordu; yenisi ikisini de siler.

## 1.3.13 — 21.12.2026
- "Günlükleri gönder" artık bir sayı teşhisi de ekliyor: analiz sürümleri, fabrika başına sayılar, Acil bulgulu çekimler ve arşivdeki dosya listesi. İki bilgisayarın sayıları neden farklı, karşılaştırmak için.

## 1.3.12 — 21.12.2026
- Özet ve Bulgular sayıları güncel eşiklerle hesaplanıyor (önceden 39 çekimde eski sayılar kalmıştı; ör. Acil 175 yerine 171). İlk açılışta arka planda bir kez yenilenir.
- Bu bilgisayarda rapor üretimi sürerken "Güncelle" beklemenizi söylüyor (süren işin ortasında dosyalar değişmesin).
- Yeni paket gerektiren güncellemede "Kapat ve kurulumu çalıştır" düğmesi çıkıyor; kurulum penceresi kendiliğinden açılıyor.
- Boş not kaydedilmiyor.

## 1.3.11 — 21.12.2026
- İki bilgisayarın saati farklıysa aynı klasörü aynı anda üretebiliyordu; kilitler artık ortak klasörün saatiyle ölçülüyor.
- Program kapatılıp açılınca bu bilgisayardaki üretim "İptal et" ile durdurulabiliyor.
- İptalden sonra sonraki üretim 15 dk yavaşlamıyor; yarım kalan kopyalama artıkları temizleniyor.
- Sıradaki iş başlatılamazsa kaybolmuyor; sırada kalıp yeniden deneniyor.
- İş yönetimi listesi hata olunca donmuyor; "yeniden deneniyor" gösteriyor.
- "Eski işi durdur" yalnız gerçekten o işe ait süreci durduruyor.

## 1.3.10 — 20.12.2026
- Ayarlar güvenle kaydediliyor: iki ayar aynı anda değişince arşiv/çıktı klasörü gibi ayarlar silinebiliyordu. Ayar dosyası bozulursa yedeklenir.
- Toplu rapor sekmesi uzun süre açık kalınca arka plandaki istekler birikmiyor.
- Excel: hızlı taramada Hizalama "yapılmadı (hızlı tarama)" yazıyor (iç kod değil); bulgusuz raporda özet satırı düzgün.
- Önbellek temizliği: yalnız hızlı sonucu ortak arşivde olan bir çekimin yereldeki tam analizi artık silinmiyor.

## 1.3.9 — 20.12.2026
- Raporlar: silinmiş bir raporun Excel ya da zip bağlantısı artık boş bir sayfada bırakmıyor; "Dosya bulunamadı" ve "Raporlara dön" gösteriliyor.
- Raporlar sayfasındaki toplu kartlar iş bitince kendiliğinden güncelleniyor.
- Koyu temada Acil/Öncelikli/İzle sayıları ve sarı/gri etiketler okunur oldu.
- Aynı tarama hızlı ikinci tıkla iki kez başlatılmaya çalışılmıyor.
- Güvenlik: tarayıcıda açılan başka bir web sitesi programa komut gönderemiyor (yalnız program penceresi).

## 1.3.8 — 20.12.2026
- Eşikler: boş ya da geçersiz kutu artık 0 olarak kaydedilmez; uyarı verir. Sınırlar İzle < Öncelikli < Acil sırasında olmalı.
- Eşikler: hiçbir değer değişmediyse "Kaydet" raporları yeniden üretmez.
- Eşikler: kaydedilen değerler ayrı bir dosyada tutuluyor; Eşikler'i kaydetmek artık "Güncelle"yi engellemiyor. Eski sürümde kaydedilmiş eşikler güncellemede kendiliğinden taşınır.
- Sayfa, pano, çekim, ekran kartı ve analiz ekranları bir hata olunca "yükleniyor"da takılı kalmaz; hata ve "Yeniden dene" gösterilir.

## 1.3.7 — 20.12.2026
- Ağdaki arşivde başlatma kontrolü ve "güncel olmayan klasörler" hesabı çok daha az tarama yapıyor: arşiv her kontrolde 3-4 kez değil bir kez geziliyor.
- Toplu üretim sürerken arşiv arka planda sürekli yeniden taranmıyor; sayılar üretim bitince bir kez yenileniyor.
- Bir ayar kaydedilemezse düğme eski konumuna döner (önceden yeni konumda kalıp yanıltıyordu).
- Güncelleme sırasında hata ya da bağlantı kopması olursa "Güncelleniyor…" yazısında takılmaz; hata ve "Geri" gösterilir.
- Toparla, güncel planı alamazsa eski bir listeyle onay sormaz; birazdan yeniden denemenizi söyler.

## 1.3.6 — 20.12.2026
- Yeni "Nasıl kullanılır" sekmesi: görüntü klasörünü seçmek, hızlı/tam ya da ikisini birden üretmek, yeni çekimler gelince Güncelle, raporları bulup okumak ve eşiklerin anlamı; şekilli kısa kılavuz.

## 1.3.5 — 20.12.2026
- Analiz sonuçları artık rapor klasöründe (_sistem/analiz_ortak) bilgisayarlar arasında paylaşılıyor: bir çekimi bir bilgisayar analiz ettiyse diğerleri modeli yeniden çalıştırmaz ve aynı sonucu kullanır.
- Günlükte her klasör için analizin yapılıp yapılmadığı görünür: "N yeni analiz (X s)" ya da "analiz zaten vardı, atlandı".
- Başlatma onayı, hazırlık ne kadar uzun sürerse sürsün, dokunulmazsa 10 sn sonra kendiliğinden onaylanır (ayarlardan kapatılabilir).
- Yerel önbellek günde bir kez kendini temizler: arşivde artık olmayan ve 30 gündür dokunulmamış çekimler silinir (yıl değişince eski yılın görüntüleri); önbellek 4 GB'ı aşarsa en eski görüntüler silinir. Silinen görüntüler gerektiğinde fotoğraftan yeniden çıkarılır.

## 1.3.4 — 20.12.2026
- "Bakım ve teşhis" bölümü (günlük gönderme, önbellek temizleme) Ayarlar sayfasının en altına, kapalı olarak taşındı.

## 1.3.3 — 20.12.2026
- Ayarlarda varsayılan olarak açık gelen anahtarların (otomatik başlatma onayı, otomatik toparla) yanında "önerilen: açık" etiketi var.

## 1.3.2 — 20.12.2026
- "Günlükleri geliştiriciye gönder" düğmesi Ayarlar › Program › "Bakım ve teşhis" bölümüne taşındı (önbellek temizlemenin yanına).

## 1.3.1 — 20.12.2026
- Ayarlar › Program › "Bakım (gerekmedikçe dokunmayın)" altında "Analiz önbelleğini temizle": iki ayrı onay ister (ikincisinde SİL yazılır), çalışan ya da sıradaki iş varken yapılmaz. Raporlara, arşive ve ayarlara dokunmaz; sonraki tam tarama her çekimi modelle baştan işler. Normalde gerekmez.

## 1.3.0 — 20.12.2026
- 1.2.11–1.2.31 arasındaki düzeltmelerin toplandığı sürüm: başlatma onayı ve hazırlık göstergesi, hızlı + tam için tek kontrol, hata veren klasörlerin kendiliğinden yeniden denenmesi, üretim bitince otomatik Toparla, kopyalama dahil süre, sabit bölme, günlük gönderme ve teşhis kayıtları, hizalı kartlar.

## 1.2.31 — 20.12.2026
- Toplu rapor sekmesinde hızlı ve tam kartlarının bütün bölümleri (notlar, günlük, kapsam, son üretilenler, düğmeler) yan yana aynı hizada.

## 1.2.30 — 20.12.2026
- Toplu üretim bitince düzeltilecek bir şey kaldıysa (hata veren klasör, artık dosya, yarıda kalmış iş kaydı) "… bitti · düzeltilecekler var" penceresi açılıyor: ne düzeltileceği listeleniyor, dokunulmazsa 10 sn sonra Toparla kendiliğinden çalışıyor. Ayarlar › Üretim › "Üretim bitince otomatik toparla" ile kapatılabilir (varsayılan açık).
- Teşhis: uygulanan Toparla'nın ne yaptığı günlüğe yazılıyor.

## 1.2.29 — 20.12.2026
- Teşhis: Toparla'nın neleri saydığı (yeniden üretilecek klasörler, artık dosyalar, kapanmamış iş kayıtları, eski Dizin) günlüğe yazılıyor.

## 1.2.28 — 20.12.2026
- "Hızlı + tam" tuşu başlatmadan önce arşivi artık bir kez tarıyor; iki taramanın üreteceği klasörler ve tek ortak kopya tek hesapta bulunuyor.
- Hazırlık 20 saniyeden uzun sürdüyse başlatma onayı artık kendiliğinden verilmiyor; pencere siz "Başlat" ya da "Vazgeç" diyene kadar açık kalıyor.

## 1.2.27 — 20.12.2026
- "Hızlı + tam" tuşu: başlatma kontrolü (ne kadar kopyalanacak, ne kadar yer) yapılamazsa artık pencere hiç çıkmadan sessizce başlamıyor; "Başlatma kontrolü yapılamadı" penceresi nedenini gösterip "Yine de başlat / Vazgeç" diye soruyor (kendiliğinden onaylanmaz). Tek tarama tuşlarında da aynı.
- İki taramanın kontrolü artık aynı anda değil sırayla yapılıyor (ağdaki arşiv aynı anda iki kez taranmıyor).
- Teşhis: kontrol hatası ayrıntısıyla günlüğe yazılıyor.

## 1.2.26 — 20.12.2026
- Teşhis: başlatma onayının elle mi yoksa 10 sn sonra kendiliğinden mi verildiği (ya da vazgeçildiği) günlüğe yazılıyor.

## 1.2.25 — 20.12.2026
- Başlatma sırasındaki "Hazırlanıyor · … geçti" yazısında kapatma çarpısı kaldırıldı (her saniye yenilendiği için basınca geri geliyordu; hazırlık bitince kendiliğinden kapanır).

## 1.2.24 — 20.12.2026
- Toplu rapor sekmesinde hızlı ve tam kartlarının sayı kutuları aynı hizada (açıklama metinleri farklı uzunlukta olduğu için kayıyordu).

## 1.2.23 — 20.12.2026
- Sağ altta çıkan "bitti" bildirimlerinin sağ üst köşesinde kapatma (×) düğmesi var; beklemeden kapatılabiliyor (toplu üretimde kendiliğinden 30 sn, tek raporda 12 sn sonra kapanır).

## 1.2.22 — 20.12.2026
- Başlatma onayı 10 saniyede kendiliğinden onaylandığında bu artık 20 saniyelik bir bildirimle söyleniyor (ne kadar kopyalanacağı ve ne kadar yer kullanılacağıyla); pencere başka işle uğraşırken açılıp kapandıysa gözden kaçmıyor.

## 1.2.21 — 20.12.2026
- Sessiz hatalar görünür oldu: sunucuda bir hata olursa "Bağlantı kesildi" yerine hatanın kendisi bildirim olarak çıkıyor ve günlüğe yazılıyor; arayüzde beklenmeyen bir hata olursa "İşlem tamamlanamadı" bildirimi çıkıyor (önceden düğme hiçbir şey yapmıyormuş gibi görünüyordu).

## 1.2.20 — 20.12.2026
- Toplu üretimi başlatırken yapılan hazırlık (ağdaki arşivde neyin üretileceğinin hesaplanması) artık ekranda geçen süreyle birlikte sürekli görünüyor; bildirim kaybolup "hiçbir şey başlamadı" gibi görünmüyor.

## 1.2.19 — 20.12.2026
- Toplu üretimin süresi artık çekimlerin kopyalanmasını da içeriyor (bitiş bildirimi ve rapor listesi). Kopyalama uzun sürdüyse üretimin kendi süresi ayrıca yazılır.
- Kopyalama sırasında anlamsız "0 / ? klasör" yerine kaç çekimin kopyalandığı, ondan önce de "Hazırlanıyor" yazıyor.

## 1.2.18 — 20.12.2026
- Toplu üretimdeki "İptal et" düğmesi çalışmıyordu (onay penceresi açılırken hata veriyordu); düzeltildi.

## 1.2.17 — 20.12.2026
- Teşhis: toplu başlatma kontrolleri ve "yeniden üret" seçimi günlüğe yazılıyor (hızlı + tam düğmesinin onay sormaması ve güncel saymasını incelemek için).

## 1.2.16 — 20.12.2026
- "Hızlı tarama + tam tarama, sırayla" düğmesi de başlamadan önce kopyalanacak boyutu, gereken boş alanı ve süreyi gösterip onay istiyor.
- Başlatma onay penceresi, dokunulmazsa 10 saniye sonra kendiliğinden başlatıyor (düğmede geri sayım var; pencereye tıklamak durdurur). Ayarlar › Üretim › "Başlatma onayında otomatik başlat" ile kapatılabilir; varsayılan açık.
- Raporlar sayfasındaki toplu tarama kartları yeniden yan yana.

## 1.2.15 — 20.12.2026
- Raporlar sayfasındaki toplu tarama sayıları Toplu rapor sekmesindeki gibi tek satırda.

## 1.2.14 — 20.12.2026
- Büyük klasörlerin kaç PDF'e bölüneceği artık sabit kurala bağlı: aynı arşiv her çalıştırmada aynı sayıda rapor verir (önceden işin sırasına göre 43/45 gibi oynayabiliyordu). Bir sonraki yeniden üretimden itibaren geçerli.
- Raporlar sayfasındaki toplu tarama kartlarında Öncelikli ve İzle sayıları da gösteriliyor.

## 1.2.13 — 20.12.2026
- Toplu üretimde hata veren klasörler iş sonunda kendiliğinden bir kez daha deneniyor; geçici aksaklıklar (dosya o an açık, ağ kısa kopması, motor çökmesi) için Toparla'ya basmak gerekmiyor. Düzelen klasör hata sayısına girmez.

## 1.2.12 — 20.12.2026
- Toplu üretimde ara sıra çıkan "Access is denied" hatası düzeltildi: rapor dizini o an okunuyorsa program artık bekleyip yeniden yazıyor. Bu hata bazı klasörlerin raporunu üretip sayıya katmıyordu (hızlıda eksik rapor).
- Böyle bir hata yine olursa hangi klasörde olduğu gösterilir ve "yeniden dene" ile o klasör tekrar üretilebilir.

## 1.2.11 — 20.12.2026
- "Günlükleri geliştiriciye gönder" düğmesi geri geldi (Ayarlar › Program ve hatalı klasörler kutusu). Gönderilen pakette klasör yolları, sunucu adı, bilgisayar ve kullanıcı adları gizlenir.

## 1.2.10 — 20.12.2026
- "Günlükleri geliştiriciye gönder" düğmesi kaldırıldı (takılma teşhisi bitti). Takılma kayıtları yalnız bu bilgisayarda tutulmaya devam ediyor.

## 1.2.9 — 20.12.2026
- Toplu rapor ↔ Ayarlar arasında gidip gelince program takılıyordu, düzeltildi. "Güncel olmayan klasörler" hesabı artık arka planda tek seferde yapılıyor; sekme her açıldığında yeniden başlamıyor.
- Bu hesap ağ klasöründe çok daha hızlı.

## 1.2.8 — 20.12.2026
- Güncellemeden sonra "Yeniden başlat": yeni pencere, eskisi tamamen kapanınca açılıyor. Önceden ilk açılışta takılma ve sekme karışıklığı oluyor, kapatıp açınca düzeliyordu.
- Ayarlar sayfası artık toplu rapor durumunun hesaplanmasını beklemiyor; hemen açılıyor.
- Toplu rapor durumu hesaplanırken sayfa en çok 10 sn bekliyor, sonra "hesaplanıyor" gösterip kendiliğinden yenileniyor.

## 1.2.7 — 19.12.2026
- Ayarlar › Program'da ve toplu rapor hata kutusunda "Günlükleri geliştiriciye gönder" düğmesi: üretim günlükleri, hata veren klasörlerin günlükleri ve takılma kayıtları GitHub'daki ayrı "teshis" dalına gider. Rapor ve görüntü gönderilmez; program değişmez.
- Takılma teşhisi: üstteki "çalışıyor" çizgisi 20 saniyeyi geçerse programın o an neyi beklediği kayda geçer.

## 1.2.6 — 19.12.2026
- Düzeltme: sekmeler arasında geçerken, bilgisayar meşgulken eski sayfa ekranda kalıyordu. Artık sayfa hemen değişir ("Yükleniyor…"); geç gelen cevap başka sayfanın üstüne yazılmaz.
- Raporlar ve Toplu rapor sekmeleri bilinen son durumu hemen gösterir, tazesini arkadan getirir.

## 1.2.5 — 19.12.2026
- Rapor listesinde (Dizin.html) her satırdaki büyük "güncellendi" yazısı kalktı; yerine küçük bir nokta var (mavi: güncellendi, yeşil: ilk kez üretildi, gri: görüldü). Noktaya tıklayınca ne değiştiği görünür; açıklama üstteki sayı tablosunun sağında. Var olan listeler program açılınca kendiliğinden yenilenir.

## 1.2.3 — 19.12.2026
- Düzeltme: ağdaki arşivde, bir düğmeye bastıktan sonra üstteki ince "çalışıyor" çizgisi bazen hiç durmuyordu. Toplu rapor sekmesindeki "Toparla" denetimi arka planda üst üste birikiyordu; artık birikmiyor ve çizgi yalnız basılan düğmenin işini bekliyor.
- "Arşivi yeniden tara", arka planda zaten süren taramayı bekler; aynı anda ikinci bir tarama başlatmaz.
- Teşhis için yavaş işlemler `ciktilar/_yavas_istekler.log` dosyasına yazılır.

## 1.2.2 — 19.12.2026
- Sıcaklığı doğrulanamayan çekim ve pano artık "Normal" değil, gri "Doğrulanamadı" görünür.
- Hızlı taramada karenin kenarındaki sıcak noktaya "pano dışı olabilir, fotoğrafla kontrol edin" notu eklenir; seviye değişmez.

## 1.2.1 — 19.12.2026
- Daha az yanlış alarm: türünün sınırının çok altındaki (ör. 43 °C) bir eleman, komşusundan sıcak diye "Öncelikli" olmaz, en çok "İzle" olur.
- Karenin alt kenarında, panonun yanındaki fırın/brülör gövdesi artık "Acil" çıkmaz; "pano dışı olabilir" notuyla "İzle" olur.
- Sıcaklığı doğrulanamayan çekimden "Acil" çıkmaz.

## 1.2.0 — 19.12.2026
- Hizalama: karanlık, düz (soğuk) ya da zayıf görüntülü çekimlerde üçüncü bir deneme yapılıyor; arşivde ~30 çekim daha hizalanıyor. Bu çekimlerde raporda "Hizalama şüpheli" notu çıkar. Çekimler yeniden analiz edilir.

## 1.1.4 — 19.12.2026
- Hizalama: ikinci deneme, pano kasası benzeyip içi farklı olan (komşu hücreye kaymış) fotoğrafları artık kabul etmiyor. Çekimler yeniden analiz edilir.

## 1.1.3 — 19.12.2026
- PDF üretimi hızlandı: rapor başına ~7–10 s yerine ~0,5–1 s (çok büyük raporlarda ~30 s yerine ~6 s). PDF'in içeriği değişmedi.
- PDF sırasında arkada kapanmayan Edge pencereleri ve uzun takılmalar giderildi.

## 1.1.2 — 18.12.2026
- Güncelleme, programın kurulu olduğu dalı izler: şirket kurulumu kararlı sürümü (main), geliştirme kopyası dev dalını alır. Ayarlar'da dal adı görünür.

## 1.1.1 — 18.12.2026
- Ayarlar üst menüden çıktı; sağ üstte tema düğmesinin yanında dişli simgesiyle açılır.

## 1.1.0 — 18.12.2026
- Hizalama: fotoğrafı net olup ilk denemede eşleşmeyen çekimlerde ikinci bir yöntem deneniyor. Tüm arşivde yaklaşık 125 çekim daha (%74 → %79) elemanlara sıcaklık atanabilir hâle geliyor.
- Bozuk sensör verisi: 3 çekimde kameranın kaydettiği en alt satır bozuktu ve sahte -30 / 155 °C "Acil" bulgular üretiyordu. Bu satır artık onarılıyor, raporda not düşülüyor.
- 155 °C'ye ulaşan gerçek sıcak noktalarda "kameranın ölçüm üst sınırı; gerçek sıcaklık daha yüksek olabilir" notu.
- Bu sürümde analiz değiştiği için güncelleme sonrası raporlar baştan üretilir (tam tarama birkaç saat sürebilir).

## 1.0.0 — 18.12.2026
- Sürüm numarası ve bu "Yenilikler" listesi. Ayarlar'da güncelleme denetimi en üstte.
- Ayarlar › Klasörler: Raporlar sekmesindeki raporlar için ayrı "Tek raporlar klasörü" seçilebilir (varsayılan bu bilgisayar).
- Raporlar sekmesi: "klasörlere göre ayrı raporlar" seçeneği; ağdaki arşivde çekimler önce bu bilgisayara kopyalanır.
- Özet: tam ve hızlı tarama sayıları ayrı ayrı gösterilir.
- Raporlar sekmesi: klasör başına raporlar yan yana iki kartta (hızlı / tam tarama), sayılar ve düğmelerle.
- Rapor listesi (eski adıyla Dizin): yalnız gerçekten değişen raporlar "yeni" işaretlenir, ne değiştiği açılır, "Gördüm" ile kapatılır.
- Fotoğraf bulanıksa raporda "Fotoğraf bulanık; hizalama güvenilmez" notu; hizalanamayan çekimde düğmede "hizasız" / "belirsiz" etiketi.
- Toplu üretim: yalnız güncel olmayan klasörler kopyalanır; ağ kesintisinde yeniden dener; üretim sürerken bilgisayar uyku moduna geçmez.
- Renk paleti seçimi (Ayarlar › Görünüm).

## 0.9 — 16.12.2026
- İlk dağıtım sürümü: program her bilgisayarın kendi diskine kurulur, raporlar ortak klasörde toplanır.
- Kurulum, güncelleme ve kaldırma tek tıkla: Fluke_Reporter_Kurulum.cmd, tools\Guncelle.cmd, Fluke_Reporter_Kaldir.cmd.
- Hızlı tarama ve tam tarama raporları, filtrelenebilir bulgu listesi ve toplu üretim.
