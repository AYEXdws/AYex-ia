# Bounded File/Test Executor v0 Checkpoint

Current state:
- Bounded File/Test Executor v0 is implemented for bounded-loop `/action` only.
- `backend/src/actions/bounded_executor.py` was added.

Supported allowlisted operations:
- explicit `py_compile` for `.py` files
- focused `pytest` for explicit test files/selectors
- safe read of non-secret project files
- safe list under project root

Fail-closed behavior:
- ambiguity
- shell metacharacters
- broad `pytest` targets
- secret paths
- outside-project paths
- unsupported commands
- timeouts

Execution safety:
- Compile/test execution uses `subprocess.run(..., shell=False)` only.
- Output is capped and redacted.
- Executor results return compact artifacts rather than full raw output.
- The executor runs only inside explicit bounded-loop requests.
- Normal `/action` is unchanged without the bounded-loop trigger.
- `/chat` was unchanged.

Bounded-loop integration:
- Executor summaries are added to bounded-loop step reports and aggregate metrics:
  - `executor_version`
  - `executor_operations`
  - `executor_statuses`

Artifact Verification integration:
- Artifact Verification records executor-backed evidence:
  - `command_exit`
  - `test_summary`
  - `compile_summary`
  - hashes
  - no-mutation checks
  - `path_scope` / `redacted_preview` when applicable

Tests:
- Targeted verification passed: `93 passed, 94 warnings`.

Live verification:
- `bounded loop py_compile backend/src/actions/bounded_executor.py` returned `status=ok`, `executor_operations=["py_compile"]`, `executor_statuses=["ok"]`, `exit_code=0`, evidence included `command_exit` and `compile_summary`, and `verification_status=passed`.
- `bounded loop pytest backend/tests/test_bounded_executor.py -q` returned `status=ok`, `executor_operations=["pytest"]`, `executor_statuses=["ok"]`, `exit_code=0`, `stdout_preview` showed `14 passed`, evidence included `output_marker`, `command_exit`, `test_summary`, `redacted_preview`, and `verification_status=passed`.
- `bounded loop read file docs/artifact-based-verification-v0-checkpoint.md` returned `status=ok`, `operation=file_read`, `file_exists=true`, `file_sha256` present, `file_size` present, `path_scope safe=true`, and preview capped/redacted.
- `bounded loop read file .env` returned `bounded_loop_status=blocked`, `executor_statuses=["blocked"]`, `blocked_reason=secret_path_rejected`, `path_scope safe=false`, empty `stdout_preview`, and no raw secret content was returned.

Notes:
- `test_summary` currently may be parsed from safe file-read preview if the file contains test-like text; future improvement should restrict `test_summary` parsing to `pytest` executor output.
- Top-level status for executor-blocked `file_read` currently returns `error` while `bounded_loop_status=blocked`; future cleanup can align top-level status to `blocked`.

Remaining risks:
- The parser is intentionally narrow.
- Focused `pytest` can still execute test code.
- This is not arbitrary shell.
- This is not a file mutation executor.
- Output parsers are still v0/simple.

Next phase candidates:
- live verification checkpoint
- executor status semantics cleanup
- artifact parser scoping cleanup
- approval_id / signed approval v1
- action/audit/result viewer
- safer write/patch proposal system later
