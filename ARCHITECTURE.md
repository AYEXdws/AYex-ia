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
- reviewed memory ve approval-bound action boundaries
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
- `MemoryRecord`: reviewed apply version, audit state and rollback lifecycle
- `ActionProposal`: bounded intent, exact approval binding, execution and undo state
- `RepoObservation`: redacted metadata, fingerprint, deterministic/model-assisted reasoning mode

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

### Repo Intelligence Flow
1. User explicitly starts an observation
2. Scanner excludes `.env*`, `.ayex`, generated and private runtime trees
3. Deterministic Reader creates bounded metadata summaries
4. Optional model adapters receive only allowlisted metadata and fail soft
5. Architect returns proposal-only direction
6. No diff, patch, apply, commit or push path is exposed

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

---

## 9. Core Architectural Truth

AYEX-IA should evolve as:
- a physical body,
- a cognitive extension,
- and a public insight surface,

all connected by one disciplined core.
