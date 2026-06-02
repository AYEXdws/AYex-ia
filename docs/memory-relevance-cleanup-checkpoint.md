# Memory Relevance v0.1 + Local Memory Cleanup Checkpoint

Current stable `/chat` behavior:
- `/chat` is intel-free in the current product mode.
- `/chat` does not use external intel, live inventory, proactive brief, or event-driven routing.
- Message Understanding v0 classifies memory relevance verification prompts as `mode=project_work`.

Message Understanding v0:
- Project and technical verification prompts around memory relevance are classified as project work.
- The live verification prompt below resolves to `domain=project`, `intent=next_step`, `mode=project_work`.
- These prompts no longer fall back to generic chat or market/edge framing.

Memory Relevance v0.1:
- Project context, profile context, and recalled memory are kept in separate sections.
- For `project_work`, project context is prioritized before recalled memory.
- Recalled memory remains passive and does not infer personality or fabricate missing facts.

Base model instructions:
- Default/base model instructions were cleaned of old hardcoded external-source behavior.
- `/chat` should not assume live external data access.
- External sources should not be mentioned unless they appear in provided tool evidence or the user explicitly asks for them.

Local stale memory cleanup:
- Stale local memory records containing old external-source examples were backed up and quarantined.
- Active `.ayex` chat, memory, and state paths no longer contain old external-source contamination such as `CoinGecko`, `BBC`, `The Hacker News`, or `Bitcoin rises`.
- Cleanup backups are under `.ayex/cleanup_backups/`.
- Quarantined bad chat session files are under `.ayex/quarantine_bad_memory/`.

Live verification:
- Input: `Memory relevance fazını doğrulamak için kontrol listesi çıkar. Madde madde ve teknik olsun.`
- Classification: `domain=project`, `intent=next_step`, `mode=project_work`.
- Result: produced a project-work checklist without `CoinGecko`, `BBC`, `The Hacker News`, or `Bitcoin` leakage.

Remaining risks:
- `.ayex/intel_events.json` still contains old examples, but `/chat` does not use it in intel-free mode.
- Future stale memories may need a sanitizer or relevance filter before they reach model context.

Current next actions:
- standardize project-state updates
- improve project-state answer specificity
- later design Memory Relevance v0.2 ranking and filtering
