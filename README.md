# AYEX-IA

AYEX-IA, Ahmet için geliştirilen local-first ve tek kullanıcılı kişisel IA işletim çekirdeğidir. Chat ürünün tamamı değildir; kanonik oturum, proje, hafıza, kişisel plan, günlük odak, güvenli aksiyon ve salt okunur repo gözlemi aynı kontrollü omurgada birleşir.

Bu deponun `codex/ayex-v1-local` dalı **yerel V1 sürüm adayıdır**. Bu tanım; ürünün yayınlandığı, push edildiği veya gerçek kullanıcı verisinin migrate edildiği anlamına gelmez.

## Güncel Gerçek

- Canonical backend entrypoint: `backend/src/index.py`
- Operator UI: `frontend/src`
- Canonical state: `SQLiteStateStore`, `backend/src/memory/sqlite_state.py`
- Canonical session facade: `SessionRepository`, `backend/src/services/session_repository.py`
- Canonical operator packet: `GET /operator/snapshot`
- Primary interaction: `POST /chat` ve `POST /chat/stream`
- Personal planning: Goals, Tasks, Routines ve frontend `Plan` çalışma alanı
- Safe action boundary: yalnız `document.create`
- Repo/self observation: working-tree üzerinde salt okunur metadata ve proposal-only yönlendirme

Ürün local-first, bearer korumalı ve Ahmet için single-user varsayımıyla çalışır. SQLite kayıtları tenant izolasyonu sağlayan bir multi-user veri modeli değildir.

## Entegre V1 Yetkinlikleri

### Oturumlar

- Yeni oturum ve mesaj yazımları SQLite `chat_sessions`, `chat_messages` ve `session_summaries` tablolarına gider.
- `SessionRepository`, backend içinde hem `services.sessions` hem `services.chat_store` sorumluluğunu taşır.
- JSONL chat store ve eski `session_memory` kayıtları yalnız read-only compatibility kaynağıdır.
- Silme soft-delete/tombstone üretir; eski kaynak aynı oturumu yeniden görünür yapamaz.
- Legacy veri aktarımı otomatik değildir. `scripts/migrate_chat_sessions.py` varsayılan olarak dry-run çalışır; apply için ayrı backup yolu ve exact confirmation token gerekir.

### Chat ve streaming

- `POST /chat`, tam JSON cevap yoludur.
- `POST /chat/stream`, OpenAI Responses ve Anthropic istemcilerinden provider-native text delta taşıyabilir.
- Native streaming başlamadan önce provider desteklenmiyorsa buffered fallback kullanılabilir. Bir delta çıktıktan sonra başka modele failover yapılmaz.
- Disconnect, timeout veya cancellation tamamlanmamış assistant cevabını kanonik mesaj olarak persist etmez.
- Explicit `X-Idempotency-Key` veya `X-Request-Id` aynı mantıksal turu `/chat` ve `/chat/stream` arasında bağlar; SQLite message idempotency kısıtı duplicate persistence'ı sınırlar.
- Metadata-only telemetry alanları `intent_ms`, `context_ms`, `provider_ms`, `first_token_ms`, `postprocess_ms`, `persistence_ms` ve `total_ms` değerlerini taşır.

### Hafıza

- Hafıza adayı önce review, ardından approve/reject ve ayrı explicit apply adımlarından geçer.
- Prompt'a yalnız `lifecycle_status='active'` ve `review_status='applied_to_memory'` olan, canonical `memory_records` kaydına bağlı içerik girer.
- Orphan legacy satırlar, yalnız approved ama uygulanmamış adaylar ve rolled-back kayıtlar prompt'a girmez.
- `scripts/inventory_legacy_memory.py` salt okunur, values-free envanter üretir; değer veya içerik döndürmez ve apply modu yoktur.
- Gerçek kullanıcı verisi üzerinde values-free memory envanteri çalıştırıldı; memory migrasyonu çalıştırılmadı.

### Kişisel plan ve Daily Operator

