# Memory Relevance v0.2 Checkpoint

What changed:
- Memory Relevance v0.2 was implemented for `/chat` only.
- Memory context now uses line-level candidate scoring and suppression.
- Stale intel/live-source markers are suppressed before reaching the model prompt.
- Legitimate crypto or user-interest lines are not blindly suppressed unless they include stale live/source/intel framing.

`/chat` metrics:
- `memory_relevance_version`
- `selected_memory_count`
- `suppressed_memory_count`
- `suppressed_reasons`

Live verification:
- `memory_relevance_version=v0.2`
- `mode=project_work`
- `domain=project`
- `intent=next_step`
- `answer_specificity=project_v0`
- `selected_memory_count=22`
- `suppressed_memory_count=0` in clean context

Boundary:
- `/action` was unchanged.

Tests:
- Focused Memory Relevance and `/chat` suites passed: `37 passed`.
- `/action` + `/chat` checkpoint suite passed: `21 passed`.

Project-state update:
- The local `AYEX-IA` project state was updated to Memory Relevance v0.2 stabilization.

Remaining risks:
- The sanitizer is rule-based and may miss new stale-source phrases.
- Project state still needs checkpoint updates to stay fresh.
- Line-level scoring depends on the quality of already-built memory strings.

Next phase candidates:
- Tool/Action Boundary v0
- UI planning
- richer answer specificity
