# AYEX-IA V1 Hardening — Release Truth — 2026-07-14

## Verdict

AYEX-IA, v0.3-v0.8 entegrasyonundan sonra yerel bir Günlük Operator sürüm adayıdır. Canonical state, kontrollü memory, approval-bound düşük riskli action ve bounded repo intelligence omurgaları vardır. Sistem henüz yayınlanmış, genel amaçlı otonom veya kendi kodunu uygulayabilen bir işletim sistemi değildir.

## Integrated Truth

### Canonical operator and project state

- `GET /operator/snapshot`, frontend ve cockpit-aware chat için tek normalize operator packet'idir.
- `ProjectState`; amaç, faz, odak, açık döngüler, kararlar, riskler ve sonraki aksiyonları canonical SQLite state olarak taşır.
- Project state değişiklikleri önce proposal olur; chat doğrudan canonical state'i sessizce değiştirmez.
- Compatibility operator endpointleri korunur ancak snapshot'tan farklı bir ürün gerçeği üretmemelidir.

### Chat quality and transport

- Intent/routing; smalltalk, personal, project/operator ve action gibi davranışları ayırır.
- Context precedence: current message, recent session, active project, approved memory, profile ve yalnızca gerektiğinde repo/intel metadata.
- Eski konuşma benzerliği canonical project state veya approved memory'nin önüne geçemez.
- `POST /chat/stream`, status/heartbeat ve buffered NDJSON delta event'leri verir.
- Bu akış provider-native token streaming değildir; model cevabı üretildikten sonra transport parçalarına ayrılır.

### Memory lifecycle

- Candidate review, approve/reject, explicit apply, audit ve undo vardır.
- Duplicate ve sensitive-looking content kontrolleri apply sınırında çalışır.
- JSONL review queue ile SQLite canonical memory tek transaction değildir.
- Stable operation/audit kimlikleri, atomic queue updates ve reconciliation status; kısmi hatayı görünür ve retry edilebilir tutar.
- Reconciliation tamamlanmadığında sistem başarılı mutation varmış gibi davranmaz.

### Safe actions

- V1 action kapsamı yalnızca `document.create` operasyonudur.
- Persisted proposal, exact user/session/payload/target binding, signed single-use approval ve ayrı execution adımı gerekir.
- Execution ve undo stable operation kimliği, audit ve reconciliation state'i taşır.
- Undo, dosya hash'i değişmişse fail-closed davranır.
- Legacy generic filesystem write, istemci `approved=true` gönderse bile güvenilir execution yolu değildir.

### Repo Intelligence

- Observation açık kullanıcı isteğiyle, read-only ve on-demand çalışır; login sırasında repo taranmaz.
- Scanner excluded tree pruning, kök sınırı, symlink rejection ve bounded read uygular.
- Max file, per-file byte, total byte ve time budget bulunur.
- Sonuçlar `partial`, `partial_reasons`, `scan_budget`, `freshness_status`, `freshness_reason` ve `repo_fingerprint_v2` ile güven seviyesini açıklar.
- Change proposal öncesi ve sonrası fingerprint güncelliği doğrulanır.
- Stale, partial veya doğrulanamayan observation üzerinden proposal üretimi fail-closed olur.
- Model-assisted Reader/Architect isteğe bağlıdır; deterministic bounded metadata varsayılan ve fallback yoldur.
- Repo self-improvement proposal-only'dir; raw code, diff, patch, apply, commit veya push üretmez.

## Public V1 Interfaces

- `GET /operator/snapshot`
- `GET /projects/{id}/state`
- `POST /projects/{id}/state-proposals`
- `POST /chat`
- `POST /chat/stream`
- memory review approve/reject/apply ve memory undo endpointleri
- low-risk action proposal/approve/execute/undo endpointleri
- `POST /self/observations`
- `GET /self/observations/latest`
- `POST /self/change-proposals`

Bu yüzeyler bearer koruması altında çalışır. Mutation endpointlerinin varlığı otomatik yetki anlamına gelmez; lifecycle ve approval kontrolleri ayrıca uygulanır.

## Explicitly Excluded Autonomy

- provider-native model token streaming
- genel amaçlı filesystem veya shell execution
- `document.create` dışındaki write-capable action türleri
- otomatik memory apply
- otomatik project state mutation
- patch generation veya patch apply
- otomatik commit, push, deployment veya history rewrite
- background repo scanning
- agent swarm ve onaysız self-development

