**Orman Yangınlarında Müdahale Kaynaklarının Çok Amaçlı Yerleşimi ve Atanması**

*Risk ağırlıklı müdahale süresi ve yanan alan hedefleriyle GA, PSO ve NSGA-II karşılaştırması*

# 1 \| Özet, amaç ve araştırma sorusu
dfffffrfff
Çalışma, orman yangınlarına ilk müdahalede kullanılan kaynakların (helikopter üssü, arazöz bekleme noktası ve gözetleme kulesi) Türkiye'de bir pilot bölgede **nereye konumlandırılacağını** ve riskli bölgelerin hangi kaynağa **atanacağını** metasezgisel yöntemlerle bulmayı amaçlar. Yangın riski, NASA FIRMS uydu yangın noktalarının geçmiş yoğunluğu ile eğim ve bitki örtüsü katmanlarından üretilen bir grid üzerinde tanımlanır. Hedefler, risk ağırlıklı ortalama müdahale süresini ve yanan alanı temsil eden bir göstergeyi birlikte azaltmaktır.

**Araştırma sorusu:** Aynı fonksiyon değerlendirme bütçesinde Genetik Algoritma (GA), Parçacık Sürü Optimizasyonu (PSO) ve NSGA-II, risk ağırlıklı müdahale süresi ve yanan alan hedeflerinde hangi kalitede ve ne kadar kararlı çözümler üretmektedir?

**Anahtar kelimeler:** orman yangını, tesis yerleşimi, çok amaçlı optimizasyon, GA, PSO, NSGA-II, NASA FIRMS.

# 2 \| Giriş ve ilgili çalışmalar

Yangın söndürme kaynaklarının yerleşimi literatürde incelenmiştir. Mendes ve Alvelos, yanan alanı azaltmak üzere kaynak yerleşimi için bir iterated local search metasezgiseli önermiştir \[1\]. Matos ve arkadaşları, orman yangınıyla mücadelede kaynak sevkini genetik algoritmayla ele almıştır \[2\]. Maraş, Dönmez ve Emecen, Muğla'nın Milas ilçesinde helikopter üssü ve su kaynağı konumlarını GIS destekli çok amaçlı programlamayla belirlemiştir \[3\]. Gözetleme kulesi yerleşiminde Heyns ve arkadaşları metasezgisel ve NSGA-II tabanlı yaklaşımlar kullanmıştır \[4\].

Bu öneri yeni bir model icat etme iddiası taşımaz. Katkı, Türkiye'ye ait uydu tabanlı bir yangın risk gridi üzerinde birden fazla metasezgiselin eşit bütçeyle ve istatistiksel testlerle karşılaştırılmasıdır. Taradığımız kaynaklarda bu karşılaştırmayı Türkiye verisiyle yapan bir çalışmaya rastlamadık; ancak bu bir ön gözlemdir ve proje başında DergiPark, Scopus ve Google Scholar'da sistematik tarama yapılarak doğrulanacaktır.

# 3 \| Problem tanımı ve matematiksel model

Pilot bölge, 1–2 km çözünürlüklü hücrelerden oluşan bir kümeye (i ∈ I) bölünür. Her hücreye bir risk ağırlığı w<sub>i</sub> atanır; bu ağırlık FIRMS yangın noktası yoğunluğu, eğim ve bitki örtüsü sınıfının normalize edilmiş bileşimidir. Aday konumlar kümesi J, kaynak türüne göre (helikopter üssü, arazöz noktası, kule) ayrılır ve her türün eligibility kuralı vardır (örneğin helikopter için eğim ve yol yakınlığı sınırı).

**Karar değişkenleri:** x<sub>j</sub> ∈ {0,1} (aday j seçildi mi) ve her hücre için en yakın seçili kaynağa atama. **Amaçlar:**

> f<sub>1</sub> = Σ<sub>i</sub> w<sub>i</sub> · t<sub>i</sub>(x) → min (risk ağırlıklı ortalama müdahale süresi)
>
> f<sub>2</sub> = Σ<sub>i</sub> w<sub>i</sub> · A(t<sub>i</sub>(x)) → min (yanan alan göstergesi; A(t), müdahale süresiyle artan basit bir yangın büyüme fonksiyonudur)

