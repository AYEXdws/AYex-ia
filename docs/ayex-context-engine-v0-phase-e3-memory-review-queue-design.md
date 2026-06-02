# AYEX Context Engine v0 Phase E3: Memory Review Queue Design

## 1. Why Memory Review Queue Exists

Phase E1 detects deterministic memory candidates from user text. Phase E2 previews those candidates in `/chat` metrics. That is still not memory.

AYEX-IA must not silently mutate Ahmet's long-term context model just because a phrase matched a rule. The Memory Review Queue is the trust boundary between "noticed" and "remembered".

The queue exists so AYEX-IA can say:

- this looks meaningful,
- this might become memory,
- this has evidence,
- this still needs human trust before it becomes durable context.

Without this layer, candidate extraction would turn into memory pollution. With this layer, AYEX-IA can grow carefully.

## 2. Core Principle

Candidate does not mean memory.

Candidate does not mean truth.

A candidate is a structured suggestion that may be:

- approved,
- edited,
- rejected,
- expired,
- merged with an existing memory item.

The review queue must preserve this distinction in schema, UI, CLI output, metrics, and future persistence flows.

## 3. Queue Item Lifecycle

Review item statuses:

- `pending_review`: candidate is waiting for human decision.
- `approved_for_persistence`: reviewer accepted the item, but it has not necessarily been written to persistent memory yet.
- `rejected`: reviewer decided it should not become memory.
- `needs_edit`: reviewer agrees with the direction, but statement/evidence/sensitivity needs correction.
- `duplicate_suspected`: item appears similar to an existing pending, approved, or persistent memory item.
- `expired`: item aged out before review or no longer matters.
- `applied_to_memory`: future state meaning the approved item was written into persistent memory.

`applied_to_memory` is not implemented in E3. It is reserved for the future write path.

The lifecycle is intentionally not a simple boolean. A memory candidate can be useful but imprecise, valid but duplicated, or true for a short time but stale before review.

## 4. Review Queue Item Schema

Conceptual v0 fields:

```json
{
  "review_item_id": "memreview_...",
  "candidate_id": "memcand_...",
  "candidate_type": "stable_identity",
  "original_disposition": "review_required",
  "statement": "Ahmet prefers being addressed as Ayex.",
  "suggested_normalized_statement": "Ahmet prefers being addressed as Ayex.",
  "confidence": 0.9,
  "importance": "high",
  "sensitivity": "low",
  "requires_user_review": true,
  "detected_project_id": null,
  "evidence_excerpt": "Bana Ayex diye hitap et.",
  "reason_codes": ["explicit_addressing_preference"],
  "created_from": "user_message",
  "originating_session_id": "optional-session-id",
  "originating_message_ref": "optional-message-ref",
  "created_at": "2026-05-20T00:00:00Z",
  "review_status": "pending_review",
  "reviewer_note": null,
  "reviewed_at": null,
  "duplicate_of": null,
  "merge_target_memory_id": null,
  "expiry_at": null
}
```

Field notes:

- `review_item_id` should be stable enough for CLI operations and audit references.
- `candidate_id` links back to deterministic E1 extraction output.
- `statement` is the candidate's current review-facing statement.
- `suggested_normalized_statement` is the proposed memory wording after normalization.
- `evidence_excerpt` must stay capped and safe.
- `duplicate_of` points to another queue item when duplicate suppression detects overlap.
- `merge_target_memory_id` is reserved for future persistent memory merge flows.

## 5. Queue Storage Strategy

Storage options:

- `.ayex/memory_review_queue.jsonl`
- relational store later
- project-local committed data folder

Recommended v0:

- append-only JSONL under `.ayex/` or the equivalent runtime state path,
- not Git-tracked,
- one event/item per line,
- read-only viewer first,
- reviewer CLI later.

The review queue should not live inside committed seed context because seed context is curated baseline product data, while the queue is runtime operational state. The queue may contain rejected, duplicate, stale, or sensitive-adjacent candidates. Those should not become source-controlled context by accident.

JSONL also keeps the first implementation simple:

- append-only history,
- easy manual inspection,
- simple backup behavior,
- compatible with future migration into SQLite or another relational store.

## 6. Enqueue Policy

Candidate types that may enter the queue:

- `stable_identity`: yes, always review required.
- `behavioral_pattern`: yes, always review required.
- `project_knowledge`: yes, usually review required.
- `adaptive_preference`: yes only when disposition is `review_required`; `session_only` should normally not queue.
- `temporal_context`: only when it goes beyond immediate session scope and disposition is `review_required`.
- `unknown`: normally no.
- `discard`: never.

