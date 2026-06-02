# AYEX-IA Operator Mode v0 Design

Status: docs-only architecture checkpoint.

Patch/apply/backup/restore/integrity v0 is now a closed core. AYEX-IA can create patch proposals, bind approvals to exact patch payloads, preflight and apply a controlled single-file patch, create backups, append apply and recovery events, view those events, restore from backup through CLI, and run restore-aware integrity checks.

Operator Mode v0 builds on that closed core as a read-only intelligence layer.

## 1. Scope

Operator Mode v0 turns low-level project state into understandable operator intelligence.

It should:
- Summarize what happened recently.
- Show current project health.
- Surface risks.
- Suggest next actions.
- Distinguish facts from recommendations.
- Provide compact terminal output.
- Provide machine-readable JSON output.
- Stay read-only in v0.

Initial proposed command:

```bash
scripts/operator_status.py
```

Potential command shapes:

```bash
scripts/operator_status.py
scripts/operator_status.py --json
scripts/operator_status.py --since 7d
scripts/operator_status.py --include-integrity
scripts/operator_status.py --phase patch-core
```

## 2. Non-Goals

Operator Mode v0 must not:
- Modify runtime code.
- Modify tests.
- Modify `/action`.
- Modify `/chat`.
- Modify `.ayex` data.
- Create approvals.
- Apply patches.
- Restore files.
- Create recovery events.
- Perform hidden writes.
- Execute write-capable workflows.
- Print secrets.
- Dump full file content.
- Expose absolute paths in user-facing output.

Write-capable operator mode is explicitly out of scope until read-only mode is stable.

## 3. Data Sources

Candidate read-only sources:
- `git status`
- recent git commits
- docs checkpoints under `docs/`
- `.ayex/action_audit.jsonl`
- `.ayex/action_approvals.jsonl`
- `.ayex/patch_apply_events.jsonl`
- `.ayex/patch_recovery_events.jsonl`
- patch backup manifests under `.ayex/patch_backups/`
- restore-aware integrity checker output
- `README`
- `REPO_STRUCTURE`
- `RESET_PLAN`

Operator Mode should tolerate missing files. Missing optional sources should reduce confidence, not crash the command.

## 4. Read-Only Boundaries

Operator Mode v0 must be read-only by construction.

Allowed:
- Read files.
- Read JSONL logs.
- Run safe read-only git inspection commands.
- Invoke existing read-only viewers/checkers.
- Summarize compact metadata.

Disallowed:
- Writing files.
- Creating or consuming approvals.
- Applying patches.
- Restoring files.
- Mutating proposals, apply events, backup manifests, or recovery events.
- Running arbitrary shell commands.
- Running model-generated actions.
- Reading obvious secret files.
- Printing raw prompts, raw tool evidence, raw payloads, diffs, or full file contents.

## 5. CLI/API Shape Proposal

Phase v0 should start as CLI-only:

```bash
scripts/operator_status.py
```

Flags:
- `--json`: machine-readable output.
- `--since 7d`: summarize recent activity window.
- `--include-integrity`: include restore-aware patch integrity status.
- `--phase patch-core`: focus on a specific subsystem.

Later read-only API candidate:

```text
GET /operator/status
```

The API route should be introduced only after the CLI output schema is stable.

## 6. Output Schema

Proposed JSON shape:

```json
{
  "operator_mode_version": "v0",
  "generated_at": "2026-05-03T00:00:00Z",
  "project_status": "stable",
  "current_phase": "patch_core_closed",
  "confidence": "high",
  "recent_activity": [],
  "completed_milestones": [],
  "open_risks": [],
  "next_recommended_actions": [],
  "blocked_items": [],
  "safety_state": {
    "read_only": true,
    "hidden_writes": false,
    "approval_creation": false,
    "patch_apply": false,
    "restore_execution": false
  },
  "write_core_state": {
    "patch_proposal": "available",
    "patch_approval_binding": "available",
    "patch_apply": "available_cli_or_action_controlled",
    "backup": "available",
    "restore": "available_cli_only",
    "integrity": "restore_aware"
  },
  "facts": [],
  "recommendations": []
}
```

Field meanings:
- `project_status`: `stable | warning | critical`
- `current_phase`: concise phase label.
- `recent_activity`: recent audit, patch, restore, doc, and git events.
- `completed_milestones`: confirmed completed capabilities.
- `open_risks`: risks still present.
- `next_recommended_actions`: advisory only.
- `blocked_items`: known unavailable or intentionally closed paths.
- `safety_state`: whether Operator Mode itself stayed read-only.
- `write_core_state`: state of the patch/apply/restore core.
- `confidence`: `low | medium | high`, based on source completeness and integrity results.

## 7. Example Compact Output

```text
AYEX-IA Operator Mode v0
Status: stable
Phase: patch_core_closed
Confidence: high

Recent:
- Patch apply/backup/restore/integrity v0 closed core is documented.
- Latest restore-aware integrity check reports no issues.
- Recovery state is understood as intentional restore, not target drift.

Safety:
- Operator mode is read-only.
- No approvals, patch apply, or restore execution performed.

Open risks:
- /action restore is intentionally unsupported.
- File write, approval mark-used, and event append are not one transaction.
- Multi-file patching is intentionally unsupported.

Next recommended actions:
- Implement read-only operator CLI skeleton.
- Add patch-core state integration.
- Add git/docs checkpoint summarization.
```

## 8. Example JSON Output

