# AYEX-IA

AYEX-IA, sadece Ahmet Cemal Kurulay icin var olan kisisel bir yapay zeka isletim sistemi olarak yeniden konumlaniyor.

Bu repo aktif urun genislemesinde degil, `reset / rebuild preparation` asamasinda.

## Durum

Bu repo icin yeni yon:
- public intel urunu degil
- n8n feed merkezi degil
- dashboard-first urun degil
- Ahmet icin personal cognitive core

Bu nedenle eski n8n/public-intel yonu bu repodan cikarilmaya baslandi.

## Bu Repo Simdi Ne Iceriyor

Kalan kanonik alanlar:
- `backend/src`
- `frontend/src`
- `esp32-client`

## Migration Boundary

Phase 0/1 icin kanonik runtime yalnizca su alanlardir:
- `backend/src`
- `frontend/src`
- `esp32-client`

Asagidaki alanlar legacy/frozen kabul edilir; acikca migrate edilmeden yeni davranis, yeni sorumluluk veya refactor eklenmez:
- `src/ayex_core`
- `src/ayex_api` compatibility wrapper olarak kalir
- `backend/src/routes/web.py`
- `frontend/src/components/HeroSection.jsx` ve public/feed stilleri
- `arduino/*`
- `automation/n8n`

Phase 0/1 kapsami sadece freeze boundary, entrypoint stabilization ve secret scrubbing isleridir. Bu fazlarda behavior refactor yapilmaz.

Odak:
- kimlik
- hafiza
- karar
- operator akisi
- action sistemi
- proje yurutme zemini

## Simdilik Ne Yok

Bu reset sonrasinda cekirdek disi sayilan alanlar:
- n8n workflow katmani
- public feed sitesi
- public intel endpointleri
- feed-first urun anlatisi

## Yaklasim

Yeniden kurulum su sirayla ilerleyecek:
1. urun tezini netlestirme
2. personal cognitive core
3. memory ve project layer
4. permissioned action layer
5. self-observability
6. extension/plugin zemini

## Kural

Yeni is eklemeden once soru su:

`Bu degisiklik AYEX-IA'yi Ahmet icin daha guclu bir personal cognitive OS yapiyor mu?`

Eger cevap net degilse degisiklik yapilmamali.
