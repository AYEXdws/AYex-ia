# AYEX-IA — ARCHITECTURE

Last Updated: 2026-07-14

---

## 1. Architectural Philosophy

AYEX-IA, bir cevap motoru değil;
çok katmanlı bir varlık sistemidir.

Bu sistemin mimarisi yalnızca teknik işlevi değil,
aynı zamanda şu üç şeyi de korumalıdır:
- Ahmet’in zihinsel imzası
- modüler büyüme
- kontrol edilebilir karmaşıklık

---

## 2. Primary Axes

### A. Physical Axis
Sistemin dünyayla doğrudan etkileşen bedeni.

Possible components:
- ESP32
- microphone module
- speaker module
- local machine bridge
- Raspberry Pi or similar future compute bridge
- future context/signal/sensor modules

Purpose:
- voice input/output
- physical presence
- real-world interface
- future environmental and state signals

---

### B. Cognitive Axis
Sistemin asıl düşünme, anlama, hatırlama ve üretme çekirdeği.

Purpose:
- user interaction
- context handling
- reasoning
- task decomposition
- tool usage
- personal support
- project support
- software-related assistance
- future autonomous task handling

---

### C. Public Axis
Sistemin dış dünyaya görünür olan etkisi.

Main surface:
- `ayexdws.com.tr`

Purpose:
- insight publishing
- curated news/data presentation
- crypto/market/public intelligence surface
- structured public-facing interpretation

---

## 3. Internal Layer Model

### Layer 1 — Interaction Layer
User/system contact surface.

Includes:
- chat UI
- voice interaction surface
- possible device interface
- future public presentation surfaces

Responsibilities:
- input collection
- response display
- mode switching
- experience continuity

---

### Layer 2 — Identity & Context Layer
Sistemin kişisel bağlamı ve davranış ilkeleri.

Responsibilities:
- user-specific context
- style/tone boundaries
- memory continuity
- “how this system should behave” logic
- alignment with Ahmet’s principles

---

### Layer 3 — Cognitive Core
Asıl düşünme ve işlem merkezi.

Responsibilities:
- intent interpretation
- analysis
- response generation
- planning
- task sequencing
- generation assistance
- reasoning + synthesis

---

### Layer 4 — Tool & Execution Layer
Araçlar, dış sistemler ve görev yürütme yüzeyi.

Responsibilities:
- tool calls
- external integrations
- workflow interaction
- data fetch/write operations
- dev/project assistance flows

Examples:
- n8n
- APIs
- repos
- deployment helpers
- future custom integrations

---

### Layer 5 — Insight & Publishing Layer
Toplanan/verilen bilginin kullanıcıya veya kamuya anlamlı biçimde sunulması.

Responsibilities:
- event shaping
- insight generation
- summarization
- publishing preparation
- public presentation formatting

---

### Layer 6 — Trust / Control Layer
Karmaşıklığı ve riski sınırlayan katman.

Responsibilities:
- source trust
- permission boundaries
- safety
- validation
- fallback logic
- anti-chaos controls

---

## 4. Current Runtime Map

### Backend
Path: `backend/src/index.py`

Role:
- API entrypoint
- authenticated routing and service connection
- `/operator/snapshot` üzerinden canonical safe operator packet
- SQLite project/session/decision/permission state
- reviewed memory lifecycle, cross-store reconciliation ve approval-bound action boundaries
- canonical `ProjectState`, `ChatContextPacket`, `MemoryRecord`, `ActionProposal` and `SystemSnapshot` contracts
- bounded repo observation jobs and proposal-only self-change records

### Frontend
Path: `frontend/src/*`

Role:
- user-facing interaction surface
- login, session continuity and active project selection
- daily operator briefing and chat command surface
- developer/self-observation details loaded as deferred secondary state
- repo scanning is explicit/on-demand; login never launches the legacy scanner fan-out

### V1 Trust Contracts

