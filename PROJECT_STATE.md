# AYEX-IA PROJECT STATE

- Last Updated: 2026-07-15
- Reference Branch: `codex/ayex-v1-local`
- Owner: Ahmet / AYEXdws
- Status: Local V1 Daily Operator candidate; not released, not pushed
- Operating Model: Local-first, bearer-protected, single-user

## 1. Karar Özeti

AYEX-IA'nın V1 omurgası artık yalnız chat veya project-state etrafında değildir. 2026-07-15 entegre commit serisi şu alanları aynı kontrollü runtime içinde birleştirir:

- canonical SQLite sessions
- provider-native chat streaming ve bounded idempotency
- canonical active+applied memory prompt kuralı
- proposal-first Goals, Tasks ve Routines
- personal-first Daily Operator odağı
- yalnız `document.create` için write-capable action lifecycle
- working-tree read-only repo/self observation

Bu durum teknik olarak anlamlı bir yerel sürüm adayıdır, fakat release değildir. Gerçek-provider streaming/cancel/retry, canonical session migration/API/browser kabulü ve gerçek Memory/Action lifecycle owner acceptance tamamlandı. Retention `2026-08-14` review tarihine bağlandı; current local ve live remote secret history temizdir. Nihai push/release kararı hâlâ açıktır.

Push ve release yalnız nihai owner kararıyla yapılacaktır. Retention penceresi otomatik deletion yetkisi vermez.

## 2. Ürün Tanımı ve Sınırı

AYEX-IA, Ahmet'in kişisel bilişsel ve operasyonel çekirdeğidir. Chat, bu çekirdeğe erişen bir komut yüzeyidir; kanonik gerçek değildir.

V1 başarı ölçütleri:

1. Eski ve yeni konuşmalar güvenilir görünür, yeni yazımlar tek kanonik store'a gider.
2. Chat doğru bağlamı seçer, provider çıktısını gerçek zamanlı taşıyabilir ve duplicate tur üretmez.
3. Yalnız incelenmiş ve uygulanmış hafıza prompt'a girer.
4. Hedef, görev ve rutin değişiklikleri önce teklif olur.
5. Daily Operator kişisel öncelikleri proje ve sistem bakımından önce değerlendirir.
6. Yazma yetkisi dar, açık onaylı ve geri alınabilirdir.
7. Repo gözlemi kod veya working-tree mutation'ı yapmaz.

V1 dışı alanlar:

- multi-user veya tenant-isolated ürün
- genel amaçlı shell/filesystem execution
- autonomous patch apply, commit, push veya deployment
- local model runtime entegrasyonu
- aktif physical device ürünleştirmesi
- public publishing sistemi

## 3. Entegre Teknik Gerçek

| Alan | Kanonik sorumluluk | Güncel durum |
| --- | --- | --- |
| API | `backend/src/index.py` | Aktif FastAPI entrypoint ve bearer-protected router bileşimi |
| UI | `frontend/src` | Operator, chat, Plan, project, memory, action ve system workspace'leri |
| State | `SQLiteStateStore` | Session, project, memory, personal state, daily focus, action ve repo metadata |
| Sessions | `SessionRepository` | Yeni session/message/summary yazımlarında kanonik SQLite facade |
| Chat | `backend/src/routes/chat.py` | Intent, context, idempotency, streaming, cancellation, telemetry ve persistence orchestration |
| Model | `ModelService` | OpenAI Responses ve Anthropic için buffered ve provider-native yollar |
| Memory | `search_canonical_memory_records` | Yalnız active+applied kayıtların prompt'a seçilmesi |
| Personal state | `PersonalStateService` | Goal/task/routine proposal create/update/archive ve apply/reject/undo |
| Daily Operator | `SystemSnapshot` + daily focus policy | Kişisel önceliklerden başlayan tek güvenilir günlük odak |
| Actions | `LowRiskActionService` | Yalnız `document.create` için approval-bound lifecycle |
| Repo/self | `RepoObservationService` | Bounded, redacted, read-only observation ve proposal-only yön |

## 4. Oturum ve Süreklilik

### Canonical model

- `chat_sessions`, `chat_messages` ve `session_summaries` SQLite tabloları yeni yazımların kanonik yeridir.
- `SessionRepository`, `services.sessions` ve compatibility adı olarak `services.chat_store` üzerinden aynı facade'ı sunar.
- Session delete soft-delete/tombstone'dur.
- Message idempotency key için session-scoped unique index vardır.

