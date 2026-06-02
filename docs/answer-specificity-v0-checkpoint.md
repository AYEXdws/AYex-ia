# Answer Specificity v0 Checkpoint

What changed:
- `build_answer_specificity_policy` was added.
- `/chat` injects project-specific answer guidance for `project_work` turns.
- The policy applies only when `domain=project`, `mode=project_work`, and `intent` is one of:
  - `next_step`
  - `project_status`
  - `explanation`
- `/chat` metrics include `answer_specificity=project_v0` when the policy is applied.

What it improves:
- Project answers are more checkpoint-aware.
- The model is guided to cover current phase/stage, last technical work, verified behavior, relevant files/scripts/checkpoints when available, next actions, and open risks.
- Normal and personal chat are not made verbose because the guidance is project-only.

Verification:
- Prompt: `AYEX-IA şu an hangi aşamada? Son yaptığımız teknik iş neydi ve sıradaki adım ne?`
- Classification: `domain=project`, `intent=next_step`, `mode=project_work`.
- Specificity: `answer_specificity=project_v0`.
- Route: `reasoning`.
- Result: reply correctly mentioned Answer Specificity v0 stabilization.
- Result: reply correctly mentioned the checkpoint-aware `project_work` answer policy.
- Result: reply correctly pointed to live project-context validation and Memory Relevance v0.2 preparation.
- Result did not leak external intel or old source references.

Related project-state update:
- `scripts/update_ayex_project_state.py` was used to update the local `AYEX-IA` project row.
- `metadata.current_phase=Answer Specificity v0 stabilization`.
- `metadata.last_checkpoint=answer-specificity-v0-live-verification`.
- `next_actions` include Memory Relevance v0.2 ranking/filtering.

Remaining risks:
- Answers can still be somewhat brief.
- Exact file/script/checkpoint details only appear when project state or recalled context includes them.
- Memory Relevance v0.2 is still needed for better ranking/filtering.

Current next actions:
- design Memory Relevance v0.2
- improve context ranking/filtering
- keep project-state updated after each checkpoint
