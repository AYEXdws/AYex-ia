# AYEX-IA

AYEX-IA, Ahmet Cemal Kurulay için geliştirilen local-first kişisel IA işletim sistemidir.

Repo artık reset hazırlığında değil; Günlük Operator v1 yol haritasının aktif geliştirme aşamasındadır.

## Durum

Ürün yönü:
- public intel urunu degil
- n8n feed merkezi degil
- dashboard-first urun degil
- Ahmet icin personal cognitive core

Başarı ölçütü uzun cevap değil; Ahmet'in projeleri, kararları ve günlük odağı için güvenilir netlik üretmektir.

## Current Runtime

- FastAPI entrypoint: `backend/src/index.py`
- React operator surface: `frontend/src`
- Canonical operator truth: `GET /operator/snapshot`
- State store: SQLite through `backend/src/memory/sqlite_state.py`
- Primary interaction surfaces: `/chat` and `/action`
- Self-observation: bounded, read-only repo metadata and proposal previews

Current release line: `v1.0 local operator candidate`.

## V1 Capability Map

- Operator truth: `GET /operator/snapshot`
- Canonical project state: `GET /projects/{id}/state`
- Proposal-only project updates: `POST /projects/{id}/state-proposals`
- Normal and NDJSON chat: `POST /chat`, `POST /chat/stream`
- Reviewed memory lifecycle: approve, reject, apply and undo
- Approval-bound low-risk actions: proposal, exact approval, execute and undo
- Repo Intelligence: bounded observation and proposal-only architecture direction

Chat context precedence is fixed: current message, recent session, active project, approved memory, profile, then optional repo/intel metadata. Project state and approved memory are canonical; old conversation similarity cannot override them.

Repo observation is on demand. Normal login does not scan the repository. Model-assisted Reader/Architect reasoning is optional through `use_model=true`; deterministic bounded metadata is the default and fallback.

## Bu Repo Simdi Ne Iceriyor

Kalan kanonik alanlar:
- `backend/src`
- `frontend/src`
- `esp32-client`

## Migration Boundary

Kanonik runtime alanları:
- `backend/src`
- `frontend/src`
- `esp32-client`

Asagidaki alanlar legacy/frozen kabul edilir; acikca migrate edilmeden yeni davranis, yeni sorumluluk veya refactor eklenmez:
- `src/ayex_core`
- `src/ayex_api` compatibility wrapper olarak kalir
- `backend/src/routes/web.py`
- `frontend/src/components/HeroSection.jsx` içindeki eski public/feed davranışları
- `arduino/*`
- `automation/n8n`

Aktif v1 odağı:
- kimlik
- hafiza
- karar
- operator akisi
- action sistemi
- canonical project state
- güvenli memory lifecycle
- approval-bound action sistemi
- repo intelligence

## Simdilik Ne Yok

Bu reset sonrasinda cekirdek disi sayilan alanlar:
- n8n workflow katmani
- public feed sitesi
- public intel endpointleri
- feed-first urun anlatisi

## V1 Sırası

1. Truth Baseline ve tek operator snapshot
2. Project State v1
3. Chat Quality v1
4. Memory approve/apply/audit/undo
5. Safe Actions v1
6. Repo Reader ve Architect proposal katmanı
7. v1 hardening

All seven v1 steps are implemented on the local integration branch. Release/push is a separate owner decision.

## Safety Boundary

- Memory writes require reviewed state, explicit apply confirmation, audit and undo.
- Low-risk document creation requires a persisted proposal, session-bound signed approval and separate execute confirmation.
- The legacy generic filesystem write path is fail-closed.
- Repo Intelligence never returns `.env*`, `.ayex`, raw file contents, private payloads or diffs.
- Self-change output is proposal-only; patch apply, commit and push are not exposed.

## Known Limits

- `/chat/stream` provides immediate status events and streamed transport chunks; provider-native token streaming is not yet implemented.
- Repo sanitization is deterministic allowlist/regex defense, not a complete DLP product.
- Model-assisted repo reasoning is explicit and optional; runtime provider quality and timeout behavior depend on configured models.
- Physical, goals/routines, sync/backup and public publishing expansion remain post-v1 work.

Üç ajanlı geliştirmede State & Trust, Cognition ve Product alanları ayrı worktree/branch sahiplikleriyle yürütülür. Hiçbir ajan kullanıcı onayı olmadan kalıcı memory, patch apply, commit push veya dış sistem mutation'ı yapmaz.

## Kural

Yeni is eklemeden once soru su:

`Bu degisiklik AYEX-IA'yi Ahmet icin daha guclu bir personal cognitive OS yapiyor mu?`

Eger cevap net degilse degisiklik yapilmamali.
