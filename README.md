# AYEX-IA

Sohbet, proje durumu, gözden geçirilmiş hafıza ve kontrollü aksiyonları bir araya getiren, yerel veri kullanımına öncelik veren kişisel yapay zekâ asistanı.

**Durum:** Günlük Operator V1 geliştirme hattı. Bu README, deponun `main` dalındaki kaynakları anlatır; diğer geliştirme dallarındaki yetenekler bu sürümün parçası kabul edilmemelidir.

## Neler yapar?

- Normal ve NDJSON sohbet uçları: `POST /chat`, `POST /chat/stream`.
- Tek bir operator özeti: `GET /operator/snapshot`.
- Proje durumunu okuma ve değişiklikleri önce teklif olarak hazırlama.
- Hafıza adaylarını gözden geçirme, onaylama/reddetme, ayrı uygulama ve geri alma.
- Düşük riskli belge oluşturma için teklif, bağlı onay ve ayrı yürütme.
- İsteğe bağlı, sınırlandırılmış ve salt okunur repo gözlemi.
- Yapılandırılmış model rolleri ve kullanım/maliyet kontrolleri.

Sohbet bağlamı; güncel mesaj, yakın oturum, aktif proje, onaylanmış hafıza ve profil sırasıyla oluşturulur. Kalıcı durum değişiklikleri inceleme ve açık uygulama adımlarından geçer.

## Mimari

| Katman | Yol / teknoloji |
| --- | --- |
| API | `backend/src/index.py`; Python, FastAPI, Uvicorn |
| Operator arayüzü | `frontend/src/`; React, Vite, Tailwind |
| Durum deposu | `backend/src/memory/sqlite_state.py`; SQLite |
| Model ve bağlam servisleri | `backend/src/services/`, `backend/src/context_engine/` |
| Proje ve hafıza akışları | `backend/src/projects/`, `backend/src/memory/` |
| Kontrollü aksiyonlar | `backend/src/actions/` |
| Repo gözlemi | `backend/src/self_observation/` |
| Backend testleri | `backend/tests/` |

OpenAI ve Anthropic istemcileri bulunur. Yerel veri kullanımı, model çağrılarının çevrimdışı olduğu anlamına gelmez; seçilen provider için ağ erişimi gerekir.

## Yerel kurulum

Python 3.11, Node.js ve npm kullanın. Backend CI tanımı Python 3.11 ile çalışır.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

`.env` dosyasını kendi geliştirme ayarlarınızla düzenleyin. Temel değişken grupları:

| Değişkenler | Amaç |
| --- | --- |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | Model sağlayıcıları |
| `AYEX_USER`, `AYEX_PASS`, `AYEX_JWT_SECRET` | Tek kullanıcılı giriş ve oturum |
| `AYEX_CHAT_MODEL`, `AYEX_REASONING_MODEL`, `AYEX_POWER_MODEL`, `AYEX_FAST_MODEL` | Model rolleri |
| `AYEX_DATA_DIR`, `AYEX_PROFILE_PATH`, `AYEX_CHAT_DIR` | Yerel veri konumları |
| `AYEX_HOST`, `AYEX_PORT`, `AYEX_WEB_MVP_ONLY` | Çalışma arayüzü ve modu |

Tüm seçenekler için `.env.example` dosyasına bakın. Anahtar ve parolaları depoya eklemeyin. Yerel kullanımda `AYEX_HOST` ayarını loopback adresiyle sınırlandırın.

```bash
./run_mvp.sh
```

Başlatıcı `.env` dosyasını yükler ve sanal ortamdan backend'i çalıştırır. Mevcut başlatıcı OpenAI anahtarını kontrol eder; Anthropic rollerini kullanacaksanız ilgili anahtarı da yapılandırın.

İkinci terminalde arayüzü başlatın:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

Arayüz [localhost:5173](http://localhost:5173) adresinde açılır. Vite proxy ayarları varsayılan backend portu 8000'i hedefler.

## Doğrulama

GitHub Actions'daki backend kontrol akışına karşılık gelen komutlar:

```bash
python -m pip install pytest ruff
ruff check backend/src backend/tests --select E9,F63,F7,F82
pytest backend/tests -q
npm --prefix frontend run build
```

Testler geliştirme ortamında çalıştırılmalıdır. Bu liste güncel bir test başarı raporu değildir; sonuçlar ilgili commit ve çalıştırma çıktısıyla birlikte değerlendirilir.

## Kullanım sınırları

- Repo gözlemi istek üzerine çalışır; giriş yapmak otomatik repo taraması başlatmaz.
- Repo değişikliği çıktıları teklif niteliğindedir; bu yüzey patch uygulamaz, commit veya push üretmez.
- Hafıza onayı ve hafızaya uygulama ayrı işlemlerdir.
- `main` dalındaki NDJSON akışı durum olayları ve parçalı taşıma sunar; provider'ın doğal token akışıyla aynı şey değildir.
- Donanım entegrasyonları ve deneysel eski bileşenler, operator sürümünün fiziksel cihaz doğrulaması sayılmaz.

`esp32-client/` ve `arduino/` prototip kaynaklarını içerir. `src/ayex_core/` eski çekirdektir; `src/ayex_api/` uyumluluk katmanıdır. Aktif backend giriş noktası `backend/src/index.py` olarak korunur.

## Yayın ve belgeler

`render.yaml` backend servisi için yapılandırma içerir. Arayüzün üretim çıktısı `npm --prefix frontend run build` ile oluşturulur. Yerel bir kurulumun çalışması, internete açık veya çok kullanıcılı bir yayına hazır olduğunu göstermez.

- [Ürün durumu](PROJECT_STATE.md)
- [Mimari](ARCHITECTURE.md)
- [Uygulama planı](IMPLEMENTATION_PLAN.md)
- [Geliştirme fazları](PHASES.md)
- [Teknik belgeler](docs/)
