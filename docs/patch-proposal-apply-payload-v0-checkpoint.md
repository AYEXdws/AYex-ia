# Patch Proposal Apply Payload v0 Checkpoint

Current state:
- Patch Proposal Apply Payload v0 is implemented.
- New patch proposals include deterministic apply material.
- No patch apply path exists.
- No target file writes are performed by `/action`.
- `/chat` behavior was unchanged.

Behavior:
- New proposals include `apply_payload`.
- `apply_payload` stores expected after-content as UTF-8 base64.
- `apply_payload_sha256` is computed over canonical apply payload fields.
- `patch.patch_sha256` remains the review patch hash.
- Patch approval binding includes `apply_payload_sha256`.
- Old proposals without `apply_payload` remain viewable but are not apply-ready.
- `/action` patch approval creation rejects proposals missing valid apply payload.

Proposal apply payload shape:
- `apply_payload_version=v0`
- `type=full_file_after_content_b64`
- `encoding=utf-8`
- `target_path`
- `base_sha256`
- `after_sha256_expected`
- `after_content_b64`
- `after_size_bytes`
- `apply_payload_sha256`

Viewer behavior:
- Patch Proposal Viewer/List shows `apply_ready`.
- Viewer summarizes payload type, after size, and `apply_payload_sha256`.
- Viewer does not print full after-content.

Live smoke verification:
- Created new apply-ready proposal from `tmp_patch_test/sample.txt`.
- Base content: `hello old`
- Operation: find `old` -> `new`
- `patch_id=patch_90d5125dca2f41edaa7d942717726251`
- `proposal_path=.ayex/patch_proposals/patch_90d5125dca2f41edaa7d942717726251.json`
- `base_sha256=97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8`
- `after_sha256_expected=02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38`
- `patch_sha256=f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af`
- `apply_payload_sha256=fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35`

Placeholder negative smoke:
- Using `YENI_PATCH_ID` returned `patch_id_missing_or_malformed`.
- `approval_created=false`
- `proposal_loaded=false`
- `patch_binding_validated=false`

Successful `/action` patch approval creation smoke:
- Request: `patch patch_90d5125dca2f41edaa7d942717726251 için apply approval oluştur`
- `status=ok`
- `source=patch_approval`
- `approval_id=appr_1eba530b591245c7a41b2bb8c008947d`
- `approval_created=true`
- `proposal_loaded=true`
- `patch_binding_validated=true`
- `patch_apply_executed=false`
- `approval_patch_id=patch_90d5125dca2f41edaa7d942717726251`
- `approval_patch_sha256=f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af`
- `approval_apply_payload_sha256=fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35`
- Target: `tmp_patch_test/sample.txt`

Confirmation:
- No patch was applied.
- Target write was not performed by `/action`.
- Approval is pending and patch-bound.
- Apply payload binding is present in `raw.patch_binding`.

Verification:
- `py_compile` passed.
- Focused pytest passed: `70 passed, 94 warnings`.

Remaining risks:
- Existing old proposal files are not silently migrated.
- Old proposals need explicit regeneration or future backfill before apply can use them.
- Patch apply is still closed.
- Backup/recovery and post-apply artifact verification are still future phases.

Next phase candidate:
- Patch Apply v0 design.
