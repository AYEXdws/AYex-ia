# AYEX-IA Cockpit-Aware Chat v0 - 2026-06-01

## Summary

Phase 7 adds a read-only cockpit-aware response path to `/chat`.

When the user asks system/project status questions, chat now detects an internal `cockpit_status` intent and returns a deterministic summary from existing safe cockpit metadata instead of calling a model.

This phase does not add mutation, approve, reject, apply, restore, edit, delete, memory apply, project edit, or patch action behavior.

## Cockpit-Aware Questions

The new intent path handles questions such as:

- `AYEX-IA ne durumda?`
- `şu an neredeyiz?`
- `sistemin durumu ne?`
- `ne yapmalıyız?`
- `sıradaki adım ne?`
- `projede durum ne?`
- `cockpit ne diyor?`
- `bekleyen ne var?`

The detector normalizes Turkish characters before matching, so `şu`, `sıradaki`, and similar forms are handled.

## Read-Only Sources Used

The chat summary uses existing read-only cockpit providers:

- `/insights/overview`
- `/operator/status`
- `/projects/cockpit`
- `/memory/review`
- `/actions/review`

The implementation calls the same backend route functions internally and only uses safe fields:

- `system_state`
- `primary_focus`
- `top_risk`
- `next_best_step`
- `pending_attention`
- `project_summary`
- `health_label`
- `risk_level`
- pending memory count
- approval count
- patch proposal count

## Chat Response Shape

For `cockpit_status` questions, chat returns:

- short system status judgment
- current primary focus
- project summary when available
- biggest risk
- pending items
- next logical step

Example shape:

```text
Şu anki durum: ...

Ana odak: ...

Proje özeti: ...

En büyük risk: ...

Bekleyenler: ...

Sıradaki mantıklı adım: ...
```

The response metadata includes:

- `source: cockpit_status`
- `intent: cockpit_status`
- `response_mode: cockpit_status`
- `read_only: true`
- safe pending counts
- safe source availability flags

## Deliberately Not Shown

The chat response deliberately does not expose:

- raw memory evidence
- raw action payload
- patch diff/content
- patch apply/recovery payloads
- raw project notes
- credential/token/private payloads
- `.env` values
- raw `.ayex` contents

Only safe read-only metadata and redacted counts/summaries are used.

## Fail-Soft Behavior

If cockpit imports or source calls fail, the response does not crash the chat path.

The fallback response starts from:

```text
Operator verisi şu an okunamadı, ama mevcut bağlama göre...
```

It still returns the same high-level structure with conservative fallback values and `ok: false` in metrics.

Each cockpit source is called independently, so one failed source does not prevent the other safe summaries from being used.

## Validation

Validation performed:

- `python3 -m py_compile backend/src/routes/chat.py`
- `PYTHONPATH=src .venv/bin/python` helper import and read-only summary check
- intent sample check:
  - `AYEX-IA ne durumda?` -> matched
  - `şu an neredeyiz?` -> matched
  - `sıradaki adım ne?` -> matched
  - `bekleyen ne var?` -> matched
  - `hava nasıl?` -> not matched
- read-only cockpit summary helper returned `summary_ok=True`
- required reply sections were present
- `git diff --check -- backend/src/routes/chat.py`

The live `/chat` endpoint was not called during validation because that would write chat history.

Frontend parse was not run because no frontend file was changed in this phase.

## Changed Files

- `backend/src/routes/chat.py`
- `docs/ayex-ia-cockpit-aware-chat-v0-2026-06-01.md`

## Remaining Risks

- The broader worktree is still dirty from earlier phases and unrelated changes.
- `.env.example` security history cleanup is still unresolved; normal commit/push flow remains unsafe until the security decision is completed.
- The cockpit summary depends on existing read-only providers; if their schemas change, this deterministic chat path must be kept aligned.
- `/chat` still performs its existing chat persistence when used normally. Phase 7 does not add new durable memory/apply/project/patch mutation.

## Verdict

AYEX-IA chat is now cockpit-aware for system/project status questions, but only as a read-only interpretation layer. It can explain where the system stands; it still cannot approve, apply, restore, edit, or mutate cockpit state.
