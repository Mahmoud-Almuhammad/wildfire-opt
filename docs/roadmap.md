**Orman Yangını Müdahale Kaynaklarının Çok Amaçlı Yerleşimi**

Proje tanımı ve uygulama yol haritası

*Teknik geliştirme (Claude Code) ve makale yazımı (Claude) için aşamalı plan*

Dayanak: “Orman Yangınlarında Müdahale Kaynaklarının Çok Amaçlı Yerleşimi ve Atanması” konu onay önerisi · Hazırlanma: 11 Kasım 2026

# 0 \| Bu belge nasıl kullanılır

Bu belge iki iş görür: projeyi tek bakışta tarif eder ve her aşama için ne yapılacağını, hangi aracın kullanılacağını ve aşamanın ne zaman “bitti” sayılacağını tanımlar. Yeni bir Claude oturumuna geçerken bağlam taşıyıcı olarak tasarlanmıştır.

1.  **Yeni sohbet (Claude):** Bu belgeyi ve konu önerisini ekleyin, hangi aşamada olduğunuzu ve o aşamadaki hedefi yazın.

2.  **Claude Code:** Repo kökünde CLAUDE.md bulunsun (iskelet Bölüm 4’te). Bu belgenin Markdown hâlini docs/roadmap.md, konu önerisini docs/proposal.md olarak koyun; Claude Code her oturumda bunları okuyabilir.

3.  **Bir oturum = bir aşama (veya alt aşama).** Uzun oturumlarda bağlam dağılır; aşama bitince yeni oturum açın.

4.  **Her oturumun sonunda** docs/progress.md (ne yapıldı, ne kaldı, açık sorular) ve gerekiyorsa docs/decisions.md (tarih, karar, gerekçe) güncellenir. Sonraki oturum bu iki dosyayı okuyarak başlar.

5.  **Claude Code’da önce plan:** Her aşamaya plan modunda başlayıp planı onayladıktan sonra kod yazdırın; “Bitti ölçütü” kutusundaki maddeleri kabul kriteri olarak verin.

# 1 \| Proje özeti

Türkiye’de seçilecek bir pilot bölgede, orman yangınlarına ilk müdahale kaynaklarının (helikopter üssü, arazöz bekleme noktası, gözetleme kulesi) nereye konumlandırılacağı ve riskli hücrelerin hangi kaynağa atanacağı metasezgisel yöntemlerle belirlenir. Risk, NASA FIRMS uydu yangın noktalarının geçmiş yoğunluğu, eğim ve bitki örtüsünden üretilen bir grid üzerinde tanımlanır. GA, PSO ve NSGA-II eşit fonksiyon değerlendirme bütçesinde ve istatistiksel testlerle karşılaştırılır.

<table>
<colgroup>
<col style="width: 22%" />
<col style="width: 77%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Bileşen</strong></th>
<th><strong>Tanım</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>Araştırma sorusu</td>
<td>Aynı değerlendirme bütçesinde GA, PSO ve NSGA-II, risk ağırlıklı müdahale süresi ve yanan alan hedeflerinde hangi kalitede ve ne kadar kararlı çözümler üretir?</td>
</tr>
<tr class="even">
<td>Mekânsal birim</td>
<td>1–2 km çözünürlüklü grid hücreleri i ∈ I; her hücrenin risk ağırlığı wᵢ (FIRMS yoğunluğu + eğim + bitki örtüsü, normalize)</td>
</tr>
<tr class="odd">
<td>Karar</td>
<td>Aday konum seçimi xⱼ ∈ {0,1} (tür başına: helikopter, arazöz, kule) ve her hücrenin en yakın seçili kaynağa atanması</td>
</tr>
<tr class="even">
<td>Amaçlar</td>
<td><p>f₁ = Σ wᵢ·tᵢ → min (risk ağırlıklı müdahale süresi)</p>
<p>f₂ = Σ wᵢ·A(tᵢ) → min (yanan alan göstergesi; A(t) süreyle artan büyüme fonksiyonu)</p></td>
</tr>
<tr class="odd">
<td>Kısıtlar</td>
<td>Tür başına kaynak sayısı (K_h, K_a, K_k); aday uygunluk kuralları (eğim, yol yakınlığı); kule için asgari görüş kapsama oranı</td>
</tr>
<tr class="even">
<td>Algoritmalar</td>
<td>GA (ağırlıklı toplam), PSO (ayrık/ikili, ağırlıklı toplam), NSGA-II (Pareto); referans: rastgele arama, açgözlü seçim, mevcut üsler</td>
</tr>
<tr class="odd">
<td>Deney</td>
<td>Eşit bütçe (ör. 10.000 değerlendirme), algoritma başına 20 bağımsız koşu, 2–3 kaynak sayısı senaryosu</td>
</tr>
<tr class="even">
<td>Ölçütler</td>
<td>Ortalama ve en kötü müdahale süresi, kapsama oranı, hypervolume, yakınsama eğrileri, çalışma süresi; Wilcoxon ve Friedman testleri</td>
</tr>
<tr class="odd">
<td>Veri</td>
<td>NASA FIRMS (VIIRS/MODIS), Kaggle Türkiye yangın verisi (doğrulama), CORINE, SRTM/Copernicus DEM, OpenStreetMap, OGM kamuya açık bilgiler</td>
</tr>
<tr class="even">
<td>Ekip</td>
<td>Kişi 1: veri ve risk gridi · Kişi 2: model, GA, PSO · Kişi 3: NSGA-II, deneyler, istatistik, rapor</td>
</tr>
<tr class="odd">
<td>Teslimler</td>
<td>Akademik rapor (PDF), kaynak kod ve çalıştırma yönergesi, veri işleme kaydı, deney tabloları, kısa sunum; ardından yayın hazırlığı</td>
</tr>
</tbody>
</table>