- `SystemSnapshot`: health, focus, pending work, repo state, performance and freshness
- `ProjectState`: purpose, phase, focus, loops, decisions, risks and next actions
- `ChatContextPacket`: fixed source precedence with canonical project and approved memory
- `MemoryRecord`: reviewed apply version, audit state, reconciliation status ve rollback lifecycle
- `ActionProposal`: `document.create` ile sınırlandırılmış intent, exact approval binding, execution, reconciliation ve undo state
- `RepoObservation`: redacted metadata, scan budget, partial reasons, v2 fingerprint, freshness ve deterministic/model-assisted reasoning mode

### Compatibility Layer
Path: `src/ayex_api/server.py`

Role:
- legacy/compatibility bridge
- support for older integration paths

### Legacy/Core Space
Path: `src/ayex_core`

Role:
- core or historical logic that may still influence current runtime
- should be audited and documented

---

## 5. Architectural Principles

- one spine, many modules
- identity before feature sprawl
- physical, cognitive and public layers must remain distinct
- tools serve the core, not replace it
- no uncontrolled expansion
- insight over noise
- structure before acceleration
- modular growth over giant tangled build

---

## 6. Conceptual Data / Action Flow

### Personal Flow
1. User speaks/writes
2. Interaction layer receives input and active project identity
3. Canonical snapshot and context packet select current state
4. Cognitive core analyzes with fixed source precedence
5. Read-only response or explicit proposal is produced
6. Any mutation passes approval, audit and rollback boundaries

### Project State Review Flow
1. UI veya chat yalnızca canonical `ProjectState` için bounded bir değişiklik teklifi üretir
2. `GET /projects/{id}/state-proposals` private referansları ve sensitive-looking değerleri redacted gösterir
3. Kullanıcı belirli teklifi açıkça apply veya reject eder; otomatik karar yoktur
4. Apply, beklenen canonical version ile `BEGIN IMMEDIATE` transaction içinde karşılaştırılır
5. Teklif apply anında yeniden sensitive/private-reference kontrolünden geçer
6. Canonical state, compatibility projection, proposal status ve audit tek transaction içinde güncellenir
7. Replay, yanlış proje, stale version ve doğrulanamayan içerik fail-closed davranır

Apply öncesi canonical state snapshot ve integrity hash saklanır. `POST /projects/{id}/state-proposals/{proposal_id}/undo`; açık neden, exact canonical version ve değişmemiş applied state ister. Undo state sürümünü geri saymaz; önceki içeriği yeni bir canonical version olarak yazar. Başka bir state mutation araya girdiyse eski teklif fail-closed kalır ve yeni proposal gerekir.

### Repo Intelligence Flow
1. User explicitly starts an observation
2. Scanner traversal sırasında `.env*`, `.ayex`, generated/private runtime trees ve symlink yolları budar
3. Dosya sayısı, dosya başına byte, toplam byte ve süre bütçeleri uygulanır
4. Deterministic Reader bounded metadata summaries üretir; bütçe kesintileri `partial` olarak işaretlenir
5. Observation fingerprint güncelliği proposal öncesi ve sonrasında doğrulanır
6. Optional model adapters yalnızca allowlisted metadata alır ve fail-soft davranır
7. Architect proposal-only yön döndürür
8. Stale, partial veya doğrulanamayan observation fail-closed olur; diff, patch, apply, commit veya push yolu açılmaz

### Memory and Action Consistency Flow
1. JSONL review/approval kayıtları compatibility ve event-history sınırını taşır
2. SQLite canonical lifecycle, audit, execution ve undo state'ini taşır
3. Her mutation stable operation/audit kimliği ile hazırlanır
4. Cross-store adım tamamlanamazsa reconciliation status kalıcı olarak işaretlenir
5. Retry aynı operation kimliğiyle idempotent recovery yapar veya fail-closed kalır
6. Bu düzen iki store'u tek transaction yapmaz; aradaki farkı görünür, denetlenebilir ve recoverable kılar

