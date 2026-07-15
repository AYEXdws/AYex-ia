# AYEX-IA Retention and Secret-History Verification — 2026-07-15

## 1. Karar

Session migration backup'ı ve legacy session kaynakları için `30 gün` retention penceresi kabul edildi.

- Başlangıç: `2026-07-15`
- İlk review tarihi: `2026-08-14`
- Otomatik silme: `yok`
- Review tarihinde silme: yalnız valuesız bütünlük kontrolü ve yeni açık kullanıcı onayıyla

Bu faz backup, legacy data, Git history, branch veya remote üzerinde silme, taşıma, rewrite, fetch, push veya deployment yapmadı.

## 2. Retention Kapsamı

Korunan katmanlar:

- Repo dışı pre-apply SQLite backup
- Legacy JSONL session kaynakları
- Legacy `session_memory` compatibility kaynağı
- Canonical SQLite `chat_sessions` ve `chat_messages`

Metadata doğrulaması:

- Repo dışı backup mevcut: `yes`
- Backup file mode: `600`
- Backup directory mode: `700`
- Legacy session JSONL dosyası: `82`
- Worktree changed entry: `0`

Private session, message, memory veya credential içeriği okunmadı ve rapora alınmadı.

## 3. Review Tarihindeki Kapı

`2026-08-14` tarihinde deletion otomatik çalışmayacak. Önce:

1. Canonical SQLite integrity valuesız doğrulanmalı.
2. Migrated session/message erişiminde kayıp veya rollback incident olmadığı doğrulanmalı.
3. Backup integrity yeniden kontrol edilmeli.
4. Legacy fallback kullanımının artık gerekli olmadığı doğrulanmalı.
5. Silinecek katmanlar ayrı listelenmeli.
6. Kullanıcıdan açık delete onayı alınmalı.

Bu koşullardan biri başarısızsa retention penceresi uzatılmalıdır.

## 4. Current `.env.example` Güvenlik Durumu

Değer yazdırmadan yapılan tarama:

| Katman | Kontrol | Unsafe count |
| --- | ---: | ---: |
| Working copy | `1` dosya | `0` |
| Git diff | Değişiklik yok | `0` |
| HEAD | `1` snapshot | `0` |
| Son 50 commit | `50` commit | `0` affected commit |
| Current branch `.env.example` history | `1` file commit | `0` affected commit |
| Tüm erişilebilir local history | `1` file commit | `0` affected commit |
| Branch/remote/tag refs | `18` ref | `0` affected ref |
| Tüm Git refs | `21` ref | `0` affected ref |
| Reflog | `72` commit snapshot | `0` affected commit |
| Unreachable commits/blobs | `0` ilgili object | `0` affected object |
| Live remote mirror | `1` branch/ref, `1` file commit | `0` affected ref/commit |

Bilinen eski anahtar adları:

- `AYEX_PASS`
- `AYEX_JWT_SECRET`

Hiçbir eski veya yeni değer yazdırılmadı.

## 5. History Cleanup Kararı

Mevcut `codex/ayex-v1-local` dalı ve yerel Git object katmanı, bilinen `.env.example` maruziyeti açısından temizdir.

Sonuç:

- Ek local history rewrite gerekli: `no`
- Local `git filter-repo` gerekli: `no`
- Local BFG gerekli: `no`
- Local `git gc` güvenlik amacıyla gerekli: `no`
- Normal commit mevcut dalda güvenli: `yes`, bilinen `.env.example` kapsamı için

Eski S1-S3 raporları `codex/unified-context-console` dalının o tarihteki durumunu anlatır. Güncel sanitized branch replacement, bu raporlardaki local HEAD/upstream sonucunun yerine geçer.

## 6. Remote Durumu

Mevcut repo ref'lerini değiştirmeyen, repo dışı geçici mirror clone ile live remote valuesız tarandı.

- Clone status: `ok`
- Remote branch/ref: `1`
- `.env.example` file commit: `1`
- Affected remote ref: `0`
- Affected remote commit: `0`
- Affected key: `0`

Geçici clone taramadan sonra silindi. Remote URL veya credential yazdırılmadı. Mevcut local branch'in upstream'i hâlâ yoktur; push yapılmadı.

## 7. Commit ve Push Güvenliği

- Commit safe: `yes`, current local branch ve bilinen `.env.example` kapsamı için
- Push safe: `yes`, bilinen `.env.example` kapsamı için
- Local history cleanup gerekli: `no`
- Remote history cleanup gerekli: `no`, taranan live ref/history kapsamında
- Credential rotation durumu: private `.env` okunmadığı için `unverified`; eski değerler compromised kabul edilmeye devam edilmeli

Remote provider cache veya daha önce silinmiş ref'lerin server-side retention durumu doğrudan doğrulanamaz. Bu residual risk, current live branch/history için temiz sonucu değiştirmez.

## 8. Sonraki Güvenli Adım

1. Current clean branch için nihai owner push/release kararı al.
2. Push seçilirse yeni upstream bağını açık branch adıyla oluştur.
3. Push sonrasında remote branch HEAD ve CI/deployment durumunu ayrıca doğrula.
4. `2026-08-14` retention review tarihine kadar backup ve legacy kaynaklara dokunma.

## 9. Net Verdict

AYEX-IA'nın current local branch'i, yerel Git history katmanı ve live remote branch/history snapshot'ı bilinen `.env.example` maruziyetinden temizdir. Ek local veya remote history rewrite gerekmiyor. Backup ve legacy session kaynakları 30 günlük review penceresinde korunuyor. Kalan ana kapı nihai push/release kararıdır.
