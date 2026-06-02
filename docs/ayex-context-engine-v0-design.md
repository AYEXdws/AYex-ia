# AYEX Context Engine v0 Design

Status: design-only architecture checkpoint.

This document defines the AYEX-IA Context Engine: the system that gives AYEX-IA a real reason to exist beyond a generic chatbot.

## 1. Why AYEX Context Engine Exists

ChatGPT is a general intelligence. It can reason well inside a conversation, but it does not naturally maintain a careful, structured, evidence-aware model of Ahmet across time, projects, decisions, emotional cycles, work phases, and long-term direction.

AYEX-IA must become a persistent, Ayex-specific personal cognitive system.

AYEX-IA should not exist merely to answer questions. It should understand:

- who Ahmet is
- what he is building
- what phase his life and projects are in
- what has changed over time
- what matters now
- what is becoming a repeated pattern
- what should be surfaced proactively

The product motion is:

```text
Data -> Meaning -> Insight -> User
```

Raw data alone is not valuable. Chat logs, project files, commits, docs, events, and preferences only become useful when AYEX-IA turns them into meaning. Meaning becomes valuable when it forms insight. Insight becomes product value when it reaches Ahmet at the right moment, in the right shape, with enough evidence to be trusted.

The Context Engine is the primary reason AYEX-IA can become more valuable to Ahmet than using ChatGPT alone.

## 2. Core Principle

Context is not "save everything".

Quality comes from selective, structured, evidence-aware context.

AYEX-IA must avoid:

- memory pollution
- premature personality conclusions
- stale project assumptions
- overfitting Ahmet to one temporary emotional state
- turning one-off moments into permanent truths

The Context Engine should behave like a careful memory system, not a hoarder. It should know the difference between a durable truth, a temporary preference, a working note, a project fact, a hypothesis, and a momentary emotional signal.

The standard is not maximum memory. The standard is useful memory with evidence, freshness, scope, and the ability to revise.

## 3. Context Layers

The Context Engine separates context into layers. Each layer has different permanence, confidence, update policy, retrieval priority, and safety rules.

### A. Stable Identity Memory

Stable Identity Memory stores durable facts and preferences about Ahmet that should change slowly.

Examples:

- preferred names: `Ayex`, `Ahmetim`
- tone preference: direct, deep, sometimes harsh and honest
- learning style
- durable long-term interests
- stable product vision principles

Characteristics:

- slow-changing
- high confidence
- rarely auto-updated
- candidate plus approval before persistent mutation if inferred

Stable identity should not be inferred casually. A single intense conversation is not enough to rewrite Ahmet's identity model.

### B. Adaptive Preference Memory

Adaptive Preference Memory stores current working preferences and evolving style expectations.

Examples:

- current working preferences
- preferred answer formats
- evolving style preferences
- topic sensitivities or active interests

Characteristics:

- changeable over time
- lower permanence than stable identity
- revision-friendly
- may need revalidation

This layer lets AYEX-IA adapt without pretending every preference is permanent.

### C. Behavioral Pattern Memory

Behavioral Pattern Memory stores hypotheses about repeated patterns in how Ahmet works, reacts, decides, or loses momentum.

Examples:

- long infrastructure phases without visible outcome reduce motivation
- Ahmet values strategic meaning, not just implementation detail
- large visions are motivating, but prolonged fragmentation causes fatigue

Characteristics:

- never casually auto-written
- requires repeated evidence
- must include confidence score, evidence, and review status
- should be treated as hypothesis, not fact, until approved

This is a powerful but risky layer. AYEX-IA must not psychoanalyze Ahmet from isolated moments. Behavioral patterns must remain inspectable, revisable, and humble.

### D. Temporal Life Context

Temporal Life Context stores time-bound realities around Ahmet's current life phase.

Examples:

- current life phase
- active pressures
- current focus season
- graduation, work, business, or project cycle

Characteristics:

- time-bound
- naturally decays
- expires or weakens unless refreshed

Temporal context helps AYEX-IA avoid giving technically correct but life-misaligned advice.

### E. Session / Working Context

Session / Working Context stores what is happening now.

Examples:

- current session task
- current technical thread
- latest decision
- last unresolved step
- immediate user state relevant to current interaction

Characteristics:

- short-lived
- aggressively summarized
- not treated as permanent identity

This layer keeps the current work coherent without polluting long-term memory.

### F. Project Knowledge Context

Project Knowledge Context stores structured knowledge for each active or retained project.

For each project, AYEX-IA should understand:

- purpose
- product thesis
- architecture
- current phase
- milestones
- open risks
- decisions taken
- rejected alternatives
- next likely actions
- recent commits and checkpoints
- connected workspaces and repositories

Projects include at least:

- AYEX-IA
- VadeTakip
- Toolyflow
- MindBloom / HAL if retained in the active project graph

Project memory is where AYEX-IA becomes materially useful. It should know not just what files exist, but why work is happening and what sequence of decisions led to the current state.

