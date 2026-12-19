# Dış inceleme notu (14 Aralık 2026)

Hazırlayan: Nurseli. Dal: `inceleme-duzeltmeleri`. Bu notun tamamı **post hoc (review)**: bütün Faz 6–7 sonuçları bilindikten sonra yazıldı. Modelde, config değerlerinde, ön kayıtlı analizlerde ve mevcut koşu dosyalarında hiçbir değişiklik yok. Eklenen her şey ayrı adlı dosyalarda ve ayrı etiketle duruyor; kabul edip etmemek Mahmud'un kararı (`docs/decisions.md`, 2026-12-14).

> **Düzeltmeler (19 Aralık 2026, `results/review/review_check.md`).** (1) `review._sanity` NSGA-II için ana kol yerine greedy ile başlatılan kolu okuyordu; satırlar artık (örnek, algoritma, kol) ile eşleniyor ve X2 ana kolu veriyor: NSGA-II uzaklığı 0,00 / 0,07 / 0,13 % (önceden 0,00 / 0,06 / 0,28 %). (2) MILP süreleri makineye bağlı: çözücü tek çekirdeğe sınırlandırılmış olarak Intel i7-13620H üzerinde örnek başına 79–182 s. (3) Çıktılar `results/tables/` ve `results/summary/` yerine `results/review/` altında. (4) X3'te GA, PSO ve NSGA-II yeniden koşuldu; `wildfire` ortamında (numpy 2.4.6) değerler biraz farklı (aşağıda). (5) 93 arazöz analizi eklendi (§3.3).

İnceleme, makale devir paketine (12 Aralık) ve bu depodaki dosyalara dayanıyor. Ayrıntılı gerekçeler ve kaynaklar ayrı bir raporda (Orman yangını kaynak yerleşimi değerlendirmesi); burada yalnızca depoyu ilgilendiren kısım var.

## 1. Bu dalda ne değişti

| Dosya | Ne | Tür |
|---|---|---|
| `src/wfo/algorithms/local_search.py` | Greedy + tür içi takas (Teitz ve Bart 1968) yerel araması ve eşit bütçeli çok başlangıçlı sürüm | yeni |
| `src/wfo/algorithms/milp.py` | f1 için kesin çözüm (MILP, HiGHS; `scipy.optimize.milp`, yeni bağımlılık yok) | yeni |
| `src/wfo/experiments/review.py` | `friedman`, `baselines`, `synthetic` komutları (19 Aralık: `report`) | yeni |
| `tests/test_review.py` | 14 test: MILP = kaba kuvvet (`synthetic_tiny`), takas sonucu yerel optimum, bütçeler tam | yeni |
| `results/review/X1_friedman_subregion_blocks.*` | Friedman–Nemenyi, 4 alt bölge blok olarak | yeni çıktı |
| `results/review/X2_f1_optimality_gap.*` | f1'in optimuma uzaklığı, 12 gerçek örnek | yeni çıktı |
| `results/review/X3_synthetic_medium_f1_gap.*` | f1'in optimuma uzaklığı, sentetik örnek | yeni çıktı |
| `results/review/review_baselines.json` | X2'nin ayrıntıları (seçimler, süreler, tohumlar) | yeni çıktı |
| `results/review/review_summary.json` | Yukarıdaki komutların kaydı | yeni çıktı |
| `results/summary.md` | §5'te etiket açıklaması; §7 inceleme eklemeleri | düzeltme / ek |
| `configs/scenarios.yaml` | Yalnızca yorum satırları: 10 dk OGM hedefi, 2 dk açıklaması, 2008 planı | yorum |
| `docs/literature.md` | §9: eksik kaynaklar ve düzeltmeler | ek |
| `docs/decisions.md` | 2026-12-14 girdisi | ek |

`spec_hash` ayrıştırılmış config değerlerinden hesaplandığı için yorum değişiklikleri mevcut koşuları "stale" yapmaz.

## 2. Depoyu okuyunca paketten farklı çıkanlar

Paketi okurken eleştirdiğim bazı noktalar depoda zaten çözülmüş:

