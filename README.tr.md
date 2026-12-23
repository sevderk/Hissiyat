<div align="center">

# Hissiyat

**Kapsamlı İlgi Araştırma Stüdyosu**

*Aratmayla yetinmeyin, ötesine geçin.*

[![English README](https://img.shields.io/badge/README-English-0f766e?style=flat-square)](./README.md)
[![Next.js 16](https://img.shields.io/badge/Ön%20Yüz-Next.js%2016%20%7C%20React%2019-111827?style=flat-square)](#mimari)
[![FastAPI](https://img.shields.io/badge/Arka%20Uç-FastAPI%20%7C%20Python%203.12-0369a1?style=flat-square)](#mimari)
[![PostgreSQL 18.6](https://img.shields.io/badge/Veritabanı-PostgreSQL%2018.6-336791?style=flat-square)](#mimari)
[![Hibrit NLP](https://img.shields.io/badge/Yerel%20GPU-Qwen2.5--3B%20NF4-4f46e5?style=flat-square)](#üç-katmanlı-hibrit-yapay-zekâ-boru-hattı)

</div>

---

**Hissiyat**, **Google Trends**, **Wikimedia Sayfa Görüntülemeleri**, **tarihli açık haber akışları** ve **açık sosyal tartışma platformlarını** tek bir yerel çalışma alanında birleştiren, Türkçe öncelikli ve İngilizce destekli yapay zekâ destekli bir araştırma platformudur. İnsan ifadelerini tek boyutlu olumlu--olumsuz duygu puanına indirgemek ya da dil modellerinin grafikler üzerinde tahminde bulunmasına izin vermek yerine; birim ayrımını, tarihli haber kanıtlarına dayalı olay açıklamalarını (`[E1..En]`), dört boyutlu anlamsal söylem profilini ve yalnızca RAM içi gizlilik sınırlarını mimari düzeyde korur.

**Erciyes Üniversitesi Bilgisayar Mühendisliği Bölümü** bitirme ödevi kapsamında geliştirilmiştir.

---

## Temel Yetenekler

- **360° Konu Analizi:** Kanonik MediaWiki/Wikimedia günlük görüntülemelerini, madde düzenleme patlamalarını, normalize edilmiş Google Trends serilerini, `[E1..En]` kanıt kapılı **AI Olay Dedektifi** açıklamalarını, **Çevrim İçi İnsan Söylemi** akışını ve 14 ülke / 16 dil sürümlü **Küresel Yayılım Haritası**nı tek raporda birleştirir.
- **Aylık ve 2026 Yıllık Gündem Nabzı (`/pulse`):** Belirli bir konu adı bilmeden Dünya Geneli ve ülke bazında (`ALL`, `TR`, `US`, `GB`, `DE`, `FR`) son 30 gün, aylık ve yıllık gündemi keşfeder; kalıcılık rozetleri (*Kalıcı Gündem*, *Dönemsel Dalga*, *Tek Ay Zirvesi*), *Ay Ay 2026* şeridi, Wikimedia ile sayısal doğrulamalı **Zincirleme İlgi** (*Ripple Effect*) ve kanıtlı yıllık gündem sentezi üretir.
- **Canlı Karşılaştırma Stüdyosu (2--4 Konu):** Birden fazla konuyu bölünmüş ekranda çoklu zaman serisi, yan yana performans matrisi, ortak/özgün TF-IDF tema farkları ve dört boyutlu söylem dağılımlarıyla kıyaslar.
- **Çevrim İçi İnsan Söylemi (SSOT Boru Hattı):** **Bluesky, Mastodon, Lemmy ve Hacker News** açık API'lerinden derlenen paylaşımları yalnızca RAM'de anonimleştirir; yayın reklamlarını, tek cümlelik vefat bültenlerini, birleşik argo ifadeleri, kişisel verileri ve çıplak kısa bağlantıları ayıklayarak dört iletişimsel boyuta (*Deneyim & Gözlem*, *İhtiyaç & Bilgi Arayışı*, *Endişe & Eleştiri*, *Olumlu & Destek*) ve *Nötr / Bilgilendirici* sınıfına ayırır.
- **Metin & Makale Örüntü Laboratuvarı:** Araştırmacının kendi yapıştırdığı metinleri veya `.txt`, `.md`, `.csv`, `.pdf` dosyalarını haricî sunucuya göndermeden yerel olarak segment bazlı akış, dört boyutlu profil ve TF-IDF temalarına göre analiz eder.
- **Vaka Galerisi ve Kalıcı Geçmiş:** 7 kategoride 12 doğrulanmış canlı örnek vaka, tarihsel doğrulama arşivleri (*Civil Comments*, *Pol.is*), Markdown/JSON/PDF rapor dışa aktarımı ve tarayıcıya özel 30 günlük PostgreSQL geçmişi sunar.
- **İki Dilli ve Çift Temalı Arayüz:** Etkin arayüz diline uyumlu (`ui_locale`) kamuoyu özetleri, 30 dakikalık önbellekli 1-tık çeviri ve çerez tabanlı **Editorial Açık / Obsidian Koyu** tema geçişleri desteklenir.

---

## Arayüz Turu (Türkçe & İngilizce)

### Ana Sayfa ve Araştırma Stüdyosu

| Türkçe Arayüz | İngilizce Arayüz |
| :---: | :---: |
|  <img width="380" alt="sekil3_1_anasayfa" src="https://github.com/user-attachments/assets/d2a43bed-53b2-4a10-a216-33cc3db07fd6" /> | <img width="380" alt="en_home" src="https://github.com/user-attachments/assets/b14a1095-0210-40e6-9c48-a82aa495835c" /> |
| **Ana Sayfa (`/tr`)** — Ana başlık, 4 katmanlı canlı önizleme, Gündem Nabzı geçişi, 4 motor ve Seçili Vakalar. | **Home Page (`/en`)** — Headline, live 4-layer preview, Pulse entry, 4 engines, and featured cases. |
| <img width="380" alt="sekil3_2_arastirma_studyosu" src="https://github.com/user-attachments/assets/ed807fef-de9a-4973-9c3d-cb0ca9065d2c" /> | <img width="380" alt="en_research" src="https://github.com/user-attachments/assets/1d44bf49-30c5-467a-a918-031944e46226" /> |
| **Araştırma Stüdyosu (`/tr/research`)** — 4 birincil modül kartı ve açılır tekil kaynak / CSV araçları. | **Research Studio (`/en/research`)** — 4 primary studio cards and collapsible single-source / CSV tools. |

### 360° Konu Analizi (Grafikler, AI Olay Dedektifi & Küresel Harita)

| Türkçe Arayüz | İngilizce Arayüz |
| :---: | :---: |
| <img width="380" alt="sekil3_3_360_genel" src="https://github.com/user-attachments/assets/12488673-c223-4987-8387-081ba86af3ad" /> | <img width="380" alt="en_graphs" src="https://github.com/user-attachments/assets/58af7f3d-7af9-4c02-8016-0fb22d9eee31" /> |
| **Genel Bakış & Grafikler** — Hizalı Wikipedia, normalize Google Trends ve düzenleme hareketliliği. | **Overview & Charts** — Aligned Wikimedia views, normalized Google Trends, and edit bursts. |
| <img width="380" alt="sekil3_4_360_olay" src="https://github.com/user-attachments/assets/a605a358-1e34-4dc8-b26d-87eeebb8c220" /> | <img width="380" alt="en_event" src="https://github.com/user-attachments/assets/ed53b721-2f82-46fa-87fb-495b9934e275" /> |
| **AI Olay Dedektifi** — Otomatik zirve tespiti ve tarihli `[E1..En]` haber kanıtlı olay hipotezleri. | **AI Event Detective** — Automated peak detection paired with dated `[E1..En]` news hypotheses. |
| <img width="380" alt="sekil3_5_360_harita" src="https://github.com/user-attachments/assets/ab2aa501-324e-44fd-8970-de6446a8f09b" /> | <img width="380" alt="en_map" src="https://github.com/user-attachments/assets/004d06e8-fe2c-4e45-b469-cbc5bbb16d6d" /> |
| **Küresel Harita** — 14 ülke Google Trends yayılım endeksi ve 16 dil sürümü Wikipedia dağılımı. | **Global Spread Map** — 14-country Google Trends spread index and 16-language Wikipedia distribution. |

### Gündem Nabzı Stüdyosu (Aylık / Son 30 Gün & 2026 Yıllık Özet)

| Türkçe Arayüz | İngilizce Arayüz |
| :---: | :---: |
| <img width="380" alt="sekil3_6a_gundem_aylik" src="https://github.com/user-attachments/assets/2de80332-f988-4ddf-8448-7c4dd1fd47d5" /> | <img width="380" alt="en_month" src="https://github.com/user-attachments/assets/e911cb4f-11ee-4ba7-81c4-94f4a6b2d47b" /> |
| **Son 30 Gün / Aylık Nabız** — Öne çıkan kartlar, kanıtlı olay açıklaması, *Zincirleme İlgi* ve söylem akışı. | **Last 30 Days / Monthly Pulse** — Trending cards, verified event briefs, *Ripple Effects*, and discourse. |
| <img width="380" alt="sekil3_6b_gundem_yillik" src="https://github.com/user-attachments/assets/f690632c-83fb-4e95-add3-3ecdffc5cb36" /> | <img width="380" alt="en_year" src="https://github.com/user-attachments/assets/31c6db08-91aa-4cca-af37-564c96e40705" /> |
| **2026 Yıllık Gündem Özeti** — *Ay Ay 2026* şeridi, `[E1..E10]` yıllık sentez ve kalıcılık rozetli ilk 10 konu. | **2026 Annual Summary** — *Month-by-Month 2026* ribbon, `[E1..E10]` annual brief, and top 10 topics. |

### Canlı Karşılaştırma Stüdyosu ve Metin Örüntü Laboratuvarı

| Türkçe Arayüz | İngilizce Arayüz |
| :---: | :---: |
| <img width="380" alt="sekil3_7_karsilastirma" src="https://github.com/user-attachments/assets/4a6845d0-e12a-4bfc-a941-6fb183e4fc0a" /> | <img width="380" alt="en_compare" src="https://github.com/user-attachments/assets/7abd08df-6f8e-473f-b821-576d5a7c8e19" /> |
| **Canlı Karşılaştırma (2--4 Konu)** — Çoklu grafik, performans matrisi, 4 boyutlu söylem farkı ve TF-IDF temaları. | **Live Comparison (2–4 Topics)** — Multi-topic chart, performance matrix, 4D discourse deltas, and themes. |
| <img width="380" alt="sekil3_8_metin_lab" src="https://github.com/user-attachments/assets/f62ecaf2-d6d1-4732-9d45-38db6810cf95" /> | <img width="380" alt="en_textlab" src="https://github.com/user-attachments/assets/62ef1f9b-5715-4d30-a7f8-c774abca2f48" /> |
| **Metin & Makale Örüntü Laboratuvarı** — Kendi metin/dosyalarınızda yerel akış grafiği ve 4 boyutlu profil. | **Text & Document Pattern Lab** — Local segment flow chart and four-dimensional profile for custom texts. |

---

## Mimari

Hissiyat, tarayıcı, güvenlik vekili, analiz katmanları ve depolama arasında kesin sınırlar kurarak yalnızca yerel geri döngü arayüzünde (`127.0.0.1`) çalışır:

- **Ön Yüz (`frontend/`, Port `3086`):** Next.js 16 (App Router), React 19, TypeScript, `next-intl` ve `research-workspace-v17` protokolünü, örnek nonce eşleşmesini, izinli rota listesini ve gövde/zaman aşımı sınırlarını denetleyen aynı-köken güvenlik vekili (`/api/research/[...workspace]/route.ts`).
- **Arka Uç (`backend/`, Port `8066`):** Python 3.12, FastAPI, Pydantic, SQLAlchemy Core, `psycopg` ve Gündem Nabzı, 360°, Çevrim İçi İnsan Söylemi ile Canlı Karşılaştırma ekranlarını birleştiren Tek Doğruluk Kaynağı (SSOT) boru hattı (`live_discourse.py`).
- **Kalıcı Geçmiş (`Docker`, Port `55432`):** Alembic göçleriyle (`0001_text_foundation`, `0002_workspace_history`) yönetilen PostgreSQL 18.6. Tarayıcıya yalıtılmış `workspace_saved_runs` tablosunda yalnızca sürümlemeli JSONB özetleri tutulur (tarayıcı başına en fazla 20 kayıt, 1 MiB/kayıt, 30 gün TTL).

### Üç Katmanlı Hibrit Yapay Zekâ Boru Hattı

| Katman | Donanım / Model | Temel Görevler |
| :--- | :--- | :--- |
| **1. Yerel CPU** | Deterministik Python motoru + TF-IDF | Zaman serisi hizalama, zirve/plato ve kalıcılık ölçümü, Wikimedia zincirleme ilgi doğrulaması, `O(N)` ReDoS-güvenli PII ve kısa bağlantı temizliği, LLM öncesi yayın/vefat/argo süzgeçleri, TF-IDF tema çıkarımı, çevrimdışı kural yedeği. |
| **2. Yerel GPU** | RTX 3060 (6 GB VRAM) — `Qwen2.5-3B-Instruct` (4-bit NF4) | Ham gönderileri dış bulutlara taşımadan yerel bellekte yapılandırılmış anlamsal sınıflandırma (`post_type`, tekil `primary_dimension`, `confidence`), kinaye/olumsuzlama ayrımı, arka plan ısınma, toplu çıkarım ve otomatik CPU yedeği. |
| **3. Bulut LLM (İsteğe Bağlı)** | Görev bazlı Gemini kaskadı (`3.8-flash` → `3.6-flash` → `4-helium` → `3.5-flash-lite`) | Yalnızca kullanıcı eylemiyle tetiklenir; sentez ve hafif görevleri ayırır (`3.5-flash-lite` öncelikli), günlük (6 sa) / dakikalık (65 sn) soğutma ve `404`/`MAX_TOKENS` geçişi uygular; olay/karşılaştırma briflerini ve çevirileri 30 dk RAM'de önbellekler. |

---

## Gizlilik, Ölçüm ve Veri Sınırları

- **Yalnızca RAM Sınırı:** Bluesky, Mastodon, Lemmy ve Hacker News'ten çekilen ham paylaşımlar kullanıcı adları, e-postalar, telefon numaraları ve çıplak kısa bağlantılardan yalnızca geçici bellekte (15 dk RAM TTL) arındırılır; **hiçbir koşulda** PostgreSQL'e, Git'e veya dışa aktarımlara yazılmaz.
- **Birim ve Kapsam Ayrımı:** Wikipedia sayfa görüntülemeleri ile Google Trends endeksleri toplanmaz; Wikipedia dil sürümleri (`tr.wikipedia.org`) coğrafi ülke örneklemi olarak sunulmaz.
- **Nedensellik İddiasından Kaçınma:** Tarihli haberlerle zamansal örtüşme, kanıtlanmış nedensellik olarak değil eşzamanlı bağlam olarak aktarılır. Süzme sonrası ikiden az nitelikli kişisel yorum kalırsa sistem zorlama örnek üretmeden sınırlı örneklem uyarısı verir.
- **Anahtar İzolasyonu:** API anahtarları yalnızca sunucu tarafı `.env` dosyalarında tutulur; tarayıcıya veya sürüm kontrolüne taşınmaz.
- **Veri Atfı ve Sorumluluk Reddi:** Arama ilgisi verileri Google Trends (Google Trends Research API v1beta ve Google Trends Keşfet) kaynaklıdır. Google Trends'in veri kaynağı olarak gösterilmesi, Google'ın bu projeyi veya sunulan araştırmayı onayladığı ya da önerdiği anlamına gelmez.

---

## Çalışma Ortamı ve Erişim Kapsamı

Hissiyat, herkese açık çok kullanıcılı bir bulut hizmeti yerine **yerel-öncelikli bir akademik araştırma istasyonu** olarak tasarlanmıştır. Sistemin uçtan uca canlı veriyle çalıştırılması; akademik erişim iznine tabi **Google Trends Research API (`v1beta`)** ve isteğe bağlı **Gemini API** anahtarlarını, yerel 4-bit `Qwen2.5-3B-Instruct` çıkarımı için CUDA destekli GPU donanımını (en az 6 GB VRAM) ve kalıcı geçmiş için yerel Docker/PostgreSQL ortamını gerektirir. Sağlayıcı lisans koşulları ve gizlilik ilkeleri gereği tüm API anahtarları ile kısıtlı veri kümeleri bu deponun dışında tutulmuştur.

---

## Doğrulama ve Test Sonuçları

| Doğrulama Katmanı | Sonuç | Kapsam |
| :--- | :--- | :--- |
| Arka uç birim testleri (`pytest -q`) | **801 geçti** | Yapılandırılmış NLP kalibrasyonu, LLM öncesi süzgeçler, 429 kaskadı, `ui_locale` uyumu, SSOT 4 yüzey tutarlılığı, Trends normalizasyonu, geçici tekrar deneme ve negatif önbellek koruması. |
| PostgreSQL entegrasyon (`pytest -q -m integration`) | **97 geçti** | Yalıtılmış test veritabanı geri alımı, 30 gün TTL, tarayıcı çerez yalıtımı, 20 kayıt / 1 MiB sınırları. |
| Şema denetimi (`alembic -x target=development check`) | **0 fark** | Alembic göçleri ile SQLAlchemy Core şeması arasında tam uyum. |
| Ön yüz statik ve birim (`lint`, `typecheck`, `node --test`) | **0 hata, 136/136 geçti** | Sıfır `Intl.DisplayNames`, sıfır dekoratif emoji, `v17` vekil izin listesi, iki dilli metin doğrulamaları. |
| Üretim derlemesi ve 7 rotalı Chrome CDP denetimi | **29/29 rota, 0 hata** | Sıfır konsol hatası, sıfır hidrasyon uyarısı, `/tr/*` ve `/en` rotalarında Koyu/Açık tema sürekliliği. |

---

## Akademik Bilgi

- **Hazırlayan:** Sevde Rumeysa Kaymaz ([@sevderk](https://github.com/sevderk))
- **Danışman:** Prof. Dr. Bilal Babayiğit
- **Kurum:** Erciyes Üniversitesi, Mühendislik Fakültesi, Bilgisayar Mühendisliği Bölümü
- **Çalışma:** Bitirme Ödevi, 2026–2027