## 4. Project Memory Model

Project memory must be a living knowledge system, not a flat JSON note.

Conceptual entities:

- Project
- Milestone
- Decision
- Open Loop
- Risk
- Artifact / Evidence
- Workspace Link
- Current Phase
- Next Focus

### Project

Represents a coherent product, system, experiment, or long-running initiative.

Core fields:

- project id
- display name
- product thesis
- current phase
- active status
- linked workspaces
- latest known state

### Milestone

Represents a meaningful state transition, not just a task.

Examples:

- Patch/apply/backup/restore/integrity v0 closed core
- Operator Mode read-only CLI skeleton live
- Repo Hygiene commit grouping plan completed

### Decision

Represents a choice with reasoning.

A decision should capture:

- what was decided
- why it was decided
- alternatives considered
- tradeoffs accepted
- evidence or discussion that supports it

Why a decision was made matters because future work depends on old constraints. Without decision rationale, AYEX-IA will repeatedly reopen settled questions or suggest actions that violate the original product logic.

### Open Loop

Represents unfinished work that still matters.

Examples:

- Operator 0E read-only API endpoint
- remaining dirty working tree groups
- frontend review before staging

### Risk

Represents known uncertainty or danger.

Examples:

- large unreviewed working tree
- unknown review group
- cleanup/deletion review
- write paths that are intentionally not transactional

### Artifact / Evidence

Represents a document, commit, test run, checkpoint, event, or operator report that supports a memory item.

Memory without evidence becomes vague fiction. Project memory should point to artifacts that justify its claims.

### Workspace Link

Connects a project to actual repos, directories, remotes, or docs-only sources.

### Current Phase

Represents the current operating mode of a project.

Examples:

- design
- implementation
- stabilization
- hygiene
- live verification
- paused

### Next Focus

Represents the next meaningful action, not just the next possible task.

Project memory should answer questions like:

- What is this project?
- Why does it exist?
- What changed recently?
- What is blocked?
- What decision led us here?
- What is the next meaningful step?

## 5. Workspace Registry

AYEX-IA needs a Workspace Registry so project knowledge can connect to actual repositories and workspaces.

Without a registry, AYEX-IA may know that a project exists but not know where its real artifacts live, which access mode is safe, or whether the workspace is visible to the current server.

Conceptual fields:

- `workspace_id`
- `project_id`
- `display_name`
- `source_type`: `local_repo` | `remote_repo` | `docs_only`
- `server_path` or repo reference
- `access_mode`: `read_only` | `propose_only` | `approval_bound_write`
- `health` / `status`
- `last_seen_at`

Important constraints:

- Server-side AYEX-IA only sees server-accessible projects.
- Mac-local projects need syncing or a local companion later.
- Other repos can be represented by server clones or GitHub-connected sources later.

Access mode matters:

- `read_only`: AYEX-IA may inspect and summarize.
- `propose_only`: AYEX-IA may produce proposals but not mutate targets.
- `approval_bound_write`: AYEX-IA may write only through explicit approval-bound flows.

Workspace Registry is the bridge between memory and reality.

## 6. Context Retrieval Engine

When Ahmet sends a message, AYEX-IA should not dump every memory item into the model prompt.

Runtime process:

1. Interpret query intent.
2. Decide required context domains:
   - identity
   - preference
   - behavioral patterns
   - temporal context
   - session context
   - project context
   - workspace / repo state
3. Retrieve only the most relevant context slices.
4. Check freshness and conflicts.
5. Build a compact context packet for the model.
6. Generate a response grounded in selected context.

Retrieval must be selective.

AYEX-IA must rank context by:

- relevance
- recency
- confidence
- user-approved status
- project / task match

Context packet shape should be compact and inspectable:

- user intent
- selected project
- selected memory items
- active risks
- latest project state
- unresolved open loops
- freshness warnings
- evidence references

If context is stale or conflicting, AYEX-IA should say so rather than hallucinating continuity.

## 7. Memory Candidate Pipeline

New memory should flow through a candidate pipeline, not silently become permanent truth.

Pipeline:

1. observe conversation or event
2. extract candidate
3. classify memory type
4. score importance
5. score confidence
6. attach evidence
7. decide:
   - discard
   - session-only
   - candidate for review
   - auto-store only if non-sensitive operational summary

Examples:

- session summary may auto-store
- project progress event may auto-store if factually grounded
- behavioral pattern should become candidate only, never silent permanent truth

Candidate creation must distinguish between:

- explicit user statement
- inferred preference
- inferred behavioral pattern
- observed project event
- system-generated summary
- stale assumption

The more personal or identity-shaping the memory is, the more review it needs.

## 8. Evidence and Confidence Model

Each persistent memory item should conceptually include:

- `memory_id`
- `memory_type`
- `statement`
- `confidence`
- `sensitivity`
- `evidence_refs`
- `created_at`
- `last_confirmed_at`
- `source_kind`
- `freshness_state`
- `approval_status`: `candidate` | `approved` | `rejected` | `deprecated`
- `decay_policy`

Memory without evidence becomes vague fiction.

Memory with evidence becomes inspectable context.

Evidence references can point to:

- checkpoint docs
- commits
- user-confirmed statements
- session summaries
- operator status records
- action/audit events
- project artifacts

Confidence should not be decorative. It should affect retrieval, response tone, and whether AYEX-IA presents something as fact, hypothesis, or uncertainty.

Sensitivity should affect write policy and display policy.

## 9. Decay, Revalidation, and Contradiction Handling

Context naturally ages. AYEX-IA must know when memory is stale.

Decay policies:

- Stable identity: slow decay
- Preferences: moderate decay
- Behavioral patterns: require repeat validation
- Temporal context: fast decay
- Session context: session-summary only
- Project current-state: refreshed by checkpoints, operator state, commits, or explicit updates

If two memories conflict:

- do not silently choose one
- prioritize fresher, higher-confidence, explicitly approved items
- surface uncertainty if necessary
- preserve the evidence trail
- mark stale or contradicted items for review

Example:

If an old preference says Ahmet wants terse answers and a newer approved preference says he wants deeper architectural reasoning during planning, AYEX-IA should adapt by context instead of treating one as universally true.

## 10. Write Policy and Safety

The Context Engine needs a strict write policy.

Auto-write candidates:

- session summary
- project event logs from direct explicit user/system actions
- low-risk operational state updates

Approval-required:

- durable identity claims
- behavioral patterns
- high-level project narrative changes
- self-model changes
- long-term goal reinterpretations

The existing safe write and approval system is the model.

Context Engine can later produce memory update proposals. Sensitive persistent changes should eventually use a proposal -> approval -> apply flow similar in spirit to patch apply, but specialized for memory state rather than raw source files.

The memory write path should be:

```text
observe -> propose -> review -> approve -> apply -> audit
```

No hidden identity rewrite.

No silent behavioral labeling.

No permanent self-model mutation from one conversation.

## 11. Minimal v0 Scope

The smallest valuable implementation after this design should include:

1. Context domain schemas
2. Read-only project/profile/context loaders
3. Context retrieval selection
4. Prompt/context packet builder
5. Session summary capture
6. Memory candidate objects in read-only/candidate mode
7. No automatic permanent self-model mutation in the first cut

The first visible benefit should be that AYEX-IA can answer:

- "Şu an projelerimde neredeyim?"
- "Benim için şu an en önemli şey ne?"
- "Toolyflow/VadeTakip/AYEX-IA bağlamında neyi kaçırıyorum?"
- "Bu konu benim önceki kararlarımla nasıl ilişkili?"

v0 should prioritize accuracy and restraint over magic.

If context is missing, AYEX-IA should identify the missing context instead of inventing it.

## 12. Relationship to Existing AYEX-IA Modules

Likely integration points:

### `profile_service`

May become a source for stable identity, preferences, and user profile context.

The Context Engine should not blindly treat every profile field as equally permanent.

### `query_context`

Likely integration point for query intent, domain selection, and context retrieval decisions.

The Context Engine should improve query context by deciding which memory layers matter for a given request.

### Project State Documents

Existing project state docs and checkpoints can serve as project memory artifacts and evidence sources.

They should not remain only human-readable notes. They should become extractable project context.

### Operator Status

Operator status provides current project health, git state, integrity state, and recent milestones.

The Context Engine should use it as a trusted current-state signal when answering project-level questions.

### Intel / Event Engine

The intel/event layer can supply external or domain events, but only selected events should enter long-term context.

Not every event is memory.

### Approval / Patch Safety Core

The approval and patch safety core establishes the philosophy for safe mutation.

Memory mutation should adopt the same discipline:

- proposals before sensitive writes
- approval before durable self-model changes
- auditability
- rollback or deprecation paths

These are likely integration points, not final implementation commitments.

## 13. Suggested Future Phases

Phase A:

- Context Engine architecture doc complete

Phase B:

- Context schemas and stores

Phase C:

- Read-only context retrieval for `/chat`

Phase D:

- Project knowledge ingestion

Phase E:

- Memory candidate pipeline

Phase F:

- Human review / approve memory updates

Phase G:

- Context panel in frontend

Phase H:

- Proactive insight generation

Write-capable memory updates should remain out of scope until read-only retrieval and candidate generation are stable.

## 14. Product Standard

AYEX-IA should not merely remember facts about Ahmet.

It should maintain a careful, revisable, evidence-aware model of:

- Ahmet as a person
- Ahmet in time
- Ahmet in projects
- Ahmet in decision cycles
- Ahmet in relation to the world he is building within

This is the line separating AYEX-IA from a generic chatbot.

The Context Engine is not a feature.

It is the spine of the product.
