# AYEX-IA ARCHITECTURE

- Last Updated: 2026-07-15
- Reference Branch: `codex/ayex-v1-integration`
- Release State: Local V1 candidate, not released

## 1. Mimari İlke

AYEX-IA'nın V1 mimarisi bir chat uygulaması değil, güven sınırları açık bir kişisel state ve operator sistemidir.

Temel ilkeler:

- canonical state, compatibility kaynağından üstündür
- read ile write sorumlulukları ayrıdır
- her kalıcı kişisel değişiklik önce proposal olur
- provider akışı tamamlanmadan assistant cevabı kanonik sayılmaz
- action yetkisi operation allowlist ile daraltılır
- repo gözlemi working-tree mutation'ı yapmaz
- local-first ve single-user varsayımı açıkça korunur
- post-V1 physical/public genişleme V1 çekirdeğine karıştırılmaz

## 2. V1 Runtime Topolojisi

```text
React Operator UI
  |-- Chat workspace
  |-- Plan workspace
  |-- Project / Memory / Action / System views
  |
FastAPI: backend/src/index.py
  |-- SessionRepository
  |-- Chat orchestration + ModelService
  |-- ProjectService / PersonalStateService
  |-- Memory lifecycle / LowRiskActionService
  |-- Operator snapshot + daily focus policy
  |-- RepoObservationService
  |
SQLiteStateStore
  |-- canonical sessions and summaries
  |-- canonical project and personal state
  |-- canonical memory lifecycle
  |-- daily focus, action and repo metadata
  |
Read-only compatibility inputs
  |-- JSONL ChatStore
  |-- legacy session_memory
  |-- frozen core / compatibility modules
```

Canonical application `backend/src/index.py:app`'dir. `src/ayex_api/server.py` yalnız bu app'i re-export eder. `backend/src/routes/web.py` V1 app'e register edilmez.

## 3. Sorumluluk Haritası

### `backend/src/index.py`

- FastAPI app ve middleware composition
- bearer-protected route registration
- SPA static delivery
- `AYEX_WEB_MVP_ONLY` durumunda audio/tts/event compatibility yüzeylerinin koşullu kaydı

### `SQLiteStateStore`

- schema initialization ve idempotent schema migration kayıtları
- canonical SQL transaction sınırları
- session, project, memory, personal state, focus, action ve repo metadata persistence
- version, hash, tombstone ve audit primitives

`SQLiteStateStore` legacy data migration kararı vermez. Schema'nın hazır olması eski gerçek verinin taşındığı anlamına gelmez.

### `SessionRepository`

- yeni session/message/summary yazımlarının tek facade'ı
- canonical SQLite read/write
- JSONL ve `session_memory` için read-only compatibility merge
- soft-delete/tombstone enforcement
- message idempotency ve recovery-oriented read semantics

`BackendServices.chat_store` adı compatibility için korunur, fakat nesne artık `SessionRepository`'dir.

### `backend/src/routes/chat.py`

- canonical intent ve mode seçimi
- context packet hazırlığı
- request idempotency claim/replay
- provider stream callback ve cancellation orchestration
- postprocess, completed-response persistence ve stage telemetry
- explicit personal proposal command short path

### `ModelService` ve provider client'ları

- buffered model çağrısı
- OpenAI Responses provider-native streaming
- Anthropic provider-native streaming
- provider-specific usage/model metadata normalizasyonu
- stream unavailable, cancelled ve interrupted ayrımı

### `ChatContextPacket` ve memory search

- fixed context precedence
- project-context mode gating
- canonical active+applied memory lookup
- prompt redaction ve bounded context rendering

### `ProjectService` ve `PersonalStateService`

- Project State ile Goal/Task/Routine domain'lerini ayrı tutar
- proposal create/list/apply/reject/undo lifecycle'ları
- expected version, before snapshot, hash ve audit enforcement
- private/sensitive content fail-closed validation

### Operator katmanı

- `build_system_snapshot`: tek normalize operator packet
- `PersonalStateService.daily_snapshot`: kişisel günlük state metadata'sı
- `build_system_snapshot._select_daily_focus`: deterministic personal-first focus policy
- `operator_daily_focus`: bugünün explicit user pin'i ve audit'i

### `LowRiskActionService`

