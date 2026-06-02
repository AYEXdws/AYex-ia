# AYEX-IA Memory Review Write Gate Design — 2026-06-02

## Purpose

Memory Review is currently read-only. It can show pending candidate counts and redacted candidate summaries, but it must not approve, reject, apply, rewrite, or persist long-term memory from the UI yet.

This document defines the gate between the current read-only cockpit and a future write-capable Memory Review flow.

## Current Safe Surface

Implemented today:

- `GET /memory/review` returns read-only candidate metadata.
- The cockpit shows pending count, confidence, memory type, redacted summary, and reason.
- Raw evidence, raw user messages, credentials, private payloads, file contents, and `.ayex` raw data are intentionally hidden.
- No approve, reject, apply, restore, edit, delete, or auto-memory action exists in the cockpit.

## Future State Model

Future candidates should move through explicit states:

- `pending_review`: candidate is visible and waiting for user decision.
- `approved`: user accepted the candidate, but it has not necessarily been applied.
- `rejected`: user rejected the candidate; it should not be re-suggested without a stronger reason.
- `applied`: approved candidate was written into the durable memory store.
- `expired`: candidate aged out before review.

State transitions must be one-way unless a separate recovery mechanism exists.

## Required User Actions

Future write-capable UI may add only explicit, separate controls:

- `Approve`: marks the candidate as accepted for future application.
- `Reject`: marks the candidate as not useful.
- `Apply approved`: writes only approved memory into the durable memory store.

There should be no combined approve-and-apply default. Memory persistence must be deliberate.

## Safety Preconditions

Before any write-capable implementation:

- Candidate IDs must be stable and non-guessable enough for local use.
- Every mutation endpoint must require bearer auth.
- Every mutation endpoint must validate candidate state before writing.
- Every mutation endpoint must write an audit event.
- Every response must remain redacted.
- Duplicate memory detection must run before apply.
- Apply must fail closed if the candidate contains sensitive-looking content.
- UI must show confirmation before apply.
- UI must never show raw evidence or raw private user text.

## Data Allowed In UI

Allowed:

- candidate id
- status
- created_at
- source_type
- suggested_memory_type
- confidence
- redacted_summary
- reason

Not allowed:

- raw evidence
- full private user messages
- credentials
- tokens
- private payloads
- patch diffs
- file contents
- `.env` values
- raw `.ayex` data

## Mutation Endpoint Shape

Future endpoint candidates:

- `POST /memory/review/{id}/approve`
- `POST /memory/review/{id}/reject`
- `POST /memory/review/{id}/apply`

Each endpoint must return:

- `ok`
- `read_only: false`
- `id`
- `previous_status`
- `new_status`
- `audit_event_id`
- `redacted_summary`

The response must not return raw memory body or raw evidence.

## Audit Requirements

Every future decision must record:

- candidate id
- decision type
- previous status
- new status
- timestamp
- actor label
- redaction status
- reason

Audit records must not include secret values, raw evidence, or full private messages.

## Failure Behavior

Expected fail-soft behavior:

- Missing candidate: return safe not-found message.
- Already reviewed candidate: return current safe status, do not mutate.
- Sensitive-looking content: block apply and request manual cleanup.
- Duplicate candidate: block apply or link to existing memory.
- Storage error: leave candidate state unchanged.

## Acceptance Criteria For Write-Capable Phase

The next implementation phase is acceptable only if:

- Read-only cockpit behavior remains intact.
- Approve/reject/apply are separate, authenticated, auditable operations.
- Apply cannot run on an unapproved candidate.
- Raw evidence never appears in frontend or API responses.
- Tests cover state transitions, duplicate handling, auth failure, and sensitive-looking apply rejection.
- A scoped manual verification confirms no button can mutate memory accidentally.

## Recommendation

Do not implement write-capable memory yet. First stabilize cockpit visibility, commit the read-only product surface, then add Memory Review mutation behind explicit authenticated endpoints with audit-first behavior.
