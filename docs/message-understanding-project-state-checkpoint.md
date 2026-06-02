# Message Understanding v0 + Project-State Checkpoint

Current stable `/chat` behavior:
- Message Understanding v0 classifies project-state and project-next-step questions as `mode=project_work`.
- Project next-step phrasing such as `en mantikli adim` no longer triggers market/edge framing.
- `/chat` keeps normal model execution for project-work turns and does not re-enable external intel.

Intel-free `/chat` state:
- `/chat` does not use external intel, proactive brief, or live inventory routing in the current product mode.
- Stale duplicate replies with old intel/live markers are not reused.

Project-state awareness:
- `CoreContextBuilder` emits a compact `Proje durumu` block when an active project row exists.
- The local AYEX-IA project row exists in `.ayex/state.db`.
- Project-state answers currently depend on that explicit local project row and its metadata.

Live verification:
- Input: `Son yaptigimiz teknik is neydi ve siradaki en mantikli adim ne?`
- Classification: `domain=project`, `intent=next_step`, `mode=project_work`.
- Result: produced a project-state answer instead of `net edge yok`.

Current next actions:
- continue live `/chat` behavior tests
- measure project-state answer quality
- design the memory relevance phase
