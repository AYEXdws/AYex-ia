# AYEX-IA System Understanding Report — 2026-06-01

Bu rapor salt okuma/denetim modunda hazırlandı. Runtime kodu, testler, `.ayex` verisi, seed/context verisi, git staging/commit/push, dosya silme/taşıma/yeniden adlandırma ve test çalıştırma yapılmadı. Dış network/model/API çağrısı yapılmadı.

Not: Kullanıcı `vizyon.txt` istedi; repo kökünde `vizyon.txt` bulunmadı. Aynı rolü taşıyan `VISION.md` mevcut olduğu için vizyon kaynağı olarak `VISION.md`, `PROJECT_STATE.md`, `README.md`, `PHASES.md`, `ARCHITECTURE.md`, `AI_HANDOFF.md`, `IMPLEMENTATION_PLAN.md`, mevcut audit raporu ve ilgili `docs/*.md` checkpoint/design dosyaları kullanıldı.

## 1. AYEX-IA'nın Gerçek Vizyonu Nedir?

AYEX-IA'nın gerçek vizyonu sıradan chatbot, project manager, Codex clone veya public feed ürünü olmak değil. Gerçek vizyon, Ahmet'in context, memory, decisions, tasks, safe actions, workflows ve personal reasoning kapasitesini taşıyan kişisel operasyon sistemi olmak.

Vizyonun çekirdeği:

- Ahmet'e özel personal IA operating core: `VISION.md`, `PROJECT_STATE.md`.
- Veri -> Anlam -> İçgörü -> İnsan formülü: `docs/ayex-context-engine-v0-design.md`.
- Ana runtime ayrımı: `/chat` düşünme, konuşma, bağlam, karar ve netlik yüzeyi; `/action` güvenli yürütme ve onaylı aksiyon yüzeyi: `VISION.md`, `PROJECT_STATE.md`, `ARCHITECTURE.md`.
- Project execution güçlü bir modül, ama ana kimlik değil: `VISION.md`, `PROJECT_STATE.md`.
- Public axis uzun vadede var, ama mevcut reset anlatısı public/n8n/feed merkezini repo odağından çıkarıyor: `README.md`, `IMPLEMENTATION_PLAN.md`.

Acımasız gerçek: vizyon çok daha büyük; repo şu an bu vizyonun özellikle güvenli backend omurgasına ağırlık vermiş durumda. Kullanıcının hayatında netlik üreten uçtan uca product henüz yok.

## 2. Kod Tabanı Bu Vizyona Ne Kadar Uyuyor?

Uyduğu yerler:

- `/chat` ve `/action` ayrımı gerçekten var: `backend/src/routes/chat.py`, `backend/src/routes/action.py`.
- Context Engine fikri kodda karşılık bulmuş: `backend/src/context_engine/*`, `data/context/ayex_context_seed_v0.json`.
- Memory candidate -> review queue sınırı kodda var: `backend/src/context_engine/candidates.py`, `backend/src/context_engine/review_queue.py`, `scripts/view_memory_review_queue.py`, `scripts/enqueue_memory_review_candidates.py`.
- Güvenli action/patch/approval omurgası ciddi şekilde uygulanmış: `backend/src/actions/*`, `backend/src/routes/action.py`, `scripts/check_patch_apply_integrity.py`, `scripts/plan_patch_restore.py`, `scripts/restore_patch_backup.py`.
- Operator mantığının read-only CLI zemini var: `scripts/operator_status.py`, `scripts/repo_hygiene_inventory.py`, `scripts/repo_hygiene_commit_plan.py`.
- Frontend artık public feed landing değil, private operator console yönünde: `frontend/src/pages/SystemPage.jsx`, `frontend/src/components/ChatPanel.jsx`, `frontend/src/components/StatusPanel.jsx`, `frontend/src/components/SessionRail.jsx`.

Uymadığı veya eksik kaldığı yerler:

- Vizyon "kişisel operasyon sistemi" diyor, UI ise hâlâ chat + statü paneli ağırlığında: `frontend/src/pages/SystemPage.jsx`.
- Memory review queue backend/CLI tarafında var, ama kullanıcıya review product olarak sunulmuyor: `scripts/view_memory_review_queue.py`, `frontend/src/*`.
- Action safety çok güçlü ama ürün yüzeyi yok: `backend/src/actions/*`, `frontend/src/components/StatusPanel.jsx`.
- Project-state awareness var ama proje yürütme cockpit'i yok: `backend/src/projects/service.py`, `backend/src/routes/projects.py`, `frontend/src/components/SessionRail.jsx`.
- Top-level docs hâlâ Phase 0/reset diliyle konuşuyor, kod ise Phase 1/2 seviyesinde parçalar içeriyor: `PHASES.md`, `README.md`, `docs/ayex-ia-current-state-audit-2026-06-01.md`.