- **Ön kayıt.** Ön kayıt kayıtları koşulardan önce ayrı commit'ler olarak duruyor (örneğin `1bea068` Faz 6c ön kaydı, `223b25f` sonuçları). Bu, iç bir zaman damgası olarak işe yarıyor. Ancak depo 14 Aralık'ta GitHub'a gönderildi ve commit tarihleri yazarın makinesinden geliyor; dışarıdan doğrulanabilir bir kayıt sayılmaz. Makalede "pre-registered" yerine "protocol fixed before the runs (commit hash)" demek ve commit'leri listelemek daha güvenli.
- **Etiketler.** `summary.md` §2.3 olay düzeyindeki NSGA-II – mevcut yerleşim Wilcoxon testini ön kayıtlı, güven aralığını post hoc olarak doğru ayırıyor. §5'teki cümle bunu genel "post hoc" ifadesiyle karıştırıyordu; bu dalda açıklandı.
- **Duyarlılık sayısı.** `summary.md` "11 senaryo + eşik yeniden değerlendirmesi" diyor; T6'da 12 senaryo satırı × 4 örnek = 48. Doğru. Paketteki "11 × 4 = 48" yalnızca kısaltma hatası.
- **f2'nin dar cephesi.** decisions.md (2026-12-07) mugla_ref'te NSGA-II arşivinin f1 ve f2'de %0,7 / %0,6 yayılımla kaldığını ve kuralın orada tetikleneceğini zaten yazıyor. Bu, makalede açıkça tartışılmalı.
- **Kaynaklar.** `docs/literature.md` çoğu kaydı DOI'siyle doğru veriyor (Eren ve Tezcan 2026, PAJES dahil). Paketteki yazar-yıl biçimi karışıklık yaratıyordu.

## 3. Yeni analizlerin sonuçları

### 3.1 Friedman, 4 alt bölge blok olarak (X1)

Aynı alt bölgenin üç düzeyi talep hücrelerini, adayları, süre matrislerini ve doğrulama olaylarını paylaşıyor, yani 12 bağımsız blok değil. Alt bölgeler blok alınınca (N = 4) sıralama yine tam: χ² = 8,0, asimptotik p = 0,018, kesin p = 6/1296 = 0,0046. Nemenyi CD = 1,657; yalnız NSGA-II – PSO farkı (2,0) anlamlı, komşu çiftler (1,0) değil. Bu yüzden T4'teki "her çift farklı" sonucu 12 bloğun bağımsızlığına dayanıyor. Öneri: T4'ü ön kayıtlı haliyle bırakıp X1'i yanında duyarlılık olarak vermek ya da "NSGA-II ranked first on all 12 instances (4 independent sub-regions)" demek.

### 3.2 f1'in optimuma uzaklığı (X2 gerçek örnekler, X3 sentetik)

Örnek dosyaları (Mahmud'un 14 Aralık paylaşımı) önce doğrulandı: greedy 12 örneğin hepsinde Faz 6 greedy f1 değerini birebir verdi.

**Gerçek örnekler (X2).** MILP 12 örneğin hepsini örnek başına 79–182 saniyede (çözücü tek çekirdeğe sınırlandırılmış, Intel i7-13620H; `results/review/X_exact_gaps.csv`) kanıtlanmış optimuma çözdü. 20 tohumun medyanında optimumdan uzaklık (12 örnekte en düşük / medyan / en yüksek):

| Yöntem | Uzaklık (%) | Optimumu bulan koşu |
|---|---|---|
| NSGA-II | 0,00 / 0,07 / 0,13 | 60 / 240 |
| GA | 0,24 / 0,53 / 0,77 | 4 / 240 |
| PSO | 0,85 / 1,44 / 2,39 | 1 / 240 |
| Greedy | 0,23 / 1,11 / 4,51 | – |
| Greedy + takas (tek koşu) | 0,00 / 0,03 / 3,05 | – |
| Çok başlangıçlı takas (B = 50.000) | 0,00 / 0,00 / 0,08 | 154 / 240 |

Okuma:
- Paketteki sıralama f1'de de geçerli: NSGA-II üç metasezgiselin en iyisi ve optimuma çok yakın. İnceleme raporunda "basit yerel arama metasezgiselleri geçebilir" beklentisi tek koşuluk greedy + takas için tutmadı (R1_base'de %3,05 geride). Eşit bütçeli çok başlangıçlı takas ise 12 örneğin 11'inde NSGA-II medyanına eşit ya da daha iyi (istisna R2_high: %0,08'e karşı %0,07).
- Asıl önemli sonuç: alt bölge boyutunda f1 birkaç dakikada kesin çözülebiliyor. Makalede f1 için metasezgisel gerekçesi kurulamaz; gerekçe iki amaçlı cephe (f1, f2) ve il ölçeği üzerine kurulmalı. Bir hakem bu çözüm sürelerini kolayca yeniden üretebilir.

