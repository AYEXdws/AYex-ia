# AYEX-IA Daily Operator V1 Implementation ve Handoff

- Date: 2026-07-15
- Integrated Reference: `codex/ayex-v1-local`
- Documentation State: Updated on `codex/ayex-v1-local`
- Product State: Local V1 candidate, not released
- Mutation State: Real session migration completed; no push, no deployment

## 1. Handoff Kararı

2026-07-15 entegre commit serisi, AYEX-IA'nın local-first Daily Operator V1 omurgasını teknik olarak bir araya getirir:

- canonical SQLite sessions
- provider-native streaming, bounded idempotency ve stage telemetry
- canonical active+applied memory prompt rule
- proposal-first Goals, Tasks ve Routines
- Plan workspace
- personal-first Daily Operator ve explicit daily focus
- chat üzerinden explicit personal create proposal komutları
- yalnız `document.create` için write-capable action lifecycle
- working-tree read-only repo/self observation

Bu bir **implementation handoff** ve **release candidate açıklaması**dır. Session migration daha sonra approval-gated olarak tamamlandı; full release, memory migration, kalan owner acceptance, remote push veya deployment iddiası değildir.

## 2. Faz Kapsamı

### Kapsama alınanlar

1. Oturum yazımının JSONL'den canonical SQLite facade'a taşınması
2. Legacy session kaynaklarının read-only compatibility olarak korunması
3. Session migration için default dry-run ve explicit apply gate
4. OpenAI ve Anthropic provider-native text streaming
5. Chat request/message idempotency ve cancellation-safe persistence
6. Intent/context/provider/postprocess/persistence telemetry
7. Prompt memory seçiminde active+applied canonical rule
8. Values-free, read-only memory migration inventory
9. Goal/task/routine canonical item ve proposal lifecycle
10. Frontend Plan workspace
11. Personal-first Daily Operator focus policy
12. Today's focus için `POST` ve `DELETE` API'ları
13. Explicit chat command ile bounded personal create proposal
14. V1 action ve deprecated compatibility sınırlarının sertleştirilmesi

### Kapsam dışı kalanlar

- gerçek `.env` veya private kullanıcı payload'ı incelemesi
- actual memory migration/apply
- secret history rewrite veya release kararı
- push, tag, deployment veya public release
- local model entegrasyonu
- physical device acceptance
- public publishing
- multi-user/tenant isolation
- autonomous patch apply, commit veya push

## 3. Değişen Mimari Sorumluluklar

### Session ownership

Önceki yapı:

- JSONL `ChatStore` session listesi ve messages için aktif yazım sorumluluğu taşıyabiliyordu.
- `session_memory` ayrı SQLite fallback olarak bulunuyordu.

Yeni yapı:

- `SessionRepository`, canonical session facade'dır.
- `BackendServices.sessions` ve compatibility adı olan `BackendServices.chat_store` aynı repository nesnesine işaret eder.
- Yeni session, message, summary, delete/tombstone ve message metrics yazımları SQLite'a gider.
- JSONL ChatStore ve `session_memory` yalnız read-only compatibility/recovery kaynağıdır.

### Chat transport ownership

Önceki buffered-only anlatı artık geçerli değildir.

- `ModelService.stream_action` provider-native delta generator'ıdır.
- `OpenAIDirectClient.stream_responses` OpenAI Responses stream'ini taşır.
- `AnthropicClient.stream_chat` Anthropic stream'ini taşır.
- Chat route provider callback, cancellation, failover boundary, postprocess ve completed persistence'ı yönetir.
- Frontend aynı idempotency key ile stream/request fallback yapabilir.

### Memory ownership

- Prompt lookup doğrudan canonical `memory_records` lifecycle durumuna bağlıdır.
- Compatibility `search_long_term_memory` legacy-only arama yapmaz; canonical search'e yönlenir.
- Inventory logic persistence service'den ayrıdır ve values-free read-only rapor üretir.

### Personal state ownership

