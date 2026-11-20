# Hissiyat birleşik ürün tasarımı ve uygulama planı

20 Kasım 2026 · B0 tamamlandı · B1 ve sonrası için uygulama onayı gerekli

Dayanaklar [20 Kasım bağımsız denetimi](../audits/hissiyat-comprehensive-product-audit-2026-11-20.md) ve [Google Trends API entegrasyon kararı](hissiyat-trends-api-integration-decision-2026-11-20.md). Aşağıdaki rota, sözleşme, depolama ve kabul kararları hedef tasarımı anlatır. Mevcut özellik, izin ve denetim kanıtı kaynak tablosunda ayrıca belirtilmiştir.

## 1. Ürün kararı ve ilk teslim kapsamı

Hissiyat, kullanıcının bir araştırma sorusunu **uygun ve izinli bir kanıt kaynağıyla eşleştirdiği, kapsamı onayladığı ve tekrar inceleyebildiği bir araştırma çalışma alanı** olacak. Ürünün birincil birimi **araştırma çalıştırması**. Hazır vaka, kullanıcının dosyası ve gelecekteki yetkili veri edinimi aynı sonuç sözleşmesine ulaşır. Her yol kendi ölçme yöntemini, kapsamını ve kullanım koşullarını taşır.

Ana sayfanın birincil eylemi **Araştırma sorusu seç**. Kullanıcı hazır soru veya konu girebilir. Sistem yalnızca katalogdaki uygun kaynakları önerir ve önerinin gerekçesini gösterir. Kullanıcı isterse doğrudan **Kaynakları incele** yoluyla katalogdan başlar. Bu, denetimde önerilen kaynak şeffaflığını korurken araştırma sorusunu ana deneyimin başlangıcına taşır. Vaka, dosya ve simülasyon ayrı giriş koşulları olan yollar. Simülasyon, ayrı ve açıkça işaretlenmiş bir laboratuvar.

| Ürün sınırı | İlk yerel teslimde |
| --- | --- |
| **Gerçek, kullanıcı güdümlü analiz** | Arama ilgisi için **koşullu API-first**. Doğrulanmış ölçüm, izinli yerel özet ve çalıştırmaya ait kapsam onayı varsa resmî Trends API tercih edilir. Kullanıcı, uyumlu Explore bağlantısı ve sağlama hakkına sahip CSV ile aynı araştırma akışında alternatif bir kaynak seçebilir. |
| **Gerçek, tekrar incelenebilir araştırma** | Pol.is 92 ve Civil Comments’ın mevcut ücret ve iş fırsatı toplulaştırmaları. Her biri tanımlı soru, provenance ve yöntemle açılır. CareerNet’in izinli toplu önizlemesi yöntem bağlamında kalır. |
| **Devam eden çalışma** | Birden çok ayrı sonuç, yenileme, TR/EN geçişi, yeni araştırma için önceki kapsamı kopyalama ve yerel oturum içinde yeniden açma. Hakları izin veren özetlerin süreçler arası açılması ayrı aşamada. |
| **Yöntemler ve kurgu** | Mevcut kurgu tartışma ve yerel analiz araçları ayrı laboratuvar yolunda. Canlı veya gerçek çağdaş bulgu etiketi almazlar. |
| **AI ve işletim** | Model çalışmadan soru, grafik, hesap ve kanıt kullanılabilir. Doğrulanmış ve seçilebilir anlatım ayrı iş. İlk yerel teslim için mevcut Next.js/FastAPI sınırı ve mevcut veri sözleşmeleri temel alınır. |

Resmî Trends’in katalog ve sözleşme hazırlığı B1’de, yerel ortak sonuç yoluna entegrasyonu B2’dedir. Ölçüm veya özet hakkı açık kaldığında B2’nin çalışır yolu Explore CSV’dir. Hazır vakalar ilk sonuç düzenini doğrular. Sonraki büyüme, uygun bir yerel tarihsel arşivde yeni kapsam seçimi ve ayrı izinli bir çağdaş sosyal metin pilotuyla ilerler. Genel ağ araması ve birleşik kamuoyu puanı ilk teslim kapsamı dışındadır.

## 2. Kullanıcılar ve ana araştırma yolculukları

| Yol | Başlangıç ve adımlar | Başarı ve toparlanma |
| --- | --- | --- |
| **J1 · Sosyal bir soruyu kanıt üzerinden anla** | İlk ziyaretçi tarihsel katılım sorusunu seçer → katalog Pol.is sabit vakasını ve tarihi gösterir → vaka sonucu açılır → oy şeridini klavyeyle inceler → kaynağı ve örneklem sınırlarını bulur. | 315 kayıtlı yanıtın 224 katılma, 54 katılmama, 37 pas olduğunu ve bunun 92 numaralı ifadeyle sınırlı olduğunu anlatır. Güncel genel AI deneyimi sorarsa uygun çağdaş kaynak durumu açıkça gösterilir. Vaka ancak kullanıcı seçerse açılır. |
| **J2 · Arama ilgisi sorusunu araştır** | Öğrenci “Arama ilgisi dönem içinde nasıl değişti?” sorusunu seçer. **J2a** uygun API koşullarında tek arama terimi, ülke ve tamamlanmış ayları seçer → ölçü/kapsamı ve yerel izin durumunu görür → ayrı onaylı kapsamı dosyasız çalıştırır → izinli özeti açar. **J2b** Explore bağlantısını girer → kapsamı görür → izinli CSV’yi ve aynı grafik onayını sağlar → sonucu açar. | API yolunda istenen ve doğrulanan kapsam, gözlenen dönem, ölçü ve izinli özet görünür. CSV yolunda dosya hatası alan bazlıdır, 61 günlük Türkiye serisi tarihsel CSV kabulüne bağlanır. Her iki yolda da TR/EN, yenileme ve ikinci çalışma önceki sonuç kimliğini korur. API kapalıysa neden ve elle CSV’ye geçiş görünür. |
| **J3 · Bir araştırma bulgusunu denetle ve genişlet** | Akademik kullanıcı Civil Comments’ta ücretler veya iş fırsatları sorusunu seçer → tarihsel toplulaştırmayı açar → örneklem, karar kuralları ve metrikleri inceler → yöntem kaydını bulur → desteklenen sonraki araştırma sorusunu taslak olarak açar. | 2/100 ve 1/76 değerlerinin ayrı seçili örneklemler olduğunu, ARI’nin yöntem bölmeleri arasındaki uyumu ölçtüğünü açıklayabilir. Yeni örnekleme hazır olursa katalog yerel arşiv veya kapsam izni önkoşulunu gösterir. |

J1’in konusu kapsam dışına çıktığında sistem **Karşılanamayan soru** durumunu korur. Uygun hazır vaka, kendi dosyasını sağlama yolu ve açık kurgusal laboratuvar ayrı seçeneklerdir. Hiçbiri seçili sorunun gerçek cevabı olarak otomatik çalıştırılmaz.

## 3. Bilgi mimarisi ve rota sözleşmesi