# 2 \| İnceleme notları ve önerilen netleştirmeler

Öneri metni sağlam bir iskelet sunuyor; ancak uygulamaya geçmeden önce aşağıdaki noktaların netleştirilmesi hem deneylerin geçerliliğini hem de makalenin hakem sürecindeki dayanıklılığını belirler. Onaylı öneriden sapma anlamına gelenler (★) hocayla paylaşılmalı ve docs/decisions.md dosyasına yazılmalıdır.

| **\#** | **Konu**                | **Sorun**                                                                                                                                                                                                                                         | **Öneri**                                                                                                                                                                                                                                                                                                                        |
|--------|-------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1 ★    | f₁–f₂ çatışması         | A(t) süreyle monoton arttığı için f₂, f₁’in bir dönüşümüdür. A doğrusal ise iki amaç aynıdır ve Pareto cephesi tek noktaya çöker; konveks olsa bile (ör. A(t)=c·t²) çatışma zayıf kalabilir. Bu durumda NSGA-II karşılaştırması anlamını yitirir. | Aşama 4’te 1.000 rastgele çözümde f₁–f₂ Spearman korelasyonunu ölçün. ρ \> 0,95 ise ikinci amaç olarak (a) T dakika içinde ulaşılamayan riskli hücrelerin toplam ağırlığı veya (b) kaynak kurulum/işletme maliyeti kullanın. Bu karar hocaya bildirilmeli.                                                                       |
| 2      | Çok tipli kaynakta tᵢ   | Helikopter, arazöz ve kulenin rolleri farklı; tᵢ’nin bunları nasıl birleştirdiği tanımlı değil.                                                                                                                                                   | tᵢ = δᵢ + min(helikopter varışı, arazöz varışı). δᵢ: hücre bir kulenin görüş alanındaysa δ_kule, değilse δ_yok (tespit gecikmesi). Böylece kule kararları amaç fonksiyonuna girer; asgari görüş kısıtı da korunabilir.                                                                                                           |
| 3      | Adil karşılaştırma      | GA ve PSO tek amaçlı (ağırlıklı toplam), NSGA-II çok amaçlı çalışıyor; bütçe nasıl eşitlenecek belirsiz.                                                                                                                                          | GA/PSO M ağırlık vektörüyle (ör. M=5) her biri B/M bütçeyle koşar, toplam B = NSGA-II bütçesi. Amaçlar ortak ideal–nadir değerleriyle normalize edilir, HV tek referans noktasıyla hesaplanır. Ek olarak her ağırlık vektörü için en iyi skalerleştirilmiş değer, NSGA-II cephesinden aynı ağırlıkla seçilen çözümle kıyaslanır. |
| 4      | İstatistik testleri     | Wilcoxon işaretli sıra testi eşleştirilmiş veri ister, bağımsız koşular eşleşmez. Friedman testi bloklar (problem örnekleri) üzerinden çalışır; 2–3 senaryo yeterli blok sağlamaz.                                                                | Örnek başına ikili karşılaştırma: Mann–Whitney U (Wilcoxon sıra toplamı) + Holm düzeltmesi + Vargha–Delaney A₁₂ etki büyüklüğü. Friedman + Nemenyi için en az 8–12 problem örneği (alt bölge × kaynak senaryosu) kurun.                                                                                                          |
| 5      | Örneklem dışı doğrulama | Risk gridi ve değerlendirme aynı yangın verisinden gelirse sonuçlar “geçmişe uydurma” olarak eleştirilebilir.                                                                                                                                     | Risk gridini ilk yıllarla (ör. 2012–2021) kurun, bulunan yerleşimleri sonraki yılların (ör. 2022–2025) gerçekleşen yangın noktalarında değerlendirin. Maliyeti düşük, ikna gücü yüksek.                                                                                                                                          |
| 6      | Kodlama ve kütüphane    | mealpy’nin GA/PSO’su temelde sürekli uzay içindir; ayrık seçim, onarım ve operatör eşitliği kütüphaneye göre değişir.                                                                                                                             | Random-key kodlama: her adaya sürekli bir anahtar; tür başına en büyük K anahtar seçilir. Onarım gerekmez, üç algoritma aynı çözümleyiciyi kullanır. GA ve NSGA-II pymoo’da aynı operatörlerle; PSO random-key üzerinde (mealpy veya kısa bir kendi uygulaması). Bütçe, değerlendirme sayacıyla sabitlenir.                      |
| 7      | FIRMS filtreleri        | Termal anomaliler sanayi, gaz yakma ve tarım yakmalarını da içerir.                                                                                                                                                                               | Arşiv verisindeki type alanında yalnızca bitki örtüsü yangını (0) tutulur; VIIRS düşük güvenli noktalar çıkarılır; CORINE orman/çalı/maki sınıfları (311, 312, 313, 321–324) maskesi uygulanır. Filtre sonrası nokta sayıları raporlanır.                                                                                        |
| 8      | Literatür boşluğu       | Öneride “Türkiye verisiyle bu karşılaştırmaya rastlamadık” bir ön gözlem olarak geçiyor.                                                                                                                                                          | Aşama 0’da sistematik tarama ile doğrulanır; benzer çalışma çıkarsa katkı cümlesi (ör. örneklem dışı doğrulama, çok tipli kaynak) buna göre yeniden kurulur.                                                                                                                                                                     |

