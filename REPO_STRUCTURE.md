# AYEX-IA - REPO STRUCTURE

Last Updated: 2026-04-12

## 1. Canonical Runtime

Yeni cekirdek:
- `backend/src`
- `frontend/src`
- `esp32-client`

Gecis / legacy:
- `src/ayex_core` - frozen legacy core; acik migrate karari olmadan degismez
- `src/ayex_api` - compatibility wrapper only; yeni runtime sorumlulugu almaz

Frozen public/feed residue:
- `backend/src/routes/web.py`
- `frontend/src/components/HeroSection.jsx`
- `frontend/src/styles/index.css` icindeki public/feed stilleri
- `arduino/*`
- `automation/n8n`

Phase 0/1 migration rule:
- yalnizca freeze boundaries, entrypoint stabilization ve secret scrubbing
- behavior refactor yok
- davranis korunur; test gate: `pytest backend/tests -q`

## 2. Active Product Axes

### Cognitive Core

Primary folders:
- `backend/src`
- `.ayex`

Responsibilities:
- kimlik
- hafiza
- karar
- operator akisi
- action orchestration

### Interface Axis

Primary folders:
- `frontend/src`

Responsibilities:
- IA ile etkilesim
- durum, oturum, karar, hafiza gorunumleri

### Physical Axis

Primary folders:
- `esp32-client`

Responsibilities:
- cihaz tarafli ses ve fiziksel uzanti

Not:
- `arduino/*` legacy hardware reference olarak frozen kalir.

## 3. Removed From Core Direction

Artik cekirdek yon sayilmayan alanlar:
- `automation/n8n`
- public feed urunu
- public intel yayin mimarisi

## 4. Folder Rules

### `backend/src`

Ana product core burada buyur.

### `frontend/src`

Tek ana yuzey:
- IA workspace

### `esp32-client`

Fiziksel uzanti olarak korunur, ama urun tezini tanimlamaz.

### `automation/`

Bu alan artik aktif urun stratejisinin parcasi degildir.
Yeniden kullanilacaksa sifirdan ele alinmalidir.
`automation/n8n` frozen sayilir; Phase 0/1 kapsaminda davranis degistirilmez.

## 5. Product-Critical Paths

- `backend/src/index.py`
- `backend/src/routes/chat.py`
- `backend/src/routes/action.py`
- `backend/src/routes/intel.py`
- `backend/src/services/container.py`
- `backend/src/services/model_service.py`
- `backend/src/services/query_context.py`
- `backend/src/services/market_decision.py`
- `backend/src/services/chat_store.py`
- `backend/src/services/long_memory.py`
- `frontend/src/App.jsx`
- `frontend/src/pages/SystemPage.jsx`
- `frontend/src/components/ChatPanel.jsx`
- `frontend/src/components/StatusPanel.jsx`

## 6. Structural Goal

Bu repo artik:
- bir public intel urunu degil
- Ahmet icin personal cognitive OS cekirdegi olma hazirligindadir
