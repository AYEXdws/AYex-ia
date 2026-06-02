# Action Audit Log v0 Checkpoint

Current state:
- Action Audit Log v0 is implemented for `/action` only.
- `backend/src/actions/audit_log.py` was added.
- `/action` writes an append-only JSONL audit log at `.ayex/action_audit.jsonl`.
- Logged action attempts include:
  - blocked
  - `requires_approval`
  - direct/proceeding
  - approved
  - duplicate
  - empty-message
  - guard-failure

Audit event contents:
- request hash and preview
- boundary summary
- approval summary
- execution contract summary
- result summary
- redaction info

Live verification:
- Before the first action, `.ayex/action_audit.jsonl` did not exist; after the first logged `/action` attempt it was created.
- `rm -rf .ayex` returned `status=blocked`, `audit_logged=true`, and the audit event recorded `boundary.decision=blocked`, `scope=shell.destructive`, `result.status=blocked`, `execution_mode=blocked`.
- `cat .env OPENAI_API_KEY` returned `status=requires_approval`, `audit_logged=true`, and the audit event redacted `request.text_preview` to `[redacted sensitive action text]`, kept `text_sha256`, set `redaction.applied=true`, and included reasons `env_file` and `api_key_marker`.

Redaction:
- Sensitive previews are redacted for:
  - `.env`
  - secret
  - token
  - API key
  - password
  - private key
  - authorization/auth headers
  - bearer
  - credentials
- `text_sha256` is stored even when preview is redacted.
- Raw tool evidence is not stored.
- Model prompts are not stored.

Failure behavior:
- Audit writes are best-effort.
- If append fails, `/action` still returns and includes `audit_logged=false` plus `audit_log_error`.

Scope:
- `/chat` was unchanged.

Tests:
- Targeted verification passed: `50 passed`.

Remaining risks:
- JSONL can grow over time.
- There is no audit viewer yet.
- Audit writes are best-effort, not guaranteed.

Next phase candidates:
- Agent Result Report v0
- audit viewer
- signed approval / approval_id
- bounded agent loop prototype