# 3 \| Araçların iş bölümü

Genel kural: **araştırma, düşünme ve yazı Claude sohbette; dosya üreten, çalıştırılan ve tekrarlanması gereken her şey Claude Code’da.** Sohbette üretilen kararlar Claude Code’a docs/decisions.md üzerinden, Claude Code’da üretilen sonuçlar sohbete results/summary.md ve şekiller üzerinden taşınır.

| **İş**                                                     | **Araç**                       | **Not**                                                       |
|------------------------------------------------------------|--------------------------------|---------------------------------------------------------------|
| Literatür tarama, yenilik kontrolü, hedef dergi seçimi     | Claude (web arama / araştırma) | Bulunan her kaynak DOI üzerinden elle doğrulanır              |
| Model formülasyonu, parametre varsayımlarının gerekçesi    | Claude                         | Sonuç docs/decisions.md dosyasına yazılır                     |
| Repo, ortam, veri hattı, grid, süre matrisleri             | Claude Code                    | Aşama 1–3                                                     |
| Problem sınıfı, algoritmalar, referans yöntemler, testler  | Claude Code                    | Aşama 4–5                                                     |
| Deney koşuları, metrikler, istatistik, şekil ve tablolar   | Claude Code                    | Tek komutla yeniden üretilebilir olmalı                       |
| Sonuçları yorumlama, bölüm taslakları, hakem gözüyle okuma | Claude                         | Girdi: results/summary.md, şekiller, docs/literature.md       |
| Kaynakça                                                   | Zotero + Claude                | Claude kaynak uydurabilir; listedeki her kayıt kontrol edilir |
| Sunum                                                      | Claude                         | Makale bittikten sonra                                        |

## Teknik ortam notları

- **Ayrı conda ortamı açın** (ör. wildfire, conda-forge kanalı). Windows’ta GDAL, rasterio, geopandas ve osmnx pip ile kurulduğunda sık sorun çıkarır; base ortama eklemeyin.

- **Hesaplama CPU ağırlıklıdır**, GPU gerekmez. Süre matrisleri önceden hesaplandığında bir değerlendirme milisaniyeler sürer; 20 koşu × algoritma × örnek, joblib ile çekirdeklere dağıtılır. Uzun koşular gerekirse Colab’a taşınabilir.

- **Notebook yalnızca keşif ve görselleştirme için.** Deneyler src/ altındaki modüllerden, YAML konfigürasyonla ve komut satırından çalışır; bu, hem tekrarlanabilirlik hem de Claude Code’un kodu güvenle değiştirebilmesi için gereklidir.

- **Git + GitHub** (3 kişilik ekip). Ham veri git dışında (data/ .gitignore), indirme ve işleme adımları repoda script olarak veya docs/data_log.md içinde yazılı.

# 4 \| Repo yapısı ve CLAUDE.md iskeleti

## Önerilen klasör yapısı

> wildfire-opt/
>
> ├── CLAUDE.md
>
> ├── README.md
>
> ├── environment.yml
>
> ├── configs/ region.yaml, risk.yaml, scenarios.yaml, algorithms.yaml
>
> ├── data/ raw/ interim/ processed/ (gitignored)
>
> ├── docs/ proposal.md roadmap.md progress.md decisions.md
>
> │ data_log.md literature.md
>
> ├── src/wfo/
>
> │ ├── data/ firms.py landcover.py dem.py roads.py boundary.py
>
> │ ├── grid/ build_grid.py risk.py
>
> │ ├── candidates/ candidates.py viewshed.py
>
> │ ├── travel/ travel_time.py
>
> │ ├── model/ problem.py decode.py objectives.py
>
> │ ├── algorithms/ ga.py pso.py nsga2.py baselines.py
>
> │ ├── experiments/ run.py metrics.py stats.py make_all.py
>
> │ └── viz/ maps.py plots.py
>
> ├── notebooks/ keşif ve kontrol defterleri
>
> ├── results/ runs/ (ham koşu kayıtları) summary/ (tablolar)
>
> ├── paper/ figures/ tables/ draft/
>
> └── tests/

## CLAUDE.md iskeleti

Claude Code her oturumda bu dosyayı okur. Kısa ve kurallara odaklı tutun; aşama ilerledikçe güncelleyin.