- yalnız `document.create`
- persisted proposal
- user/session/payload/target bound signed single-use approval
- explicit execute, retry/reconciliation ve hash-guarded undo

### `RepoObservationService`

- on-demand bounded scanner
- redacted metadata ve v2 fingerprint
- optional model-assisted Reader/Architect reasoning
- fresh observation'a bağlı proposal-only direction
- repo write, patch, commit ve push yetkisi yok

### Frontend

- session restore ve chat transport continuity
- Daily Operator command strip
- Plan workspace ve proposal review
- Project State, Memory ve Action review
- Repo observation'ın explicit/on-demand tetiklenmesi
- partial/degraded kaynakları doğrulanmış başarı gibi göstermeme

## 4. Kanonik Veri Doğruları

| Domain | Canonical store | Compatibility source | Write kuralı |
| --- | --- | --- | --- |
| Sessions | SQLite `chat_sessions`, `chat_messages`, `session_summaries` | JSONL ChatStore, `session_memory` | Yeni runtime writes yalnız `SessionRepository` |
| Project State | SQLite project state/proposal/audit tabloları | legacy project projection | Proposal + exact version apply |
| Personal State | SQLite item/proposal/audit tabloları | Yok | Goal/task/routine proposal-first |
| Daily Focus | SQLite `operator_daily_focus` ve audit | Derived snapshot focus | Yalnız explicit POST/DELETE pin mutation |
| Memory | SQLite `memory_records` lifecycle + linked `long_term_memory` | review queue JSONL | Review, approve, explicit apply, reconciliation, undo |
| Action | SQLite proposal/execution metadata + approval record | legacy action routes | Yalnız `document.create` lifecycle |
| Repo observation | SQLite observation/proposal metadata | working-tree metadata | Observation read-only; proposal repo'yu değiştirmez |

## 5. Session ve Data Migration Akışı

### Runtime akışı

1. Session create veya chat turn `SessionRepository.ensure_session` üzerinden canonical SQLite session üretir.
2. User ve tamamlanmış assistant messages SQLite'a yazılır.
3. List/read sırasında canonical kayıt önce gelir.
4. Canonical kayıt yoksa JSONL veya `session_memory` read-only recovery kaynağı olabilir.
5. Tombstone varsa compatibility kayıt görünmez.

### Data migration akışı

1. `scripts/migrate_chat_sessions.py` default dry-run snapshot toplar.
2. Rapor yalnız counts ve issue codes üretir.
3. Owner dry-run sonucunu incelemeden apply yapılmaz.
4. Apply için mevcut state DB, mevcut olmayan ayrı backup path ve exact `APPLY_CANONICAL_SESSION_MIGRATION` token gerekir.
5. Backup SQLite backup API ile alınır.
6. Tombstone session'lar migrate edilmez; messages deterministic idempotency key ile eklenir.

Bu akış 2026-07-15 tarihinde owner onayıyla gerçek session verisine uygulandı. Repo dışı backup alındı; `95` session ve `402` message canonical SQLite'a taşındı. Legacy kaynaklar retention kararı için korundu. Memory migration çalıştırılmadı.

## 6. Chat Transport ve Persistence Akışı

1. Request bearer auth ve bounded request idempotency kimliği alır.
2. Intent bir kez belirlenir.
3. Session ve current user message idempotent biçimde persist edilir.
4. `ChatContextPacket` fixed precedence ile hazırlanır.
5. Model route seçilir.
6. Stream endpointi callback sağladıysa `ModelService.stream_action` provider-native delta üretmeyi dener.
7. Provider native stream açılmadan unavailable olursa buffered fallback kullanılabilir.
8. İlk delta çıktıktan sonra failover kapalıdır.
9. Cancellation/disconnect/timeout provider token'ını kapatır ve tamamlanmamış assistant persistence'ını engeller.
10. Tam cevap postprocess edilir, assistant message idempotent biçimde yazılır ve done event'i safe metrics ile döner.

Stage telemetry:

- `intent_ms`
- `context_ms`
- `provider_ms`
- `first_token_ms`
- `postprocess_ms`
- `persistence_ms`
- `total_ms` / `turn_ms`

Telemetry message content, prompt veya provider raw payload'ı değildir.

## 7. Context ve Memory Akışı

Context precedence:

1. current message
2. recent session
3. active project
4. approved memory
5. profile
6. optional repo/intel metadata