### Compatibility model

- JSONL `ChatStore` yalnız compatibility source olarak okunur.
- Eski `session_memory`, canonical kayıt yoksa recovery/read fallback sağlar.
- Compatibility kayıtlarına yeni runtime yazımı yapılmaz.
- Legacy session kaynakları canonical SQLite'a taşındı; kaynakları silmek ayrı bir retention kararıdır.

### Migration truth

- `scripts/migrate_chat_sessions.py` varsayılan dry-run'dır.
- Apply, explicit backup path ve exact confirmation token olmadan çalışmaz.
- Gerçek session migration owner onayı, repo dışı backup ve exact confirmation ile tamamlandı.
- Canonical sonuç `95` session ve `402` message; legacy kaynaklar retention kararı için korundu.

## 5. Chat, Streaming ve Telemetry

- `POST /chat` tam JSON cevabı verir.
- `POST /chat/stream` provider-native delta, status, heartbeat ve done event'leri üretir.
- Provider streaming yoksa, henüz delta yayınlanmadan buffered fallback kullanılabilir.
- Provider delta başladıktan sonra failover yapılmaz; yarım cevap ikinci provider cevabıyla karıştırılmaz.
- Disconnect, timeout ve explicit cancellation provider stream'i kapatır; tamamlanmamış assistant cevabı persist edilmez.
- Explicit request key `/chat` ve `/chat/stream` arasında aynı mantıksal turu bağlar.
- Persisted user/assistant messages role-specific deterministic idempotency key alır.
- Stage telemetry yalnız metadata taşır: intent, context, provider, first token, postprocess, persistence ve total süreleri.

Known limitation:

- Native streaming model/provider desteğine bağlıdır; local fast veya compatibility cevaplar buffered delta olarak taşınabilir.
- In-memory idempotency registry process sınırındadır; persisted explicit message key duplicate message yazımını ayrıca sınırlar.

## 6. Canonical Hafıza

Prompt eligibility kuralı iki koşulun birlikte sağlanmasını ister:

```text
lifecycle_status = active
review_status = applied_to_memory
```

Ek kurallar:

- Kayıt canonical `memory_records` ile `long_term_memory` bağlantısına sahip olmalıdır.
- Project-scoped memory yalnız ilgili project context modlarında seçilir.
- Global memory project dışı turlarda kullanılabilir.
- Orphan legacy kayıt, approved-but-unapplied kayıt, candidate ve rolled-back kayıt prompt'a girmez.
- Compatibility `search_long_term_memory` çağrısı aynı canonical arama kuralına yönlenir.

`scripts/inventory_legacy_memory.py`:

- SQLite'ı read-only URI ve `PRAGMA query_only` ile açar.
- Yalnız counts/status/schema durumu üretir.
- Memory, project, workspace veya session değerlerini çıktılamaz.
- Apply modu sunmaz.
- Bu fazda gerçek veri üzerinde çalıştırılmadı.

## 7. Goals, Tasks, Routines ve Plan

Personal state item türleri:

- `goal`
- `task`
- `routine`

Proposal operasyonları:

- `create`
- `update`
- `archive`

Lifecycle:

1. Kullanıcı, Plan UI veya açık chat komutu ile teklif oluşturur.
2. Canonical item değişmez; proposal `pending_review` kalır.
3. Apply, create dışı operasyonlarda exact expected version ister.
4. Apply/reject atomik ve auditlidir.
5. Uygulanan teklif, current version ve snapshot hash değişmediyse undo edilebilir.
6. Sensitive-looking içerik, private path, `.env` veya `.ayex` referansı fail-closed kalır.

Frontend Plan workspace:

- Hedefler, Görevler ve Rutinler sekmelerini gösterir.
- Canonical state ile proposal listesini ayrı yükler ve kısmi hatada doğrulanmış tarafı korur.
- Yeni kayıt formu doğrudan item yaratmaz, create proposal üretir.
- Apply, reject ve uygun durumda undo kontrollerini sunar.
- Backend update/archive destekler; doğrudan inline update/archive formu bu ilk Plan UI diliminde first-class değildir.

Chat commands:

- Açık `görev ekle: ...`, `hedef oluştur: ...`, `rutin planla: ...` biçimleri create proposal üretir.
- Komut prefix'i, ayraç ve bounded title gereklidir.
- Soru, alıntı, birleşik komut, belirsiz veya private-looking içerik mutation üretmez.
- Chat proposal oluşturduğunda auto-apply ve memory enqueue yapmaz.

## 8. Personal-first Daily Operator

Canonical focus seçim sırası:

1. Bugün için user-pinned focus
2. Gecikmiş veya blocked kritik task
3. Aktif goal'a bağlı sıradaki task
4. Aktif project'e bağlı sıradaki task
5. Stale project doğrulama ihtiyacı veya canonical project next action
6. Bekleyen memory review
7. Bekleyen action/approval
8. Repo release blocker

`GET /operator/snapshot` ve `GET /operator/today` read-only özet üretir. Focus mutation ayrı endpointlerdedir:

- `POST /operator/focus`: İstanbul yerel tarihi için focus pinler; isteğe bağlı goal/task/routine bağı doğrulanır.
- `DELETE /operator/focus`: yalnız bugünün pinini kaldırır.

Focus metni ve item binding'i sensitivity/private-path kontrollerinden geçer ve audit kaydı üretir.

## 9. V1 Action ve Repo Sınırı

### Action

- Kanonik write-capable operation yalnız `document.create`.
- Proposal, exact user/session/payload/target bağlı signed single-use approval ve ayrı `confirm=true` execute gerekir.
- Retry/undo aynı kullanıcı ve session bağını yeniden doğrular.
- Undo, output hash değişmişse fail-closed kalır.
- `/action` V1 web modunda execution'a ulaşmadan bloklanır.
- `POST /actions/execute` deprecated compatibility endpointidir ve V1 web modunda bloklanır.
- Generic filesystem write, patch apply/restore ve shell execute V1 action proposal'ı olamaz.

### Repo/self observation

- Observation explicit ve on-demand'dir; login sırasında otomatik scan yoktur.
- Scanner sensitive/generated ağaçları budar, symlink ve root dışı path'i reddeder.
- Observation output bounded metadata, partial reason, freshness ve fingerprint taşır.
- Stale, partial veya doğrulanamayan observation change proposal üretmez.
- Change proposal raw code, diff veya patch içermez; repo write, apply, commit ve push kapalıdır.
- Eski self-plan endpointleri deprecated compatibility yüzeyleridir.

## 10. Frozen ve Silinmiş Alanlar

2026-07-15 tracked inventory:

- `backend/src/routes/web.py`: 1 tracked file, mevcut ve frozen; canonical app'e register edilmiyor.
- `esp32-client`: 4 tracked file, mevcut; V1 Daily Operator release kapsamı dışında firmware istemcisi.
- `arduino`: 2 tracked sketch, mevcut ve frozen.
- `src/ayex_core`: 7 tracked file, mevcut legacy core.
- `src/ayex_api`: 2 tracked file, mevcut compatibility wrapper.

Kökte `firmware/` dizini yoktur. `automation/n8n`, eski PublicPage, HeroSection ve n8n export scripti mevcut değildir. V1 dokümantasyonu mevcut frozen kodu silmez ve daha önce kaldırılan public/feed alanlarını geri getirmez.

## 11. Verification Truth

2026-07-15 tarihinde güncel integrated branch üzerinde:

- `./scripts/verify_v1_local.sh` geçti.
- Full backend: `956 passed`.
- Full frontend: `96 passed`.
- Production build ve scoped `git diff --check` geçti.
- Ana frontend chunk `115.31 kB` oldu; önceki chunk-size uyarısı giderildi.
- `1280x800` ve `390x844` izole browser smoke geçti: login, Daily Operator focus pinleme, Plan lazy-load, Sistem görünümü, composer erişilebilirliği ve overflow doğrulandı.
- Ek izole provider smoke'ta kısa native stream cevabı tek kez gösterildi; reload sonrası `1` user ve `1` assistant mesajı kaldı, legacy `session_memory` yazımı `0` oldu ve boş runtime action sayacı `0` döndü.
- Uzun native stream ilk delta sonrası kesildiğinde yarım assistant cevabı persist edilmedi. Aynı idempotency anahtarıyla retry sonunda `1` user ve `1` assistant mesajı kaldı; legacy yazım yine `0` oldu.
- Tarayıcı konsolunda hata görülmedi.
- Güncel backend gerçek runtime üzerinde yeniden başlatıldı; health, auth ve sekiz read-only operator/session/project/memory/action endpointi `200` döndü.
- Apply öncesi values-free session dry-run: `95` legacy session, `402` migration candidate message ve `0` issue.
- Values-free memory dry-run: `1` legacy row, `1` linked canonical active/applied record, `0` orphan ve `1` prompt-eligible record.
- Session migration geçici özel kopyada prova edildi: ilk apply `95` session/`402` message, ikinci apply `0/0`, integrity `ok`, orphan/duplicate `0`; backup restore başlangıç durumunu geri verdi.
- Gerçek session migration tamamlandı: canonical `95/402`, integrity `ok`, orphan/duplicate/turn mismatch `0`; API bütün session/message kayıtlarını okudu ve browser reload smoke geçti.

İzole smoke'lara ek olarak gerçek session state migration, read-only API/browser acceptance ve gerçek Memory/Action write lifecycle owner acceptance tamamlandı. Credential, private session içeriği, raw memory evidence veya action payload rapora yazdırılmadı.

## 12. Açık Riskler ve Kararlar

1. Owner acceptance: Memory ve `document.create` action lifecycle gerçek local runtime üzerinde apply/execute, reload ve undo kapılarını geçti.
2. Actual data dry-run: session ve memory count-only dry-run tamamlandı; private payload basılmadı.
3. Data migration: session apply tamamlandı; backup ve legacy kaynaklar `2026-08-14` review tarihine kadar korunacak.
4. Secret history: current local branch/ref/reflog/object ve geçici mirror live remote taraması temiz; ek history rewrite gerekmiyor.
5. Single-user model: mevcut SQLite domain'leri multi-tenant isolation sağlamaz.
6. Compatibility debt: legacy JSONL, `session_memory` ve frozen core dosyaları fiziksel olarak hâlâ mevcut olabilir.
7. Post-V1 scope: local model, physical device ve public publishing için ayrı contract ve acceptance gerekir.

## 13. Sonraki Üç Faz

### Faz 1: V1 Owner Acceptance ve Retention Decision

- Geçen local release gate'i kod değişirse yeniden çalıştır.
- Desktop/mobile, gerçek-provider stream/cancel/retry ve gerçek canonical session restore tamamlandı.
- Memory ve document lifecycle owner acceptance tamamlandı; yeni mutation açma.
- `2026-08-14` retention review tarihine kadar backup/legacy kaynaklara dokunma.

### Faz 2: Release ve Migration Kararı

- Retention review tarihinde valuesız integrity ve fallback kullanımını yeniden doğrula.
- Live remote history güvenlik kararı temiz sonuçla kapandı.
- Tüm gate'ler temizse local release commit/tag ve push/deploy için ayrı owner kararı al.

### Faz 3: Post-V1 Genişleme

- Local model entegrasyonunu ölçülebilir routing/fallback contract'ıyla ele al.
- Physical device hattını `esp32-client` üzerinden yeni bir device contract ile yeniden aç.
- Public publishing'i kişisel çekirdekten ayrı trust ve deployment sınırıyla tasarla.
- Genel amaçlı execution veya self-edit autonomy'yi bu fazların varsayılanı yapma.

## 14. Status Summary

AYEX-IA kanonik state, kontrollü kişisel plan, personal-first günlük odak, native stream ve dar aksiyon sınırı olan güçlü bir local candidate'tır.

Henüz release değildir. Sıradaki iş yeni özellik eklemek değil; nihai push/release kararını açıkça vermektir. Retention review `2026-08-14` tarihindedir.

İlgili belgeler:

- [README.md](README.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [V1 implementation handoff](docs/ayex-ia-daily-operator-v1-implementation-2026-07-15.md)
- [Session migration rehearsal](docs/ayex-ia-session-migration-rehearsal-2026-07-15.md)
- [Session migration apply](docs/ayex-ia-session-migration-apply-2026-07-15.md)
- [Memory and Action owner acceptance](docs/ayex-ia-memory-action-owner-acceptance-2026-07-15.md)
- [Retention and secret-history verification](docs/ayex-ia-retention-secret-history-verification-2026-07-15.md)