> \# Wildfire resource location optimization (course project + paper)
>
> \## Goal
>
> Multi-objective siting of helibases, fire-engine standby points and lookout
>
> towers over a FIRMS-based risk grid in a Turkish pilot region. Compare GA, PSO
>
> and NSGA-II under equal objective-evaluation budgets, with statistical tests.
>
> \## Read first
>
> \- docs/proposal.md approved topic proposal (scope changes go to decisions.md)
>
> \- docs/roadmap.md phases and acceptance criteria
>
> \- docs/progress.md current state; update it at the end of every session
>
> \- docs/decisions.md modelling decisions with date and reason
>
> \## Environment
>
> Windows 11, conda env "wildfire" (environment.yml). Tests: pytest -q
>
> \## Conventions
>
> \- Library code in src/wfo/; notebooks are for exploration only.
>
> \- All parameters live in configs/\*.yaml. No magic numbers in code.
>
> \- Projected CRS for the pilot region (EPSG:32635 for Mugla).
>
> Distances in metres, times in minutes.
>
> \- Every objective evaluation goes through Problem.evaluate, which counts calls.
>
> Budgets are in evaluations, never in generations.
>
> \- Every run is seeded and logged to results/runs/ (one file per
>
> algorithm x instance x seed). Figures and tables are regenerated by
>
> python -m wfo.experiments.make_all
>
> \- Raw data in data/raw is never edited. Manual download steps are recorded
>
> in docs/data_log.md (source, date, version, filters).
>
> \## Do not
>
> \- Invent data or parameter values. If a value is missing, add a TODO in the
>
> config and ask.
>
> \- Change the problem definition without updating docs/decisions.md.

# 5 \| Aşamalar

Süreler 8 haftalık örnek bir plana göredir ve ders takvimine göre uyarlanmalıdır. Aşama 2–3 (veri) ile Aşama 4–5 (model, algoritma) sentetik küçük bir grid sayesinde paralel yürütülebilir: Kişi 2, gerçek veri hazır olmadan sentetik matrislerle algoritmaları geliştirir.

## Aşama 0 — Literatür taraması ve yenilik kontrolü

| **Süre** | **Ana araç**                   | **Sorumlu**               |
|----------|--------------------------------|---------------------------|
| Hafta 1  | Claude (web arama / araştırma) | Kişi 3 öncülüğünde herkes |

**Amaç:** Önerideki “Türkiye verisiyle bu karşılaştırma yapılmamış” gözlemini doğrulamak, katkı cümlesini netleştirmek ve hedef yayın yerini seçmek.

### Yapılacaklar

- DergiPark, Google Scholar, Scopus ve Web of Science’ta Türkçe ve İngilizce sorgular:

  - “wildfire suppression resource location optimization”, “helibase location wildfire”, “fire lookout tower location optimization”, “wildfire NSGA-II facility location”, “forest fire metaheuristic resource allocation”

  - “orman yangını kaynak yerleşimi optimizasyon”, “orman yangını helikopter üssü konum”, “yangın gözetleme kulesi yer seçimi”

- Öneride geçen \[1\]–\[4\] kaynaklarından ileri ve geri atıf takibi.

- 15–25 çalışmalık karşılaştırma tablosu: problem, kaynak türü, amaçlar, yöntem, veri, bölge, doğrulama.

- Boşluk cümlesi ve katkı listesinin (en fazla 3 madde) yazılması.

- Hedef yayın yeri için 2–3 aday: kapsam, dil, değerlendirme süresi ve ücret bilgisi derginin kendi sayfasından kontrol edilir.

### Çıktılar

- docs/literature.md (tablo + boşluk cümlesi)

- paper/references.bib (Zotero dışa aktarımı)

- Hedef dergi/konferans kararı (docs/decisions.md)

> **Bitti ölçütü**
>
> Karşılaştırma tablosundaki her kayıt DOI veya yayıncı sayfasıyla doğrulanmış; katkı cümlesi ekipçe onaylanmış; benzer bir Türkiye çalışması çıktıysa farkımız tek cümleyle yazılmış.

## Aşama 1 — Ortam ve repo kurulumu

| **Süre** | **Ana araç** | **Sorumlu** |
|----------|--------------|-------------|
| Hafta 1  | Claude Code  | Kişi 2      |

**Amaç:** Tüm ekibin aynı ortamda çalışabileceği, test edilebilir bir proje iskeleti kurmak.

### Yapılacaklar

- environment.yml: Python 3.11; numpy, pandas, scipy, geopandas, rasterio, gdal, shapely, osmnx, networkx, pymoo, mealpy, scikit-posthocs, matplotlib, pyyaml, joblib, pyarrow, pytest.

- Bölüm 4’teki klasör yapısı, CLAUDE.md, .gitignore, boş docs/ dosyaları.

- Konfigürasyon yükleyici (YAML → dataclass) ve wfo.check_env modülü (tüm importları ve GDAL sürümünü raporlar).

- Küçük sentetik problem üreticisi (ör. 200 hücre, 30 aday, rastgele süre matrisi): Aşama 4–5 bu sentetik veriyle başlayabilsin.

### Çıktılar

- GitHub reposu, çalışan conda ortamı

- tests/ altında ilk testler

> **Bitti ölçütü**
>
> Üç ekip üyesinin bilgisayarında conda env create + python -m wfo.check_env + pytest -q hatasız çalışıyor.

## Aşama 2 — Veri toplama ve risk gridi

| **Süre**  | **Ana araç** | **Sorumlu** |
|-----------|--------------|-------------|
| Hafta 2–3 | Claude Code  | Kişi 1      |

**Amaç:** Pilot bölge için hücre bazında orman oranı, eğim, yangın yoğunluğu ve risk ağırlığı wᵢ içeren gridi üretmek.

### Yapılacaklar