Buradaki `approved memory` etiketi prompt eligibility için yeterli değildir. Runtime sorgusu yalnız şu canonical kesişimi seçer:

```sql
memory_records.lifecycle_status = 'active'
AND memory_records.review_status = 'applied_to_memory'
AND memory_records.long_term_memory_id mevcut linked içeriğe işaret eder
```

Project scope varsa global ve aynı project kayıtları seçilebilir; project scope yoksa project-specific kayıt prompt'a girmez. Legacy orphan, unapplied candidate ve rolled-back kayıtlar compatibility alias üzerinden de aranamaz.

Values-free inventory ayrı bir operasyonel araçtır:

- DB read-only URI ile açılır.
- schema ve count bilgisi üretir.
- seed JSON'larda yalnız grup ve approval status sayar.
- value, statement, path, project adı veya session içeriği döndürmez.
- apply modu yoktur.

## 8. Proposal-first State Akışları

### Project State

1. Proposal bounded field set ile oluşturulur.
2. Canonical state değişmez.
3. List response redacted change preview ve canonical version taşır.
4. Apply exact expected version ve tekrar sensitivity/private-reference validation ister.
5. Canonical state, compatibility projection, proposal status ve audit tek SQLite transaction içinde değişir.
6. Undo current applied version, before snapshot ve integrity hash ister; state version geri sayılmaz.

### Personal State

1. Item type `goal`, `task` veya `routine` olur.
2. Operation `create`, `update` veya `archive` olur.
3. Proposal source yalnız `user` veya `chat` olabilir.
4. Update/archive target ve expected version ister.
5. Apply/reject atomiktir; undo applied version ve snapshot hash'e bağlıdır.
6. Goal, task ve routine referansları apply sınırında doğrulanır.

### Chat personal proposal short path

1. Anchored explicit command algılanır.
2. Ayraç ve bounded title doğrulanır.
3. Ambiguous/private-looking içerik fail-closed kalır.
4. Accepted komut local create proposal üretir.
5. Canonical item değişmez, model çağrısı ve memory enqueue yapılmaz.
6. Aynı explicit idempotency key ikinci proposal üretmez.

## 9. Personal-first Daily Operator Akışı

`SystemSnapshot` project-only bir dashboard değildir. Focus seçimi şu öncelik sırasını kullanır:

1. User-pinned focus
2. Critical overdue/blocked task
3. Active goal'a bağlı task
4. Active project'e bağlı task
5. Stale project doğrulama veya project next action
6. Memory review
7. Action/approval review
8. Repo release blocker

`GET /operator/snapshot` ve `GET /operator/today` read-only kalır. Mutation yalnız:

- `POST /operator/focus`
- `DELETE /operator/focus`

üzerinden, bugünün `Europe/Istanbul` local date kaydında yapılır. Optional personal item binding item existence ve type ile doğrulanır. Focus ve why metinleri sensitivity/private-path guard'dan geçer.

## 10. Public V1 Endpoint Aileleri

### Sessions ve chat

- `GET /sessions`
- `POST /sessions`
- `GET /sessions/{session_id}/messages`
- `DELETE /sessions/{session_id}`
- `POST /sessions/{session_id}/messages/{message_id}/decision-feedback`
- `POST /chat`
- `POST /chat/stream`

### Operator ve personal state

- `GET /operator/snapshot`
- `GET /operator/today`
- `POST /operator/focus`
- `DELETE /operator/focus`
- `GET /personal/state`
- `GET /personal/state/{item_id}`
- `GET /personal/state-proposals`
- `POST /personal/state-proposals`
- `POST /personal/state-proposals/{proposal_id}/apply`
- `POST /personal/state-proposals/{proposal_id}/reject`
- `POST /personal/state-proposals/{proposal_id}/undo`

### Project, memory, action ve self

- Project State proposal create/list/apply/reject/undo
- Memory review/records, approve/reject/apply ve undo
- `document.create` proposal list/create/approve/execute ve execution retry/undo
- Repo observation create/latest ve change proposal create

Tam endpoint matrisi [implementation handoff](docs/ayex-ia-daily-operator-v1-implementation-2026-07-15.md) içindedir.

## 11. Action ve Legacy Deprecation Sınırı

V1 write-capable allowlist:

```text
document.create
```

Kanonik lifecycle `/actions/proposals` ve ilişkili approval/execute/retry/undo endpointleridir.

Legacy davranış:

- `/action`, `AYEX_WEB_MVP_ONLY=true` iken execution service'e ulaşmadan bloklanır.
- `POST /actions/execute` OpenAPI'da deprecated ve V1 web modunda blokludur.
- Generic `filesystem.write`, patch apply/restore ve shell execution V1 proposal operasyonu değildir.
- Legacy `approved=true` kanonik document lifecycle onayı yerine geçmez.

Deprecated self-plan endpointleri:

- `GET /self/improvement-plan`
- `GET /self/branch-publication-plan`
- `GET /self/reader-agent-v1-plan`
- `GET /self/architect-agent-v1-plan`
- `GET /self/proposal-only-patch-plan`

Bu endpointlerin mevcut olması aktif ürün sorumluluğu veya write yetkisi anlamına gelmez.

## 12. Repo Observation Güven Sınırı

Canonical self-observation akışı:

- `POST /self/observations`
- `GET /self/observations/latest`
- `POST /self/change-proposals`

Guarantees:

- working-tree read-only
- `.env*`, `.ayex` ve generated/private tree pruning
- root boundary ve symlink rejection
- file count, per-file byte, total byte ve time budget
- partial/freshness/fingerprint görünürlüğü
- stale veya unverifiable observation için fail-closed proposal
- response içinde raw source, diff, patch veya credential olmaması
- apply, commit, push ve deploy yolunun bulunmaması

## 13. Frozen Envanter

| Alan | 2026-07-15 durumu | V1 sorumluluğu |
| --- | --- | --- |
| `backend/src/routes/web.py` | Mevcut, 1 tracked file | Frozen; canonical app'e register edilmez |
| `esp32-client` | Mevcut, 4 tracked file | Firmware istemcisi; V1 release kapsamı dışında |
| `arduino` | Mevcut, 2 tracked sketch | Legacy firmware prototypes; frozen |
| `src/ayex_core` | Mevcut, 7 tracked file | Legacy core; yeni davranış eklenmez |
| `src/ayex_api` | Mevcut, 2 tracked file | Canonical app compatibility re-export |
| `firmware/` | Yok | Ayrı runtime alanı yok |
| `automation/n8n` | Yok | Geri getirilmedi |

Frozen, silinmiş demek değildir. Yukarıdaki mevcut dosyalar bu dokümantasyon fazında korunur. Buna karşılık eski public/feed dosyaları mevcut değildir ve V1 tarafından yeniden açılmaz.

## 14. Release ve Deployment Sınırı

Yerel teknik gate:

1. Python compile
2. Full backend tests
3. Frontend node tests
4. Frontend production build
5. Scoped `git diff --check`

`scripts/verify_v1_local.sh` gerçek `.env*`/`.ayex` okumalarını ve network erişimini sandbox ile engeller. Bu gate:

- owner browser acceptance yerine geçmez
- gerçek data dry-run/migration kararı vermez
- secret history kararını çözmez
- commit, push veya deployment yapmaz

Memory/action lifecycle kabulü 2026-07-15 tarihinde gerçek local runtime üzerinde tamamlandı. Backup/legacy için `2026-08-14` review tarihli 30 günlük retention seçildi; otomatik deletion yoktur. Current local Git history ve geçici mirror ile taranan live remote history bilinen `.env.example` maruziyetinden temizdir. Release için artık nihai owner push/release kararı gerekir.

Bu kapılar kapanana kadar push ve release mimari olarak blocked kabul edilir.

## 15. Post-V1 Genişleme

Post-V1 alanlar ayrı contract ve acceptance ile ele alınmalıdır:

- local model routing, quality ve fallback
- physical device transport ve firmware lifecycle
- public insight/publishing trust boundary
- multi-user istenirse tenant isolation ve authorization redesign
- yeni write-capable operation türleri için ayrı threat model

Genel amaçlı execution veya autonomous self-edit, bu genişlemelerin varsayılan sonucu değildir.

İlgili belgeler:

- [README.md](README.md)
- [PROJECT_STATE.md](PROJECT_STATE.md)
- [V1 implementation handoff](docs/ayex-ia-daily-operator-v1-implementation-2026-07-15.md)
