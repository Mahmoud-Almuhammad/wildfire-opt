# Literatür taraması ve yenilik kontrolü (Aşama 0)

- **Proje:** Orman yangını müdahale kaynaklarının (helikopter üssü, arazöz bekleme noktası, gözetleme kulesi) çok amaçlı yerleşimi; GA, PSO ve NSGA-II karşılaştırması
- **Tarama tarihi:** 11 Kasım 2026
- **Durum:** Taslak. Katkı cümlesi ve hedef dergi ekip onayı bekliyor (bkz. §5, §6). Kaynakça Zotero'ya aktarılınca `paper/references.bib` üretilecek.

---

## 1. Yöntem

**Sorgular (yol haritası Aşama 0):**

- İngilizce: `wildfire suppression resource location optimization`, `helibase location wildfire`, `fire lookout tower location optimization`, `wildfire NSGA-II facility location`, `forest fire metaheuristic resource allocation`
- Türkçe: `orman yangını kaynak yerleşimi optimizasyon`, `orman yangını helikopter üssü konum`, `yangın gözetleme kulesi yer seçimi`
- Ek sorgular: `orman yangını arazöz konumlandırma`, `orman yangını genetik algoritma konum`, `forest fire Turkey metaheuristic facility location`, `NASA FIRMS ... location optimization`, `forest fire station location GA PSO comparison`

**Kaynaklar:** Crossref API (anahtar kelime ve DOI sorgusu), Semantic Scholar API (ileri atıf), Crossref referans listeleri (geri atıf), web araması (DergiPark, YÖK Açık Bilim, üniversite AVESİS/açık arşivleri, yayıncı sayfaları, RePEc/IDEAS).

**Atıf takibi (öneri kaynakları [1]–[4]):**

| Kaynak | İleri atıf (Semantic Scholar) | Geri atıf (Crossref) | Öne çıkan bulgular |
|---|---|---|---|
| [1] Mendes ve Alvelos (2023) | 28 atıf | 55 kaynak | Türkiye'den 4 atıf (Tezcan ve Eren, 2025–2026); Avcı vd. (2024) de [1]'e atıf yapıyor (RePEc kaydı) |
| [2] Matos vd. (2023) | 1 atıf | 20 kaynak | Aynı grubun DE (2024) ve metasezgisel karşılaştırma (2024) bildirileri |
| [3] Maraş vd. (2023) | 7 atıf | 32 kaynak | Şişman vd. (2026, su rezervuarı yer seçimi, Türkiye) |
| [4] Heyns vd. (2019) | 23 atıf | 37 kaynak | Heyns vd. (2021, ITOR), Bao vd. (2015), Sakellariou vd. (2022) |

**Sınırlılıklar (ekip tamamlamalı):**

- **Scopus ve Web of Science bu oturumda doğrudan sorgulanamadı** (kurumsal erişim gerekiyor). Kişi 3, aynı sorguları üniversite erişimiyle bu iki veri tabanında tekrarlamalı ve yeni kayıt çıkarsa tabloya eklemeli.
- Google Scholar doğrudan sorgulanamadı. Onun yerine Crossref, Semantic Scholar ve genel web araması kullanıldı.
- DergiPark ve TR Dizin taraması web araması üzerinden yapıldı. Türkçe bildiri ve tezler eksik kalmış olabilir.
- Bazı makalelerin yalnızca özetine ulaşıldı. Tabloda "özetten doğrulanamadı" yazan hücreler tam metinden kontrol edilmeli.

---

## 2. Karşılaştırma tablosu (25 çalışma)

**Kaynak türü kısaltmaları:** H = helikopter / hava aracı üssü · A = arazöz / kara ekibi / araç · K = gözetleme kulesi / kamera · D = diğer (su kaynağı, drone, balon vb.)

### 2a. Türkiye çalışmaları

