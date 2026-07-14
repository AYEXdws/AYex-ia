# AYEX-IA v1 Multi-Agent Roadmap — 2026-07-14

## Product Goal

AYEX-IA v1 is a local-first daily operator for Ahmet. It must restore sessions, know the active project's current state, produce one trusted daily focus, keep reviewed memory safely, and execute only bounded actions with explicit approval.

## Ownership

- State & Trust Lead: contracts, SQLite, migrations, operator snapshot, memory apply, action gates and integration.
- Cognition Agent: chat, context precedence, model routing, memory relevance, repo reader and architect proposals.
- Product Agent: frontend API client, daily operator UI, browser verification and user-facing docs.

Agents use separate worktrees. Shared contracts are changed only by State & Trust. No agent pushes or performs unapproved mutation.

## Release Line

1. v0.3 Truth Baseline
2. v0.4 Project State v1
3. v0.5 Chat Quality v1
4. v0.6 Memory v1
5. v0.7 Safe Actions v1
6. v0.8 Repo Intelligence
7. v1.0 Hardening

## Release Gate

Every integrated release requires backend full suite, frontend production build, desktop/mobile browser smoke, privacy checks, `git diff --check`, and an explicit handoff record. Existing compatibility endpoints remain until v1; self-coding remains read-only observation and proposal-only during the first 90 days.