- **Pilot bölge:** Muğla önerilir (yangın sıklığı yüksek; literatürdeki \[3\] Milas çalışmasıyla kıyas imkânı). İl sınırı OSM veya GADM’den alınır; alt bölgeler Aşama 6’daki problem örnekleri için tanımlanır.

- **FIRMS:** Türkiye için VIIRS (S-NPP 2012’den itibaren) ve gerekirse MODIS arşivi, FIRMS Archive Download sayfasından CSV olarak talep edilir (manuel adım, docs/data_log.md). Filtre: type = 0, düşük güven hariç, orman maskesi içi.

- **Kaggle Türkiye verisi:** Ortak dönemde FIRMS ile nokta sayısı ve konum tutarlılığı karşılaştırılır.

- **CORINE Land Cover 2018** (100 m raster) → orman/çalı/maki maskesi ve sınıf bazlı bitki örtüsü puanı.

- **Copernicus DEM GLO-30** veya SRTM → eğim rasteri (hücre ortalaması ve en büyük değer).

- **Grid:** 1 km kare hücre, projeksiyonlu CRS; orman oranı eşiğin (ör. %30) altındaki hücreler talep kümesinden çıkarılır.

- **Risk ağırlığı:** wᵢ = a·yangın_yoğunluğu + b·eğim + c·bitki_puanı (her bileşen 0–1 normalize). Yoğunluk için çekirdek yoğunluk tahmini (bant genişliği konfigürasyonda). a, b, c configs/risk.yaml içinde; Aşama 6’da duyarlılık analizi.

- **Eğitim / doğrulama ayrımı:** Risk gridi eğitim yıllarıyla (ör. 2012–2021) kurulur; sonraki yılların noktaları Aşama 6’daki örneklem dışı doğrulama için ayrı saklanır.

### Çıktılar

- data/processed/grid.gpkg (cell_id, geometri, forest_frac, slope, fire_density, w)

- Risk haritası ve filtre öncesi/sonrası nokta sayıları

- docs/data_log.md (kaynak, indirme tarihi, sürüm, filtreler)

> **Bitti ölçütü**
>
> Grid tek komutla ham veriden yeniden üretilebiliyor; risk haritası bilinen büyük yangın alanlarıyla (ör. 2021 Muğla yangınları) görsel olarak tutarlı; tüm veri adımları kayıtlı.

## Aşama 3 — Aday konumlar ve süre matrisleri

| **Süre** | **Ana araç** | **Sorumlu** |
|----------|--------------|-------------|
| Hafta 3  | Claude Code  | Kişi 1      |

**Amaç:** Her kaynak türü için aday konumları ve hücre–aday müdahale süresi matrislerini önceden hesaplamak (optimizasyonun hızlı çalışmasının anahtarı).

### Yapılacaklar

- **Helikopter adayları:** düşük eğimli, orman dışı açık alan, yola yakın noktalar; aralarında asgari mesafe (ör. 5 km) ile seyreltme.

- **Arazöz adayları:** yol ağı düğümlerinden (kavşak, yerleşim kenarı) seyreltilmiş örneklem.

- **Kule adayları:** DEM’deki yerel tepe noktaları; her aday için görüş alanı (GDAL viewshed, yarıçap konfigürasyonda) ve hücre kapsama matrisi V\[k, i\].

- **Yol ağı:** osmnx ile pilot bölge sürüş ağı; yol sınıfına göre hız, eğimle düzeltme katsayısı.

- **Süre matrisleri:** T_h\[i, j\] = hazırlık süresi + mesafe / hız; T_a\[i, j\] = ağ üzerinde en kısa süre + yoldan hücre merkezine erişim cezası (her aday için tek kaynaklı Dijkstra).

- **Mevcut kaynaklar:** OGM kamuya açık bilgilerinden derlenen mevcut üs/kule konumları (elle, kaynaklı) ayrı bir katman olarak tutulur.

### Çıktılar

- data/processed/candidates.gpkg

- data/processed/matrices.npz (T_h, T_a, V, w)

- Aday haritası ve süre dağılımı grafikleri

> **Bitti ölçütü**
>
> Matris boyutları ve eksik değer sayısı raporlanmış; rastgele seçilen birkaç hücre için süreler elle (harita üzerinde) kontrol edilmiş; sentetik ve gerçek matris aynı arayüzle yüklenebiliyor.

## Aşama 4 — Problem modeli ve değerlendirme fonksiyonu

| **Süre** | **Ana araç**                      | **Sorumlu** |
|----------|-----------------------------------|-------------|
| Hafta 4  | Claude Code (+ karar için Claude) | Kişi 2      |

**Amaç:** Tüm algoritmaların ortak kullanacağı, hızlı, test edilmiş ve değerlendirme sayacı olan problem sınıfını yazmak.

### Yapılacaklar

- **Çözümleyici (decode):** random-key vektörü → tür başına seçilen K aday. Sayı kısıtı yapı gereği sağlanır.

- **Amaçlar:** tᵢ = δᵢ + min(T_h\[i, seçili\], T_a\[i, seçili\]) (Bölüm 2, madde 2); f₁ = Σ wᵢ·tᵢ, f₂ = Σ wᵢ·A(tᵢ). Hesap numpy ile vektörel.

- **Kule kısıtı:** asgari kapsama oranı sağlanmazsa kısıt ihlali değeri döndürülür (pymoo’nun kısıt mekanizması; tek amaçlılarda ceza).