Gezinme **Araştırma**, **Kaynaklar**, **Sonuçlar**, **Yöntem** ve dil seçiciden oluşur. **Sonuçlar** yerel veya yetkili çalışma alanında görünür. Laboratuvara ana sayfadan ikincil bağlantı ve Yöntem’den erişilir. Rotalar `/{locale}` ile başlar, varsayılan dil Türkçe kalır. Ürün metni TR ve EN anahtarlarıyla birlikte eklenir.

| Rota | Görevi ve sahip olduğu durum | Geçiş kararı |
| --- | --- | --- |
| `/` | Ürün vaadi, kullanılabilir yollar, tek bir hazır örnek. | Ana sayfadan gömülü genel sorgu ve tekrar eden Pol.is grafik kartları çıkar. |
| `/research`, `/research/{draftId}` | Soru → kaynak → kapsam → çalıştırma. API ve CSV aynı arama ilgisi sorusunun ayrı kaynak seçenekleri. Taslak aynı oturumda sürdürülür. | Eski `/?source=trends`, dili koruyarak `/research?preset=explore` yoluna gider. `preset` yalnız sabit anahtar alır. API’nin önerilmesi sunucu koşullarına bağlıdır. |
| `/catalog`, `/catalog/{sourceId}` | Kaynak listesi ve ayrıntı. Kanıt türü, mevcut kapsam, gerçek/kurgu, erişim koşulu, ölçü ve sınırlama. | Eski `/cases` bağlantısı `/catalog?view=cases` filtresine gider. Kaynak ayrıntısı tek kayıt üzerinden üretilir. |
| `/cases/polis`, `/cases/comments` | Hazır vakalar. Kaynağa bağlı sabit revizyon ve ortak sonuç görünümü. | Mevcut bağlantılar korunur. Civil kartı iki toplulaştırmaya aynı ölçüm düzeniyle erişim verir. |
| `/results`, `/results/{runId}` | Yetkili yerel sonuç geçmişi. Sonuç kapsamı, kanıt, açıklama durumu ve **Kapsamı yeni çalışmaya kopyala**. | Kapsam ve metrikler çalıştırma kimliğinden gelir. Formdaki geçici değerler sonucu değiştiremez. |
| `/methods` | Örnekleme, haklar, yöntemin sürümü, değerlendirme ve sınırlamalar. | `#historical-methods` bağlantısı korunur. Mevcut analiz araçları burada bir bağlantıyla temsil edilir. |
| `/lab` | Kurgu etiketi, hazır simülasyon kapsamı, yerel metin analizi ve gerekirse eski sentetik ölçüm örnekleri. | Eski `/?source=simulation`, `/lab?preset=community` yoluna gider. Desteklenen kurgusal sonuçlar da ortak sonuç görünümünü kullanır. |

Dil seçici aynı belge veya nesne kimliğini korur. Geçerli sabit `preset`, `view` ve kanıt bağlantısı parçası korunabilir. Kullanıcı sorusu, özgün Explore URL’si, dosya adı, izin ve kimlik bilgileri sayfa URL’sine girmez. Kimlikler opaktır ve erişim kararı oturum sahipliğinden bağımsız olarak her istekte uygulanır. Geçersiz kimlik veya başka oturum kapsamı aynı genel 404 görünümünü kullanır.

## 4. Ekran taslağı

| Ekran | Ekranda yukarıdan aşağıya | Ana eylem ve özel durum |
| --- | --- | --- |
| **Ana sayfa** | Tek cümlelik vaat → **Araştırma sorusu seç** → üç kısa yol kartı. Hazır vaka, arama ilgisi araştırması, kurgusal laboratuvar. Arama ilgisi kartında uygun API koşulu veya CSV seçeneği. İkinci ekranda tek örnek. | İlk bakışta gerçek ve kurgu ayrımı. API koşulu eksikse çalışır CSV yolu görünür. Yerel modda **Araştırma sorusu seç**, yalnız-okunur modda **Hazır vakaları incele**. |
| **Soru** | Hazır soru türleri → isteğe bağlı “Katalogda konu ara” alanı → yorumlanan ölçüyle ilgili seçim. | Örneğin “Yapay zekâ” girilince arama ilgisi ile bildirilen deneyim arasında seçim. İkincisi için uygun gerçek kaynak yoksa açık bekleme durumu. |
| **Kaynak seçimi ve katalog** | Uyumlu ve kullanılabilir kartlar önce → eksik önkoşulu olanlar → kapsam dışı veya kapalılar. Kartta etiket, dönem/yer/dil, yapılabilen analiz, verinin kimden geleceği. | **Bu kaynakla devam et**, **Dosyamı hazırla**, **Kapsamı incele** eylemleri duruma göre değişir. Kullanıcı yetki eksikliği nedeniyle seçim yaptıktan sonra 403’e bırakılmaz. |
| **Kapsam ve çalıştırma** | Soru ve kaynak özeti → kaynak alanları → ölçü, işleme ve saklama özeti → **Çalıştır**. API’de terim, ülke, iki ay sınırı ve ayrı sunucu izni. CSV’de bağlantı → dönem ve konum önizlemesi → dosya → aynı grafiği onayla. | Tarih, biçim, yerel izin ve sağlayıcı hataları ayrıdır. Aktif işte son durum ve güvenli iptal. Kaynak değişimi açık kullanıcı eylemidir. |
| **Sonuç** | Dondurulmuş soru ve kapsam → ölçülen kısa cevap → izinli ölçüm görünümü → tek kanıt/yöntem bölümü → varsa isteğe bağlı açıklama. CSV için seri grafiği ve tablo. API için izinli toplu özet, doğrulanmış dönemin ve arama ilgisi ölçüsünün etiketi. | **Kapsamı kopyala** veya **Kanıtı incele**. Veri yetersiz, ölçü bilinmiyor, gösterim doğrulanmadı ve model kullanılamıyor ayrı durumlar. Geçerli önceki sonuç başarısız yeni istekle kaybolmaz. |
| **Yöntem ve laboratuvar** | Yöntem’de kanıt türü, örneklem, sürüm ve doğrulama. Laboratuvarda kullanım kapsamı, gerçek/kurgu işareti ve model durumu. | Yöntem’den ilgili vakaya dönüş. MiniLM yoksa isteği göndermeden açıklama ve kullanılabilir NMF seçimi. Eski pano tutulursa çeviri sağlayıcısı tamamlanır. |

Mobil sıralama aynı kalır. Kaynak durumu ve birincil eylem, grafiğin veya uzun yöntem metninin arkasına taşınmaz. Oy şeridinde kategori, sayı ve payda birlikte bulunur. Zaman çizelgesinde dönem etiketleri, seçili konum, boş/gizli değer ayrımı ve tablo eşleniği vardır. Yöntem panelleri açıldığında da yatay belge kaydırması oluşmamalıdır.

## 5. Kaynak ve analitik strateji