Sonuç: Kod tabanı vizyonun güvenli altyapısına yaklaşık uyuyor; ürün deneyimi vizyona henüz yetişmiyor.

## 3. Sistem Şu Anda Hangi Ana Parçalardan Oluşuyor?

Ana parçalar:

- FastAPI backend: `backend/src/index.py`.
- Route yüzeyleri: `backend/src/routes/chat.py`, `backend/src/routes/action.py`, `backend/src/routes/history.py`, `backend/src/routes/projects.py`, `backend/src/routes/profile.py`, `backend/src/routes/self_model.py`, `backend/src/routes/actions.py`, `backend/src/routes/intel.py`, `backend/src/routes/events.py`, `backend/src/routes/auth.py`.
- Service container ve runtime wiring: `backend/src/services/container.py`.
- Model/provider routing: `backend/src/services/model_service.py`, `backend/src/services/model_router.py`, `backend/src/services/openai_client.py`, `backend/src/services/anthropic_client.py`.
- Context Engine: `backend/src/context_engine/models.py`, `bootstrap.py`, `retrieval.py`, `prompt.py`, `project_ingestion.py`, `candidates.py`, `review_queue.py`.
- State store: `backend/src/memory/sqlite_state.py`, `.ayex/state.db`.
- Action/approval/patch safety: `backend/src/actions/approval_store.py`, `boundary.py`, `execution_contract.py`, `patch_proposal.py`, `patch_apply.py`, `patch_backup.py`, `patch_apply_events.py`, `patch_recovery_events.py`, `audit_log.py`.
- Frontend operator console: `frontend/src/App.jsx`, `frontend/src/pages/SystemPage.jsx`, `frontend/src/components/*`.
- Runtime state: `.ayex/*`.
- Seed context: `data/context/ayex_context_seed_v0.json`.
- Operator/repo hygiene scripts: `scripts/operator_status.py`, `scripts/repo_hygiene_inventory.py`, `scripts/repo_hygiene_commit_plan.py`.
- Patch/recovery scripts: `scripts/create_patch_proposal.py`, `scripts/view_patch_proposals.py`, `scripts/view_patch_apply_events.py`, `scripts/view_patch_backups.py`, `scripts/view_patch_recovery_events.py`, `scripts/check_patch_apply_integrity.py`, `scripts/plan_patch_restore.py`, `scripts/restore_patch_backup.py`.
- Legacy/frozen surfaces: `src/ayex_core`, `src/ayex_api`, `backend/src/routes/web.py`, `frontend/src/components/HeroSection.jsx`, `arduino/*`, `automation/n8n`: `README.md`.

## 4. Backend'de Gerçekten Çalışan Yetenekler Neler?

Kod seviyesinde gerçek backend yetenekleri:

- App boot ve router registration: `backend/src/index.py`.
- Auth login ve bearer auth middleware: `backend/src/routes/auth.py`, `backend/src/middleware/auth_middleware.py`.
- Chat endpoint: `backend/src/routes/chat.py`.
- Session list/create/messages/delete/decision feedback: `backend/src/routes/history.py`.
- Project CRUD-benzeri API: `backend/src/routes/projects.py`.
- Profile get/update: `backend/src/routes/profile.py`.
- Self overview: `backend/src/routes/self_model.py`.
- Permission grants ve generic action execute: `backend/src/routes/actions.py`, `backend/src/actions/policy.py`.
- Main `/action` endpoint with boundary/audit/approval/patch apply: `backend/src/routes/action.py`.
- Health/readiness: `backend/src/routes/health.py`.
- Intel/events yüzeyi: `backend/src/routes/intel.py`, `backend/src/routes/events.py`, `backend/src/intel/*`.
- Cost guard: `backend/src/services/cost_guard.py`.
- Model routing/fallback/cache/provider wrappers: `backend/src/services/model_router.py`, `backend/src/services/model_service.py`.
- SQLite runtime state initialization: `backend/src/memory/sqlite_state.py`.

Uncertain:

- HTTP server bu denetimde çalıştırılmadı. Bu yüzden "endpoint canlı çalıştı" değil, "kodda route ve entegrasyon mevcut" denebilir.
- Dış model/provider çağrıları denetlenmedi; network/model çağrısı yapılmadı.
- Audio/TTS/STT gerçek runtime durumu doğrulanmadı; route ve service dosyaları var: `backend/src/routes/audio.py`, `backend/src/routes/tts.py`, `backend/src/services/stt_service.py`, `backend/src/services/tts_service.py`.

## 5. Frontend'de Gerçekten Kullanıcıya Sunulan Yetenekler Neler?

Kullanıcıya görünen mevcut frontend yüzeyi:

- Tek ana sayfa: `frontend/src/App.jsx` -> `frontend/src/pages/SystemPage.jsx`.
- Login ekranı: `frontend/src/pages/SystemPage.jsx`.
- Auth token localStorage kullanımı: `frontend/src/pages/SystemPage.jsx`.
- Surface yükleme:
  - `/sessions?limit=24`
  - `/projects?limit=16`
  - `/profile`
  - `/self/overview`
  - `/actions/grants`
  - `/intel`
  Dosya: `frontend/src/pages/SystemPage.jsx`.
- Proje oluşturma: `frontend/src/pages/SystemPage.jsx` -> `/projects`.
- Chat gönderme: `frontend/src/components/ChatPanel.jsx` -> `/chat`.
- Session message load: `frontend/src/components/ChatPanel.jsx` -> `/sessions/{session_id}/messages`.
- Decision feedback: `frontend/src/components/ChatPanel.jsx`, `frontend/src/components/MessageBubble.jsx` -> `/sessions/{session_id}/messages/{message_id}/decision-feedback`.
- Sol rail: projeler ve oturumlar: `frontend/src/components/SessionRail.jsx`.
- Sağ statü paneli: model, latency, source, profile, aktif proje, self model, kararlar, grants, helper context, son cevap izleri: `frontend/src/components/StatusPanel.jsx`.
- Cevap trace gösterimi: `frontend/src/components/MessageBubble.jsx`.

Kullanıcıya sunulmayan ama backend/scriptte olan yetenekler:

- Memory review queue list/review: backend/script var, UI yok.
- Patch proposal viewer: script var, UI yok.
- Approval queue: backend/log var, UI yok.
- Patch apply/recovery/integrity: scripts/checkpoint var, UI yok.
- Repo hygiene / operator status: scripts var, UI yok.
- `.ayex` runtime state browser yok.
- Context seed inspector yok.

Acımasız gerçek: Frontend "operator product" gibi görünmeye başlamış ama en kritik operator işleri hâlâ terminal/script seviyesinde.

## 6. Chat Sistemi Nasıl Çalışıyor?

Kod yolu: `backend/src/routes/chat.py`.

Akış:

1. `ChatRequest` alınıyor: `backend/src/schemas.py`.
2. Boş mesaj reddediliyor: `backend/src/routes/chat.py`.
3. Kullanıcı/request bilgisi middleware state'ten alınıyor: `backend/src/routes/chat.py`, `backend/src/middleware/auth_middleware.py`, `backend/src/middleware/request_metrics.py`.
4. Mesaj sınıflandırılıyor: `backend/src/services/query_context.py`, `classify_message_v0`.
5. Memory candidate preview çalışıyor: `backend/src/context_engine/candidates.py`, `backend/src/routes/chat.py`.
6. Cost guard çalışıyor: `backend/src/services/cost_guard.py`.
7. Guard geçerse memory review enqueue ancak env flag açıksa deneniyor: `backend/src/config/env.py`, `backend/src/routes/chat.py`.
8. Session oluşturuluyor/kullanılıyor ve user mesajı kaydediliyor: `backend/src/services/chat_store.py`, `backend/src/turns/persistence.py`.
9. Duplicate assistant response cache kontrol ediliyor: `backend/src/routes/chat.py`.
10. Query context hazırlanıyor: `backend/src/services/query_context.py`.
11. Context Engine seed + project ingestion + retrieval + prompt packet çalışıyor: `backend/src/context_engine/bootstrap.py`, `project_ingestion.py`, `retrieval.py`, `prompt.py`, `backend/src/routes/chat.py`.
12. Memory relevance filtresi profile/project/recalled memory bloklarını düzenliyor: `backend/src/services/memory_relevance.py`.
13. Model seçiliyor: `backend/src/services/model_router.py`.
14. Model çağrısı yapacak yol hazırlanıyor: `backend/src/services/model_service.py`.
15. Assistant cevabı session/state içine yazılıyor: `backend/src/services/chat_store.py`, `backend/src/turns/persistence.py`.
16. Metrics ile `ChatResponse` dönüyor: `backend/src/schemas.py`.