- `PersonalStateService` Goal, Task ve Routine item/proposal lifecycle'ının domain sahibidir.
- `SQLiteStateStore` transaction, version, snapshot hash ve audit primitive'lerini taşır.
- `PlanWorkspace` canonical item ve proposal review UX'inin sahibidir.
- Chat yalnız explicit create proposal short path sağlar; item apply sorumluluğu chat'e verilmez.

### Daily Operator ownership

- `SystemSnapshot` project-first özet olmaktan çıkarak personal state ve pinned focus kaynaklarını da birleştirir.
- Deterministic focus policy kişisel task/goal bağlarını project/action/repo maintenance sinyallerinden önce değerlendirir.
- Focus mutation read-only snapshot route'larından ayrıdır.

### Action ve self ownership

- `LowRiskActionService` V1'deki tek write-capable operation olan `document.create` lifecycle'ını taşır.
- Legacy `/action` ve `/actions/execute` kanonik execution yüzeyi değildir.
- `RepoObservationService` read-only observation ve proposal-only direction sahibidir; code mutation sahibi değildir.

## 4. Canonical Session Contract

### SQLite tabloları

- `chat_sessions`
- `chat_messages`
- `session_summaries`

Önemli constraints:

- session soft-delete için `deleted_at` ve `tombstone_reason`
- turn state için `current_turn_id` ve `turn_status`
- message için `turn_id`, `turn_status` ve `idempotency_key`
- `(session_id, idempotency_key)` üzerinde partial unique index

### Compatibility read sırası

1. Canonical active SQLite session/message
2. Canonical yoksa legacy JSONL ChatStore
3. JSONL message yoksa legacy `session_memory`
4. Tombstone varsa legacy kayıt gösterilmez

Compatibility kaynaktan okumak otomatik bulk migration değildir. `ensure_session`, aktif bir legacy session explicit kullanıldığında canonical session metadata'sı oluşturabilir; gerçek bulk migration ayrı script ve onay sınırındadır.

### Session endpoints

| Method | Path | Sorumluluk |
| --- | --- | --- |
| `GET` | `/sessions` | Canonical-first, tombstone-aware session listesi |
| `POST` | `/sessions` | Canonical SQLite session oluşturur |
| `GET` | `/sessions/{session_id}/messages` | Canonical-first merged message read |
| `DELETE` | `/sessions/{session_id}` | Soft-delete/tombstone |
| `POST` | `/sessions/{session_id}/messages/{message_id}/decision-feedback` | Message metrics ve decision feedback update |

## 5. Chat Streaming, Idempotency ve Telemetry

### Public transport

| Method | Path | Contract |
| --- | --- | --- |
| `POST` | `/chat` | Full JSON response, bounded idempotency |
| `POST` | `/chat/stream` | NDJSON status/heartbeat/delta/done, native veya buffered mode |

### Streaming kuralları

- OpenAI ve Anthropic model yolları provider-native delta üretebilir.
- Native stream henüz içerik yayınlamadan unavailable olursa buffered fallback mümkündür.
- İlk delta yayınlandıktan sonra provider/model failover yapılmaz.
- Local fast ve compatibility cevaplar buffered delta olarak taşınabilir.
- Disconnect, timeout veya cancellation provider stream'i kapatır.
- Assistant message yalnız tamamlanmış cevap için persist edilir.
- Native stream cevabına, yayınlanmış deltaları değiştirecek sonradan naturalization uygulanmaz.

### Idempotency kuralları

- `X-Idempotency-Key` veya `X-Request-Id`, 8-128 karakterlik bounded explicit key olarak kabul edilir.
- Explicit key user kimliğiyle hash'lenir.
- Aynı key `/chat` ve `/chat/stream` arasında aynı mantıksal request'i temsil eder.
- User ve assistant messages role-specific deterministic key alır.
- In-process request registry concurrent duplicate çalışmayı sınırlar.
- Persisted message unique index process sonrası duplicate persistence'a karşı ikinci sınırdır.
- Explicit personal proposal command replay ikinci proposal üretmez.

### Stage telemetry

Safe response/persistence metrics:

- `intent_ms`
- `context_ms`
- `provider_ms`
- `first_token_ms`
- `postprocess_ms`
- `persistence_ms`
- `total_ms`
- `turn_ms`
- `transport_mode`
- `idempotent_replay`

Bu alanlar prompt, user text, memory content veya provider raw payload taşımaz.

## 6. Canonical Memory Prompt Rule

Prompt'a uygun kayıt aynı anda şu koşulları taşır:

```text
memory_records.lifecycle_status == active
memory_records.review_status == applied_to_memory
memory_records.long_term_memory_id linked canonical content'e bağlı
```

Seçim davranışı:

- project seçilmemişse yalnız global kayıtlar
- project seçilmiş ve chat mode project context istiyorsa global + aynı project kayıtları
- selected project record global recorddan daha yüksek ranking alabilir
- content hash ile bounded dedupe
- sonuç sayısı bounded

Prompt dışı kalanlar:

- orphan `long_term_memory`
- approved ama apply edilmemiş review item
- active fakat review status'u `applied_to_memory` olmayan kayıt
- rolled-back memory
- başka project'e ait scoped memory

### Values-free inventory

`scripts/inventory_legacy_memory.py`:

- explicit `--state-db` ister
- SQLite'ı `mode=ro` ve `query_only` ile açar
- schema status ve count üretir
- optional explicit seed dosyalarında yalnız grup/status sayar
- values, project names, paths, statements veya session content döndürmez
- `--apply` kabul etmez

Gerçek data inventory bu handoff sırasında çalıştırılmamıştır.

## 7. Personal State ve Plan Workspace

### Domain contract

Item types:

- `goal`
- `task`
- `routine`

Operations:

- `create`
- `update`
- `archive`

Proposal statuses:

- `pending_review`
- `applied`
- `rejected`
- `undone`

Apply/reject/undo kuralları:

- update/archive target item ve expected version ister
- create title ve bounded change set ister
- sensitive/private-looking content fail-closed kalır
- apply/reject SQLite transaction ve audit üretir
- undo current applied version, before snapshot ve integrity hash ister
- stale version mutation yapmaz

### Personal state endpoints

| Method | Path | Sorumluluk |
| --- | --- | --- |
| `GET` | `/personal/state` | Goal/task/routine item listesi ve counts |
| `GET` | `/personal/state/{item_id}` | Tek canonical item |
| `GET` | `/personal/state-proposals` | Redacted proposal listesi |
| `POST` | `/personal/state-proposals` | Create/update/archive proposal |
| `POST` | `/personal/state-proposals/{proposal_id}/apply` | Version-bound apply |
| `POST` | `/personal/state-proposals/{proposal_id}/reject` | Explicit reject |
| `POST` | `/personal/state-proposals/{proposal_id}/undo` | Hash/version-bound undo |

### Plan workspace

- Frontend sidebar'da lazy-loaded `Plan` çalışma alanıdır.
- Hedefler, Görevler ve Rutinler sekmeleri vardır.
- Canonical items ve proposal listesi ayrı yüklenir.
- Kısmi backend hatasında doğrulanmış taraf korunur.
- Create form doğrudan item yazmaz, proposal oluşturur.
- Pending proposal apply/reject ve uygun applied proposal undo edilebilir.
- Backend update/archive contract'ı hazırdır; current UI'da doğrudan inline update/archive first-class form değildir.

## 8. Chat Personal Proposal Commands

Accepted örnekler:

```text
görev ekle: Test raporunu tamamla
hedef oluştur: V1 kabulünü bitir
rutin planla: Her sabah 20 dakika oku
```

Kurallar:

- Komut input'un tamamını kapsamalıdır.
- Prefix sonrası `:` veya dash ve non-empty title gerekir.
- Yalnız create proposal üretilir.
- Question/discussion, quoted example, chained command ve ambiguous title eşleşmez veya fail-closed kalır.
- Email, IBAN, phone, secret/token, private path, `.env` ve `.ayex` benzeri içerik proposal üretmez.
- Accepted command model çağırmaz.
- Memory candidate extraction/enqueue bastırılır.
- Canonical personal item auto-apply edilmez.
- Response yalnız safe proposal id/type/status metrics taşıyabilir; title veya changes metrics'e girmez.

