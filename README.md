# AYEX-IA

AYEX-IA, Ahmet Cemal Kurulay için geliştirilen local-first kişisel IA işletim sistemidir. Chat, ürünün kendisi değil; proje durumu, hafıza, güvenli aksiyon ve repo farkındalığına erişen komut yüzeyidir.

Repo, Günlük Operator v1 için **yerel sürüm adayıdır**. Bu ifade yayınlandığı, push edildiği veya tam otonom olduğu anlamına gelmez.

## Durum

Ürün yönü:
- public intel ürünü değil
- n8n feed merkezi değil
- dashboard-first ürün değil
- Ahmet için kişisel bilişsel ve operasyonel çekirdek

Başarı ölçütü uzun cevap değil; Ahmet'in projeleri, kararları ve günlük odağı için güvenilir netlik üretmektir.

## Current Runtime

- FastAPI entrypoint: `backend/src/index.py`
- React operator surface: `frontend/src`
- Canonical operator truth: `GET /operator/snapshot`
- State store: SQLite through `backend/src/memory/sqlite_state.py`
- Primary interaction surfaces: `/chat` and `/action`
- Self-observation: sınırlandırılmış, güncelliği doğrulanan read-only repo metadata ve proposal-only yönlendirme

Current release line: `v1.0 local operator candidate + v1.1A chat stabilization`.

Canonical planning truth:
- current reality and immediate priorities: `PROJECT_STATE.md`
- architectural and release boundaries: `ARCHITECTURE.md`
- macro product phases: `PHASES.md`
- active execution order: `IMPLEMENTATION_PLAN.md`

## V1 Capability Map

- Operator truth: `GET /operator/snapshot`
- Canonical project state: `GET /projects/{id}/state`
- Reviewed project updates: proposal create/list plus explicit version-bound apply/reject; chat never applies state silently
- Normal ve buffered NDJSON chat: `POST /chat`, `POST /chat/stream`
- Chat v1.1A: canonical intent reuse, mode-scoped project context, natural default response style, failover validation, reload/view-safe drafts and idempotent transport retry
- Reviewed memory lifecycle: approve, reject, apply, audit, configured queue consistency, reconciliation ve undo
- Approval-bound düşük riskli action: yalnızca `document.create` için proposal, exact approval, execute, reload-safe recovery, reconciliation ve undo
- Repo Intelligence: dosya/byte/süre bütçeli gözlem, freshness/fingerprint doğrulaması ve proposal-only mimari yön

Chat context precedence is fixed: current message, recent session, active project, approved memory, profile, then optional repo/intel metadata. Project state and approved memory are canonical; old conversation similarity cannot override them.

Repo observation istek üzerine çalışır. Normal login repoyu taramaz. Model-assisted Reader/Architect reasoning `use_model=true` ile açıkça istenir; varsayılan ve hata dönüşü deterministik, sınırlandırılmış metadata yoludur. Stale, partial veya doğrulanamayan bir observation üzerinden change proposal üretilmez.

## Bu Repo Şimdi Ne İçeriyor

Kalan kanonik alanlar:
- `backend/src`
- `frontend/src`
- `esp32-client`

## Migration Boundary

Kanonik runtime alanları:
- `backend/src`
- `frontend/src`
- `esp32-client`

Asagidaki alanlar legacy/frozen kabul edilir; acikca migrate edilmeden yeni davranis, yeni sorumluluk veya refactor eklenmez:
- `src/ayex_core`
- `src/ayex_api` compatibility wrapper olarak kalir
- `backend/src/routes/web.py`
- `frontend/src/components/HeroSection.jsx` içindeki eski public/feed davranışları
- `arduino/*`
- `automation/n8n`

Aktif v1 odağı:
- kimlik
- hafiza
- karar
- operator akisi
- action sistemi
- canonical project state
- güvenli memory lifecycle
- approval-bound action sistemi
- repo intelligence

## Simdilik Ne Yok

Bu reset sonrasinda cekirdek disi sayilan alanlar:
- n8n workflow katmani
- public feed sitesi
- public intel endpointleri
- feed-first urun anlatisi

## V1 Sırası

1. Truth Baseline ve tek operator snapshot
2. Project State v1
3. Chat Quality v1
4. Memory approve/apply/audit/undo
5. Safe Actions v1
6. Repo Reader ve Architect proposal katmanı
7. v1 hardening

v0.3-v0.8 uygulama dilimleri ve v1 hardening local integration branch üzerinde bulunuyor. İzole local release gate geçmiştir; owner acceptance, secret/history kararı ve push ayrı kararlardır.

## Safety Boundary

- Memory writes reviewed state, explicit apply confirmation, audit, reconciliation ve undo ister.
- Project State writes önce proposal olur; apply açık onay, canonical version eşleşmesi, sensitive/private-reference revalidation ve audit ister.
- Düşük riskli belge oluşturma persisted proposal, session-bound signed approval ve ayrı execute confirmation ister; retry/undo aynı kullanıcı ve oturum bağını yeniden doğrular.
- The legacy generic filesystem write path is fail-closed.
- Repo Intelligence traversal sırasında sensitive/generated ağaçları budar, symlink ve kök dışı yolları reddeder; `.env*`, `.ayex`, raw file content, private payload veya diff döndürmez.
- Self-change output is proposal-only; patch apply, commit and push are not exposed.

## Known Limits

- `/chat/stream` status/heartbeat ve buffered NDJSON parçaları üretir; provider-native token streaming değildir.
- JSONL compatibility kayıtları ile SQLite canonical state tek fiziksel transaction değildir; memory/action reconciliation durumları bu sınırı görünür ve recoverable tutar. Memory karar kaydı ile review audit dosyası da tek fiziksel transaction değildir.
- Repo sanitization is deterministic allowlist/regex defense, not a complete DLP product.
- Model-assisted repo reasoning is explicit and optional; runtime provider quality and timeout behavior depend on configured models.
- Repo observation bütçe nedeniyle bilinçli olarak `partial` olabilir; eski fingerprint kullanan kayıtlar stale kabul edilir.
- Action execution genel amaçlı değildir; v1 yalnızca `document.create` operasyonunu destekler. Recovery kimliği public listede yalnız güvenli execution metadata olarak görünür; payload, path ve approval verisi dönmez.
- Project State apply, hash doğrulamalı önceki-state snapshot'ı ile geri alınabilir; undo yalnız exact applied version hâlâ canonical ise çalışır.
- Physical, goals/routines, sync/backup and public publishing expansion remain post-v1 work.

## Yerel Release Gate

Gerçek `.env` ve `.ayex` verisine dokunmadan compile, test, build ve whitespace gate çalıştırmak için:

```bash
./scripts/verify_v1_local.sh --check
./scripts/verify_v1_local.sh
```

Script macOS sandbox altında gerçek repo `.env*`/`.ayex` okumalarını ve network erişimini reddeder; model çağrısı, stage, commit veya push yapmaz. Browser acceptance ve gerçek kullanıcı verisiyle owner acceptance bu scriptin dışında, ayrı ve bilinçli adımlardır.

Üç ajanlı geliştirmede State & Trust, Cognition ve Product alanları ayrı worktree/branch sahiplikleriyle yürütülür. Hiçbir ajan kullanıcı onayı olmadan kalıcı memory, patch apply, commit push veya dış sistem mutation'ı yapmaz.

## Kural

Yeni is eklemeden once soru su:

`Bu degisiklik AYEX-IA'yi Ahmet icin daha guclu bir personal cognitive OS yapiyor mu?`

Eger cevap net degilse degisiklik yapilmamali.