Önemli gözlem:

- `CHAT_EXTERNAL_INTEL_ENABLED = False`: `/chat` içinde external/live intel akışı varsayılan olarak kapalı: `backend/src/routes/chat.py`.
- `/chat` memory candidate extraction yapıyor ama default kalıcı memory yazmıyor: `backend/src/routes/chat.py`, `backend/src/config/env.py`.
- `/chat` context failure durumunda fail-soft davranacak şekilde yazılmış: `backend/src/routes/chat.py`.

Uncertain:

- Bu denetimde `/chat` endpoint'i çalıştırılmadı.
- Gerçek provider model cevabı ve latency doğrulanmadı.

## 7. Memory / Context Sistemi Nasıl Çalışıyor?

Context sistemi iki ayrı katmanda okunmalı:

1. Seed/context/retrieval katmanı.
2. Runtime memory candidate/review queue katmanı.

Seed/context/retrieval:

- Seed path: `data/context/ayex_context_seed_v0.json`.
- Seed loader: `backend/src/context_engine/bootstrap.py`.
- Şema: `backend/src/context_engine/models.py`.
- Store/read/summary: `backend/src/context_engine/store.py`.
- Retrieval intent/domain selection: `backend/src/context_engine/retrieval.py`.
- Prompt packet formatter: `backend/src/context_engine/prompt.py`.
- Project docs ingestion: `backend/src/context_engine/project_ingestion.py`.

Memory candidate/review:

- Candidate extraction: `backend/src/context_engine/candidates.py`.
- Candidate preview `/chat` metrics içinde: `backend/src/routes/chat.py`.
- Review queue schema/read/append/filter/summary: `backend/src/context_engine/review_queue.py`.
- Queue viewer: `scripts/view_memory_review_queue.py`.
- Manual enqueue CLI: `scripts/enqueue_memory_review_candidates.py`.

Runtime durum, içerik basmadan sayı olarak:

- `.ayex/memory_review_queue.jsonl`: 1 satır.
- `.ayex/memory*.json`, `.ayex/memory*_*.jsonl` dosyaları mevcut.
- SQLite `long_term_memory`: 0 satır.
- SQLite `session_memory`: 62 satır.
- SQLite `profile_state`: 1 satır.

Acımasız gerçek:

- Memory adaylarını fark etme ve sıraya alma var.
- Memory governance ürün olarak yok.
- Queue item -> human review -> durable memory apply zinciri tamamlanmış görünmüyor.
- `applied_to_memory` statüsü design'da gelecek durum olarak anlatılıyor: `docs/ayex-context-engine-v0-phase-e3-memory-review-queue-design.md`.

## 8. Action / Operator Sistemi Ne Durumda?

Action sistemi:

- `/action` route mevcut: `backend/src/routes/action.py`.
- Boundary sınıflandırma: `backend/src/actions/boundary.py`.
- Execution contract: `backend/src/actions/execution_contract.py`.
- Audit log: `backend/src/actions/audit_log.py`.
- Approval store/signature/binding: `backend/src/actions/approval_store.py`.
- Patch approval parse: `backend/src/actions/patch_approval.py`.
- Patch proposal: `backend/src/actions/patch_proposal.py`.
- Patch apply: `backend/src/actions/patch_apply.py`.
- Backup: `backend/src/actions/patch_backup.py`.
- Apply/recovery events: `backend/src/actions/patch_apply_events.py`, `backend/src/actions/patch_recovery_events.py`.
- Result report: `backend/src/actions/result_report.py`.
- Bounded executor/loop: `backend/src/actions/bounded_executor.py`, `backend/src/actions/bounded_loop.py`.

Operator sistemi:

- Design: `docs/operator-mode-v0-design.md`.
- CLI status: `scripts/operator_status.py`.
- Repo hygiene inventory: `scripts/repo_hygiene_inventory.py`.
- Commit plan: `scripts/repo_hygiene_commit_plan.py`.
- Checkpointler: `docs/operator-mode-v0-phase-0b-live-smoke-checkpoint.md`, `docs/operator-mode-v0-phase-0c-live-smoke-checkpoint.md`, `docs/operator-mode-v0-phase-0d-live-smoke-checkpoint.md`, `docs/repo-hygiene-v0-plan.md`, `docs/repo-hygiene-v0-phase-0c-live-commit-plan-checkpoint.md`, `docs/repo-hygiene-v0-phase-0d-manual-commit-execution-plan.md`.

