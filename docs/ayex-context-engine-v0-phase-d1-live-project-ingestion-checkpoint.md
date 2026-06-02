# AYEX Context Engine v0 Phase D1 Live Project Ingestion Checkpoint

## Status

AYEX Context Engine v0 Phase D1 read-only AYEX-IA project knowledge ingestion was live-smoked through the local `/chat` runtime path.

The local HTTP backend was not already listening on the usual local ports during this checkpoint. The smoke therefore used the safest available method: direct in-process execution of the real `backend.src.routes.chat.chat(...)` route with the existing fake local services/model pattern used by the test suite.

This exercised:

- seed AYEX context loading
- read-only AYEX project ingestion
- runtime-only bundle merge
- retrieval over the enriched runtime bundle
- prompt composition through `/chat`
- fail-soft behavior when ingestion fails

No external model or network call was made.

## Smoke Method

Command shape used:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
# in-process /chat route smoke with fake local model/services
PY
```

The fake model returned short responses based on the assembled prompt context and/or smoke prompt. Metrics were captured from the actual `ChatResponse.metrics` returned by `/chat`.

Seed file hash was checked before and after the smoke. Result:

- seed_unchanged=true

## Query 1: Technical Phase

Prompt:

```text
Şu an AYEX-IA projesinde teknik olarak hangi aşamadayız?
```

Metrics:

- context_packet_used=true
- context_retrieval_intent=technical_execution
- context_selected_item_count=4
- context_selected_domains=["preference", "project", "temporal"]
- project_ingestion_used=true
- project_ingestion_ok=true
- project_ingestion_warning_count=0
- project_ingestion_failure_reason=null

Visible project fact:

- Response reflected `context_engine_v0` and the move into C2 `/chat` context packet plus D1 project ingestion.

Result: passed.

## Query 2: Completed Cores

Prompt:

```text
AYEX-IA’da son büyük tamamlanan çekirdekler neler?
```

Metrics:

- context_packet_used=true
- context_retrieval_intent=project_status
- context_selected_item_count=3
- context_selected_domains=["project", "temporal", "workspace"]
- project_ingestion_used=true
- project_ingestion_ok=true
- project_ingestion_warning_count=0
- project_ingestion_failure_reason=null

Ingestion facts verified:

- patch/restore/integrity closed core
- operator foundation
- repo hygiene foundation
- Context Engine architecture
- C2 `/chat` context packet completion

Observation:

- The ingestion layer contains these milestone facts.
- The current `/chat` project summary formatter mainly exposes phase, next focus, open loops, and risks rather than full milestone IDs. Milestone-level prompt formatting can be refined later if needed.

Result: passed for ingestion and runtime merge; formatter observation recorded.

## Query 3: Next Meaningful Step

Prompt:

```text
Şu an AYEX-IA için sıradaki en anlamlı adım ne?
```

Metrics:

- context_packet_used=true
- context_retrieval_intent=project_status
- context_selected_item_count=3
- context_selected_domains=["project", "temporal", "workspace"]
- project_ingestion_used=true
- project_ingestion_ok=true
- project_ingestion_warning_count=0
- project_ingestion_failure_reason=null

Prompt evidence:

- prompt_contains_project_knowledge_ingestion=true
- prompt_contains_memory_candidate_pipeline=true
- prompt_contains_multi_project_registry=true
- prompt_contains_absolute_path=false

Visible project fact:

- Response reflected D1 project knowledge ingestion, memory candidate pipeline, and multi-project registry expansion as next steps.

Result: passed.

## Query 4: Why Not A Generic Chatbot

Prompt:

```text
Bu proje neden sıradan bir chatbot değil?
```

Metrics:

- context_packet_used=true
- context_retrieval_intent=project_status
- context_selected_item_count=3
- context_selected_domains=["project", "temporal", "workspace"]
- project_ingestion_used=true
- project_ingestion_ok=true
- project_ingestion_warning_count=0
- project_ingestion_failure_reason=null

Visible product fact:

- Response reflected that AYEX-IA is grounded in seed context plus ingested project knowledge, making it an Ahmet-specific persistent cognitive system rather than a generic chatbot.

Observation:

- The answer was product-vision aligned, but the deterministic v0 retrieval classifier currently maps this exact prompt to `project_status`, not `product_vision`.
- This is acceptable for the D1 smoke because project context was still selected and ingestion was used, but the phrase “sıradan chatbot” should be considered for a future retrieval keyword refinement.

Result: passed for context grounding; classifier observation recorded.

## Fail-Soft Ingestion Verification

Ingestion failure was simulated in-process by temporarily replacing the ingestion function in memory only. No repository files, seed files, or `.ayex` data were changed.

Prompt:

```text
Şu an AYEX-IA projesinde teknik olarak hangi aşamadayız?
```

Metrics:

- context_packet_used=true
- context_retrieval_intent=technical_execution
- context_selected_item_count=4
- context_selected_domains=["preference", "project", "temporal"]
- project_ingestion_used=false
- project_ingestion_ok=false
- project_ingestion_warning_count=0
- project_ingestion_failure_reason=project_ingestion_failed
- model_called=true

Result:

- `/chat` still returned a response.
- Seed-only context remained available.
- Ingestion failure did not break chat.

Metric note:

- Current implementation semantics use `project_ingestion_used=false` when ingestion fails because no ingested project record is merged into the runtime bundle.

Result: passed.

## Guardrails Preserved

- `/action` unchanged.
- `/chat` code unchanged during this smoke turn.
- `.ayex` data unchanged.
- `data/context/ayex_context_seed_v0.json` unchanged.
- No patch apply.
- No restore.
- No staging.
- No commit.
- No push.
- No delete, move, or rename.
- No external model/network call.
- No file contents, diffs, payloads, secrets, or absolute project-root paths were included in this checkpoint.

## Conclusion

Phase D1 live smoke passed with two useful observations:

1. `/chat` now successfully uses seed context plus read-only project ingestion and retrieves from the merged runtime bundle.
2. Future refinement candidates are milestone-aware project prompt formatting and adding “generic chatbot / sıradan chatbot” language to product-vision intent rules.