Duplicate suppression policy:

- compute a normalized statement fingerprint,
- include candidate type in the fingerprint,
- include `detected_project_id` when present,
- compare against pending and recently reviewed queue items,
- mark likely duplicates as `duplicate_suspected` instead of endlessly re-enqueuing.

Near-identical candidates should not create review fatigue. If Ahmet says the same durable preference five times, the queue should keep evidence count or latest evidence metadata later, not create five independent review chores.

## 7. Sensitivity and Privacy Rules

The queue must be inspectable, not overexposed.

Rules:

- Never queue secrets.
- Reject or redact path-like credentials, tokens, passwords, API keys, bearer headers, and `.env` references.
- Keep evidence excerpts capped.
- Avoid storing raw full messages when a compact excerpt is enough.
- Normalize candidate text before review display.
- Preserve enough evidence to understand why the candidate exists.
- Do not expose absolute paths in CLI or panel output.

High-sensitivity candidates are allowed only if they are useful and review-required. They should never auto-apply.

## 8. Reviewer Experience

Future CLI or panel actions:

- list pending items,
- inspect item,
- approve as-is,
- edit then approve,
- reject,
- mark duplicate,
- expire,
- filter by type,
- filter by project,
- filter by sensitivity.

Possible CLI shape:

```bash
scripts/view_memory_review_queue.py --pending
scripts/view_memory_review_queue.py --type behavioral_pattern
scripts/review_memory_candidate.py approve memreview_...
scripts/review_memory_candidate.py edit memreview_... --statement "..."
scripts/review_memory_candidate.py reject memreview_... --note "too situational"
scripts/review_memory_candidate.py duplicate memreview_... --of memreview_...
scripts/review_memory_candidate.py expire memreview_...
```

Reviewer UI should separate facts from hypotheses. Behavioral pattern items should visually say hypothesis/review-required until approved.

## 9. Relationship To Persistent Memory

Future flow:

```text
candidate
-> queue item
-> human review
-> approved memory proposal
-> persistent context mutation
```

Persistent mutation should not be a direct side effect of `/chat`.

The future persistent write path can reuse the safe approval/write philosophy already established by patch apply:

- explicit proposal,
- clear before/after state,
- approval-bound operation,
- audit/event trail,
- no silent durable mutation.

The memory write model should be specialized for memory state, not raw source file patching. It needs semantic merge, decay policy, evidence references, and contradiction handling.

## 10. Metrics / Audit Expectations

Future queue system should expose:

- `pending_count`
- `approved_count`
- `rejected_count`
- `duplicate_count`
- `expired_count`
- `by_type` counts
- `by_sensitivity` counts
- `latest_reviewed_at`

Operational events should capture:

- enqueue attempt,
- duplicate suppression,
- approval,
- edit,
- rejection,
- expiry,
- applied-to-memory event once future persistence exists.

Audit output must not include uncapped raw user messages.

## 11. Failure Modes

Failure modes:

- duplicate candidate flood,
- queue pollution,
- accidental secret capture,
- low-quality behavioral pattern claims,
- user fatigue from too many review prompts,
- stale candidates hanging forever.

Mitigations:

- deterministic fingerprint-based duplicate suppression,
- strict enqueue policy by candidate type/disposition,
- secret/path redaction before queue entry creation,
- behavioral patterns always require review and moderate confidence,
- rate limits or batching for review prompts,
- expiry policy for temporal/session-adjacent items,
- viewer filters that prioritize high-importance and high-confidence items,
- periodic integrity check for malformed or stale queue rows.

## 12. Minimal Implementation Plan

Recommended phases:

- E3A: design checkpoint complete.
- E3B: queue schema plus read-only viewer.
- E3C: deterministic enqueue from explicit manual CLI or isolated function tests.
- E3D: optional `/chat` enqueue behind strict config flag.
- E3E: review actions CLI.
- E3F: approved item to persistent memory proposal.

Important sequencing:

1. Build read-only visibility first.
2. Add enqueue in isolated/manual form.
3. Add review actions.
4. Only then connect reviewed approvals to persistent memory mutation.

Do not jump from preview metrics directly to auto-write.

## 13. Product Standard

AYEX-IA does not remember because it can.

AYEX-IA remembers only when a candidate has enough meaning, enough evidence, and enough human trust.