## 9. Personal-first Daily Operator

### Focus policy

Deterministic sıra:

1. Bugünün explicit user-pinned focus'u
2. Gecikmiş veya blocked, priority 1-2 task
3. Aktif goal'a bağlı sıradaki task
4. Aktif project'e bağlı sıradaki task
5. Stale project doğrulama veya canonical project next action
6. Pending memory review
7. Pending action/approval
8. Repo release blocker

Snapshot şu safe metadata'yı taşır:

- focus source
- focus ve why it matters
- optional personal item id/type
- personal next step
- project focus/risk/freshness
- pending personal proposal count

### Operator endpoints

| Method | Path | Sorumluluk |
| --- | --- | --- |
| `GET` | `/operator/snapshot` | Canonical read-only operator packet |
| `GET` | `/operator/today` | Aynı focus policy ile read-only daily loop |
| `POST` | `/operator/focus` | Bugünün İstanbul tarihine explicit focus pin |
| `DELETE` | `/operator/focus` | Bugünün pinini temizler |

Focus pin optional personal item binding taşır. Item existence ve type doğrulanır. Pin/clear auditlidir. Snapshot ve today route'ları read-only kalır.

## 10. Project, Memory, Action ve Self Endpointleri

### Project State

| Method | Path |
| --- | --- |
| `GET` | `/projects/{project_id}/state` |
| `POST` | `/projects/{project_id}/state-proposals` |
| `GET` | `/projects/{project_id}/state-proposals` |
| `POST` | `/projects/{project_id}/state-proposals/{proposal_id}/apply` |
| `POST` | `/projects/{project_id}/state-proposals/{proposal_id}/reject` |
| `POST` | `/projects/{project_id}/state-proposals/{proposal_id}/undo` |

### Memory

| Method | Path |
| --- | --- |
| `GET` | `/memory/review` |
| `GET` | `/memory/records` |
| `POST` | `/memory/review/{item_id}/approve` |
| `POST` | `/memory/review/{item_id}/reject` |
| `POST` | `/memory/review/{item_id}/apply` |
| `POST` | `/memory/{memory_id}/undo` |

### V1 safe actions

| Method | Path |
| --- | --- |
| `GET` | `/actions/proposals` |
| `POST` | `/actions/proposals` |
| `POST` | `/actions/proposals/{proposal_id}/approve` |
| `POST` | `/actions/proposals/{proposal_id}/execute` |
| `POST` | `/actions/executions/{execution_id}/retry` |
| `POST` | `/actions/executions/{execution_id}/undo` |

Proposal endpoint yalnız `operation=document.create` kabul eder. Execute/retry/undo `confirm=true` ister.

### Canonical repo/self

| Method | Path |
| --- | --- |
| `POST` | `/self/observations` |
| `GET` | `/self/observations/latest` |
| `POST` | `/self/change-proposals` |

Bu endpointler bearer-protected private runtime yüzeyleridir.

## 11. V1 Action Boundary ve Deprecations

### Allowed write operation

```text
document.create
```

Required lifecycle:

1. persisted proposal
2. exact user/session/payload/target binding
3. signed single-use approval
4. explicit execute confirmation
5. audit ve reconciliation state
6. matching user/session ile retry veya hash-guarded undo

### Blocked/legacy surfaces

- `/action`: V1 web modunda execution service'e ulaşmadan fail-closed
- `POST /actions/execute`: deprecated ve V1 web modunda fail-closed
- generic filesystem write/read action execution: V1 canonical action lifecycle değildir
- patch apply/restore: V1 action operation değildir
- shell execution: V1 action operation değildir
- legacy `approved=true`: signed proposal approval yerine geçmez

### Deprecated self-plan endpoints

- `GET /self/improvement-plan`
- `GET /self/branch-publication-plan`
- `GET /self/reader-agent-v1-plan`
- `GET /self/architect-agent-v1-plan`
- `GET /self/proposal-only-patch-plan`

Bu endpointler compatibility için tutulur. Canonical self akışı değildir ve write yetkisi vermez.