- Goals, Tasks ve Routines, SQLite üzerinde proposal-first domain'lerdir.
- Backend create/update/archive tekliflerini ve version-bound apply/reject/undo lifecycle'ını destekler.
- Frontend `Plan` alanı kanonik kayıtları ve bekleyen teklifleri gösterir; yeni kayıt talebi önce teklif oluşturur.
- Açık chat komutları yalnız create proposal üretir. Örnek: `görev ekle: Test raporunu tamamla`.
- Belirsiz veya private-looking komut fail-closed kalır; model çağrısı, memory enqueue veya auto-apply yapılmaz.
- Daily Operator odağı önce bugüne sabitlenmiş kullanıcı odağını, sonra kritik kişisel görevleri ve aktif hedef/proje bağlı görevleri değerlendirir; proje, memory/action ve repo riskleri daha sonra gelir.
- `POST /operator/focus` bugünün İstanbul tarihine odak sabitler; `DELETE /operator/focus` bu sabitlemeyi kaldırır.

### Aksiyon ve self-observation

- V1 write-capable action lifecycle yalnız `document.create` kabul eder.
- Proposal, user/session/payload/target bağlı tek kullanımlık onay, explicit execute, audit, retry/reconciliation ve hash-guarded undo gerekir.
- `/action` V1 web modunda fail-closed compatibility yoludur.
- Deprecated `POST /actions/execute` V1 web modunda execution açmaz.
- Eski self-plan endpointleri deprecated kalır; kanonik self yüzeyi `POST /self/observations`, `GET /self/observations/latest` ve `POST /self/change-proposals` üçlüsüdür.
- Repo observation dosya/byte/süre bütçeli, symlink-safe ve working-tree read-only çalışır. Diff, patch, apply, commit veya push üretmez.

## Temel Endpoint Grupları

- Sessions: `GET/POST /sessions`, `GET /sessions/{id}/messages`, `DELETE /sessions/{id}`
- Chat: `POST /chat`, `POST /chat/stream`
- Operator: `GET /operator/snapshot`, `GET /operator/today`, `POST/DELETE /operator/focus`
- Personal state: `GET /personal/state`, `GET/POST /personal/state-proposals`, apply/reject/undo
- Project State: `GET /projects/{id}/state`, proposal create/list/apply/reject/undo
- Memory: review/list, approve/reject/apply ve undo
- Safe actions: proposal list/create/approve/execute ve execution retry/undo
- Repo observation: observation create/latest ve change proposal create

Ayrıntılı endpoint, migrasyon ve test kapıları için [V1 Daily Operator implementation handoff](docs/ayex-ia-daily-operator-v1-implementation-2026-07-15.md) belgesine bakın.

## Runtime ve Frozen Envanter

Aktif V1 runtime:

- `backend/src`
- `frontend/src`
- `src/ayex_api/server.py` yalnız canonical app re-export eden compatibility wrapper

Depoda duran fakat V1 geliştirme hattında frozen olan alanlar:

- `backend/src/routes/web.py`: mevcut, fakat canonical `backend/src/index.py` tarafından register edilmiyor
- `esp32-client/*`: mevcut firmware istemcisi; V1 Daily Operator release kapsamı dışında
- `arduino/*`: mevcut eski firmware prototipleri; frozen
- `src/ayex_core/*`: mevcut legacy core; yeni sorumluluk verilmez
- `src/ayex_api/*`: silinmedi; yalnız compatibility wrapper

Kökte ayrı bir `firmware/` dizini yoktur. Eski `automation/n8n`, public page ve public feed dosyaları depoda mevcut değildir; frozen envanter anlatımı bunların geri getirildiği anlamına gelmez.

## Migrasyon Kuralı

- Schema initialization idempotenttir; `0007_canonical_chat_sessions_v1`, `0008_personal_state_v1` ve `0009_operator_daily_focus_v1` kayıtları SQLite schema seviyesini tanımlar.
- Schema hazırlığı, legacy gerçek verinin taşındığı anlamına gelmez.
- Session data migration önce dry-run raporu ile değerlendirilir.
- `--apply` ancak owner kararı, mevcut olmayan explicit backup path ve `APPLY_CANONICAL_SESSION_MIGRATION` confirmation token ile çalıştırılabilir.
- Memory envanteri yalnız values-free dry-run'dır; apply yolu yoktur.
- 2026-07-15 dry-run aşamasında gerçek `.ayex` üzerinde yalnız values-free/count-only session ve memory envanteri çalıştırıldı. İçerik, mesaj, evidence veya credential yazdırılmadı. Provider smoke sırasında runtime mevcut environment yapılandırmasını yükledi; credential değeri incelenmedi, yazdırılmadı veya dokümana alınmadı.
- Session migration, owner onayı ve repo dışı backup ile sonradan tamamlandı: `95` session ve `402` message canonical SQLite'a taşındı. Legacy kaynaklar korundu.