Durum:

- Action/patch safety core güçlü.
- Operator read-only CLI mantığı mevcut.
- Operator product UI eksik.
- Operator API route bu denetimde görülmedi; design'da future step olarak geçiyor: `docs/operator-mode-v0-design.md`.

## 9. Proje Yönetimi ve Project-State Farkındalığı Ne Durumda?

Mevcut parçalar:

- Proje vizyonu/top state docs: `PROJECT_STATE.md`, `PHASES.md`, `ARCHITECTURE.md`, `AI_HANDOFF.md`, `IMPLEMENTATION_PLAN.md`.
- Project service: `backend/src/projects/service.py`.
- Project routes: `backend/src/routes/projects.py`.
- SQLite `projects` table: `backend/src/memory/sqlite_state.py`.
- Context Engine project ingestion: `backend/src/context_engine/project_ingestion.py`.
- Frontend proje listesi ve yeni proje oluşturma: `frontend/src/pages/SystemPage.jsx`, `frontend/src/components/SessionRail.jsx`.
- Self overview project count/stale count: `backend/src/self_model/service.py`, `frontend/src/components/StatusPanel.jsx`.
- Project-state update suggestion/update scripts: `scripts/suggest_ayex_project_state_update.py`, `scripts/update_ayex_project_state.py`.

Mevcut runtime sayı:

- SQLite `projects`: 1 satır.
- SQLite `project_memory`: 0 satır.
- SQLite `decision_history`: 1 satır.

Eksikler:

- Chat payload'ında seçili frontend project id gönderilmiyor gibi görünüyor: `frontend/src/components/ChatPanel.jsx`, `frontend/src/pages/SystemPage.jsx`.
- Project milestones/open loops/risks/decisions için tam UI yok.
- Workspace registry design'da var, ama product olarak görünmüyor: `docs/ayex-context-engine-v0-design.md`, `backend/src/context_engine/models.py`.
- Project-state docs ile runtime project DB arasında otomatik, güvenilir, insan-onaylı senkronizasyon net değil.

Uncertain:

- `scripts/update_ayex_project_state.py` gerçek kullanım protokolü bu denetimde çalıştırılmadı.

## 10. Güvenlik, Onay, Risk ve Credential Tarafında Sorun Var mı?

Evet, sorun var.

Credential tarafı:

- `.env.example` içinde sensitive-looking value detected.
- Bu raporda hiçbir credential değeri yazılmadı.
- Tespit edilen riskli anahtar isimleri: `OPENAI_API_KEY`, `AYEX_API_KEY`, `ANTHROPIC_API_KEY`, `AYEX_PASS`, `AYEX_JWT_SECRET`, `AYEX_INTEL_INGEST_TOKEN`: `.env.example`.
- Bu dosya git status'ta modified görünüyor.

Güvenlik/approval tarafında güçlü yanlar:

- Approval id, signature, TTL, single-use mantığı var: `backend/src/actions/approval_store.py`.
- Patch binding exact payload/hash ile bağlanıyor: `backend/src/actions/approval_store.py`, `backend/src/actions/patch_proposal.py`.
- Patch apply secret path, absolute path, traversal, symlink ve hash kontrolleri içeriyor: `backend/src/actions/patch_proposal.py`, `backend/src/actions/patch_apply.py`.
- Backup ve restore-aware integrity var: `backend/src/actions/patch_backup.py`, `scripts/check_patch_apply_integrity.py`.
- Memory queue secret/evidence cap tasarımı var: `docs/ayex-context-engine-v0-phase-e3-memory-review-queue-design.md`, `backend/src/context_engine/review_queue.py`.

Riskli yanlar:

- `.env.example` sensitive-looking value detected.
- `.ayex` runtime dosyaları çok sayıda ve potansiyel private data içeriyor; içerik basılmadı.
- Worktree çok kirli: 110 changed entries bu denetimde sayıldı; önceki audit dosyasının oluşturulması bu sayıya dahil.
- `backend/src/__pycache__`, `scripts/__pycache__`, `.DS_Store` gibi generated/local artifacts repo ağacında mevcut görünüyor.
- `/action` patch apply safety güçlü olsa da atomic transaction tam değil; bu önceki audit ve checkpointlerde de risk olarak belirtilmiş: `docs/patch-apply-v0-phase-3c3e-live-restore-aware-integrity-checkpoint.md`, `docs/ayex-ia-current-state-audit-2026-06-01.md`.