Burada t<sub>i</sub>, hücreye en yakın seçili kaynaktan ulaşım süresidir: helikopter için mesafe/hız, arazöz için yol ağı üzerinden eğimle düzeltilmiş süre. **Kısıtlar:** her kaynak türü için toplam sayı sınırı (K<sub>h</sub>, K<sub>a</sub>, K<sub>k</sub>), aday uygunluk kuralları ve kule için asgari görüş (viewshed) kapsama oranı. A(t) ve hız parametreleri sabitlenerek raporlanacak, duyarlılık analizi yapılacaktır. Model bilinçli olarak basit tutulmuştur; gerçek yangın yayılım simülasyonu kapsam dışıdır.

# 4 \| Yöntem ve açıkça tanımlanan özgün katkı

Çözüm, her kaynak türü için seçilen aday indekslerinden oluşan bir vektör olarak kodlanır; sayı sınırlarını bozan çözümler onarım adımıyla düzeltilir. Üç algoritma karşılaştırılır:

- **GA:** turnuva seçimi, indeks tabanlı çaprazlama ve mutasyon. f<sub>1</sub> ve f<sub>2</sub> ağırlıklı toplamla tek amaca indirgenir (birkaç ağırlık vektörüyle tekrarlanır).

- **PSO:** ikili/ayrık PSO; aynı ağırlıklı toplam amaç ve aynı onarım mekanizması.

- **NSGA-II:** baskın olmayan sıralama ve kalabalık mesafesiyle doğrudan Pareto cephesi \[5\].

Karşılaştırma eşit bütçeyle yapılır (örneğin her koşuda 10.000 fonksiyon değerlendirmesi), her algoritma 20 bağımsız koşuyla çalıştırılır. Referans yöntemler: rastgele arama ve açgözlü (greedy) seçim; mümkünse mevcut üs konumlarına göre hesaplanan durum. Tek amaçlı ve çok amaçlı çıktıları ortak bir ölçüte bağlamak için tüm koşulardan toplanan çözümler aynı hypervolume referansına göre değerlendirilir. Uygulama için mealpy ve pymoo kütüphaneleri kullanılacaktır.

# 5 \| Veri, deney tasarımı ve değerlendirme

Kullanılacak veri setleri ve kaynakları aşağıdadır.

<table>
<colgroup>
<col style="width: 18%" />
<col style="width: 45%" />
<col style="width: 36%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Veri</strong></th>
<th><strong>Kaynak / bağlantı</strong></th>
<th><strong>Kullanım ve not</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>Uydu yangın noktaları (birincil)</td>
<td><p><a href="https://firms.modaps.eosdis.nasa.gov/download/">https://firms.modaps.eosdis.nasa.gov/download/</a></p>
<p>NASA FIRMS Archive Download</p></td>
<td><p>Türkiye için seçilen yıl aralığında VIIRS (375 m) ve gerekirse MODIS yangın noktaları; CSV. Alanlar: enlem, boylam, tarih, parlaklık sıcaklığı, FRP, güven düzeyi, gündüz/gece.</p>
<p>Not: Bunlar termal anomalidir, resmi yangın çıkış kaydı değildir; tarım yakmaları orman maskesiyle ayıklanacaktır.</p></td>
</tr>
<tr class="even">
<td>Türkiye yangın verisi (ikincil / doğrulama)</td>
<td><p><a href="https://www.kaggle.com/datasets/brsdincer/investigative-wildfire-data-for-turkey-nasa">https://www.kaggle.com/datasets/brsdincer/investigative-wildfire-data-for-turkey-nasa</a></p>
<p>Kaggle: Investigative Wildfire Data for Turkey / NASA (brsdincer)</p></td>
<td>NASA verisinden derlenmiş Türkiye yangın noktaları (MODIS ve iki VIIRS kaynağı). Yakın dönemi kapsadığı için geçmiş yıllar FIRMS arşivinden alınacak; iki kaynak tutarlılık için karşılaştırılacaktır.</td>
</tr>
<tr class="odd">
<td>Arazi örtüsü / orman maskesi</td>
<td>CORINE Land Cover (Copernicus)</td>
<td>Orman hücrelerini seçmek, bitki örtüsü sınıfına göre risk ağırlığı vermek.</td>
</tr>
<tr class="even">
<td>Eğim ve yükseklik</td>
<td>SRTM veya Copernicus DEM</td>
<td>Eğim hesabı, helikopter üssü uygunluğu, kule görüş analizi.</td>
</tr>
<tr class="odd">
<td>Yol ağı</td>
<td>OpenStreetMap</td>
<td>Arazöz ulaşım süreleri ve aday konum uygunluğu.</td>
</tr>
<tr class="even">
<td>Mevcut üs ve kule konumları</td>
<td>OGM kamuya açık bilgiler, haberler ve literatür (elle derleme)</td>
<td>Mevcut düzenle karşılaştırma. OGM'den ayrıntılı yangın kaydı için resmi başvuru yapılacak; alınamazsa FIRMS birincil veri olarak kalır.</td>
</tr>
</tbody>
</table>