## Yerel Doğrulama

Gerçek repo `.env*` ve `.ayex` okumalarını, provider network erişimini ve runtime mutation'ı kapatan yerel kapı:

```bash
./scripts/verify_v1_local.sh --check
./scripts/verify_v1_local.sh
```

Script compile, backend testleri, frontend testleri, production build ve scoped `git diff --check` çalıştırır. Model çağrısı, stage, commit veya push yapmaz. Browser ve owner acceptance bu scriptin dışındadır.

2026-07-15 son kapı `956` backend ve `96` frontend testiyle geçti. Production bundle bölündü; ana frontend chunk `115.31 kB` seviyesine indi ve Vite chunk uyarısı kalktı. İzole geçici runtime üzerinde desktop/mobile temel smoke'a ek olarak gerçek OpenAI streaming, kısa başarılı yanıt, reload sonrası tekil session history, native stream cancel/retry ve boş runtime action sayaçları doğrulandı. Kısa provider cevabı yaklaşık `2.5 s` içinde tamamlandı; tarayıcı konsolunda hata görülmedi. Release gate gerçek `.ayex` ve kullanıcı verisinden izole kaldı; gerçek session migration ve read-only API/browser kabulü ayrı, approval-gated akışta tamamlandı.

## Açık Kararlar

1. Gerçek provider streaming/cancel/retry ve gerçek canonical session API/browser restore kabulü geçti.
2. Session migration tamamlandı; backup ve legacy kaynaklar `2026-08-14` review tarihine kadar korunacak, otomatik silme yapılmayacak.
3. Memory ve `document.create` action lifecycle gerçek local runtime üzerinde apply/execute, reload ve undo kabulünü geçti.
4. Current local branch, local Git history ve geçici mirror ile doğrulanan live remote branch/history bilinen `.env.example` maruziyeti açısından temiz.
5. Local model, physical device ve public publishing entegrasyonları post-V1 fazlarıdır.

Nihai owner push/release kararı verilene kadar push ve release yapılmaz. Retention review tarihi `2026-08-14` olup otomatik deletion yoktur.

## Doküman Haritası

- [PROJECT_STATE.md](PROJECT_STATE.md): güncel ürün ve release durumu
- [ARCHITECTURE.md](ARCHITECTURE.md): sorumluluklar, veri doğruları ve güven sınırları
- [PHASES.md](PHASES.md): uzun vadeli ürün fazları
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md): aktif yürütme sırası
- [V1 implementation handoff](docs/ayex-ia-daily-operator-v1-implementation-2026-07-15.md): entegre teknik teslim ve doğrulama kaydı
- [Session migration rehearsal](docs/ayex-ia-session-migration-rehearsal-2026-07-15.md): geçici kopyada apply, idempotency ve backup/restore kabulü
- [Session migration apply](docs/ayex-ia-session-migration-apply-2026-07-15.md): gerçek `95/402` apply, kalıcı backup ve API/browser kabulü
- [Memory and Action owner acceptance](docs/ayex-ia-memory-action-owner-acceptance-2026-07-15.md): gerçek lifecycle confirmation, reload ve undo kabulü
- [Retention and secret-history verification](docs/ayex-ia-retention-secret-history-verification-2026-07-15.md): 30 günlük retention ve valuesız local Git history kabulü

## Kural

Yeni iş eklemeden önce soru şudur:

`Bu değişiklik AYEX-IA'yı Ahmet için daha güvenilir bir personal cognitive OS yapıyor mu ve mevcut güven sınırlarını koruyor mu?`
