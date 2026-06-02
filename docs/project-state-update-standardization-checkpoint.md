# Project State Update Standardization Checkpoint

Utility added:
- `scripts/update_ayex_project_state.py`
- Local/dev-only project-state update utility.
- Uses `SQLiteStateStore` and `ProjectService`.
- Defaults to dry-run.
- Requires `--apply` for writes.
- Creates a timestamped backup under `.ayex/project_state_backups/` before writing.
- Updates only the existing `AYEX-IA` project row.
- Merges provided metadata keys into existing project metadata safely.

Verified behavior:
- Dry-run succeeded.
- Apply succeeded.
- Backup was created before the write.
- `AYEX-IA` row count: `1`.
- `current_focus` was updated to memory relevance verification and project-state answer specificity.
- `next_actions` include:
  - continue live `/chat` behavior tests
  - standardize project-state updates
  - design Memory Relevance v0.2 ranking/filtering
- `backend/tests/test_core_context.py` passed.

Live `/chat` verification:
- Prompt: `AYEX-IA şu an hangi aşamada? Son yaptığımız teknik iş neydi ve sıradaki adım ne?`
- Classification: `domain=project`, `intent=next_step`, `mode=project_work`.
- Route: `reasoning`.
- Result: reply correctly mentioned Memory Relevance v0.1 stabilization and stale local memory cleanup.
- Result did not leak external intel or old source references.

Remaining weakness:
- The reply was correct but too brief/general.
- It did not mention the project-state update utility explicitly.
- The next phase should improve answer specificity for project and technical questions.

Current next actions:
- design Answer Specificity v0
- make project-state answers more complete and technically useful
- later design Memory Relevance v0.2 ranking/filtering