- **f₁–f₂ çatışma testi:** 1.000 rastgele çözümde Spearman ρ ve saçılım grafiği. Sonuç Claude ile tartışılır; ikinci amaç değişecekse hocaya bildirilir ve docs/decisions.md güncellenir.

- **Referans yöntemler:** rastgele arama (aynı bütçe), açgözlü seçim (her adımda risk ağırlıklı süreyi en çok azaltan aday), mevcut yerleşim (varsa).

- **Testler:** küçük örnekte kaba kuvvet (brute force) ile optimum karşılaştırması; sayaç doğruluğu; tekrarlanabilirlik (aynı seed → aynı sonuç).

### Çıktılar

- src/wfo/model/ modülleri ve testleri

- Çatışma testi grafiği ve kararı

- Referans yöntem sonuçları

> **Bitti ölçütü**
>
> Tek değerlendirme gerçek matriste birkaç milisaniye mertebesinde; küçük örnekte kaba kuvvet optimumu doğru bulunuyor; f₂ kararı yazılı.

## Aşama 5 — Algoritmaların uygulanması

| **Süre**  | **Ana araç** | **Sorumlu**                        |
|-----------|--------------|------------------------------------|
| Hafta 4–5 | Claude Code  | Kişi 2 (GA, PSO), Kişi 3 (NSGA-II) |

**Amaç:** Üç algoritmayı aynı problem sınıfı, aynı kodlama ve aynı bütçe tanımıyla çalışır hâle getirmek.

### Yapılacaklar

- **GA (pymoo):** turnuva seçimi, random-key üzerinde SBX veya düzgün çaprazlama, polinom/Gauss mutasyonu; ağırlıklı toplam amaç, M ağırlık vektörü, her biri B/M bütçe.

- **PSO:** random-key üzerinde standart (inertia ağırlıklı) PSO; aynı ağırlık vektörleri ve bütçe bölüşümü. mealpy veya kısa bir kendi uygulaması; seçim docs/decisions.md’ye yazılır.

- **NSGA-II (pymoo):** GA ile aynı operatörler; baskın olmayan sıralama + kalabalık mesafesi.

- **Ortak arayüz:** run(algorithm, instance, seed, budget) → kayıt (nihai çözümler, her 500 değerlendirmede en iyi değerler/HV, süre).

- **Parametre ayarı:** yalnızca ayrılmış bir “ayar örneği” üzerinde sınırlı ızgara araması (popülasyon, mutasyon oranı, PSO katsayıları); test örneklerine göre ayar yapılmaz.

### Çıktılar

- src/wfo/algorithms/

- Ayar örneği sonuçları ve seçilen parametreler (configs/algorithms.yaml)

> **Bitti ölçütü**
>
> Üç algoritma ve referans yöntemler ayar örneğinde tek komutla çalışıyor; yakınsama eğrileri makul; bütçe aşımı yok (sayaçla doğrulanmış).

## Aşama 6 — Deneyler

| **Süre** | **Ana araç** | **Sorumlu** |
|----------|--------------|-------------|
| Hafta 6  | Claude Code  | Kişi 3      |

**Amaç:** Tüm algoritmaları tüm problem örneklerinde 20 bağımsız koşuyla çalıştırmak ve ölçütleri hesaplamak.

### Yapılacaklar

- **Problem örnekleri:** alt bölge × kaynak sayısı senaryosu (ör. K_h ∈ {2,3,4}, K_a ∈ {10,15,20}, K_k sabit) → en az 8–12 örnek.

- **Koşular:** algoritma × örnek × 20 seed; joblib ile paralel; her koşu results/runs/ altına kayıt.

- **Ölçütler:** f₁, f₂; ortalama ve en kötü müdahale süresi; T dakika içinde kapsama oranı; HV (ortak normalizasyon ve referans noktası); çalışma süresi.

- **Örneklem dışı doğrulama:** her yöntemin en iyi/temsilci çözümü, doğrulama yıllarının yangın noktalarına göre ortalama müdahale süresi ile değerlendirilir; mevcut yerleşimle kıyaslanır.

- **Duyarlılık analizi:** hız parametreleri ±%20, A(t) parametresi, risk ağırlıkları (a, b, c) ve grid çözünürlüğü (1 km ve 2 km).

### Çıktılar

- results/runs/ (ham kayıtlar)

- results/summary/\*.csv (örnek × algoritma özet tabloları)

> **Bitti ölçütü**
>
> python -m wfo.experiments.make_all ham kayıtlardan tüm özet tabloları yeniden üretiyor; eksik veya başarısız koşu yok.

## Aşama 7 — İstatistiksel analiz ve görselleştirme

| **Süre**  | **Ana araç** | **Sorumlu** |
|-----------|--------------|-------------|
| Hafta 6–7 | Claude Code  | Kişi 3      |

**Amaç:** Sonuçları istatistiksel olarak desteklemek ve makaleye girecek şekil ve tabloları üretmek.

### Yapılacaklar

- Örnek başına ikili karşılaştırma: Mann–Whitney U + Holm düzeltmesi + A₁₂ etki büyüklüğü.

- Örnekler üzerinden Friedman testi ve Nemenyi post-hoc; kritik fark (CD) diyagramı.

- **Şekiller:** risk haritası; seçilen konumlar haritası (yöntem başına); Pareto cepheleri; yakınsama eğrileri; HV kutu grafikleri; duyarlılık grafikleri; örneklem dışı karşılaştırma.