Memory review route'u runtime `BackendSettings.memory_review_queue_path` ile aynı configured queue'yu kullanır. Tekrar approve/reject çağrıları audit üretmeden `409` ile kapanır. Apply veya undo HTTP 200 dönse bile frontend yalnız `ok=true`, synchronized reconciliation ve `reconciliation_required=false` koşullarında başarı gösterir.

Düşük riskli action listesi ham target, payload, hash veya approval kaydı döndürmeden execution kimliği, reconciliation durumu ve izinli recovery yönünü taşır. Reload veya yeni sekmede frontend bu safe metadata ile retry/undo kimliğini yeniden kurar; backend aynı user, session, signed approval ve deterministic execution binding'i yeniden doğrular. `executing`, `approval_sync_required`, `undo_pending` ve manuel reconciliation durumları tamamlanmış başarı olarak sunulmaz.

### Chat Transport Truth
1. `/chat` tam JSON cevap yoludur
2. `/chat/stream` status ve heartbeat event'lerini erken verebilir
3. Model cevabı hazır olduktan sonra içerik buffered NDJSON delta parçaları olarak taşınır
4. Bu transport provider-native token streaming değildir
5. Stream ve request fallback aynı bounded idempotency kimliğini kullanır; belirsiz retry aynı mantıksal gönderimi çoğaltmaz
6. Smalltalk/personal turlar seçili proje kimliği UI'da bulunsa bile canonical intent project-scoped değilse proje/repo context'i prompt'a eklemez
7. Provider-native streaming açılmadan önce cancellation, partial reply ve yalnız tamamlanmış cevabın persistence'a yazılması sözleşmesi dondurulur

### Operator Truth Flow
1. Project, memory, action and repo sources expose safe metadata
2. `SystemSnapshot` normalizes counts, health, focus and freshness
3. Frontend and chat consume the same packet
4. Compatibility endpoints remain available but cannot invent a different truth

### Multi-Agent Development Flow
1. State & Trust Lead freezes contracts and migrations
2. Cognition Agent consumes contracts in chat/context modules
3. Product Agent consumes public API contracts in frontend modules
4. Handoffs include base commit, tests, risks and API impact
5. Integration runs full backend, frontend, browser and privacy gates

### Public Flow
1. External data arrives
2. Tool/execution layer gathers or triggers it
3. Insight/publishing layer shapes it
4. Public surface displays it on `ayexdws.com.tr`

### Physical Flow
1. Device receives sound/input
2. Local/bridge system transfers signal
3. Cognitive core processes it
4. Output returns through device/body

---

## 7. What This Architecture Is NOT

- tek parça chatbot altyapısı değil
- sadece otomasyon yığını değil
- sadece haber sitesi sistemi değil
- sadece hardware projesi değil
- sadece agent swarm fantezisi değil

---

## 8. Expansion Direction

Allowed expansion:
- better public insight presentation
- stronger personal support
- deeper execution capabilities
- richer physical interfaces

Disallowed expansion:
- kimliksiz feature ekleme
- dokümansız entegrasyon büyütme
- her fikri çekirdeğe bağlamadan sisteme atma
- fiziksel cihazı erken aşamada çekirdeğin önüne koyma
- stale/partial repo observation üzerinden self-change üretme
- kullanıcı onayı olmadan memory, action, patch, commit veya push mutation'ı

---

## 9. Release Boundary

V1 local candidate şu sınırlar içinde değerlendirilir:
- canonical operator ve project state
- context precedence kullanan chat
- reviewed ve undo edilebilir memory lifecycle
- yalnızca `document.create` için approval-bound action lifecycle
- bounded/fresh repo observation ve proposal-only self-improvement

Release gate; compile, backend/frontend test, frontend production build, `git diff --check`, desktop/mobile browser smoke, gerçek kullanıcı acceptance ve secret/history kararından oluşur. Yerel gate scripti macOS sandbox ile gerçek repo `.env*`/`.ayex` okumalarını ve network erişimini işletim sistemi seviyesinde reddeder.

---

## 10. Core Architectural Truth

AYEX-IA should evolve as:
- a physical body,
- a cognitive extension,
- and a public insight surface,

all connected by one disciplined core.
