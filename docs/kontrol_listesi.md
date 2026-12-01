# Kontrol listesi — sınıfından emin olmadığım kutular

Kutuların çoğunda sorun yok. Burada sadece **cihazın ne olduğundan emin olamadığım** 17 kutu var; hepsi 15 fotoğrafta. Görev numarasına tıklayınca Label Studio'da o fotoğraf açılır. "Kutu" sütunundaki numara, sağdaki bölge listesindeki sırayı gösterir.

Her satırda iki seçenek var. Hangisi doğruysa onu yaz ya da etiketi Label Studio'da değiştir. Emin değilsen bir elektrikçiye sorman yeterli; bilmiyorsan "bilmiyorum" de, o kutuyu eğitimden çıkarırız.

| # | Görev | Kutu | Şu anki etiket | Seçenek A | Seçenek B |
|---|---|---|---|---|---|
| 1 ✅ MCCB (kullanıcı) | [59](http://localhost:8080/projects/1/data?task=59) · 010 U1-TR11ADP4 | 1 | Kompakt şalter | Kompakt şalter (MCCB) | Hava devre kesici (ACB) |
| 2 ✅ MCCB (kullanıcı) | [5](http://localhost:8080/projects/1/data?task=5) · 026 U1-TR11ADP6 | 1 | Kompakt şalter | Kompakt şalter (MCCB) | Hava devre kesici (ACB) |
| 3 ❌ silindi | [86](http://localhost:8080/projects/1/data?task=86) · 042 U1-TR11ADP1 | 2 | Hava devre kesici | Hava devre kesici | Kompakt şalter / fotoğraf çok bulanık, sil |
| 4 | [104](http://localhost:8080/projects/1/data?task=104) · 063 Ü2-09038 | 19 | Trafo | Trafo | Başka bir kutu |
| 5 | [11](http://localhost:8080/projects/1/data?task=11) · 064 Ü2-10023 | 5 | Röle | Röle | Klemens / başka modül |
| 6 | [108](http://localhost:8080/projects/1/data?task=108) · 068 Ü2-16012 | 3 | Sürücü | Sürücü (frekans konvertörü) | Yumuşak yolverici |
| 7 | [12](http://localhost:8080/projects/1/data?task=12) · 071 Ü2-07102 | 15 | Motor koruma şalteri | Motor koruma şalteri | Döner seçici anahtar |
| 8 | [112](http://localhost:8080/projects/1/data?task=112) · 073 Ü2-09010 | 7 | Güç kaynağı | Güç kaynağı | Başka bir kutu |
| 9 | [138](http://localhost:8080/projects/1/data?task=138) · 104 Ü2-12006 | 12 | Emniyet rölesi | Emniyet rölesi | Başka modül |
| 10 | [20](http://localhost:8080/projects/1/data?task=20) · 122 Ü2-16003 | 2 | Kaçak akım şalteri | Kaçak akım şalteri | Otomat / başka modül |
| 11–13 | [29](http://localhost:8080/projects/1/data?task=29) · 179 U3-09027 | 8, 9, 10 | Kontaktör | Kontaktör | Motor koruma şalteri |
| 14 | [227](http://localhost:8080/projects/1/data?task=227) · 209 U3-07051 | 2 | Sürücü | Sürücü | Yumuşak yolverici |
| 15 | [43](http://localhost:8080/projects/1/data?task=43) · 269 U4-07019 | 3 | PLC | PLC | Güç kaynağı |
| 16 | [298](http://localhost:8080/projects/1/data?task=298) · 293 OCT-07025 | 12 | PLC | PLC / kontrol ünitesi | HMI (operatör paneli) arkası |
| 17 | [304](http://localhost:8080/projects/1/data?task=304) · 300 OCT-07017 | 1 | Sürücü | Sürücü | Başka güç ünitesi (doğrultucu vb.) |

**Neden sadece bunlar?** "DOĞRULANMADI" yazan 1.250 kutunun çoğunda cihazın ne olduğu belli. Onları sadece fotoğraf karanlık ya da bulanık olduğu için, ya da kenarları tam oturmadığı için böyle işaretledim. Eğitimde bu tür küçük hatalar tolere edilir. Bu 17 kutuda ise cihazın türünden emin değilim; yanlış sınıf modele yanlış şey öğretir.

**01.12.2026 — kullanıcı yanıtı:** 1 ve 2 kompakt şalter olarak onaylandı. 3 numaralı kutu silindi, bara kutusu korundu. Kalan 14 kutu `uncertain` olarak kalıyor ve eğitimde grileştirilecek. Bu sınıf çiftlerinin ayrımı açık veri setleriyle güçlendirilecek.
