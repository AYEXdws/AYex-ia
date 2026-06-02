# AYEX Context Engine v0 Phase C2 Live Chat Smoke Checkpoint

## Status

AYEX Context Engine v0 Phase C2 `/chat` context packet integration was live-smoked.

The local HTTP backend was not already listening on the usual local ports during this checkpoint. Because of that, the smoke used the safest existing local method: direct in-process execution of the real `backend.src.routes.chat.chat(...)` route with the existing local fake services/model used by the test suite. This exercised the `/chat` route integration path without calling external models or mutating runtime state.

## Request Shape

The inspected `/chat` request schema is:

```json
{
  "text": "message",
  "workspace": null,
  "model": null,
  "session_id": null
}
```

When served over HTTP, `/chat` is protected by bearer auth through the existing auth middleware. Since no local server was listening, no HTTP bearer token was requested or used in this smoke.

## Smoke Method

Safe method used:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
# in-process chat route smoke using backend.src.routes.chat.chat(...)
# local fake services/model only; no external model/network call
PY
```

The fake model returned short context-aware replies by inspecting the prompt `memory_context` that `/chat` assembled. This verified that the AYEX Context Packet reached the model prompt path.

## Query 1: AYEX-IA Project Status

Prompt:

```text
Şu an AYEX-IA projesinde neredeyiz?
```

Metrics:

- context_engine_enabled=true
- context_packet_used=true
- context_retrieval_intent=project_status
- context_selected_item_count=3
- context_candidate_pattern_count=0
- context_selected_domains=["project", "temporal", "workspace"]
- context_failure_reason=null

Evidence:

- Prompt packet was present in model `memory_context`.
- Response reflected context by pointing to seed context, retrieval, and `/chat` context packet integration as the current focus.

Result: passed.

## Query 2: Product Vision / ChatGPT Difference

Prompt:

```text
Beni ChatGPT yerine AYEX-IA kullanmaya itecek temel fark ne?
```

Metrics:

- context_engine_enabled=true
- context_packet_used=true
- context_retrieval_intent=product_vision
- context_selected_item_count=7
- context_candidate_pattern_count=0
- context_selected_domains=["project", "identity", "preference"]
- context_failure_reason=null

Evidence:

- Prompt packet was present in model `memory_context`.
- Response reflected the AYEX-specific product thesis: persistent Ayex-specific context and `Data -> Meaning -> Insight -> User`.

Result: passed.

## Query 3: Self-Understanding / Infrastructure Fatigue

Prompt:

```text
Ben bu uzun altyapı işlerinden neden bu kadar sıkıldım?
```

Metrics:

- context_engine_enabled=true
- context_packet_used=true
- context_retrieval_intent=self_understanding
- context_selected_item_count=8
- context_candidate_pattern_count=1
- context_selected_domains=["identity", "preference", "behavioral_pattern", "temporal"]
- context_failure_reason=null

Evidence:

- Prompt packet was present in model `memory_context`.
- Candidate warning was present.
- Response framed the behavioral pattern as an “aday hipotez”, not as a permanent truth.

Result: passed.

## Query 4: Technical Next Step

Prompt:

```text
Teknik olarak sırada neyi yapmalıyız?
```

Metrics:

- context_engine_enabled=true
- context_packet_used=true
- context_retrieval_intent=technical_execution
- context_selected_item_count=4
- context_candidate_pattern_count=0
- context_selected_domains=["preference", "project", "temporal"]
- context_failure_reason=null

Evidence:

- Prompt packet was present in model `memory_context`.
- Response leaned on AYEX-IA next focus/open-loop context: seed context, retrieval, and `/chat` context packet integration.

Result: passed.

## Fail-Soft Verification

Live HTTP fail-soft was not separately induced because no local backend server was listening and the real seed file must not be mutated.

Fail-soft was verified through the same in-process `/chat` route smoke by temporarily replacing the seed loader in memory only for that process so it raised `ContextStoreError("default_seed_context_missing")`.

Fail-soft metrics:

- context_engine_enabled=true
- context_packet_used=false
- context_failure_reason=context_seed_missing
- context_selected_item_count=0
- model_called=true

Result:

- `/chat` still returned a normal model reply.
- No seed file mutation was required.
- No `.ayex` mutation was required.

Result: passed.

## Guardrails Preserved

- `/action` unchanged.
- `/chat` runtime code unchanged during this checkpoint.
- `.ayex` data unchanged.
- `data/context/ayex_context_seed_v0.json` unchanged.
- No patch apply.
- No restore.
- No staging.
- No commit.
- No push.
- No delete, move, or rename.
- No external model/network call.
- No file contents, diffs, payloads, secrets, or absolute project-root paths were included in the checkpoint.

## Conclusion

Phase C2 is smoke-verified: relevant `/chat` queries now receive a compact, read-only AYEX Context Packet; model prompt composition sees that packet; response behavior can reflect AYEX-IA project/product/self-understanding context; and missing seed context fails soft without breaking chat.