## 12. Repo/Self Observation Boundary

Working-tree observation:

- explicit/on-demand çalışır
- login sırasında otomatik scan başlatmaz
- root dışı path ve symlink'i reddeder
- `.env*`, `.ayex` ve generated/private trees'i traversal sırasında budar
- file count, per-file byte, total byte ve duration budget uygular
- partial reason, freshness ve repo fingerprint döndürür
- model-assisted Reader/Architect yalnız allowlisted metadata alır
- stale/partial/unverifiable observation change proposal üretmez
- proposal raw code, diff veya patch içermez
- repo write, patch apply, commit, push ve deploy yoktur

Repo observation metadata'sının SQLite'a yazılması working-tree mutation değildir.

## 13. Schema ve Data Migration Durumu

### Relevant schema ledger entries

| Version | Sorumluluk |
| --- | --- |
| `0007_canonical_chat_sessions_v1` | Canonical session/message/summary schema contract |
| `0008_personal_state_v1` | Goal/task/routine item/proposal/audit contract |
| `0009_operator_daily_focus_v1` | Daily focus ve focus audit contract |

SQLite store initialization bu schema seviyelerini idempotent kaydeder. Bu kayıtlar legacy payload'ların taşındığını kanıtlamaz.

### Session data migration

Tool: `scripts/migrate_chat_sessions.py`

Default:

- dry-run
- counts + issue codes
- write yok

Apply preconditions:

- explicit `--apply`
- existing state DB
- non-existing, separate `--backup` path
- `--confirm APPLY_CANONICAL_SESSION_MIGRATION`
- owner review ve karar

Tombstones skip edilir. Legacy message id/idempotency deterministik normalize edilir. 2026-07-15 owner onaylı gerçek apply `95` session ve `402` message taşıdı; backup ve legacy kaynaklar korundu.

### Memory inventory

Tool: `scripts/inventory_legacy_memory.py`

- always read-only dry-run
- values-free counts
- no apply mode
- missing/unreadable sources fail-soft status üretir
- source count ve file-size bounds vardır

Gerçek memory üzerinde values-free inventory çalıştırıldı: `1` legacy row canonical active/applied kayda bağlı, orphan `0`. Memory apply/migration çalıştırılmadı.

## 14. Frozen Envanter ve Silinmeyenler

2026-07-15 tracked inventory:

| Path | Tracked durum | Karar |
| --- | --- | --- |
| `backend/src/routes/web.py` | 1 file, mevcut | Frozen; `backend/src/index.py` register etmez |
| `esp32-client` | 4 files, mevcut | Firmware istemcisi; post-V1 physical track |
| `arduino` | 2 sketches, mevcut | Legacy/frozen firmware prototypes |
| `src/ayex_core` | 7 files, mevcut | Legacy core; yeni V1 sorumluluğu verilmez |
| `src/ayex_api` | 2 files, mevcut | Compatibility app re-export |

Ek gerçekler:

- `firmware/` adında ayrı kök dizin yoktur.
- `automation/n8n` mevcut değildir.
- Eski `frontend/src/pages/PublicPage.jsx` mevcut değildir.
- Eski `frontend/src/components/HeroSection.jsx` mevcut değildir.
- Eski `scripts/update_n8n_exports.py` mevcut değildir.

Bu dokümantasyon commit'i mevcut frozen alanları silmez ve daha önce kaldırılmış public/feed alanlarını geri getirmez.

## 15. Test ve Acceptance Kapıları

### Commit setiyle teslim edilen focused test grupları

Session canonicalization:

```bash
.venv/bin/python -m pytest -q \
  backend/tests/test_session_repository.py \
  backend/tests/test_history_route.py \
  backend/tests/test_migrate_chat_sessions.py
```

Provider streaming ve telemetry:

```bash
.venv/bin/python -m pytest -q \
  backend/tests/test_chat_stream.py \
  backend/tests/test_provider_streaming.py \
  backend/tests/test_model_service.py \
  backend/tests/test_chat_telemetry.py
```

Canonical memory:

```bash
.venv/bin/python -m pytest -q \
  backend/tests/test_canonical_memory_search.py \
  backend/tests/test_chat_context_packet.py \
  backend/tests/test_memory_migration_inventory.py \
  backend/tests/test_query_context.py
```

Personal state ve Plan:

```bash
.venv/bin/python -m pytest -q backend/tests/test_personal_state_v1.py
node --test frontend/tests/personalPlan.test.js
```

Daily Operator ve chat commands:

```bash
.venv/bin/python -m pytest -q \
  backend/tests/test_operator_daily_v1.py \
  backend/tests/test_operator_snapshot.py \
  backend/tests/test_personal_state_chat_intent.py \
  backend/tests/test_personal_state_chat_route.py \
  backend/tests/test_chat_route.py
```

V1 action/deprecation contract:

```bash
.venv/bin/python -m pytest -q \
  backend/tests/test_v1_release_contract.py \
  backend/tests/test_action_route.py \
  backend/tests/test_private_workspace_routes.py \
  backend/tests/test_auth_middleware.py
```

Frontend Plan-specific test dosyası `frontend/tests/personalPlan.test.js`'dir. Frontend `test` scripti tüm `frontend/tests/*.test.js` dosyalarını çalıştırdığı için final gate'te tam frontend suite tercih edilmelidir.

### Integrated release gate

```bash
./scripts/verify_v1_local.sh --check
./scripts/verify_v1_local.sh
```

Gate şunları çalıştırır:

1. Python compile
2. Full backend tests
3. Full frontend node tests
4. Frontend production build
5. Scoped `git diff --check`

2026-07-15 final integrated gate sonucu:

- Python compile: geçti
- Full backend: `956 passed`
- Full frontend: `96 passed`
- Frontend production build: geçti
- Scoped `git diff --check`: geçti
- Ana frontend chunk: `115.31 kB`; önceki Vite chunk-size uyarısı giderildi

### Owner acceptance durumu

Geçen izole browser smoke:

- safe temp login
- desktop `1280x800` ve mobile `390x844`
- Daily Operator focus pinleme ve canonical snapshot reload
- mobil focus editörü açıkken chat/composer kullanılabilirliği
- Plan lazy-load ve boş state
- teknik sayaçların yalnız Sistem görünümünde kalması
- yatay/dikey document overflow olmaması
- browser console error sayısı `0`
- gerçek OpenAI native stream ile kısa `Hazırım.` cevabı başarılı
- reload sonrası konuşma alanında `1` user ve `1` assistant mesajı; canonical DB'de `2` mesaj, legacy `session_memory` içinde `0` yeni satır
- uzun native stream ilk delta sonrası kesildiğinde assistant persistence yapılmadı; aynı idempotency anahtarlı retry sonunda yalnız `1` user ve `1` assistant mesajı oluştu
- temiz `AYEX_DATA_DIR` ile memory, approval ve patch sayaçları `0`; repo `.ayex` verisi izole runtime'a sızmadı
- güncel backend gerçek runtime üzerinde yeniden başlatıldı; health/auth ve read-only operator/session/project/memory/action endpointleri `200` döndü
- gerçek session values-free dry-run: `95` legacy session, `402` migration candidate message ve `0` issue
- gerçek memory values-free dry-run: `1` legacy row, `1` linked active/applied canonical record, `0` orphan

Kalan full-release owner sign-off senaryoları:

- mobile navigation/composer ve overflow
- Plan create proposal, apply/reject/undo
- Daily Operator personal-first focus
- focus pin/clear
- explicit repo observation ve proposal-only boundary
- browser console error/warn kontrolü

Gerçek local runtime Memory ve `document.create` action lifecycle kabulü ayrıca tamamlandı: onaysız mutation `409` ile reddedildi; onaylı apply/execute, reload ve undo senkron kaldı; geçici belge bırakılmadı.

## 16. Riskler ve Açık Kararlar

Push ve release yalnız nihai owner sign-off ile yapılacaktır. Local ve live remote secret-history taraması temizdir. Backup/legacy retention review tarihi `2026-08-14`; otomatik deletion yoktur.