## 11. Sistem Neden Henüz v1 Operator Product Değil?

Çünkü operator intelligence'ın çoğu terminalde ve checkpointlerde; product yüzeyi eksik.

Somut nedenler:

- Memory review queue UI yok: `backend/src/context_engine/review_queue.py`, `scripts/view_memory_review_queue.py`, `frontend/src/*`.
- Approval queue UI yok: `.ayex/action_approvals.jsonl`, `backend/src/actions/approval_store.py`, `frontend/src/*`.
- Patch proposal/apply/recovery/integrity UI yok: `scripts/view_patch_proposals.py`, `scripts/check_patch_apply_integrity.py`, `frontend/src/*`.
- Operator status API/panel görünmüyor: `docs/operator-mode-v0-design.md`, `scripts/operator_status.py`, `frontend/src/components/StatusPanel.jsx`.
- Project cockpit yok; sadece liste/aktif proje özeti var: `frontend/src/components/SessionRail.jsx`, `frontend/src/components/StatusPanel.jsx`.
- Project-state docs/runtime DB ilişkisinin güvenilir ürün akışı yok: `PROJECT_STATE.md`, `backend/src/projects/service.py`, `backend/src/context_engine/project_ingestion.py`.
- Credential hygiene çözülmemiş: `.env.example`.
- Worktree 110 changed entry ile v1 stabilitesine uygun değil: git status metadata.
- Top-level docs reset/Phase 0 diyor; kod çok daha ileri ve dağınık bir state'te: `README.md`, `PHASES.md`, `docs/ayex-ia-current-state-audit-2026-06-01.md`.
- Kullanıcının hayatında netlik üreten "tek yerden kontrol" deneyimi yok; UI hâlâ chat/status ağırlıklı.

Kısa hüküm: Sistem v1 operator product değil; v1 operator product için gereken trust boundary'ler backendde var, ama productlaştırılmış kontrol yüzeyi yok.

## 12. v1 Olmak İçin En Kritik 10 Eksik

1. Secret scrub ve `.env.example` temizliği: `.env.example`.
2. Dirty worktree hygiene ve commit/stage planının uygulanması: `docs/repo-hygiene-v0-phase-0d-manual-commit-execution-plan.md`.
3. Read-only operator status API: design var, route görünmüyor: `docs/operator-mode-v0-design.md`, `backend/src/routes/*`.
4. Frontend operator cockpit: `frontend/src/pages/SystemPage.jsx`, `frontend/src/components/StatusPanel.jsx`.
5. Memory review queue UI + approve/reject/edit/apply lifecycle: `backend/src/context_engine/review_queue.py`, `docs/ayex-context-engine-v0-phase-e3-memory-review-queue-design.md`.
6. Durable reviewed memory apply flow: `backend/src/memory/sqlite_state.py`, `backend/src/context_engine/review_queue.py`.
7. Patch/action safety UI: proposals, approvals, audit, backup, restore, integrity: `backend/src/actions/*`, `scripts/view_patch_*.py`.
8. Project cockpit: milestones, risks, decisions, open loops, next actions, session binding: `backend/src/projects/service.py`, `backend/src/context_engine/project_ingestion.py`, `frontend/src/components/SessionRail.jsx`.
9. Docs-current-state alignment: `README.md`, `PHASES.md`, `PROJECT_STATE.md`, `docs/ayex-ia-current-state-audit-2026-06-01.md`.
10. Frontend smoke/verification discipline for actual UI: `frontend/src/*`, no current browser smoke was run in this denetim.

## 13. Ahmet'in Vizyonuna Göre En Doğru Sıradaki Geliştirme Adımları

Doğru sıra "daha çok feature" değil, "operasyonel netlik" olmalı.

1. Secret ve repo hygiene freeze.
   - Önce `.env.example` riskini düzelt.
   - 110 changed entry'yi gruplandır.
   - Runtime/test/docs/local artifacts ayrımını yap.
   - Kaynaklar: `.env.example`, `docs/repo-hygiene-v0-plan.md`, `docs/repo-hygiene-v0-phase-0d-manual-commit-execution-plan.md`.

2. Top-level truth alignment.
   - `README.md`, `PROJECT_STATE.md`, `PHASES.md`, `ARCHITECTURE.md`, `AI_HANDOFF.md` gerçek implementation state'i yansıtmalı.
   - Şu an Phase 0 dili ile backend gerçekliği çakışıyor.