**Sentetik örnek (X3).** `synthetic_medium` üzerinde MILP optimumu buldu (f1 = 20,455; inceleme makinesinde 162 s, i7-13620H'de tek çekirdekte 148 s). 20 tohumun medyanında NSGA-II %0,26 (2 koşu optimumda), GA %1,13, PSO %3,6 geride (`wildfire` ortamı, numpy 2.4.6; inceleme makinesinde numpy 2.5.3 ile %0,19, %0,95, %3,9); greedy + takas bu örnekte optimumu buluyor. Gerçek örneklerdeki tablo daha karışık, bu yüzden makalede X2 kullanılmalı.

### 3.3 93 arazöz (19 Aralık kontrolü, `results/review/X_engines93.csv`)

Valiliğin açıkladığı 93 arazöz, K_a kuralıyla (yuvarlanmış 93 × w payı) R1–R4 taban örneklerine 27, 21, 20, 25 olarak dağıtıldı. 4 taban örneğin 56 doğrulama olayında (havuzlanmış):

| | 30 arazöz | 93 arazöz |
|---|---|---|
| a: mevcut yerleşim (gerçek üs ve kuleler, arazözler greedy) | 21,30 dk | 20,37 dk |
| b: gerçek üs ve kuleler, arazözler kesin optimum | 21,30 dk | 20,37 dk |
| c: üç tür serbest, f1 kesin optimum | 18,55 dk | 18,33 dk |
| c − a (%95 GA, bootstrap, T5 yöntemi) | −2,75 (−4,02; −1,50), Wilcoxon p = 0,0003 | −2,05 (−3,38; −0,77), p = 0,008 |
| 20 dk içinde, a → c | %46 → %71 | %50 → %71 |

- 30'dan 93 arazöze geçiş mevcut yerleşimin ortalama süresini 0,92 dk azaltıyor (yuvarlanmamış değerlerin farkı).
- b, 8 durumun 6'sında greedy ile aynı arazöz noktalarını seçiyor (iki istisna R3_base).

## 4. Açık kalan bulgular (bu dalda çözülmedi)

Öncelik sırasıyla; ayrıntı ve kaynaklar değerlendirme raporunda.

1. **Karşılaştırmanın tasarımı.** GA ve PSO ağırlıklı toplamla, bütçeyi 5 ağırlık vektörüne bölerek çalışıyor; NSGA-II 400 nüfusla bütün bütçeyi iki amaca harcıyor ve ölçüt arşiv HV'si. Sıralamanın bir kısmı bu tasarımdan geliyor. Seçenekler: tek amaçlı f1 karşılaştırması (aynı bütçe, X2 ile birlikte) ve aynı ayarlarla çok amaçlı rakipler (MOEA/D, SMS-EMOA).
2. **Mevcut yerleşim.** Model ilde 28 kule ve K_a = 30 kullanıyor; Muğla Valisi'nin 20 Temmuz 2026 açıklamasında 36 kule (17'si kameralı), 5 kamera noktası ve 93 arazöz var. 2,7 dakikalık kazanç modelle hesaplanmış bir süre ve büyük olasılıkla üst sınır. Gerçek sayılarla bir taban senaryosu ve "mevcut ağa k yeni tesis ekleme" senaryosu önerilir.
3. **Doğrulamanın dili.** FIRMS, Türkiye'de 10 ha üstü yangınların yaklaşık dörtte birini yakalıyor (Coşkuner 2022). Doğrulama olayları "kaçan yangınlar" olarak tanımlanmalı; "reached fires faster" yerine "model-estimated response time".
4. **Parametre kaynakları.** 15 dk hedefi ve 2 dk tespit açıklaması (bkz. `configs/scenarios.yaml` yorumları, literature.md §9.3).
5. **Rüzgâr, kapasite, eşzamanlı yangınlar.** Sınırlılıklar bölümünde açıkça yazılmalı (Muğla'da 29 Temmuz – 12 Ağustos 2021 arasında 75 yangın).
6. **Ders.** ★ sapmalar hocaya bildirilmedi (decisions.md 2026-12-09). Ders raporu teslim edilmeden önce bildirilmesi önerilir.

## 5. Bu ortamda test durumu

`pytest -q`, GIS kütüphanesi (shapely, geopandas, rasterio) gerektiren 6 test dosyası hariç, numpy 2.5.3 ile: 363 geçti, 3 başarısız, 4 atlandı. Başarısızların hiçbiri bu daldaki değişikliklerden değil: ikisi eksik paketlerden (`check_env`, `shapely` gerektiren test), biri `test_greedy_matches_step_by_step_brute_force` (numpy 2.5'te `synthetic_tiny` üzerinde iki helibase arasında yuvarlama eşitliği). `wildfire` ortamında (numpy 2.4.6) tam test takımı yeniden çalıştırılmalı.

19 Aralık 2026: `wildfire` ortamında (numpy 2.4.6) tam test takımı geçiyor. Greedy artık f1 değerleri 1e-12 içinde eşit olan adaylardan en düşük indeksliyi seçiyor (decisions.md 2026-12-19); numpy 2.5.3 ile yeniden denenmedi.