| Risk / karar | Durum | Kapanış koşulu |
| --- | --- | --- |
| Owner browser acceptance | İleri kabul | Temel desktop/mobile, provider/session/cancel ve gerçek Memory/Action lifecycle geçti; kalan ürün senaryoları ile nihai sign-off ayrı |
| Actual session migration | Geçti | Canonical `95` session/`402` message; integrity/API/browser kabulü temiz |
| Actual memory inventory | Geçti | `1` legacy row canonical kayda bağlı, orphan yok; seed kaynağı istenmedi |
| Real data migration | Session tamamlandı | Repo dışı valid backup mevcut; memory migration yapılmadı |
| Secret history / remote release | Local ve remote temiz | Current branch/ref/reflog/object ile live remote mirror valuesız tarandı; affected ref/commit yok |
| Single-user state model | Bilinçli sınır | Multi-user istenirse tenant-aware schema/auth redesign |
| Provider native support | İzole kabul geçti | OpenAI native kısa stream yaklaşık `2.5 s` içinde geçti; cancel yarım cevabı persist etmedi ve aynı-key retry duplicate üretmedi |
| Plan update/archive UX | Kısmi | Backend contract mevcut; first-class UI akışı ayrı ürün kararı |
| Local model | Post-V1 | Routing, quality, privacy ve fallback contract |
| Physical/public surfaces | Post-V1 | Ayrı device/public trust ve deployment contract |

## 17. Sonraki Üç Faz

### Faz 1: Acceptance ve Retention Kararı

Hedef: kalan gerçek provider ve kullanıcı-verisi senaryolarını doğrulamak, fakat izinsiz data mutation yapmamak.

- kod değişirse integrated release gate'i tekrar çalıştır
- tamamlanan Memory/Action kabul raporunu release kararına bağla
- Plan ve Daily Operator kabulü
- `2026-08-14` retention review tarihine kadar backup/legacy kaynakların korunması
- no additional data apply, no push, no deployment

### Faz 2: Migration ve Release Kararı

Hedef: yalnız owner onayıyla data ve release kararlarını kapatmak.

- session backup/legacy retention review sonucu
- Memory/Action owner acceptance sonucu
- secret/history kararı
- clean gate ve owner release sign-off
- push/tag/deploy için ayrıca explicit karar

### Faz 3: Post-V1 Expansion

Hedef: V1 güven sınırını bozmadan yeni eksenleri ayrı sözleşmelerle açmak.

- local model routing ve quality track
- `esp32-client` üzerinden physical device contract
- public publishing için ayrı trust/deployment boundary
- gerekiyorsa Plan update/archive UX tamamlama
- yeni action operation için ayrı threat model ve approval design

Autonomous self-edit, generic execution ve approval bypass bu fazın varsayılan kapsamı değildir.

## 18. Teslim İddiaları

Bu handoff şu iddiaları yapar:

- Entegre V1 kanonik sorumlulukları ve endpointleri dokümante edildi.
- Session ve memory migration araçlarının dry-run/apply sınırları ayrıştırıldı.
- Owner onaylı gerçek session migration, backup ve API/browser kabulü kaydedildi.
- Provider-native streaming ve telemetry eski buffered-only anlatının yerine geçirildi.
- Personal state, Plan, Daily Operator ve chat proposal command davranışları açıklandı.
- V1 `document.create` sınırı ve deprecated compatibility endpointleri listelendi.
- Frozen web/firmware/core envanteri ve mevcut olmayan alanlar kaydedildi.
- Final integrated test ve temel browser smoke sonuçları kaydedildi.
- Release, push veya tam owner acceptance tamamlanmış gibi gösterilmedi.

Bu handoff şu iddiaları yapmaz:

- V1 yayınlandı
- memory verisi migrate edildi
- owner acceptance tamamlandı
- secret history güvenli bulundu
- remote push/deploy yapıldı
- local model, physical veya public eksenleri tamamlandı

İlgili üst düzey belgeler:

- [README](../README.md)
- [Project State](../PROJECT_STATE.md)
- [Architecture](../ARCHITECTURE.md)