- **Tablolar:** ortalama ± standart sapma, en iyi değer kalın; test sonuçları (+ / = / −).

- results/summary.md: Claude sohbete verilecek, yorumsuz ve sayı odaklı bulgu özeti (her bulgu için kaynak tablo/şekil adı).

### Çıktılar

- paper/figures/ (PNG + PDF, 300 dpi)

- paper/tables/

- results/summary.md

> **Bitti ölçütü**
>
> Her şekil ve tablo koddan üretiliyor; summary.md içindeki her sayı bir özet tabloya izlenebiliyor.

## Aşama 8 — Makale yazımı

| **Süre**  | **Ana araç** | **Sorumlu**                                 |
|-----------|--------------|---------------------------------------------|
| Hafta 7–8 | Claude       | Bölüm sorumluları aşağıda; son okuma herkes |

**Amaç:** Ders raporu olarak teslim edilebilecek ve küçük uyarlamalarla hedef dergiye gönderilebilecek bir makale taslağı üretmek.

### Makale yapısı

| **Bölüm**                   | **İçerik**                                                                                | **Girdi dosyası**           | **Sorumlu** |
|-----------------------------|-------------------------------------------------------------------------------------------|-----------------------------|-------------|
| Özet ve anahtar kelimeler   | Problem, yöntem, temel bulgu (sayılarla), katkı                                           | summary.md                  | Kişi 3      |
| 1\. Giriş                   | Türkiye’de orman yangını sorunu, ilk müdahale süresinin önemi, araştırma sorusu, katkılar | literature.md               | Kişi 3      |
| 2\. İlgili çalışmalar       | Kaynak yerleşimi, kule yerleşimi, metasezgisel karşılaştırmalar; boşluk                   | literature.md               | Kişi 3      |
| 3\. Problem tanımı ve model | Notasyon, amaçlar, kısıtlar, varsayımlar                                                  | decisions.md, proposal.md   | Kişi 2      |
| 4\. Veri ve çalışma alanı   | Pilot bölge, veri kaynakları, filtreler, risk gridi, adaylar, süre matrisleri             | data_log.md, şekiller       | Kişi 1      |
| 5\. Yöntemler               | Kodlama, GA, PSO, NSGA-II, referans yöntemler, parametreler                               | algorithms.yaml             | Kişi 2      |
| 6\. Deney tasarımı          | Örnekler, bütçe, koşu sayısı, ölçütler, istatistik, örneklem dışı doğrulama               | scenarios.yaml              | Kişi 3      |
| 7\. Bulgular                | Tablolar, Pareto cepheleri, testler, haritalar, duyarlılık                                | summary.md, figures, tables | Kişi 3      |
| 8\. Tartışma                | Yöntem farklarının nedeni, pratik anlam, sınırlılıklar                                    | summary.md                  | Herkes      |
| 9\. Sonuç                   | Kısa sonuç ve gelecek çalışma                                                             | —                           | Kişi 3      |

### Yazım sırası

1.  Yöntem → Veri → Deney tasarımı (en somut kısımlar; kod ve kararlar elde).

2.  Bulgular (yalnızca summary.md, tablolar ve şekillerden).

3.  Tartışma ve sınırlılıklar.

4.  Giriş ve ilgili çalışmalar (artık katkı net).

5.  Sonuç, özet ve başlık en son.

### Claude ile çalışma akışı

- Her bölüm için ayrı oturum: ilgili girdi dosyalarını (summary.md, şekiller, literature.md, decisions.md) ekleyin ve hedef uzunluğu, dili (Türkçe/İngilizce) ve hedef dergi biçimini belirtin.

- Taslaktan sonra Claude’dan aynı bölümü **hakem gözüyle** okumasını isteyin: desteklenmeyen iddialar, eksik kontrol deneyleri, belirsiz notasyon.

- Notasyon tutarlılığı için tüm bölümler bittikten sonra tam metni tek oturumda kontrol ettirin.

- İngilizce sürüm gerekiyorsa Türkçe metin kesinleştikten sonra çeviri + akademik dil düzeltmesi yapılır.

> **Yazım kuralları**
>
> Makaledeki her sayı results/ dosyalarından gelir; Claude’un ürettiği metindeki sayılar tablolarla karşılaştırılır. Claude’un önerdiği her kaynak DOI veya yayıncı sayfasıyla doğrulanır; doğrulanamayan kaynak kullanılmaz. Dersin ve hedef derginin yapay zekâ kullanım politikası kontrol edilir; gerekiyorsa yöntem veya teşekkür bölümünde beyan edilir.
>
> **Bitti ölçütü**
>
> Tüm bölümler yazılmış, iki ekip üyesi tarafından okunmuş; her şekil/tablo metinde atıflı; kaynakça hedef biçimde ve doğrulanmış; benzerlik taraması (üniversitenin aracıyla) yapılmış.

## Aşama 9 — Teslim ve yayın hazırlığı

| **Süre**           | **Ana araç**         | **Sorumlu** |
|--------------------|----------------------|-------------|
| Hafta 8 ve sonrası | Claude + Claude Code | Herkes      |

### Ders teslimleri (önerideki liste)

- Akademik rapor (PDF)

- Kaynak kod ve çalıştırma yönergesi (README: kurulum, veri indirme, make_all komutu)