## Release Gate

`scripts/verify_v1_local.sh` şu güvenli yerel kontrolleri çalıştırır:

1. Python source compile
2. backend test suite
3. frontend dependency-free test suite
4. frontend production build
5. `.env*` dışındaki çalışma ağacı için `git diff --check`

`scripts/verify_v1_local.sh --check`, testleri çalıştırmadan interpreter, dependency ve sandbox önkoşullarını doğrular.

Script AYEX runtime yollarını geçici bir dizine yönlendirir ve credential değişkenlerini kaldırır. macOS `sandbox-exec`, gerçek repo `.env*`/`.ayex` okumalarını ve tüm network erişimini işletim sistemi seviyesinde reddeder; sandbox yoksa gate fail-closed durur. Bu nedenle whitespace kontrolü `.env*` pathspec'lerini bilinçli olarak hariç tutar; secret/env hygiene ayrı güvenlik kapısıdır. Script model çağrısı, stage, commit veya push yapmaz.

Bu gate browser veya owner acceptance yerine geçmez. Release öncesinde ayrıca login, session restore, active project, chat, memory recovery, action recovery, Repo Intelligence ve desktop/mobile layout gerçek runtime üzerinde doğrulanmalıdır.

## Verification State

2026-07-14 tarihinde `scripts/verify_v1_local.sh`, entegre çalışma ağacı üzerinde tek release snapshot'ı olarak başarılı çalıştı:

- Python compile: başarılı.
- Tam backend suite: 766 passed; 367 mevcut `datetime.utcnow()` deprecation uyarısı.
- Frontend suite: 39 passed.
- Production build: başarılı; ana paket 464.88 kB, ayrı workspace paketi 44.10 kB ve 500 kB chunk uyarısı yok.
- `.env*` dışındaki scoped `git diff --check`: temiz.
- Gate boyunca gerçek repo `.env*`/`.ayex` okuması ve network erişimi sandbox tarafından kapalıydı.

Canlı browser smoke; mevcut giriş oturumu, geçmiş session görünürlüğü, chat composer, ana merkez, proje, hafıza, aksiyon ve sistem görünümleri için tamamlandı. Lazy workspace entegrasyonunda bulunan eksik icon import'u smoke sırasında düzeltildi ve sonrasında yeni console error/warn oluşmadı. Mobil yerleşim 390x844, 320x568 ve 390x430 boyutlarında kontrol edildi. Gerçek memory/action mutation owner acceptance kapsamında ayrıca ve bilinçli uygulanmalıdır.

## Remaining Risks

1. JSONL compatibility state ve SQLite canonical state fiziksel olarak tek transaction değildir.
2. Chat NDJSON transport gerçek provider first-token streaming sağlamaz.
3. Repo sanitization güçlü bir bounded allowlist savunmasıdır; tam DLP değildir.
4. Repo fingerprint bilinçli olarak muhafazakârdır; yalnızca metadata değişimi observation'ı stale yapabilir.
5. Proposal son freshness kontrolü ile DB kaydı arasında küçük bir yarış aralığı vardır; proposal patch uygulamadığı için etki proposal metadata ile sınırlıdır.
6. `O_NOFOLLOW` bulunmayan platformlarda lstat kontrolüne düşülür; ana hedef macOS bu primitive'i destekler.
7. Action ve memory cross-store recovery için operator görünürlüğü vardır ancak gerçek hata senaryolarında owner acceptance gereklidir.
8. Ana frontend paketi 464.88 kB ile uyarı sınırının altındadır; chat markdown ve motion bağımlılıkları gelecekte ayrı performans adayıdır.
9. Gerçek credential, secret history ve remote paylaşım durumu bu gate'in kapsamı dışındadır; release/push öncesi ayrı güvenlik kararı gerekir.
10. Runtime provider latency ve cevap kalitesi gerçek model konfigürasyonuna bağlıdır.

## Release Decision

Commit/push için teknik ön koşul: tüm ajan değişikliklerinin entegrasyonu, temiz bir HEAD üzerinde local release gate, desktop/mobile browser smoke, owner acceptance ve secret/history kararının tamamlanmasıdır.

AYEX-IA v1 şu anda kontrollü state ve proposal sınırları olan bir local operator candidate'tır; henüz otonom self-editing veya genel amaçlı execution sistemi değildir.