3. Operator status read-only API + UI.
   - `scripts/operator_status.py` product yüzeyine taşınmalı.
   - İlk hedef yazma değil, görünürlük.
   - Bu Ahmet'in "şu an sistem ne durumda?" sorusuna cevap verir.

4. Memory review queue productlaştırma.
   - `pending_review` item'ları güvenli özetle göster.
   - Approve/reject/needs-edit akışı ekle.
   - Kalıcı memory apply ayrı ve explicit olmalı.

5. Action/patch safety cockpit.
   - Approval queue, patch proposals, apply events, restore/integrity state tek ekranda görünmeli.
   - Bu olmadan `/action` güvenli ama kullanışsız kalır.

6. Project cockpit.
   - Aktif proje, next action, open risk, last decision, session binding, workspace health tek yerde olmalı.
   - Project execution modül olmaya ancak burada başlar.

7. Chat'i netlik üreten operator entrypoint yap.
   - Chat sadece cevap vermemeli; hangi context'i kullandığını, hangi memory/project state'in eksik olduğunu ve sıradaki doğru aksiyonu gösterebilmeli.

Bu sıra Ahmet'in formülüne uyuyor: önce veri/state görünür olur, sonra anlam çıkar, sonra içgörü üretilir, sonra insana karar netliği olarak döner.

## 14. Merkezi Öneme Sahip Dosyalar

Ürün/vizyon:

- `VISION.md`
- `PROJECT_STATE.md`
- `README.md`
- `PHASES.md`
- `ARCHITECTURE.md`
- `AI_HANDOFF.md`
- `IMPLEMENTATION_PLAN.md`
- `docs/ayex-ia-current-state-audit-2026-06-01.md`
- `docs/ayex-context-engine-v0-design.md`
- `docs/operator-mode-v0-design.md`
- `docs/ayex-context-engine-v0-phase-e3-memory-review-queue-design.md`

Backend runtime:

- `backend/src/index.py`
- `backend/src/services/container.py`
- `backend/src/config/env.py`
- `backend/src/schemas.py`
- `backend/src/memory/sqlite_state.py`

Chat/context/memory:

- `backend/src/routes/chat.py`
- `backend/src/services/query_context.py`
- `backend/src/services/memory_relevance.py`
- `backend/src/context_engine/models.py`
- `backend/src/context_engine/bootstrap.py`
- `backend/src/context_engine/retrieval.py`
- `backend/src/context_engine/prompt.py`
- `backend/src/context_engine/project_ingestion.py`
- `backend/src/context_engine/candidates.py`
- `backend/src/context_engine/review_queue.py`
- `data/context/ayex_context_seed_v0.json`

Action/safety:

- `backend/src/routes/action.py`
- `backend/src/actions/boundary.py`
- `backend/src/actions/approval_store.py`
- `backend/src/actions/patch_proposal.py`
- `backend/src/actions/patch_apply.py`
- `backend/src/actions/patch_backup.py`
- `backend/src/actions/patch_apply_events.py`
- `backend/src/actions/patch_recovery_events.py`
- `backend/src/actions/audit_log.py`
- `backend/src/actions/execution_contract.py`

Project/operator:

- `backend/src/routes/projects.py`
- `backend/src/projects/service.py`
- `backend/src/self_model/service.py`
- `backend/src/routes/self_model.py`
- `scripts/operator_status.py`
- `scripts/repo_hygiene_inventory.py`
- `scripts/repo_hygiene_commit_plan.py`
- `scripts/view_memory_review_queue.py`
- `scripts/enqueue_memory_review_candidates.py`
- `scripts/check_patch_apply_integrity.py`

Frontend:

- `frontend/src/App.jsx`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/ChatPanel.jsx`
- `frontend/src/components/StatusPanel.jsx`
- `frontend/src/components/SessionRail.jsx`
- `frontend/src/components/MessageBubble.jsx`
- `frontend/src/styles/index.css`

Runtime/private state:

- `.ayex/state.db`
- `.ayex/memory_review_queue.jsonl`
- `.ayex/action_approvals.jsonl`
- `.ayex/action_audit.jsonl`
- `.ayex/patch_apply_events.jsonl`
- `.ayex/patch_recovery_events.jsonl`
- `.ayex/patch_proposals/*`

Bu runtime dosyalarının içerikleri rapora basılmadı.

## 15. Eski, Yarım, Gereksiz veya Vizyonla Uyumsuz Görünen Parçalar

Eski/frozen görünüyor:

- `src/ayex_core`: README bunu legacy/frozen sayıyor.
- `src/ayex_api`: compatibility wrapper olarak kalıyor.
- `backend/src/routes/web.py`: README'de legacy/frozen boundary içinde.
- `frontend/src/components/HeroSection.jsx`: public/feed geçmişinden kalan yüzey gibi görünüyor; mevcut `App.jsx` bunu kullanmıyor.
- `arduino/*`: legacy/frozen; canonical device alanı `esp32-client`.
- `automation/n8n`: README reset sınırında eski public/feed yönü olarak geçiyor; git status'ta eski workflow deletion'ları var.

Yarım görünüyor:

- Operator Mode: design + CLI var, API/UI yok.
- Memory review: candidate + queue var, review/apply product yok.
- Project-state: docs + DB + frontend list var, gerçek project cockpit yok.
- Workspace registry: design/schema var, ürün akışı yok.
- Public insight: vizyonda var, reset docs'a göre ertelenmiş; şu an merkez olmamalı.
- Physical presence: ESP32 dosyaları var, ana ürün omurgasına bağlı değil.
- Local model routing: API/provider routing var; gerçek local model path görünmüyor.

Vizyonla uyumsuz riskler:

- `.env.example` içinde sensitive-looking value detected.
- Generated/local dosyalar repo ağacında görünüyor: `__pycache__`, `.DS_Store`.
- Top-level docs ve implementation state tutarsız.
- UI'da hâlâ "canli veri ile karar", helper context/intel copy'leri var; reset vizyonu public/intel merkezinden uzaklaşıyor: `frontend/src/components/ChatPanel.jsx`, `frontend/src/components/StatusPanel.jsx`, `README.md`.

## Runtime ve Git Durumu Kısa Özeti

Denetim sırasında güvenli metadata olarak görülenler:

- Branch: `codex/unified-context-console`.
- Upstream relation: ahead 24, behind 0.
- Changed entries: 110.
- Status counts: 32 modified, 5 deleted, 73 untracked.
- Area counts: backend 63, root_or_other 18, scripts 8, docs 8, frontend 6, automation 3, device 2, data 1, legacy_src 1.
- Test dosyası sayısı: 56.
- Test function sayısı: 520.
- Docs markdown sayısı: 58.
- Backend Python dosyası sayısı: 108.
- Frontend source dosyası sayısı: 12.
- Script dosyası sayısı: 20.

`.ayex` counts, içerik basmadan:

- `.ayex/memory_review_queue.jsonl`: 1 line.
- `.ayex/action_approvals.jsonl`: 12 lines.
- `.ayex/action_audit.jsonl`: 52 lines.
- `.ayex/patch_apply_events.jsonl`: 1 line.
- `.ayex/patch_recovery_events.jsonl`: 1 line.
- SQLite row counts: `projects=1`, `session_memory=62`, `decision_history=1`, `permission_grants=5`, `long_term_memory=0`, `project_memory=0`, `profile_state=1`, `action_audit=0`.

## Denetim Komut Özeti

Kullanılan komut türleri:

- Dosya varlığı ve listeleme: `test`, `find`, `rg --files`.
- Doküman okuma: `sed`, `rg`.
- Kod yüzeyi inceleme: `rg`, `find`, `sed`.
- Runtime metadata sayımı: `find`, `wc`, `sqlite3` count sorguları.
- Git metadata: `git rev-parse`, `git rev-list --left-right --count`, `git status --porcelain=v1 -uall`.
- Credential denetimi: sadece key isimleri redacted olarak çıkarıldı; değerler yazılmadı.

Çalıştırılmayanlar:

- Testler.
- Dev server.
- Runtime endpoint çağrıları.
- Network/model/API çağrıları.
- Patch/apply/restore.
- Git add/commit/push.

## Final Hüküm

AYEX-IA şu anda Ahmet'in kişisel operasyon sistemi vizyonuna doğru kurulmuş ciddi bir backend ve safety omurgasıdır; ama henüz Ahmet'in günlük karar, proje, memory ve action akışlarını tek yerden yöneten v1 operator product değildir.

Sistem şu an "chatbot değil" iddiasını backend mimarisiyle kanıtlamaya başlamış durumda. Fakat kullanıcı açısından hâlâ büyük ölçüde chat + status panel + terminal scriptleri birleşimi. Vizyonun ürüne dönüşmesi için sıradaki iş daha fazla zeka eklemek değil; mevcut state'i görünür, denetlenebilir, karar üretir ve kullanıcıya netlik verir hale getirmek.