- Veri kaynakları ve işleme adımları kaydı (docs/data_log.md)

- Deney tabloları

- Kısa sunum (10–12 slayt: problem, model, veri, yöntem, bulgular, sınırlılıklar)

### Yayın hazırlığı

- Hedef derginin şablonuna aktarım, kelime/sayfa sınırı, kaynak biçimi.

- Kapak yazısı (cover letter) ve önerilen hakem listesi (dergi istiyorsa).

- Kod ve işlenmiş verinin açık paylaşımı (GitHub + isteğe bağlı Zenodo DOI); lisans kontrolü (FIRMS, CORINE, OSM atıf koşulları).

- Hocanın geri bildirimleriyle bir revizyon turu, ardından gönderim.

# 6 \| Örnek takvim

| **Hafta** | **Kişi 1**                                    | **Kişi 2**                                 | **Kişi 3**                          |
|-----------|-----------------------------------------------|--------------------------------------------|-------------------------------------|
| 1         | Veri kaynakları, FIRMS arşiv talebi           | Ortam, repo, sentetik problem (A1)         | Literatür taraması (A0)             |
| 2         | FIRMS + CORINE + DEM işleme (A2)              | Problem sınıfı sentetik veriyle (A4)       | Literatür tablosu, hedef dergi (A0) |
| 3         | Risk gridi, adaylar, süre matrisleri (A2–A3)  | GA, PSO sentetik veriyle (A5)              | NSGA-II sentetik veriyle (A5)       |
| 4         | Mevcut üs/kule katmanı, veri kaydı            | Gerçek veriye geçiş, f₂ çatışma testi (A4) | Deney altyapısı, metrikler (A5–A6)  |
| 5         | Doğrulama yılları verisi; Veri bölümü taslağı | Parametre ayarı (A5)                       | Ön deney koşuları                   |
| 6         | Harita şekilleri                              | Duyarlılık analizi (A6)                    | Tam deneyler, istatistik (A6–A7)    |
| 7         | Veri bölümü                                   | Model ve Yöntem bölümleri                  | Bulgular, Giriş, İlgili çalışmalar  |
| 8         | Okuma ve düzeltme                             | Okuma ve düzeltme; README                  | Tartışma, Özet, sunum; teslim       |

Kritik yol: **FIRMS arşiv talebi** (yanıt gecikebilir; ilk gün yapılmalı; beklerken Kaggle verisi ve FIRMS API ile kısa dönem verisi kullanılabilir) ve **f₂ kararı** (Hafta 4’te verilmezse deneyler kayar).

# 7 \| Riskler ve B planları

| **Risk**                                       | **Etki**                              | **B planı**                                                                                               |
|------------------------------------------------|---------------------------------------|-----------------------------------------------------------------------------------------------------------|
| f₁ ve f₂ neredeyse aynı (yüksek korelasyon)    | NSGA-II karşılaştırması anlamsızlaşır | İkinci amacı eşik üstü risk veya maliyet olarak değiştir (Bölüm 2, madde 1)                               |
| FIRMS arşiv talebi gecikir                     | Aşama 2 kayar                         | Kaggle Türkiye verisi + FIRMS API kısa dönem verisiyle başla; arşiv gelince değiştir                      |
| OGM mevcut üs/kule bilgisi bulunamaz           | Mevcut durum kıyası yapılamaz         | Kıyası açgözlü ve rastgele referanslarla sınırla; sınırlılık olarak yaz                                   |
| Yol ağı süre hesabı yavaş                      | Aşama 3 uzar                          | Aday sayısını seyrelt; tek kaynaklı Dijkstra’yı paralelleştir; gerekirse ağ basitleştirme                 |
| Windows’ta coğrafi kütüphane kurulum sorunları | Ortam günler alır                     | conda-forge ortamı; olmazsa WSL2 veya Colab’da veri işleme                                                |
| Algoritmalar arasında fark çıkmaz              | Bulgular zayıf görünür                | Bu da geçerli bir bulgu; daha zor örnekler (az kaynak, büyük bölge) ve kalite/süre ödünleşimini raporla   |
| Benzer bir Türkiye çalışması bulunur           | Yenilik iddiası zayıflar              | Katkıyı çok tipli kaynak, örneklem dışı doğrulama ve istatistiksel karşılaştırma üzerine kur              |
| Takvim sıkışır                                 | Ders teslimi riske girer              | Öncelik sırası: tek bölge + 3 algoritma + istatistik → duyarlılık → örneklem dışı doğrulama → ek bölgeler |

# 8 \| Yeni oturum başlatma kontrol listesi

### Claude (sohbet) oturumu

- Bu belge + konu önerisi + ilgili çıktı dosyaları (ör. summary.md, literature.md) eklendi mi?

- Aşama numarası, o oturumun tek hedefi ve beklenen çıktı biçimi yazıldı mı?

- Oturum sonunda alınan kararlar docs/decisions.md dosyasına aktarıldı mı?

### Claude Code oturumu

- CLAUDE.md, docs/roadmap.md, docs/progress.md güncel mi?

- Görev, ilgili aşamanın “Yapılacaklar” ve “Bitti ölçütü” maddeleriyle tanımlandı mı? Önce plan istendi mi?

- Oturum sonunda testler geçti, değişiklikler commit edildi ve docs/progress.md güncellendi mi?