```json
{
  "operator_mode_version": "v0",
  "generated_at": "2026-05-03T12:00:00Z",
  "project_status": "stable",
  "current_phase": "patch_core_closed",
  "confidence": "high",
  "recent_activity": [
    {
      "type": "checkpoint",
      "summary": "Patch/apply/backup/restore/integrity v0 closed core completed."
    }
  ],
  "completed_milestones": [
    "patch_proposal_create_v0",
    "patch_approval_binding_v0",
    "patch_apply_v0",
    "patch_restore_cli_v0",
    "restore_aware_integrity_checker"
  ],
  "open_risks": [
    "write_and_event_append_not_transactional",
    "multi_file_patches_unsupported",
    "operator_ui_missing"
  ],
  "next_recommended_actions": [
    "implement_operator_status_cli_skeleton",
    "integrate_patch_core_state",
    "summarize_git_and_checkpoint_docs"
  ],
  "blocked_items": [
    "write_capable_operator_mode",
    "automatic_restore",
    "hidden_patch_apply"
  ],
  "safety_state": {
    "read_only": true,
    "hidden_writes": false,
    "approval_creation": false,
    "patch_apply": false,
    "restore_execution": false
  },
  "write_core_state": {
    "patch_proposal": "available",
    "patch_approval_binding": "available",
    "patch_apply": "controlled",
    "backup": "available",
    "restore": "cli_only",
    "integrity": "restore_aware"
  },
  "facts": [
    "Restore-aware integrity checker reports restored target state correctly."
  ],
  "recommendations": [
    "Keep Operator Mode read-only until CLI output stabilizes."
  ]
}
```

## 9. Risk Model

Operator status should derive `project_status` conservatively:

Stable:
- Integrity checker passes.
- No manual-review events.
- No unhandled failed writes.
- Recent checkpoints are consistent.
- Read-only operator sources are available.

Warning:
- Missing optional sources.
- Corrupt but skipped JSONL lines.
- Pending approvals older than expected.
- Known risks with clear mitigation.
- Restore/apply history is present but viewer correlation is incomplete.

Critical:
- Integrity checker reports critical issues.
- Manual-review apply or recovery event exists.
- Backup manifest or backup file is missing for an applied event.
- Current target drift is unexplained.
- Recovery event indicates original apply event mutation.

Facts and recommendations must remain separate:
- Facts are directly observed from logs, docs, git, or checker output.
- Recommendations are inferred next actions and must be labeled as such.

## 10. Future Path To Write-Capable Operator Mode

Write-capable Operator Mode should not be introduced in v0.

Future path:
1. Stabilize read-only CLI output.
2. Add test coverage for missing/corrupt source handling.
3. Add read-only API route.
4. Add frontend operator panel.
5. Add explicit operator action planning, still proposal-only.
6. Consider write-capable actions only after:
   - approvals are bound to exact operation contracts,
   - all writes have dry-run planning,
   - every write has artifact verification,
   - every write has audit/result reporting,
   - recovery path exists and is tested,
   - UI makes pending risk visible.

## 11. Implementation Phases

Recommended split:
- Operator 0A: docs-only design.
- Operator 0B: read-only CLI skeleton.
- Operator 0C: integrate patch/apply/recovery/integrity state.
- Operator 0D: git/docs/checkpoint summarizer.
- Operator 0E: API route read-only status endpoint.
- Operator 0F: frontend operator panel.

## 12. Acceptance Criteria

Operator 0B should be accepted only if:
- `scripts/operator_status.py` exists.
- Default output is compact and terminal-friendly.
- `--json` returns the agreed schema.
- Missing optional sources do not crash.
- No writes occur.
- No secrets, raw file dumps, payloads, diffs, or absolute paths are printed.
- Tests prove read-only behavior using temp fixtures.

Operator 0C should be accepted only if:
- Patch apply events are summarized.
- Recovery events are summarized.
- Backup manifest count and health are summarized.
- Restore-aware integrity checker output is integrated.
- Manual-review states become warnings or critical status.
- Clean restored state is shown as stable, not drift.

Operator 0D should be accepted only if:
- Recent checkpoints can be summarized.
- Git status can be summarized without noisy full diff output.
- Facts and recommendations are separated.

## 13. Test Plan For Later Implementation

Tests for Operator 0B:
- Missing all optional files returns `project_status=warning` or `stable` with lower confidence.
- JSON output contains required top-level fields.
- Compact output excludes raw JSON dumps.
- No writes occur.
- Secret-like file paths are not read.
- Absolute paths are not exposed.

Tests for Operator 0C:
- Clean patch core returns `project_status=stable`.
- Integrity critical issue returns `project_status=critical`.
- Manual-review recovery event returns `project_status=critical`.
- Restored target with valid recovery event remains stable.
- Corrupt JSONL lines are counted and reduce confidence.

Tests for Operator 0D:
- Recent checkpoint docs are detected.
- Milestones are inferred from known checkpoint filenames.
- Git dirty state is summarized without full diff.
- Recommendations are labeled separately from facts.

## 14. Migration Path From Patch Closed Core

Current closed core should become the first Operator Mode domain:

```text
patch_core_closed -> operator_read_only_status -> operator_panel -> later operator_actions
```

Initial operator output should treat the patch core as the canonical safety example:
- It has proposal-first writes.
- It has approval binding.
- It has preflight validation.
- It has backups.
- It has event logs.
- It has recovery.
- It has restore-aware integrity.

Operator Mode v0 should reuse those lessons before adding any new write-capable behavior.