| # | Yazar / yıl | Problem | Kaynak türü | Amaçlar | Yöntem | Veri | Bölge | Doğrulama | DOI / sayfa |
|---|---|---|---|---|---|---|---|---|---|
| T1 | Maraş, Dönmez, Emecen (2023) | Helikopter pisti ve su kaynağı yerleşimi (küme kapsama) | H, D | En az pist sayısıyla tüm bölgeyi belirli ilk müdahale süresinde kapsama; süre–pist sayısı ödünleşimi | İki çok amaçlı programlama modeli, ε-kısıt; CBS (ArcGIS) | 2×2 km grid; orman yoğunluğu ağırlık; yol, yerleşim, eğim, sulak alan, rakım katmanları | Muğla–Milas | Farklı müdahale süresi senaryoları; mevcut pist/havalimanı dikkate alınmış | [10.3390/aerospace10030305](https://doi.org/10.3390/aerospace10030305) |
| T2 | Ercan, Özdilim, Avcı (2023) | İlk müdahale ekiplerinin yerleşimi | A | En az ekip sayısıyla hedef sürede tüm alanlara ulaşım; ikincil: mevcut yerleri koruma / çoklu kapsamayı artırma | İki küme kapsama modeli (tamsayılı programlama) | Mevcut ilk müdahale ekibi konumları, orman bölgeleri, hedef ilk müdahale süresi | İzmir–Aliağa | Mevcut düzenle kıyas; 2023 hedef süresi için 2 yeni ekip ihtiyacı bulunmuş | [10.53516/ajfr.1259506](https://doi.org/10.53516/ajfr.1259506) |
| T3 | Avcı, Avcı, Battarra, Erdoğan (2024) | Birden çok kaynak türü ve bunların operasyonel özellikleriyle yangın söndürme problemi | Çok tipli (türler özetten doğrulanamadı) | Özetten doğrulanamadı | İki tamsayılı programlama formülasyonu; kombinatoryal Benders kesileri | Rastgele üretilmiş örnekler + vaka verisi | Muğla–Yatağan | Formülasyonların hesaplama performansı karşılaştırması | [10.1016/j.ejor.2024.03.005](https://doi.org/10.1016/j.ejor.2024.03.005) |
| T4 | Tezcan ve Eren (2025a) | Söndürme ekipmanlarının yangın bölgelerine atanması | Ekipman (tür özette belirtilmemiş) | Toplam ulaşım süresini en aza indirme | 0-1 tamsayılı programlama; CPLEX | 8 yangın bölgesi, 20 ekipman | Balıkesir | Tek senaryo çözümü (68 dk toplam ulaşım) | [10.32328/turkjforsci.1648979](https://doi.org/10.32328/turkjforsci.1648979) |
| T5 | Tezcan ve Eren (2025b) | Senaryo tabanlı ekipman planlaması ve tahsisi | A, H | Toplam ulaşım süresini en aza indirme (yayılma hızı, öncelik, kapasite kısıtlarıyla) | Tamsayılı doğrusal programlama | 99 ilk müdahale aracı, 54 kara aracı, 18 su ikmal aracı, 2 helikopter; gerçek veri | Balıkesir–Edremit | 4 yangın senaryosu | [10.1080/21580103.2025.2513511](https://doi.org/10.1080/21580103.2025.2513511) |
| T6 | Tezcan ve Eren (2025c) | Risk analizi + ekipman tahsisi | Ekipman (tür özette belirtilmemiş) | Ulaşım süresi (yayılma hızı, öncelik, müdahale süresiyle) | Küresel bulanık AHP ve TOPSIS + tamsayılı doğrusal programlama | 4 ana, 14 alt kriter; ilçe sıralaması | Muğla–Datça | Özetten doğrulanamadı | [10.1007/s10669-025-10029-y](https://doi.org/10.1007/s10669-025-10029-y) |
| T7 | Eren ve Tezcan (2026) | Hızlı müdahale için kaynak tahsisi | Ekipman (3 senaryoda 28, 6 senaryoda 46 adet; tür özette belirtilmemiş) | Riske ve yayılma potansiyeline göre tahsis | Tamsayılı programlama; CPLEX | Geçmiş yangın verisinden 3 ve 6 yangınlı senaryolar | Balıkesir–Kepsut | Senaryo karşılaştırması | [10.65206/pajes.30232](https://doi.org/10.65206/pajes.30232) |
| T8 | Tezcan ve Eren (2026) | Kaynak tahsisi | Ekipman (tür özette belirtilmemiş) | Sınırlı kaynağın dengeli tahsisi | Hedef programlama; CPLEX | Geçmiş yangın verisinden 11 riskli bölge | Antalya–Kaş | Özetten doğrulanamadı | [10.32328/turkjforsci.1795206](https://doi.org/10.32328/turkjforsci.1795206) |
| T9 | Karakoç, Epsileli, Bul, Görpe, Şahin (2026) | Yayılım simülasyonundan türetilen talep noktalarına söndürme kaynağı tahsisi | Genel (tür belirtilmemiş); su kaynağı mesafesi dahil | Müdahale süresi, işletme maliyeti ve kapsanmayan yangın hasarını birlikte azaltma | Hücresel otomata + XGBoost (yayılım); kapasite kısıtlı çok amaçlı kapsama; **NSGA-II** | 2021 Manavgat yangını; veri kaynağı özette adlandırılmamış | Antalya–Manavgat | Simülasyon, gerçek yanan alanla kıyaslanmış; özette algoritma karşılaştırması yok | DOI yok. Kongre tam metin bildirisi (9. Uluslararası Kapadokya Bilimsel Araştırmalar Kongresi, s. 803–817). [AVESİS kaydı](https://avesis.erciyes.edu.tr/yayin/4a593aa7-3806-4018-84d1-10ebaf605d3f/yangin-yayilim-simulasyonu-ve-nsga-ii-tabanli-sondurme-kaynak-optimizasyonu-manavgat-vaka-calismasi) |
| T10 | Akay ve Bilici (2022) | Mevcut yangın helikopteri platformlarının değerlendirilmesi | H | Kritik müdahale süresinde erişilen alan oranı | CBS yakınlık analizi (optimizasyon yok) | OGM platform konumları, orman/yangın hassasiyet sınıfları | Bursa OBM | Erişim oranları (bölgenin ≈%86'sı) | [10.57165/artgrid.1201452](https://doi.org/10.57165/artgrid.1201452) |
| T11 | Küçük, Topaloğlu, Altunel, Çetin (2017) | Mevcut ve önerilen gözetleme kulelerinin görünürlük analizi | K | Görünür orman alanını artırma | CBS görünürlük (viewshed) analizi | DEM, mevcut kule konumları | Sinop–Boyabat | Mevcut ve önerilen kulelerin görünürlük oranlarının kıyası | [10.1007/s10661-017-6008-1](https://doi.org/10.1007/s10661-017-6008-1) |
| T12 | Coşgun, Coşkun, Toprak, Yıldız (2023) | 49 kulenin etkinlik değerlendirmesi ve en zayıf 6 kule için yer uygunluğu | K | Alan ve orman görünürlüğü; kayıtlı yangınların görülmesi | ArcGIS viewshed + Best–Worst yöntemi; duman yüksekliği senaryoları (0 / 100 m) | 2008–2021 arasında kulelerce kaydedilen 2504 yangın | Antalya OBM | Gerçek yangın kayıtlarının görünürlüğüyle kontrol | [10.3390/fire6080305](https://doi.org/10.3390/fire6080305) |

### 2b. Uluslararası çalışmalar

| # | Yazar / yıl | Problem | Kaynak türü | Amaçlar | Yöntem | Veri | Bölge | Doğrulama | DOI / sayfa |
|---|---|---|---|---|---|---|---|---|---|
| U1 | Mendes ve Alvelos (2023) [öneri 1] | Ateşleme noktası verilen gridde söndürme kaynaklarının hangi düğümlere yerleştirileceği | Genel kaynak | Yanan alanı ve kullanılan kaynak sayısını azaltma | Iterated local search; literatürdeki MIP ile doğrulama | 6×6–30×30 grid ağları, 64 problem (sentetik) | Sentetik | Bilinen 41 optimumun 40'ına ulaşılmış | [10.1016/j.ejor.2022.04.037](https://doi.org/10.1016/j.ejor.2022.04.037) |
| U2 | Mendes ve Alvelos (2025; çevrimiçi 2024) | U1'in sağlam (robust) genişlemesi: kaynak ihtiyacı belirsiz | Genel kaynak | En kötü durumda yanan alan | Deterministik ve robust matematiksel model + robust tabu arama | Sentetik/haritalanmış peyzaj (özetten) | Sentetik | Model–sezgisel kıyası (özetten doğrulanamadı) | [10.1111/itor.13524](https://doi.org/10.1111/itor.13524) |
| U3 | Matos, Rocha, Costa, Alvelos (2023) [öneri 2] | Kaynak sevki (7 kaynak, 20 ateşleme) | Genel kaynak | Toplam yanan alanı azaltma | Uyarlanmış GA (Python); operatörlerin istatistiksel karşılaştırması | 20 ateşleme noktası (veri ayrıntısı özetten doğrulanamadı) | Portekiz (vaka ayrıntısı doğrulanmadı) | GA operatörleri arası karşılaştırma | [10.1007/978-3-031-37108-0_28](https://doi.org/10.1007/978-3-031-37108-0_28) |
| U4 | Heyns, du Plessis, Kosch, Hough (2019) [öneri 4] | Kamera kulesi yer seçimi | K | Duman görünürlüğünü en çoklama (maximal cover) | Metasezgiseller (anahtar kelimelerde NSGA-II) | DEM, aday kule noktaları | Güney Afrika–Nelspruit | Mevcut ForestWatch sistemiyle kıyas; daha iyi kapsama | [10.1071/WF18196](https://doi.org/10.1071/WF18196) |
| U5 | Heyns, du Plessis, Curtin, Kosch, Hough (2021; çevrimiçi 2020) | Kule yer seçimi karar desteği (tek-saha ve sistem düzeyi) | K | Sistem görünürlüğü | Yeni tek-saha ve sistem düzeyi yer seçimi çerçeveleri | Uzman önerileri, DEM | Güney Afrika–Mpumalanga | Önerilen 13 sahadan 6'sı için alternatif seçilmiş (uygulamada kullanım) | [10.1111/itor.12928](https://doi.org/10.1111/itor.12928) |
| U6 | Bao, Xiao, Lai, Zhang, Kim (2015) | Gözetleme kulesi yer seçimi | K (çok tipli kamera) | Maliyet–kapsama (tam kapsama, sabit sayıda en çok kapsama, en az maliyetle kapsama) | LSCP ve MCLP tabanlı üç model + görünürlük analizi | DEM, aday kuleler | Özetten doğrulanamadı | İki amaçlı Pareto cephesi (ayrık, dışbükey olmayan) | [10.1016/j.firesaf.2014.11.016](https://doi.org/10.1016/j.firesaf.2014.11.016) |
| U7 | Sakellariou, Sfoungaris, Christopoulou (2022) | Gözetleme kulesi yer seçimi | K | Ortak görünür alanı artırma, kule sayısını ve örtüşmeyi azaltma | AHP uygunluk + simüle yanma olasılığı + kesin programlama | 654 aday konum, ≈151.900 ha orman | Yunanistan–Halkidiki | Alternatif yerleşim seçenekleri (ör. 16 kule ≈%71 kapsama) | [10.1007/s13753-022-00433-2](https://doi.org/10.1007/s13753-022-00433-2) |
| U8 | Haight ve Fried (2007) | Arazözlerin istasyonlara konuşlandırılması (standart müdahale) | A | Konuşlandırılan kaynak sayısı ve standart müdahale alamayan beklenen yangın sayısı (iki amaç) | Senaryo tabanlı standart müdahale modeli (MCLP genişlemesi) | Yangın senaryoları; 15 istasyon, en çok 22 arazöz | ABD–Orta Kaliforniya | Senaryo tabanlı değerlendirme | [10.3138/infor.45.1.31](https://doi.org/10.3138/infor.45.1.31) |
| U9 | Lee, Fried, Albers, Haight (2013) | İlk müdahale kaynaklarının konuşlandırılması | A | Standart müdahale alamayan beklenen yangın sayısını azaltma (bütçe ve istasyon kapasitesi kısıtlı) | Senaryo tabanlı optimizasyon + stokastik simülasyon (CFES) | 3 planlama birimi | ABD–Kaliforniya | Mevcut konuşlanmayla ve simülasyonla kıyas | [10.1139/cjfr-2011-0433](https://doi.org/10.1139/cjfr-2011-0433) |
| U10 | Dimopoulou ve Giannikos (2001) | Söndürme araçlarının konuşlandırılması | A | Bölge sınıfına göre farklı süre eşikleriyle en çok kapsama | Maximal covering location model; CBS | Bölge hassasiyet sınıfları | Yunanistan–Parnitha (Atina) | Önceki çalışmayla kıyas | [10.1111/1475-3995.00330](https://doi.org/10.1111/1475-3995.00330) |
| U11 | Zeferino (2020) | Hava araçlarının üslere yerleşimi | H | İlk ve genişletilmiş müdahalede beklenen kapsamayı en çoklama | Optimizasyon modeli (kapsama tipi) | Yangın tehlike seviyeleri | Portekiz | İdarenin mevcut yerleşimiyle kıyas | [10.1007/s11069-020-03856-6](https://doi.org/10.1007/s11069-020-03856-6) |
| U12 | De la Fuente, Aguayo, Contreras-Bolton (2024) | Kule, balon ve drone ile entegre izleme sistemi tasarımı | K, D | Arazi kapsamasını en çoklama | Kompakt MILP + matsezgisel (location-or-routing) | Özetten doğrulanamadı | Özetten doğrulanamadı | Özetten doğrulanamadı | [10.1016/j.ejor.2023.08.008](https://doi.org/10.1016/j.ejor.2023.08.008) |
| U13 | Huang ve Zhao (2025) | Havacılık acil müdahale ağı yer seçimi ve konfigürasyonu | H | Verimlilik ve ekonomik amaçlar (çok amaçlı, iki aşamalı stokastik) | GA + **NSGA-II** + SAA hibrit | Uzaktan algılama tabanlı yangın olasılık modeli (ürün adı özette yok) | Çin–Hainan | Özetten doğrulanamadı | [10.1016/j.susoc.2025.04.001](https://doi.org/10.1016/j.susoc.2025.04.001) |

---

## 3. Ek kayıtlar (tabloya girmeyen ama metinde kullanılabilecek)

| Kayıt | Neden ilgili | DOI / sayfa |
|---|---|---|
| Tezcan ve Eren (2025), *Natural Hazards*, yangın kaynağı optimizasyonu sistematik derlemesi (WoS'tan 92 makale) | İlgili çalışmalar bölümü için çerçeve; derleme karar destek sistemleri, hedef / tamsayılı / karma tamsayılı / stokastik / dinamik programlama, araç rotalama ve simülasyon başlıklarıyla düzenlenmiş | [10.1007/s11069-025-07227-x](https://doi.org/10.1007/s11069-025-07227-x) |
| Minas, Hearne, Handmer (2012), yöneylem araştırması derlemesi | Klasik çerçeve kaynağı | [10.1071/WF10129](https://doi.org/10.1071/WF10129) |
| Matos vd. (2024), sevk probleminde metasezgisellerin karşılaştırması | Metasezgisel kıyas emsali. **Hangi algoritmaların ve hangi bütçeyle kıyaslandığı doğrulanamadı.** Tam metin kontrol edilmeli | [10.1007/978-3-031-65223-3_21](https://doi.org/10.1007/978-3-031-65223-3_21) |
| Delazeri ve Ritt (2026), *Wildfire Suppression: Complexity, Models, and Instances* (arXiv ön baskı) | Yöntemsel emsal: kesin, sezgisel ve metasezgisel yöntemleri hücre sayısına bağlı süre sınırı, 10 tekrar ve Skillings–Mack testiyle karşılaştırıyor; örnekler GitHub'da açık | [arXiv:2603.29865](https://arxiv.org/abs/2603.29865) (hakemli yayın yeri doğrulanmadı) |
| Yüksel (2026), Anamur kuleleri CBS değerlendirmesi | Türkiye kule çalışmalarının güncel örneği (8 kule, görünürlük) | [10.32328/turkjforsci.1863033](https://doi.org/10.32328/turkjforsci.1863033) |
| Şişman vd. (2026), yangın su rezervuarı yer seçimi | Türkiye; AHP–TOPSIS (optimizasyon modeli değil) | [10.52114/apjhad.1790897](https://doi.org/10.52114/apjhad.1790897) |
| Tezcan ve Eren (2026), Kastamonu, bulanık AHP/TOPSIS + hedef programlama | Aynı serinin iç bölge uygulaması | [10.17475/kastorman.1916859](https://doi.org/10.17475/kastorman.1916859) |
| Yaraş ve Onan (2025), Türkiye için FIRMS + ERA5 ile XGBoost risk tahmini | Türkiye'de FIRMS kullanımının emsali (yer seçimi değil, risk tahmini) | [10.70030/sjmakeu.1789925](https://doi.org/10.70030/sjmakeu.1789925) |
| Wang vd. (2025), izleme noktası ağı için GIS–MCDM + geliştirilmiş GA | Üç amaçlı (kapsama, yol mesafesi, maliyet) izleme noktası yerleşimi | [10.1371/journal.pone.0338090](https://doi.org/10.1371/journal.pone.0338090) |
| Zhou ve Erdoğan (2019), söndürme ve tahliye için mekânsal kaynak tahsisi | Mekânsal optimizasyon emsali | [10.1016/j.cie.2019.106101](https://doi.org/10.1016/j.cie.2019.106101) |
| Deb vd. (2002), NSGA-II | Yöntem kaynağı [öneri 5] | [10.1109/4235.996017](https://doi.org/10.1109/4235.996017) |

**İzlenecek, kaynak olarak kullanılamayan kayıtlar:**

- **TOBB ETÜ "ATLAS" karar destek sistemi** (YAEM 2026 ikincilik ödülü; Akdeniz pilotunda ekip istasyonu yerleşimi ve devriye rotası). Yalnızca haber kaynağı var, yayın veya DOI yok. Yayımlanırsa doğrudan rakip olur, takip edilmeli.
- **Okan Üniversitesi, "Dron istasyonları için yer belirleme ve bir uygulama"** (Antalya, bitki örtüsü yangınları, GA; arama sonucundaki özetten). Kayıt sayfası bot korumasıyla açılamadı. Künye doğrulanamadı, kullanılmadan önce kontrol edilmeli.

---

## 4. Yenilik kontrolü: "Türkiye verisiyle eşit bütçeli metasezgisel karşılaştırması yapılmamış" gözlemi

**Sonuç: Gözlem kısmen doğrulandı; ifade daraltılmalı.**

1. **"Türkiye'de metasezgisel kullanılmamış" denemez.** Karakoç vd. (2026, T9) Manavgat'ta NSGA-II ile söndürme kaynağı tahsisi yapıyor. Hakem bunu bulursa genel bir "ilk" iddiası çürür.
2. **Türkiye'deki yerleşim ve tahsis çalışmalarının geri kalanı kesin yöntem kullanıyor** (T1–T8: küme kapsama, ε-kısıt, 0-1 tamsayılı ve hedef programlama, Benders tabanlı formülasyonlar; çoğunda CPLEX) **ya da CBS görünürlük/erişilebilirlik analizi yapıyor** (T10–T12, bir optimizasyon algoritması yok).
3. **Birden fazla metasezgiseli eşit bütçeyle ve istatistiksel testlerle karşılaştıran bir Türkiye çalışması bulunamadı.** T9'un özetinde algoritma karşılaştırması yok (tam metin henüz kontrol edilmedi).
4. **Türkiye'deki yerleşim çalışmalarında FIRMS tabanlı bir risk gridine rastlanmadı.** Ağırlıklar orman yoğunluğu (T1), geçmiş OGM kayıtları (T4–T8) veya yayılım simülasyonundan (T9) geliyor. FIRMS Türkiye'de risk tahmini için kullanılmış (Yaraş ve Onan 2025).
5. **Helikopter, arazöz ve kuleyi tek modelde birlikte yerleştiren bir Türkiye çalışması bulunamadı.** T1 helikopter ve su kaynağını iki ayrı modelde ele alıyor; kule çalışmaları yalnızca kuleye bakıyor. Uluslararası literatürde çok tipli modeller var (U12 izleme için; T3 söndürme için), bu yüzden "çok tipli" tek başına özgün sayılmaz.

**Farkımız (tek cümle), en yakın iki çalışmaya göre:**

- **Karakoç vd. (2026) karşısında:** Karakoç vd. Manavgat'ta yayılım simülasyonundan türetilen talep noktalarına kaynak tahsisini yalnızca NSGA-II ile çözerken, bu çalışma helikopter üssü, arazöz noktası ve kulenin konumunu FIRMS tabanlı açık bir risk gridinde seçiyor ve GA, PSO ve NSGA-II'yi eşit değerlendirme bütçesi, istatistiksel testler ve örneklem dışı yıllarla karşılaştırıyor.
- **Maraş vd. (2023) karşısında:** Maraş vd. Milas'ta helikopter pisti ve su kaynağı yerleşimini orman yoğunluğu ağırlıklı kapsama modelleriyle ε-kısıt yöntemiyle kesin olarak çözerken, bu çalışma kule ve arazözü de aynı müdahale süresi amacına bağlıyor ve metasezgisellerin çözüm kalitesini ve kararlılığını eşit bütçede karşılaştırıyor.

> **Öneri:** Pilot bölge Muğla seçilirse, Milas (T1) ve Yatağan (T3) alt bölge olarak tanımlanabilir. Böylece T1'in kapsama sonuçlarıyla doğrudan kıyas mümkün olur; bu, hakeme karşı güçlü bir dış referanstır.

---

## 5. Boşluk cümlesi ve katkılar (ekip onayına)

**Boşluk cümlesi (TR):**
Türkiye'de orman yangını müdahale kaynaklarının yer seçimi çoğunlukla CBS tabanlı görünürlük/erişilebilirlik analizleriyle ya da tek bir kesin modelle (küme kapsama, ε-kısıt, 0-1 tamsayılı veya hedef programlama) ele alınmıştır. Taradığımız kaynaklarda, uydu tabanlı açık bir risk gridi üzerinde helikopter üssü, arazöz noktası ve gözetleme kulesini birlikte yerleştiren ve birden fazla metasezgiseli eşit değerlendirme bütçesi ve istatistiksel testlerle karşılaştıran bir çalışmaya rastlanmamıştır.

**Gap statement (EN):**
In Türkiye, the siting of wildfire response resources has mostly been addressed with GIS-based visibility or accessibility analyses, or with a single exact model (set covering, ε-constraint, 0-1 integer or goal programming). In the sources we reviewed, no study jointly sites helibases, fire-engine standby points and lookout towers on an open, satellite-based risk grid while comparing several metaheuristics under an equal evaluation budget with statistical tests.

**Katkılar (en fazla 3):**

1. **Bütünleşik model:** Helikopter üssü, arazöz noktası ve gözetleme kulesi tek bir risk ağırlıklı müdahale süresi amacında birleştiriliyor; kule kararları tespit gecikmesi (δᵢ) üzerinden amaca giriyor (yol haritası §2, madde 2).
2. **Açık ve sınanabilir veri hattı:** FIRMS VIIRS, CORINE, DEM ve OSM'den yeniden üretilebilen bir risk gridi kuruluyor; çözümler sonraki yılların yangın noktalarında örneklem dışı doğrulanıyor ve mevcut yerleşimle kıyaslanıyor.
3. **Adil karşılaştırma:** GA, PSO ve NSGA-II ortak random-key kodlama ve eşit değerlendirme bütçesiyle, rastgele ve açgözlü referanslara karşı, çoklu problem örneğinde Mann–Whitney U, Holm düzeltmesi, A₁₂ ve Friedman–Nemenyi testleriyle karşılaştırılıyor; kod ve işlenmiş veri açık paylaşılıyor.

> **Dikkat:** Katkı 3'teki istatistiksel testler yol haritası §2 madde 4'e göre yazıldı (öneri metnindeki Wilcoxon işaretli sıra testi yerine). Bu, öneriden sapma (★) sayıldığı için hocaya bildirilmeli.

---

## 6. Hedef yayın yeri adayları

Bilgiler 11 Kasım 2026'da derginin kendi sayfasından kontrol edildi. Değerlendirme süreleri doğrulanmadı.

| Aday | Kapsam uyumu | Dil | Ücret | Emsal | Not |
|---|---|---|---|---|---|
| **Turkish Journal of Forest Science (TJFS)**, KSÜ Orman Fakültesi, DergiPark | Derginin konu listesinde (DergiPark sayı sayfası) "Forest fire" ve "Forest RS, GIS, and modeling" var | Şu an İngilizce ve Türkçe; **1 Ocak 2027'den itibaren yalnızca İngilizce** yayın | Ücret yok (gönderim, işlem, yayın) | Tezcan ve Eren (2025a, 2026), Yüksel (2026) | Ücretsiz ve emsali bol. Metasezgisel karşılaştırmanın derinliği orman bilimi hakemlerince ikincil görülebilir. Türkçe yazılırsa 2027 kuralının gönderime mi yayına mı uygulandığı dergiye sorulmalı |
| **Pamukkale Üniversitesi Mühendislik Bilimleri Dergisi (PAJES)** | Disiplinler arası mühendislik; endüstri mühendisliği çalışmaları yayımlıyor | Araştırma makalesi Türkçe veya İngilizce (≤8000 kelime) | **Doğrulanmadı.** DOAJ kaydı ücret olmadığını söylüyor; derginin kendi ücret sayfası açılamadı | Eren ve Tezcan (2026, Kepsut) | Yöneylem araştırması ağırlıklı makaleye uygun. Göndermeden önce ücret politikası dergiden teyit edilmeli |
| **Fire** (MDPI) | Yangın bilimi, politika ve yönetimi; yangın riski yönetimi özel sayıları var | İngilizce | Tam açık erişim; **APC 2400 CHF** (MDPI özel sayı sayfasında belirtiliyor) | Coşgun vd. (2023, Antalya kuleleri); Jeon vd. (2026, helikopter sevki) | Uluslararası görünürlük ve hızlı süreç; ücret yüksek. Atatürk Üniversitesi'nin APC desteği ya da MDPI anlaşması kontrol edilmeli |

**Alternatifler:**

- *International Journal of Wildland Fire* (CSIRO): Kapsam güçlü (U4 burada yayımlandı). 1 Ocak 2024'ten beri tam açık erişim ve APC uyguluyor; muafiyet ve Read & Publish seçenekleri var.
- *Natural Hazards* (Springer): Hibrit model. Kurumsal açık erişim anlaşması derginin "funding eligibility" sayfasından kurum seçilerek kontrol edilebilir.

**Öneri (karar ekibin):** Ders raporu sonrası makaleyi İngilizce yazmak. Fon bulunursa birinci tercih *Fire*, bulunmazsa *TJFS* (İngilizce, ücretsiz). Kesin karar `docs/decisions.md`'ye yazılacak.

---

## 7. Öneri metnindeki kaynakçada düzeltilecekler

| Öneri no | Sorun | Doğru künye |
|---|---|---|
| [1] | DOI eksik | Mendes, A. B. ve Alvelos, F. P. (2023). *European Journal of Operational Research*, 304(3), 887–900. https://doi.org/10.1016/j.ejor.2022.04.037 |
| [2] | "ve ark." yerine yazarlar ve DOI | Matos, M. A., Rocha, A. M. A. C., Costa, L. A. ve Alvelos, F. (2023). ICCSA 2023 Workshops, LNCS, 437–453. https://doi.org/10.1007/978-3-031-37108-0_28 |
| [4] | Cilt, sayı, sayfa ve DOI eksik | Heyns, A., du Plessis, W., Kosch, M. ve Hough, G. (2019). *International Journal of Wildland Fire*, 28(9), 651–665. https://doi.org/10.1071/WF18196 |
| [3], [5] | Doğru | — |

---

## 8. Açık uçlar (Kişi 3)

- [ ] Scopus ve WoS'ta sorguları tekrarla; yeni kayıt varsa tabloya ekle.
- [ ] Karakoç vd. (2026) tam metnini edin: algoritma karşılaştırması, veri kaynağı (FIRMS mi?) ve kaynak türleri.
- [ ] Matos vd. (2024) tam metni: hangi metasezgiseller, hangi bütçe.
- [ ] U2, U6, U12 ve U13'te "özetten doğrulanamadı" hücrelerini tam metinden doldur.
- [ ] Tüm kayıtları Zotero'ya DOI ile aktar → `paper/references.bib`.
- [ ] Katkı cümlesini ve hedef dergiyi ekipçe onayla → `docs/decisions.md`.

---

## 9. İnceleme eklemeleri (14 Aralık 2026)

Bu bölüm dış incelemede (Nurseli, Claude ile; `docs/review.md`) eklendi. Yukarıdaki tablolara dokunulmadı. "DOI doğrulanmadı" yazan kayıtlar Zotero'ya aktarılırken doi.org üzerinden kontrol edilmeli.

### 9.1 Katkı iddialarını doğrudan etkileyen kayıtlar

- **Huang ve Zhao (2025), U13.** Tablodaki "uzaktan algılama tabanlı yangın olasılık modeli" MODIS aktif yangın noktalarına dayanıyor; havacılık istasyonu yeri ve helikopter tipi NSGA-II + SAA ile seçiliyor (Hainan). Bu yüzden 2. katkı "uydu yangın verisiyle talep ağırlığı" üzerine kurulamaz. Yeni olan, VIIRS tabanlı talep ile sonraki yılların (2022–2025) olaylarında mevcut yerleşime karşı yapılan zamansal sınama. Metinde Huang ve Zhao ile açıkça karşılaştırılmalı. [10.1016/j.susoc.2025.04.001](https://doi.org/10.1016/j.susoc.2025.04.001)
- **Maraş, Dönmez, Emecen (2023), Milas.** Çözümleri 2021 yangınlarıyla sınayan, aynı ildeki en yakın emsal. 2. katkı bu çalışmaya göre konumlandırılmalı. [10.3390/aerospace10030305](https://doi.org/10.3390/aerospace10030305)
- **Avcı vd. (2024), EJOR, Yatağan.** Sezon öncesi yerleşim değil, operasyonel söndürme modeli (çok türlü kaynak, IP ve Benders). "Yerleşim" başlığı altında değil, bu farkla anılmalı. [10.1016/j.ejor.2024.03.005](https://doi.org/10.1016/j.ejor.2024.03.005)
- **De la Fuente vd. (2024).** Kule, balon ve drone ile bütünleşik tespit ağı; söndürme kaynakları karar değişkeni değil. 1. katkının ("kuleler söndürme üsleriyle tek amaçta") sınırını çizmek için gerekli. Tarihsel emsal olarak Harnden vd. (1972/73) bu makale üzerinden ikincil atıfla anılabilir. [10.1016/j.ejor.2023.08.008](https://doi.org/10.1016/j.ejor.2023.08.008)

### 9.2 Eklenmesi önerilen kayıtlar

| Ne için | Kayıt | Künye / bağlantı |
|---|---|---|
| Muğla'da kule ağı (Köyceğiz) | Akay vd. (2020), "Evaluation of fire lookout towers using GIS-based spatial visibility and suitability analyzes", *Šumarski list* 144(5–6) (yazar listesi DOI kaydından alınmalı) | [10.31298/sl.144.5-6.5](https://doi.org/10.31298/sl.144.5-6.5) |
| Muğla'da ekipman planlaması (13 ilçe) | Tezcan ve Eren (2025c), *Environment Systems and Decisions* (T6 zaten tabloda; Giriş'te Muğla emsali olarak anılmalı) | [10.1007/s10669-025-10029-y](https://doi.org/10.1007/s10669-025-10029-y) |
| Türkiye'de tespit ve müdahaleyi birlikte ele alan betimsel çalışma | Alkiş ve Eker (2025), İzmir OBM, kule görüş alanları ve araç hizmet alanları | [10.17475/kastorman.1845376](https://doi.org/10.17475/kastorman.1845376) |
| Yerleşimi sonraki/gerçek konumlarla kıyaslama | Sköld Gustafsson vd. (2024), ISCRAM, FWI ağırlıklı p-medyan, İsveç | [ISCRAM bildirisi](https://ojs.iscram.org/index.php/Proceedings/article/download/81/65/567) |
| VIIRS'in Türkiye'de kaçırdığı yangınlar | Coşkuner (2022), *iForest* 15:85–94: VIIRS S-NPP, OGM kayıtlarındaki 1 ha altı yangınların %1,3'ünü, 10 ha üstünün %25,6'sını tespit ediyor | [10.3832/ifor3754-015](https://doi.org/10.3832/ifor3754-015) |
| KDE bant genişliği, Muğla emsali | Kuter, Usul, Kuter (2011), *Ecological Modelling* 222(17):3033–3040 (Mumcular) | DOI doğrulanmadı; [EconPapers](https://econpapers.repec.org/RePEc:eee:ecomod:v:222:y:2011:i:17:p:3033-3040) |
| p-medyan için takas yerel araması | Teitz ve Bart (1968), *Operations Research* 16(5):955–961 | 10.1287/opre.16.5.955 (DOI doğrulanmadı) |
| Hızlı takas uygulaması | Resende ve Werneck (2007), *Annals of OR* 150(1) | [10.1007/s10479-006-0154-0](https://doi.org/10.1007/s10479-006-0154-0) |
| VNS, p-medyan | Hansen ve Mladenović (1997), *Location Science* 5(4):207–226 | [10.1016/S0966-8349(98)00030-8](https://doi.org/10.1016/S0966-8349(98)00030-8) |
| Büyük p-medyan örneklerinin kesin çözümü | Avella, Sassano, Vasil'ev (2007), *Mathematical Programming* 109(1) | [10.1007/s10107-005-0700-6](https://doi.org/10.1007/s10107-005-0700-6) |
| p-medyan + kapsama, ε-kısıt ile tam cephe | Sáez-Aguado ve Trandafir (2018), *Math. Methods Oper. Res.* 87(2) | [10.1007/s00186-017-0618-9](https://doi.org/10.1007/s00186-017-0618-9) |
| Kıyaslama ilkeleri, ayar adaleti | Bartz-Beielstein vd. (2020), "Benchmarking in Optimization: Best Practice and Open Issues" | [arXiv:2007.03488](https://arxiv.org/abs/2007.03488) |
| Ortalama sıra tabanlı post hoc testlerin sınırı | Benavoli, Corani, Mangili (2016), *JMLR* 17 | [JMLR](https://www.jmlr.org/papers/v17/benavoli16a.html) |
| Amaç fazlalığı korelasyonla değil çatışmayla tanımlanır | Brockhoff ve Zitzler (2009), *Evolutionary Computation* 17(2):135–166 | 10.1162/evco.2009.17.2.135 (DOI doğrulanmadı) |

### 9.3 Düzeltmeler

- **"OGM yangın envanteri" (Zenodo 10.5281/zenodo.21887740), decisions.md 2026-12-04.** Bu kayıt OGM'nin değil, OGM idari kayıtlarından Bikem Ekberzade'nin (İTÜ) derlediği bir envanter. Sürüm 1 kullanımdan kaldırılmış; güncel sürüm [10.5281/zenodo.24392216](https://doi.org/10.5281/zenodo.24392216). Dosyalar 31 Mayıs 2027'ye kadar ambargolu. Eşlik eden ön baskı: ESSD, essd-2026-701. Koordinatların bir kısmı VIIRS ile düzeltildiği için FIRMS tabanlı modeli bu envanterle doğrulamak kısmen döngüsel olur.
- **İlk müdahale hedefi.** Belgelenmiş OGM hedefi 10 dakika (OGM Genel Müdürü, [TÜBA Bilim ve Düşün, bölüm 17](https://www.tuba.gov.tr/files/yayinlar/bilim-ve-dusun/TUBA-978-605-2249-79-6_ch17.pdf)). "15. dakikada müdahale" ifadesi için bulunan kaynak eski bir basın haberi ve bir başarı rakamı olarak geçiyor, hedef olarak değil. `configs/scenarios.yaml` içindeki T = 15 dk modelin planlama eşiği olarak yazılmalı.
- **"Kuleden 2 dk tespit".** Bulunan açıklamalar İHA, kamera ve kulelerden oluşan sistemin bütünü için. Modelde varsayım olarak yazılmalı.
- **"OGM Yangın Eylem Planı 2008".** Çevrimiçi bir kopyası bulunamadı. Yeni dayanak: Orman Yangınlarıyla Mücadele Çalışmaları Hakkında Yönetmelik, Resmî Gazete 5 Eylül 2026, sayı 33361 (yönetmelik sayısal bir müdahale süresi koymuyor). 285 sayılı Tebliğ: "Orman Yangınlarının Önlenmesi ve Söndürülmesinde Uygulama Esasları", 07.08.2001, Resmî Gazete'de yayımlanmamış.

---

## Kaynaklar (DOI'siz kayıtlar ve dergi sayfaları)

- [Karakoç vd. (2026), Erciyes Üniversitesi AVESİS kaydı](https://avesis.erciyes.edu.tr/yayin/4a593aa7-3806-4018-84d1-10ebaf605d3f/yangin-yayilim-simulasyonu-ve-nsga-ii-tabanli-sondurme-kaynak-optimizasyonu-manavgat-vaka-calismasi)
- [Delazeri ve Ritt (2026), arXiv:2603.29865](https://arxiv.org/abs/2603.29865)
- [TJFS – Aim & Scope](https://dergipark.org.tr/en/pub/turkjforsci/aim-and-scope)
- [TJFS – Price Policy](https://dergipark.org.tr/en/pub/turkjforsci/price-policy)
- [PAJES – About Journal](https://pajes.pau.edu.tr/en/about-journal)
- [PAJES – Writing Rules](https://dergipark.org.tr/en/pub/pajes/writing-rules)
- [PAJES – DOAJ kaydı](https://doaj.org/toc/2147-5881)
- [Fire (MDPI) – özel sayı sayfası (APC bilgisi)](https://www.mdpi.com/journal/fire/special_issues/r7028043oa)
- [IJWF – Open Access](https://publish.csiro.au/wf/forauthors/OpenAccess)
- [Natural Hazards – Funding eligibility](https://link.springer.com/journal/11069/funding-eligibility)
- [DHA haberi, TOBB ETÜ ATLAS projesi (18 Ağustos 2026)](https://www.dha.com.tr/foto-galeri/universite-ogrencilerinden-orman-yanginlarina-mudahale-suresini-kisaltacak-proje-2929127)
