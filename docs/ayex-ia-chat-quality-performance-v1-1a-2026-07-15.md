# AYEX-IA Chat Quality & Performance v1.1A — 2026-07-15

## Verdict

AYEX-IA'nın buffered chat hattı artık daha doğal, daha dürüst ve görünüm değişimlerine karşı daha dayanıklıdır. Bu faz provider-native token streaming açmaz; mevcut transport ve persistence sınırını güvenli biçimde stabilize eder.

## Backend Changes

- Bir model sonucu yalnız `ok=true` ve kullanılabilir cevap içeriyorsa başarılı sayılır; uzun hata metni fallback zincirini durdurmaz.
- Canonical intent tur başında bir kez üretilir ve query context, cockpit kontrolü ve model routing boyunca yeniden kullanılır.
- Legacy `kisa ve etkili` profil tercihi normal cevapları hard `brief` moduna zorlamaz. Brief yalnız açık kısa/özet talebi veya explicit style ile etkinleşir.
- Smalltalk ve personal turlar seçili proje kimliğini taşısa bile active project, project-scoped memory ve repo context almaz.
- `project_work`, `operator_status` ve `action_request` canonical proje bağlamını korur.

## Frontend Changes

- Chat paneli çalışma alanı değişimlerinde mounted kalır; aktif istek, optimistic mesaj, draft ve stream state kaybolmaz.
- Draft'lar session veya yeni konuşma kimliğine göre ayrılır.
- History load failure ve bulunamayan session için inline retry ve yeni konuşma recovery yolu vardır.
- Heartbeat/phase bilgisi korunur; server timeout ile network failure ayrı gösterilir.
- Stream endpoint fallback'i aynı bounded idempotency kimliğini kullanır. Belirsiz manuel retry aynı kimliği korur; kullanıcı tarafından durdurulan yeni deneme yeni kimlik alır.
- History/chat telemetrisi global service readiness'i değiştirmez.
- Yavaş cevap otomatik olarak “derin” diye etiketlenmez; kullanıcıya dürüst ve sade süreç dili gösterilir.

## Verification

- Backend full suite: `827 passed`.
- Frontend suite: `74 passed`.
- Frontend production build: başarılı, `2365 modules transformed`.
- Ruff, Python compile ve `git diff --check`: temiz.
- Desktop live smoke: session ve service readiness yüklendi; görünüm değişiminde draft korundu.
- Mobile `390x430`: composer görünür, page-level horizontal overflow yok.
- Browser console: error/warn yok.

## Safety Boundaries

- Memory, Project State, Action veya patch mutation türü eklenmedi.
- Raw memory, action payload, patch content, credential veya private data yüzeye çıkarılmadı.
- Provider-native streaming açılmadı.
- Push veya deployment yapılmadı.

## Remaining Risks

1. İçerik TTFT hâlâ modelin tam cevabı tamamlamasına bağlıdır; mevcut stream buffered'dır.
2. Context, model, postprocess ve persistence süreleri henüz ayrı telemetry alanları değildir.
3. Legacy recall ve canonical SQLite/JSONL kaynakları aynı fiziksel transaction değildir.
4. Gerçek cevap tatmini deterministic testlerle tamamen ölçülemez; owner acceptance senaryo seti gerekir.

## Next Safe Move

Önce Daily Operator kalite senaryoları ve aşama telemetrisi uygulanmalıdır. Sonra provider-native streaming; cancellation, partial reply ve yalnız tamamlanmış cevabın persist edilmesi kurallarıyla ayrı v1.1B fazında açılmalıdır.