**Deney tasarımı:** Bir pilot bölge (örneğin Muğla–Antalya hattından seçilecek bir alan) ve iki üç farklı kaynak sayısı senaryosu. **Ölçütler:** ortalama ve en kötü müdahale süresi, kapsama oranı, hypervolume, yakınsama eğrileri ve çalışma süresi. **İstatistik:** algoritmalar arasında Wilcoxon (ikili) ve Friedman (çoklu) testi.

# 6 \| Beklenen katkı, sınırlılıklar ve teslim planı

Beklenen katkı, Türkiye'ye ait uydu tabanlı yangın riskiyle eşit bütçeli ve istatistiksel olarak desteklenmiş bir metasezgisel karşılaştırmasıdır. Sonuçlar karar destek amaçlı bir çalışma olarak sunulur; operasyonel öneri niteliği taşımaz.

**Sınırlılıklar:** FIRMS verisi gerçek çıkış noktası değil termal tespittir. OGM'nin ayrıntılı kayıtlarına erişim sınırlı olabilir. Yangın yayılımı basit bir göstergeyle temsil edilir. Aday konumlar ve mevcut üs bilgisi kamuya açık kaynaklardan elle derlenir. Hız ve büyüme parametreleri varsayımdır ve duyarlılık analiziyle test edilir.

**İş bölümü (3 kişi):**

| **Kişi** | **Sorumluluk**                                                                                   |
|----------|--------------------------------------------------------------------------------------------------|
| Kişi 1   | Veri toplama (FIRMS, CORINE, DEM, OSM), orman maskesi, risk gridi ve süre matrisinin üretilmesi. |
| Kişi 2   | Problem modeli, fitness fonksiyonları, GA ve PSO uygulaması.                                     |
| Kişi 3   | NSGA-II, deneylerin koşturulması, istatistiksel testler, grafikler ve rapor.                     |

**Teslimler:** onay sonrası akademik rapor (PDF), kaynak kod ve çalıştırma yönergesi, veri kaynakları ve işleme adımları kaydı, deney tabloları ve kısa sunum. Takvim ders takviminize göre netleştirilecektir. Bu belge bir konu önerisidir; henüz deney yapılmamıştır ve herhangi bir başarı sonucu öne sürülmemektedir.

# 7 \| Seçilmiş akademik kaynaklar ve veri kaynakları

\[1\] Mendes, A. ve Alvelos, F. (2023). Iterated local search for the placement of wildland fire suppression resources. European Journal of Operational Research, 304(3), 887–900.

\[2\] Matos, M. A. ve ark. (2023). Resource Dispatch Optimization for Firefighting Based on Genetic Algorithm. ICCSA 2023 (Computational Science and Its Applications).

\[3\] Maraş, E. E., Dönmez, K. ve Emecen, Y. (2023). GIS-Based Determination of the Optimal Heliport and Water Source Locations for Forest Fire Suppression Using Multi-Objective Programming. Aerospace, 10(3), 305. https://doi.org/10.3390/aerospace10030305

\[4\] Heyns, A., du Plessis, W., Kosch, M. ve Hough, G. (2019). Optimisation of tower site locations for camera-based wildfire detection systems. International Journal of Wildland Fire.

\[5\] Deb, K., Pratap, A., Agarwal, S. ve Meyarivan, T. (2002). A fast and elitist multiobjective genetic algorithm: NSGA-II. IEEE Trans. Evol. Comput., 6(2), 182–197. https://doi.org/10.1109/4235.996017

\[6\] NASA FIRMS (Fire Information for Resource Management System), Archive Download. https://firms.modaps.eosdis.nasa.gov/download/

\[7\] Kaggle, Investigative Wildfire Data for Turkey / NASA (brsdincer). <https://www.kaggle.com/datasets/brsdincer/investigative-wildfire-data-for-turkey-nasa>
