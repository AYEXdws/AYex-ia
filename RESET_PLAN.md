# RESET PLAN

## Phase 0

- freeze boundaries dokumante et
- kanonik runtime'i `backend/src`, `frontend/src`, `esp32-client` olarak sabitle
- `src/ayex_core`, `src/ayex_api`, `backend/src/routes/web.py`, frontend public/feed residue, `arduino/*`, `automation/n8n` alanlarini legacy/frozen olarak isaretle
- behavior refactor yapma
- dosya silme veya runtime degisikligi yapma
- test gate wording korunur: `pytest backend/tests -q`

## Phase 1

- entrypoint stabilization
- secret scrubbing
- `src/ayex_api/server.py` compatibility wrapper olarak kalir
- kanonik app entrypoint `backend.src.index:app` yonune tasinir
- `esp32-client` icindeki hardcoded secret/config degerleri ortam veya local config modeline tasinir
- behavior refactor yapma
- test gate wording korunur: `pytest backend/tests -q`

## Phase 2

- decision engine
- project execution loop
- operator surface

## Phase 3

- permissioned action layer
- audit log
- approval and scope model

## Phase 4

- self-observability
- self-analysis
- extension architecture
