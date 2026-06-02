# AYEX Context Engine v0 Phase E2 Live Memory Candidate Preview Checkpoint

## Status

AYEX Context Engine v0 Phase E2 read-only `/chat` memory candidate preview integration was live-smoked.

The local HTTP backend was not already listening on the usual local ports during this checkpoint. The smoke therefore used the safest available method: direct in-process execution of the real `backend.src.routes.chat.chat(...)` route with fake local services/model, matching the prior C2 and D1 smoke style.

No external model or network call was made.

## Smoke Method

Command shape used:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
# in-process /chat route smoke with fake local model/services
PY
```

This exercised:

- normal `/chat` route flow
- Context Engine seed loading
- project ingestion and runtime bundle merge
- context retrieval metrics
- deterministic memory candidate extraction
- compact candidate preview metrics
- fail-soft candidate extraction behavior

## Mutation Check

Smoke verified:

- seed_unchanged=true
- ayex_metadata_unchanged=true

No candidate was persisted. Candidate extraction remained preview-only.

## Prompt 1: Behavioral Pattern Candidate

Prompt:

```text
Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor.
```

Metrics:

- memory_candidate_extraction_used=true
- memory_candidate_extraction_ok=true
- memory_candidate_count=1
- memory_candidate_review_required_count=1
- memory_candidate_session_only_count=0
- memory_candidate_type_counts={"behavioral_pattern": 1}
- memory_candidate_disposition_counts={"review_required": 1}
- context_packet_used=true
- context_retrieval_intent=general_context
- project_ingestion_used=true
- project_ingestion_ok=true

Preview:

- candidate_type=behavioral_pattern
- disposition=review_required
- sensitivity=medium
- statement framed as hypothesis

Result: passed.

## Prompt 2: Project Knowledge Candidate

Prompt:

```text
Toolyflow’da SEO’ya geçtik.
```

Metrics:

- memory_candidate_extraction_used=true
- memory_candidate_extraction_ok=true
- memory_candidate_count=1
- memory_candidate_review_required_count=1
- memory_candidate_session_only_count=0
- memory_candidate_type_counts={"project_knowledge": 1}
- memory_candidate_disposition_counts={"review_required": 1}
- context_packet_used=true
- context_retrieval_intent=project_status
- project_ingestion_used=true
- project_ingestion_ok=true

Preview:

- candidate_type=project_knowledge
- detected_project_id=toolyflow
- statement=Toolyflow project state update: SEO phase started.

Result: passed.

## Prompt 3: Stable Identity Candidate

Prompt:

```text
Bana Ayex diye hitap et.
```

Metrics:

- memory_candidate_extraction_used=true
- memory_candidate_extraction_ok=true
- memory_candidate_count=1
- memory_candidate_review_required_count=1
- memory_candidate_session_only_count=0
- memory_candidate_type_counts={"stable_identity": 1}
- memory_candidate_disposition_counts={"review_required": 1}
- context_packet_used=true
- context_retrieval_intent=general_context
- project_ingestion_used=true
- project_ingestion_ok=true

Preview:

- candidate_type=stable_identity
- disposition=review_required
- importance=high
- statement=Ahmet prefers being addressed as Ayex.

Result: passed.

## Prompt 4: Adaptive Preference Candidate

Prompt:

```text
Teknik işlerde bana adım adım ve net anlatım daha iyi geliyor.
```

Metrics:

- memory_candidate_extraction_used=true
- memory_candidate_extraction_ok=true
- memory_candidate_count=1
- memory_candidate_review_required_count=1
- memory_candidate_session_only_count=0
- memory_candidate_type_counts={"adaptive_preference": 1}
- memory_candidate_disposition_counts={"review_required": 1}
- context_packet_used=true
- context_retrieval_intent=technical_execution
- project_ingestion_used=true
- project_ingestion_ok=true

Preview:

- candidate_type=adaptive_preference
- disposition=review_required
- statement=Ahmet prefers technical explanations to be clear, concrete, and step-by-step when useful.

Result: passed.

## Prompt 5: Generic Technical Command

Prompt:

```text
Git diff komutunu ver.
```

Metrics:

- memory_candidate_extraction_used=true
- memory_candidate_extraction_ok=true
- memory_candidate_count=0
- memory_candidate_review_required_count=0
- memory_candidate_session_only_count=0
- memory_candidate_type_counts={}
- memory_candidate_disposition_counts={}
- context_packet_used=true
- context_retrieval_intent=general_context
- project_ingestion_used=true
- project_ingestion_ok=true

Preview:

- top_candidate_summaries=[]
- discarded_reason_codes=["no_memory_signal"]

Result: passed.

## Existing Context Metrics

Existing Context Engine metrics remained present during E2 smoke:

- context_packet_used=true
- context_retrieval_intent present
- project_ingestion_used=true
- project_ingestion_ok=true

This confirms E2 preview metrics did not replace or break C2/D1 context metrics.

## Fail-Soft Candidate Extraction

Candidate extraction failure was simulated in-process by temporarily replacing the extraction function in memory only. No code, seed file, or runtime data was changed.

Metrics:

- memory_candidate_extraction_used=true
- memory_candidate_extraction_ok=false
- memory_candidate_failure_reason=memory_candidate_extraction_failed
- context_packet_used=true
- model_called=true

Result:

- `/chat` still returned normally.
- Candidate extraction failure did not break chat.

Result: passed.

## Safety Notes

Candidate preview emitted only compact structured summaries:

- counts
- candidate types
- dispositions
- short safe statements
- reason codes
- warnings/discard reasons

It did not persist candidates, create approvals, mutate seed context, mutate `.ayex`, or expose raw oversized text.

## Guardrails Preserved

- `/action` unchanged.
- `/chat` code unchanged during this smoke turn.
- `.ayex` data unchanged.
- `data/context/ayex_context_seed_v0.json` unchanged.
- No persistent memory write.
- No memory approval/write endpoint.
- No patch apply.
- No restore.
- No staging.
- No commit.
- No push.
- No delete, move, or rename.
- No external model/network call.
- No file contents, diffs, payloads, secrets, or absolute project-root paths were included in this checkpoint.

## Conclusion

Phase E2 live smoke passed. `/chat` now runs deterministic memory candidate extraction in read-only preview mode and exposes safe candidate metrics while preserving existing Context Engine retrieval and project ingestion metrics.
