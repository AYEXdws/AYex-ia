# Project State Update Suggestion v0 Checkpoint

What changed:
- `scripts/suggest_ayex_project_state_update.py` was added.
- The utility is proposal-only.
- It accepts:
  - `--summary`
  - `--checkpoint docs/...`
  - `--last-checkpoint`
- It does not write `.ayex/state.db`.
- It does not mutate files.

Output behavior:
- Generates `proposed_payload`.
- Generates `field_reasons` with confidence and reason per proposed field.
- Generates `dry_run_command`.
- Generates `apply_command_review_required`.
- Generated commands use `scripts/update_ayex_project_state.py`.

Tests and verification:
- Focused tests were added in `backend/tests/test_project_state_update_suggestion.py`.
- `py_compile` passed for `scripts/suggest_ayex_project_state_update.py`.
- Project State Update Suggestion tests passed: `5 passed`.

Current safe workflow:
- checkpoint/summary
- suggestion
- human review
- update utility dry-run
- apply

Remaining risk:
- Extraction is intentionally conservative and rule-based.
- It may fail on vague prose instead of guessing project state.

Current next action:
- design Memory Relevance v0.2