| Kanıt kaynağı | Mevcut kanıt ve ilk ürün kullanımı | Sonraki etkinleştirme kapısı |
| --- | --- | --- |
| **Explore CSV** | Önceden doğrulanmış gerçek kullanıcı verisi. Bağlantı ve dosya eşleşirse desteklenen başka araştırma kapsamlarında da zaman serisi, uç farkı, tepe/dip ve eksik değer analizi. | Mevcut biçim/scope kontrolleri yeterli başlangıçtır. Kaynak atfı kullanıcı beyanı olarak gösterilir. İzinli ortak dışa aktarım içindeki uyumlu seriler dışında mutlak kıyaslamaya izin verilmez. [İş akışı](../real-research-reports.md). |
| **Pol.is Biodiversity HiveMind** | CC BY 4.0 olarak kaydedilmiş tarihsel 92 numaralı ifade ve uzlaştırılmış oy dağılımı. 91 kapsam dışı. Yalnız izinli vaka ve atıf. | Ek hazır ifadeler için ayrı sabit sürüm, oy uzlaştırması, örneklem ve ifade gösterim koşulu gerekir. Özel arşiv dizininin varlığı tek başına erişim yetkisi sağlamaz. [Kaynak kaydı](../opinion-evidence.md). |
| **Civil Comments/Jigsaw** | CC0 1.0 olarak kayıtlı arşivden mevcut iki toplulaştırma. İzin ve yeterli yerel dosya varsa, bu arşiv sorgu ve tarih seçmeli ilk yerel tarihsel metin adayıdır. | Onaylı yerel arşiv, sürüm ve SHA-256, işleme/çıktı/saklama kararı, sınırlı kapsam, dil ve tarama bilgisi. Erişim yoksa hazır toplulaştırmalar açık kalır. Sıfır yeni indirme varsayılır. [Örnekleme](../civil-policy-comparison.md). |
| **CareerNet ve Khamis** | CareerNet’in izinli toplu yöntem/insan değerlendirmesi ve önceki Khamis fizibilitesi akademik bağlam. Özel korpus ve tekil inceleme kararları ürün indeksine alınmaz. | Bağımsız işleme ve yeniden gösterim yetkisi ile yeni değerlendirme tasarımı gerektirir. İlk yeni veri akışının bağımlılığı değildir. [Denetim](../audits/hissiyat-comprehensive-product-audit-2026-11-20.md#10-kaynak-izin-bilimsel-geçerlilik-ve-veri-stratejisi). |
| **Resmî Google Trends API** | Hesap etkin. İzinli iki `v1beta` 200 yanıtının ardından kalan engel, normal oturumda kapsam izni ve araştırma gösterimi için yanıt anlamı/özet sözleşmesi. Katalogda **Erişim var, ölçüm/özet koşulu bekleniyor**. | B1 belge ve durum hazırlığı, B2 ortak çalışma akışı. Doğrulanmış anlam, izinli yerel özet, kota ve tek kullanımlık tam kapsam onayıyla birincil arama ilgisi kaynağı. İlk gerçek kabul TR. Kamu paylaşımı ve kalıcılık ayrı. [Entegrasyon kararı](hissiyat-trends-api-integration-decision-2026-11-20.md). |
| **Çağdaş tartışma** | Lemmy ve Bluesky sınırlı metadata denemeleri kayıtlı. Wikimedia tek sayfalık pilot. YouTube kurgu ayrıştırması ve izin hazırlığı. Geniş güncel sosyal metin kaynağı ilk sürümde kapalı. | İlk aday tek Lemmy.World yorum pilotu, sağlayıcı uygunluğu, işleme dayanağı, yayın koşulu, dil ve örneklem yeterliliği ayrı doğrulanırsa. Önceki dört uygun yorum tematik analiz için yetersiz. Wikimedia kapsamı önceden doğrulanan sayfanın dışına taşınmaz. [Çağdaş veri protokolü](../contemporary-discussion.md). |
| **Kurgusal veriler** | Sabit tartışma, oy, Trends ve eski gösterim fikstürleri. Sonuç semantiği ve yetersizlik sınamaları. | Gerçek sonuçlarla karışmadan yöntem gösterimi. Tarih veya kaynak etiketi kurgu durumunu gizleyemez. |

**Ölçü ayrımı.** Oylar yanıt sayısı ve paydası, Explore CSV isteğe göre normalize edilmiş 0–100 endeksi, resmî API kendi doğrulanmış arama ilgisi ölçüsü, tarihsel metinler örüntü eşleşmesi, yayın zaman çizelgesi seçilen kayıt sayısıdır. İlk kapsamda birleşik puan, API–CSV ve çapraz kaynak karşılaştırması yapılmaz. Arama ilgisi nüfus görüşü, yaşanmış deneyim ve mutlak arama hacminden ayrı tutulur. Metin analizinde İngilizce uygunluğu, seçim kuralları ve metin sınırları ekranda yer alır. Mevcut tartışma gruplamasında en az 12 uygun belge şartı korunur. Sonlu kaynak sınırı, aynı konu benzerliği ve yetkili veri bile temsili bir örneklem veya nedensel çıkarım oluşturmaz.

## 6. Soru eşleştirme, ön kontrol ve çalıştırma

1. **Soru türü seçilir.** Vaka yanıt dağılımı, arama ilgisi ve metinde açıkça görülen örüntü ilk editoryal soru türleri. Serbest konu metni yalnızca katalog başlığı, kısa etiketi ve elle onaylı TR/EN eş anlam sözlüğünde kullanılır. Otomatik öneri, kullanıcının asıl ifadesini veya araştırma terimini değiştirmez.
2. **Katalog karar verir.** Soru türü → uygun kanıt türü → katalogdaki tarih, dil ve coğrafya → erişim ve işlem izinleri → eksik girdi. UI’da uyumluluk ve kullanılabilirlik ayrı gösterilir. Sonuç sırası kullanılabilir ve uyumlu, girdi gereken, izin bekleyen, kapsam dışı. Uygun kaynak çıkmazsa seçenekler gerekçeleriyle görünür, herhangi bir sağlayıcı tetiklenmez.
3. **Sunucu ön kontrolü doğrular.** Tek kaynak ve analiz seçilir. Tam kapsam, yetki, kaynak sürümü, numune/ölçek ve tutulacak çıktı belirlenir. Yetkisiz kapsamda işlem durur. Kullanıcı tarih değiştirdiğinde veya dosya değiştirdiğinde eski onay yeni kapsama taşınmaz.
4. **Çalıştırma ve sonuç.** Onaydan sonra kaynak adaptörü bir kez çalışır. Alınan, elenen, seçilen ve analiz edilen belge sayıları yalnız anlamsal olarak geçerli kanıtta tutulur. Tarihsel proje kayıtları seçilmiş toplulaştırma olarak açılır. Boş ve yetersiz durumlarda gerçek kabul bilgisi korunur, grafik veya model çağrısı ancak kanıt uygunsa olur.

**Durum sözleşmesi.** Katalogda `ready` (bu kip ve kapsamda çalışır), `input_required`, `approval_required`, `semantics_unverified`, `display_unverified`, `unavailable`. Uyumluluk ayrı alan olarak uygun, kapsam dışı ya da teyit gerekiyor. Kaynak kartları hazır vaka, dosya ve kurgu niteliğini erişim durumundan ayrı taşır. Trends’in kayıtlı Alpha erişimi, sunucu yapılandırması, ölçüm ve gösterim kararı ile tek kullanımlık kapsam izni ayrı bilgiler. Ön kontrol, sayfa veya dil değişimi sağlayıcıya çağrı yapmaz. Kaynak onayı ile Qwen/MiniLM sağlığı ayrı gösterilir. Sunucu tüm değişken durumlarda son otoritedir.

## 7. Sonuç ve oturum sözleşmesi

| Nesne | Karar |
| --- | --- |
| **Kaynak bildirimi** | Sabit kaynak kimliği ve revizyonu, kanıt türü, gerçek/kurgu, katalog kapsamı, desteklenen soru/işlem ve birim, izin durumu ve sonraki adım. Hak kararına atıf sunucuda kalır. Kayda ait gizli bilgiler istemciye yansıtılmaz. |
| **Taslak** | Opak `draftId`, yerel oturum, soru türü ve metni, kaynak, seçili dönem/dil/yer, alan doğrulama durumu. Dil görüntü özelliğidir, araştırma dili ayrı alandır. Seçilen dosya baytları geçici giriş olarak tutulur. Dosya seçimi sonrası yenilemede gerekirse dosya yeniden istenir. |
| **Çalıştırma** | Opak `runId`, oturum ve taslak kimliği, dondurulmuş soru/kapsam, kaynak ve yöntem sürümü, zaman, veri sınıfı, gösterilebilir sonuç ile `EvidencePackage` bağlantısı. Kanıt kimliği ve sonuç kimliği ayrıdır. API kaydı ayrıca doğrulanmış ölçüm sözleşmesi ve izinli özet alanlarını bağlar. Kanıt verisi sunucuda ilişkilendirilir. |
| **Sonuç görünümü** | Tek şablon. Soru ve kapsam → kısa deterministik bulgu → izin, ölçü ve tipe uygun görünüm → kaynak ve sınırlama → varsa model açıklaması. API özeti istenen ve doğrulanmış kapsamı, gözlenen dönemi ve paydayı ayırır. Ham nokta dizisi veya CSV ölçeği bu görünüme geçirilmez. |
| **AI işi** | Çalıştırma/kanıt kimliği, dil, yöntem/prompt sürümü, doğrulama durumu. Farklı dilde açıklama ayrı alt sonuçtur. Analiz çıktısına geri yazılmaz. |

**Yaşam döngüsü.** `draft → validated → queued/running → completed`. Son durumlar ayrıca `insufficient`, `failed` ve `cancelled`. `expired` erişim durumu. Tamamlanan kapsam ve olgular değişmez. Tekrar çalıştırma veya taslağı kopyalama yeni kimlik yaratır. Yeni istek eski sonucu sonlandırmaz. Çift tıklama aynı oturumda aynı çalıştırmayı döndürür. İptal sonrası geç kalan cevap iptal edilmiş çalıştırmayı tamamlanmış sayamaz. Başlamış harici isteğin gerçekten durdurulduğu teyit edilmeden “sağlayıcı isteği iptal edildi” sözü verilmez. Başarısız veya süresi dolmuş çalışma otomatik harici yeniden deneme yapmaz.

**İlk gerçek oturum sınırı.** Yerel FastAPI sürecinde sahipliğe göre ayrılmış, süreli ve boyutu sınırlı toplu sonuç belleği. Önerilen ilk değerler oturum başına 20 tamamlanmış çalışma, toplam 8 MiB güvenli sonuç yükü ve en çok 24 saat mutlak saklama. Bu değerler ölçülene kadar üst sınırdır. Kaynağa ait daha kısa sınır üstün, süreç kapanınca bu bellek silinir. Süresi dolan sonuç okunamaz ve sonraki temizlikte kaldırılır. Kota dolunca kullanıcı eski bir çalışmayı siler veya sürenin dolmasını bekler. Başka geçerli sonuç kendiliğinden kaybolmaz. Yenileme ve aynı oturumun diğer sekmesi bu süre içinde aynı sonuca erişir. Bir çalıştırma yalnız kendi kanıtıyla yorumlanır. Yeni çalışma yolları için tek `app.state.interpretation_evidence` değişkeni yerine çalıştırmaya bağlı kayıt kullanılır.

**Süreçler arası yeniden açma.** Ayrı yerel teslimde yalnız izinli sonuç için **Özeti yerelde sakla**. Kapı açılırsa sahibi tarafından seçilen, Git dışı, eşitlenmeyen ve erişimi kısıtlı konuma sürümlü toplulaştırma yazılır. Yeniden açış uygulamanın kendi yerel arşiv kaydını, şemayı, süreyi ve kaynak kararını denetler. Dışarıdan rastgele seçilen bir özet doğrulanmış sonuç olarak içeri alınmaz. Silme ve sona erme görünür. Ham CSV, nokta nokta API değerleri, üçüncü taraf metin ve tekil kodlama saklanmaz. Seri grafiğinin yeniden oluşturulması gerekiyorsa orijinal dosya yeniden seçilir, parmak izi ve kapsam eşleşmeden çalışma aynı sonuç diye gösterilmez. Kamuya dışa aktarım ve bir kullanıcıdan diğerine paylaşım bu teslimin kapsamı dışında. [Mevcut kanıt tasarımı](../local-research-interpretation.md).

## 8. AI, doğrulama ve bağımsız F03 güvenlik işi

### B0 ile tamamlanan F03 güvenlik sınırı

**V1 serbest metin yolu sunucuda kapatıldı.** Bilinen örnekte 19 alınan ve 16 seçilen belgenin rolleri ters çevrildiğinde her iki sayının da olguda bulunması eski kontrolü geçirdi. B0 doğrulanabilir çıktı ailesini daralttı.

- Backend’in ortak üretim girişinde izinli V2 cümle planı bulunursa yalnız mevcut V2 doğrulamasıyla devam et. Plan yoksa **model çağrısından önce** `422 interpretation_not_supported` ile sonlandır. Boş kayıt, eski kanıt, izin ve hedef kontrolü korunur. İstemci bayrağı, hata, dil seçimi veya timeout V1’e geçiş açamaz. Doğrudan backend girişleri ve varsa başka üreticiler de aynı kontrolü kullanır.
- Next proxy, backend yerel durum yanıtında V2'ye özel üretim desteği bildirmeden üretim isteği göndermez. Proxy ve istemci yalnız izinli V2 sürümü ve mevcut doğrulama sözleşmesini kabul eder. Sürümler uyuşmazsa açıklama kapalı kalır. Desteklenmeyen aile bir cümleyle açıklanır, deterministik sonuçlar ve kaynak kanıtı erişilebilir kalır. Önceden kalmış V1 metni aktif doğrulanmış açıklama olarak sunulmaz. Araştırma kaydı silinmez.
- Civil, diğer eski metin ve resmî API gibi V2 planı olmayan durumlarda AI yorumu kapalıdır. B2’de deterministik resmî API özeti bu kurala uyar. V2’nin tam seçenek doğrulaması olan Pol.is 92, uygun CSV ve desteklenen kurgu senaryosu korunur. [Yerel yorum sözleşmesi](../local-research-interpretation.md#generation-and-checks), [ortak üretim girişi](../../backend/app/core/local_interpretation.py), [V2 planı](../../backend/app/core/interpretation_answer.py).

F03 kapatma kanıtı Hissiyat’ın ileriki uygulama işlerinde ilk kontrol noktasıdır. Rolü ters çevrilmiş 19/16 örneği, doğru iki sayı içeren yanlış yüzde/birim, tarih veya coğrafya, yanlış payda ve kaynak, bilinmeyen sürüm ve V2 planı yokken `request_model` çağrı sayısının sıfır olması test edilir. Gerçek veri veya gerçek model bu negatif testler için gerekmez. V2 olumlu kontrol ve sonuç sayfası erişimi gerçek tarayıcıda ayrıca sınanır.

### AI’nın rolü ve değer eşiği

- Deterministik katman uygun kaynak, ölçü, sayı, payda, kapsam ve çekirdek cevabı üretir. AI opsiyonel olarak bunu daha anlaşılır dile aktarır. Soru eşleştirme, kaynak izni, analiz, güvenlik elemesi veya nedensel çıkarım modelin görevi değildir.
- V2 kullanıcıya **Yerel AI, doğrulanmış cümle seçeneklerinden açıklamayı oluşturdu** olarak tanımlanır. Prompt yalnız izinli toplu olguları alır. Serbest soru, üçüncü taraf ham metin, ham seri, özel yol ve kimlik bilgisi prompta girmez.
- Gelecekte daha esnek anlatım gerekiyorsa model yalnız yapılandırılmış iddia seçer. Her iddia `factId`, metrik, sayısal rol, birim, dönem/yer, payda ve kaynakla bağlanır. Karşılaştırma yönü ve aritmetik sunucuda hesaplanır. Sunucu kabul edilen iddiayı biçimlendirir. Bu iş için birincil teslimde V1 yeniden açılmaz.
- İki sabit vaka üzerinde aynı kanıttan deterministik ve AI anlatımı kör görevle kıyaslanır. Sunum sırası dengelenir. Görev, bulguyu, paydayı ve çıkarım sınırını yazmak. Küçük pilotta güvenlik vakalarında **sıfır desteklenmeyen iddia** zorunlu. Aynı veya daha yüksek doğrulukta en az iki ek görevin bağımsız tamamlanması ya da medyan anlama süresinde en az %20 iyileşme ürün hedefi. Bu eşiğin altında AI ikincil, varsayılan kapalı kalır. Sonuçlar örneklem büyüklüğü, görev süresi ve hata türleriyle raporlanır.


## 9. Yeniden kullanılacak ve değişecek bileşenler

| Mevcut alan | Karar | Uygulama sınırı |
| --- | --- | --- |
| `app/core/research.py`, Pol.is, Civil, Trends adaptörleri | **Yeniden kullan.** | Örnekleme, ayrıştırma, izin, boyut, coğrafya ve güvenlik kontrolleri adaptörde kalır. Kullanıcıya görünen katalog ölçütleri aynı kurallardan veya bunların sürümlü bildirimininden beslenir. Uygulamaya genel web toplayıcı eklenmez. |
| `research_evidence.py`, `imported_evidence.py` ve ön yüz projeksiyonları | **Genişlet.** | Mevcut olgu ve provenans biçimini koruyup çalıştırma kimliğini ilişkilendir. Eski paketler için tek dönüşüm. CSV ve vaka için ayrı sayı hesabı veya üçüncü doğrulama katmanı eklenmez. |
| `ResultLead`, `VoteChart`, `TrendPlot`, kanıt grafikleri | **Koru ve ortak sonuçta kullan.** | Tek sonuç şablonu. Yığılmış oy, izinli CSV çizgi serisi ve tartışma için tipe özgü grafik bileşeni. API için ilk yüzey toplu özet. Grafik seçimini sonuç türü ve gösterim hakkı belirler. Tablo ve klavye desteği aynı grafiğin parçası. |
| `TopicResearch`, kaynak seçicisi ve gömülü ana sayfa formu | **Böl ve değiştir.** | Soru/katalog eşleştirme, kaynak kapsam formu ve çalıştırma görünümü ayrı sorumluluk. Eski form, kapsanan yollar kanıtlandıktan sonra ana sayfadan kaldırılır. İki paralel ürün formu bırakılmaz. |
| `TrendsCsvResults`, `PolisResults`, `TrendsOfficialResult` | **Ortak sonuç düzenine taşı.** | Mevcut bilimsel görüntüleme mantığı tipe özgü görünümde kalır. Resmî API kapalıyken ürün kataloğunda durum kartı görülür. Kaynak serisi tarayıcıya veya grafiğe uydurularak geçirilmez. |
| `product-cases.tsx`, vaka sayfaları ve Civil karşılaştırması | **Birleştir.** | Aynı kaynak bildirimi katalog kartını ve aynı sonuç şablonu vakayı besler. Özel vaka rotaları ve atıf bağlantıları korunur. Ayrıntılı akademik karşılaştırma Yöntem’de. |
| `ResearchInterpretationAI`, V2 ve llama.cpp | **Filtrelenmiş ikincil seçenek olarak koru.** | F03 önce. Model erişilemezse çalışma alanı açılır. Model UI’si kanıtı kopyalamaz ve sonucu değiştirmez. MiniLM ve Qwen sağlığı ayrı. |
| `LanguageSwitcher` ve `next-intl` | **Koru, bağlamı onar.** | Bağlamı koruyan locale değiştirme. TR/EN açılır panel mesajları tam. `Dashboard` sağlayıcısı, eski pano taşınıncaya kadar korunacaksa bir kez düzeltilir. |
| Sentetik pano, eski örnek başlıkları ve tekrar eden kartlar | **Laboratuvara sınırla veya görünümden çıkar.** | Tutulan bir sentetik pencere yöntem açıklamasına bağlanır. Ayrı bir araştırma sonucu veya gerçek canlı gösterge gibi sunulmaz. |
| PostgreSQL şeması ve denetimli sentetik ingestion | **Mevcut sınırda koru.** | Yerel oturum ve ilk yeniden açma özelliği yeni şema gerektirmez. Sonraki çok kullanıcılı karar, mevcut araştırma şemasını sessizce iş deposuna dönüştürmez. |

**Bir kez kurulacak ortak parçalar.** Kaynak bildirimi, oturum/çalıştırma sözleşmesi, sonuç şablonu ve veri tipine göre grafikler ilk gerçek akışta birlikte doğrulanır. Yeni adaptör aynı sözleşmeye uyar. Gerekli alanlar yeni form eklemekten önce mevcut türe eklenir. Az sayıdaki kaynak için ortak parametre motoru veya dinamik şema editörü kurulmaz. Tek referans akışında eski ve yeni sayaçlar aynı kanıtla karşılaştırılır. Bir geçiş tamamlanınca eski giriş yönlendirilir.

**Önerilen yerel API yüzeyi.** İlave çalışma rotaları mevcut Next same-origin vekili ve FastAPI yerel kapsama kuralları içinde kurulur. Adlar aşağıdaki sözleşmeyi temsil eder. Ayrı API hizmeti gerekmez.

| İşlem | En küçük kapsam |
| --- | --- |
| `GET /api/research/catalog` | Ortam ve oturum için okunabilir kaynak bildirimi, desteklenen ölçü ve kısa erişim gerekçesi. Sağlayıcı çağrısı sıfır. |
| `POST /api/research/drafts`, `PATCH /api/research/drafts/{draftId}` | Soru ve kaynak kapsamını doğrular. Geçerli taslak kimliği/sürümü, eksik alan ve bir sonraki eylemi döndürür. CSV dosyası tarayıcıda önizlenir. Taslak kaydı yalnız kapsam üstverisi tutar ve sağlayıcı çağırmaz. |
| `POST /api/research/runs`, `GET /api/research/runs/{runId}` | Onaylanan taslak kimliği/sürümü, kaynak onayı ve tekilleştirme anahtarı. CSV’de sunucu önizleme parmak izini ve yüklenen dosyayı doğrular, sonuç ile kanıtı aynı ayrıştırmadan üretir. Dosya veya taslak değişirse yeniden onay gerekir. API’de tek kullanımlık kapsam izni ve doğrulanmış ölçüm/gösterim sözleşmesi sağlayıcı I/O’sundan önce kontrol edilir. Çıkışta iş durumu veya yalnız sahip oturuma açık güvenli sonuç. Aynı istek ikinci iş başlatmaz. |
| `GET /api/research/runs`, `DELETE /api/research/runs/{runId}` | Oturuma ait yerel sonuçlar ve silme. Aktif iş için ayrı iptal eylemi. Özel sonuçlar `no-store`. |
| Mevcut yerel yorum rotası | Önce F03 kapısı. Sonra yerel beraber kullanım sırasında sonuç/kanıt bağlamına taşınır. Sonuç yeni çalıştırma otoritesine geçince eski tek paket yolunda ikinci bir saklama mekanizması sürdürülmez. |

## 10. Bağımlılıklı uygulama aşamaları

Her satır ayrı inceleme ve kabul sınırı. Bu belge uygulama, yayın veya gerçek edinim onayı vermez. **B0 tamamlandı.** B1 ve B2 aynı araştırma ve sonuç akışını kurar. API ve CSV’nin ortak kullanıcı yolu, API’nin canlı etkinleştirme şartlarından bağımsız kabul edilebilir.

| Aşama | İş, bağımlılık ve çıkış | Gerçek tarayıcı kabulü ve diğer kanıt |
| --- | --- | --- |
| **B0 · Bağımsız V1 kapatma · tamamlandı** | Bölüm 8 güvenli müdahalesi ve F03 regresyonu. Keşif ve yeni sonuç UI’sine bağımlılığı yok. | Korunacak regresyon: izinli V2 açılır, plansız Civil sonucu okunur, doğrudan istekte `422` ve sıfır model çağrısı, eski sürüm reddi. |
| **B1 · Ürün sınırı, katalog, kipler ve Trends sözleşme hazırlığı** | Kaynak/ölçü bildirimi, durumlar, rotalar ve soru türü. API erişimi ile kapsam, ölçüm ve gösterim koşullarını ayır. Aynı aşamada Google dokümanındaki açıkları ve izinli özet sınırını doğrulamaya çalış. Başlangıç deneyimi canlı teyit beklemeden ilerler. | TR/EN dar ve masaüstü Chrome’da “bugünkü AI deneyimleri” için uygun gerçek kaynak yok. Arama ilgisi sorusunda kullanıcı API’nin eksik koşulunu ve CSV girişini formdan önce bulur. Katalog/taslak için sıfır sağlayıcı isteği. Pol.is vakası ve CSV önkoşulu en çok iki gezinme eylemi. Üretim kısıtları çalışan derlemede geçer. |
| **B2 · Arama ilgisi akışı ve sonuç oturumu** | B1. API ve CSV ortak taslak, çalıştırma, sonuç ve yerel geçmiş kullanır. Var olan SDK/özet doğrulayıcısı ve CSV ayrıştırıcısı yeniden kullanılır. Varsayılan tercih, doğrulanmış sözleşme ve kapsam izni olan API. Koşullar açılmadıysa izinli CSV gerçek iş akışı olarak ilerler, API’nin çevrimdışı entegrasyon kabulü ve ayrı canlı kapısı B2’de kalır. | TR/EN’de J2b hatalı sonra uygun dosya ile geçer. Ayrı dosya yetkisi sürüyorsa gerçek CSV, 61 günlük Türkiye serisidir. J2a kurgusal taşıma ile kapsam reddi, tek istek, çift tıklama, kota/zaman aşımı ve özet verilerinin sınırını geçer. Belgeler ve yeni kapsam izni tamamlanırsa tek canlı Chrome çalıştırması dosyasız güvenli özet sunar. Aynı sonuç ikinci dış istek olmadan dil/sekme/yenileme ile açılır. Ortak oturum TTL, iptal, kopyalama ve başka oturuma erişim reddini Qwen kapalıyken doğrular. |
| **B3 · Vakalar, yöntem, laboratuvar ve açıklama deneyi** | B2 ortak şablonu. Pol.is, Civil, yöntem yolları ve kurgu taşınır. Çeviri kusuru B0’dan sonra mevcut panele dokunan ilk işte de giderilebilir, nihai kapı burada. V2 ayrı isteğe bağlı. | J1 payda, klavye ve kaynak. J3 iki ayrı örneklem, ARI/ölçüm sınırı ve yöntem bağlantısı. TR/EN’de açık panellerde çeviri anahtarı yok. Mobilde taşma yok. Kurgu ve 0/6/16 örnekleri sınanır. MiniLM/yetkili model yoksa görünür durum, NMF varsa çalışır. Gerçek yerel Qwen kabulünde yanlış iddia reddi, ağ kesintisinde önceki geçerli açıklama kalır. |
| **B4 · İzinli yerel arşiv genişlemesi ve yeniden açma** | B2/B3 ve kaynak-saklama kararı. Önce izinli toplu özeti yerel süreçler arasında açma. Ayrı alt iş olarak Civil arşivi ancak hazır ve doğrulanmış yerel dosya ile işleme kararı mevcutsa kullanıcı sorgu ve tarih alanlarına açılır. Bu veri önkoşulu özeti engellemez. | İzinli özet uygulama yeniden başlatıldıktan sonra açılır. Uyuşmayan yeniden seçilmiş dosya grafiğe bağlanmaz. Sil veya süre bitince açılmaz. İzin yokken saklama eylemi gizli. Civil arşiv kapısı önce tarayıcı fikstürüyle, sonra ayrıca yetkili gerçek dosya varsa kullanıcı sorgusuyla doğrulanır. |
| **B5 · Tek çağdaş sosyal metin pilotu** | B3 ve belirli sosyal metin kaynak hakları. Hazırlık B4 arşiv dosyasından bağımsız ilerleyebilir. Önce kurgusal veri aktarımı ve veri kartı. Ardından proje sahibinin yeni onayıyla tek kaynak, tek soru, tek sınırlı edinim. | Normal tarayıcıda aday kaynak engelli. Fikstürde tam onaylı kapsam bir kez işlenir, eksik izin veya başka kapsama sıfır istek. Gerçek kabul yalnız ayrıca yetki varsa ve haklar belgelenmişse. Yetersiz örneklemde tematik model durur, ham metin ve kısıtlı alanlar rapora girmez. |
| **B6 · Güvenli dağıtım hazırlığı** | B1/B3 ve hedef işletim onayı. Önce yalnız-okunur vaka kabuğu kabulü, ayrı karar gelirse korumalı çok kullanıcılı çalışma alanı tasarımı. B5 hakları sunucu işlevi için ayrıca gerekli. | Yerel üretim benzeri tarayıcıda kamu rotası yalnız izinli vakaları gösterir. Korumalı aşamada iki ayrık test hesabı, erişim reddi, iptal/silme, izin tüketimi yarış durumu, kotalar ve ağ sınırları. Dış dağıtım, veri yükleme veya sağlayıcı etkinleştirme ayrı yetki bekler. |

**Aşama geçiş kuralı.** Bir eylem ancak kendi görev, sözleşme ve güvenlik kabulü geçince açılır. B2’nin gerçek Trends kabulü, API sözleşmesi ve yerel özet izni ile tek onaylı çalıştırmanın başarısına bağlıdır. Kurgusal ve yapısal doğrulama ayrı raporlanır. Bu koşul açık kaldığında CSV ile B2/B3 yerel teslimi, B4’te izinli saklama ve B5’te sosyal metin hazırlığı kendi bağımlılıklarıyla ilerler. [Trends geçiş kapıları](hissiyat-trends-api-integration-decision-2026-11-20.md#5-en-küçük-ek-doğrulama-ve-geçiş-kapıları).

## 11. Denetim bulgularının ve önerilerin izlenebilirliği

| Denetim | Plan kararı, iş ve kabul |
| --- | --- |
| **F01 · R1** | B1 soru ve kanıtla eşleştirme. Ana ekranın üç yolu ve doğru kapsam dışı durum J1 ilk göreviyle ölçülür. |
| **F02 · R3** | B1 kip sınırları ve gerçek üretim derlemesi. B6 ayrı güvenli işletim kararı. Yerel geliştirme bayrakları kamu kipinde kısıtları açmaz. |
| **F03 · R2** | B0 bağımsız durdurma ve negatif regresyon. Desteklenmeyen V2 planı sıfır model çağrısı. Yeni sayısal iddialar rol/birim/kaynak bağlı. |
| **F04 · R1/R4** | B1 katalog durumu, B2 kaynak kapsam formu. Dosya/izin gereksinimi çalıştırmadan önce anlaşılır. |
| **F05 · R5** | B2 oturum ve değişmez `runId`. Dil, sekme, sıra ve TTL koşulları. B4 izinli süreçler arası açma. |
| **F06 · R4/R5** | B2 ortak sonuç ve kanıt bölümü, B3 vaka geçişi. J1/J2 kullanıcıları tek yerde kaynak ve payda bulur. |
| **F07 · R6** | B1 ayrı erişim/izin/ölçüm durumu, B2 koşullu resmî Trends ve CSV, B4 tarihsel arşiv, B5 çağdaş sosyal metin için ayrı uygunluk. |
| **F08 · R7** | B2 hesaplamayı modelden ayır, B3 NMF/MiniLM/Qwen durumları, gerçek tarayıcıda model kapalı ve hata durumu. |
| **F09 · R8** | B1 ilk ekran ve B2/B3 grafik, ekran okuyucu ve klavye. 320/390/1440 px, gerçek kullanılabilir genişlik ve 200% zoom kabulü. |
| **F10 · R7/R9** | B0’da regresyon, B1–B3 gerçek tarayıcı ve kullanıcı görevi, B3 deterministik/AI fayda karşılaştırması. |
| **F11 · R3/R9** | B1’de çalışma durumu/kayıt ayrımı. B6’da hedef işletim, içeriksiz teşhis ve dağıtım kabul sınırı. |
| **F12 · R10** | B1 sade yerleşim, B3 stabil sonuç düzeni sonrası görsel ince ayar. Çifte kart ve teknik pano tekrarı kaldırılır. |
| **F13 · R11** | B0 sonrası bağımsız düzeltilebilir. B3’te TR/EN yöntem panelleri açıkken tarayıcıda sıfır ham başlık anahtarı ve sıfır `MISSING_MESSAGE`. |

V1 kapatma tamamlandı. Arama ilgisi için kaynak ve sonuç sözleşmeleri B1/B2’de birlikte kuruluyor. Desteklenen API özeti ve CSV aynı kullanıcı iş akışını kullanıyor. Çok kullanıcılı işletim ve çağdaş sosyal metin pilotu kendi yetki kapılarına bağlı.

## 12. Kullanıcı kabul matrisi ve ölçüm planı

Aşama tablosu zorunlu teknik kapıları tanımlar. Nihai B3 yerel kabulü aşağıdaki görev paketini yeniden çalıştırır. J2a için B2’nin izinli önceki özeti hâlâ oturumda ve gösterim koşulları geçerliyse yeniden açılır. Yeni canlı çağrı ayrı yetki gerektirir. J2b için izinli CSV erişimi geçerliyse gerçek dosya kullanılır. Kurgu kabulü ayrı kaydedilir. Yerel, mevcut ve izinli model yeniden kullanılır. Yeni indirme ayrı yetki gerektirir.

- **Ekran ve dil.** Chrome’da TR ve EN, 320/390/1440 px, 200% zoom ve klavye. İlk eylem ve kapsam öğeleri görünür. Bütün tutulan açılır paneller açıkken belge yatay taşmaz. Temel grafik görevi klavye ve bir ekran okuyucuyla tamamlanır. Otomasyonda kaynak kartı durumları, API yanıtı ve rota/dil bağlamı ölçülür. Tarayıcı senaryoları gerçek çalıştırmada tekrarlanır.
- **Gerçek görevler.** J1 için payda ve pas. J2a için API’nin yerel izin durumunu, istenen ve gözlenen dönemi ve arama ilgisi ölçüsünü açıklama. J2b için dosya/bağlantı uyumunu düzeltme ve göreli endeksi okuma. J3 için ayrı örneklem, yöntem sürümü ve sınır. İzin gereklilikleri sağlanırsa 6–8 yeni kullanıcı ve 2–3 alan değerlendiricisiyle biçimlendirici oturum. Her görevde hedef en az %80 yardımsız tamamlama. İlk 30 saniyede en az %80 hazır vaka, API koşulu, dosya veya kurgu ayrımını doğru açıklar. Mühendislik kabulü ve insan görevi sonuçları ayrı raporlanır.
- **Performans.** Yerel hazır vaka için 10 koşuda okunabilir ilk sonucun p90 hedefi 2 saniye. Dosya önizleme, analiz ve AI süreleri ayrı raporlanır. Model durumu 20–30 saniyelik beklemede sürmekte ve durdurma seçeneklerini açıklar. Ek veri ya da model olmadan deterministik katman kabulü yapılır.
- **Ölçüm ve güvenlik.** Boş sonuçta model isteği sıfır. İzin uyuşmazlığı, tekrar, hatalı kapsam ve kapalı sağlayıcıda yeni harici istek sıfır. Hatalı rol, birim, payda ve kaynak iddiası sıfır kabul. Tablo, oy, grafik ve özet kendi kanıtına bağlı. Önceki 315 oy Pol.is, 61 günlük dönem Explore CSV kabulüne ait. API’nin önceki 61 noktası yapısal doğrulamadır. API özetinde ham noktalar ve anahtar ağ yanıtı, log ve tarayıcı depolamasında bulunmaz. Oturum yalıtımı, süre, sabit kapsam, üretim ve veri koruma testleri geçmeden yeni eylem açılmaz.
- **Kabul kaydı.** Faz, commit, kullanıcı görevi, locale ve görüntü genişliği, gerçek/kurgu, kullanılan izinli artefact, beklenen ve gözlenen durum, süre ve doğrulanmayan kapsam. Hassas veri, kullanıcı sorusu, CSV veya özel yol test çıktısına yazılmaz. Önceki 535/49 regresyon sayıları denetim geçmişidir. Yeni aşamada sayılar yeniden raporlanır. PostgreSQL testleri yalnız ayrı, izinli ve izole çalışmada.

## 13. Güvenlik, veri koruma ve dağıtım yaklaşımı

**İzinler ayrı tutulur.** Erişim, işleme, saklama, sonuç gösterimi ve kamu paylaşımı aynı karar değildir. Tam kaynak/kapsam izni sunucuda doğrulanır. Şu anki tek kullanımlık sağlayıcı izni I/O öncesi tüketim, döngü sınırı, gövde ve yönlendirme kısıtlarıyla korunur. Birden çok kullanıcıya geçişte onay tüketimi ve çalışma sahipliği ortak, atomik otoriteden gelir. Tek süreç kilidi bu garantinin çok kullanıcılı eşleniği sayılmaz.

| Sınır | Gereklilik |
| --- | --- |
| **Yerel kip** | Loopback, mevcut same-origin proxy, Host/Origin denetimleri, istek boyutu ve zaman sınırı. Opak oturum çerezi `HttpOnly` ve `SameSite=Strict`. HTTP loopback tasarımı yalnız yerel kipte. Oturum sahipliği her okuma, yazma, iptal ve silmede denetlenir. URL kimliği yetki taşımaz. |
| **Girdi ve kanıt** | Ön kontrol kapsamı ve dosya eşleşmesi. CSV için ilk yerel sürüm mevcut same-origin işleme yaklaşımını kullanabilir. Trends API anahtarı ve ham grafiği sunucu sınırında, kısa süre bellekte ve log dışında. İzinli özet alanları dışında tarayıcı, model ve kayıt çıkışı kapalı. İzin ve uygunluk eksikse araştırma işlemi yapılmaz. |
| **Saklama ve silme** | Varsayılanı geçici yerel bellek. Süreli ve sınırlı özet saklama, yalnız açık sahip eylemi ve kaynak kararı. Önceki tez, özel inceleme ve kontrollü araştırma artefact’larının kendi tarihleri geçerlidir. Yeni ürün oturumu bu tarihleri uzatmaz. Yükleme, sonuç, yol veya kullanıcı sorgusu telemetriye girmez. |
| **Yalnız-okunur kamu kipi** | Atfı ve yayın hakkı doğrulanmış hazır vaka sayfaları. Kullanıcı verisi, özel sonuç geçmişi, yerel AI, sağlayıcı ve PostgreSQL işleme uçları dışarıdan kapalı. Üretim kısıtları korunur. İlk yayın kararı, panel davranışından ayrı süreçtir. |
| **Korumalı araştırma kipi** | Ayrı tasarım/onay. HTTPS, kimlik doğrulama, kullanıcı/rol sahipliği ve negatif erişim testleri, `Secure` çerez, CSRF, sunucu tarafı gizli bilgiler, kaynak ve kişi kotaları, çıkış ağı izin listesi, iş/saklama denetimi, izin iptali ve içeriksiz log. Kullanılabilirlik, yedekleme/silme, olay yönetimi ve gerçek barındırma kapasitesi staging’de doğrulanır. |

[Mevcut yerel güven sınırları](../topic-event-research.md), [yerel başlatıcı](../../scripts/start-workspace.ps1) ve [kontrollü veri yükleme](../controlled-ingestion.md) başlangıç noktasıdır. Dış yayın, güncel lisans ve kurum politikalarının onayı ayrıca gerekir.

## 14. Riskler, önkoşullar ve kapatılacak kararlar

| Konu | Bu planın varsayılan kararı | Aşama için gereken kanıt veya sahip kararı |
| --- | --- | --- |
| **F03 güveni** | B0 ile V1 kapalı. Deterministik cevap ve doğrulanan V2 korunur. | B0 regresyonları sonraki aşamalarda korunur. Serbest metin yolu ayrı güvenlik incelemesi gerektirir. |
| **Oturum ve sonuç saklama** | İlk yerel ürün 24 saate kadar geçici bellek. Özet saklama B4’te ayrı kapı. | Sahip saklanabilecek alanları ve son tarihi seçer. Kaynak hakları, dosya erişimi ve erişilemez/süresi dolan sonuç davranışı doğrulanır. |
| **Trends’in etkinleştirilmesi** | B1–B2 koşullu API-first. Ölçüm ve gösterim beklerken CSV kullanılabilir. | Sürüme özgü kapsam/dönem/değer anlamı, izinli yerel özet, kaynak kotası ve yeni sahip onayı. Bir yapı 200’ü gerçek araştırma kabulü değildir. Saklama ve kamu paylaşımı ilgili sonraki aşamada ayrı değerlendirilir. |
| **Sosyal metin kaynakları** | Civil arşivi yerel tarihsel metin genişleme adayı, ardından tek çağdaş sosyal metin pilotu. | Yerel arşiv varlığı ve onayı belirsiz. Sağlayıcı izni, örneklem, dil, kota ve özet hakları bağımsız belgelenir. |
| **Çok kullanıcılı mimari ve DB** | İlk yerel ürün tek servis süreci, sınırlı bellek. Yeni şema planlanmış iş olarak varsayılmaz. | Eşzamanlı kullanıcı, süreçler arası kalıcılık ve tekrar başlatma gereği ölçülünce iş deposu kararı. Veritabanı seçilirse migrasyon ve 90 entegrasyon testi ayrı izinli ortam ve aşama. |
| **Üretim hedefi** | Önce yerel çalışma ve yalnız-okunur aday görünümü. | Sahip ve akademik değerlendirici yayın hedefini seçer. Korumalı araştırma dağıtımı için erişim, hukuki uygunluk, barındırma, operasyon ve staging kabulü gerekli. |
| **AI değerinin sınırlı kalması** | Elde edilen güvenli V2 isteğe bağlı. Model genişlemesi ancak kullanıcı görevinde fayda ölçülürse. | B3 kör görev karşılaştırması. Ek katma değer ölçülmezse deterministik yol ana ürün olarak kalır. |
| **Geçiş ve kapsam büyümesi** | B2 referans akışından sonra diğer yollar ortak sonuç sözleşmesine taşınır. | Önceki bağlantıların yönlendirme ve dil testleri, korunan vaka kapsamı, tek yeni sonuç şablonu. Kataloğa uyacak veri olmadan yeni kaynak ekranı açılmaz. |

**İncelemede beklenen karar.** B1’in soru merkezli kataloğu ve Trends sözleşme hazırlığı, ardından B2’nin ortak araştırma yolu. B2 canlı yetkisi, B4 saklama ve B5–B6 kaynak/yayın kararları ayrı kalır. Bu güncelleme uygulama planıyla sınırlıdır.
