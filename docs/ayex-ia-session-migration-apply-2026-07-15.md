# AYEX-IA Session Migration Apply — 2026-07-15

## 1. Karar

Kullanıcının açık devam onayı sonrasında, daha önce geçici kopyada kabulü geçen session migration gerçek AYEX-IA state verisine uygulandı.

Migration yalnız legacy session verisini canonical SQLite `chat_sessions` ve `chat_messages` tablolarına taşıdı. Legacy kaynaklar silinmedi, taşınmadı veya değiştirilmedi.

## 2. Apply Öncesi Durum

- Backend kontrollü şekilde durduruldu.
- SQLite integrity: `ok`
- Canonical session: `0`
- Canonical message: `0`
- Migration candidate session: `95`
- Migration candidate message: `402`
- Dry-run issue: `0`

Mesaj metni, session başlığı, private payload, memory içeriği veya credential çıktıya yazdırılmadı.

## 3. Kalıcı Backup

Apply öncesi SQLite backup repo dışında oluşturuldu:

`/Users/ayexdws/AYEX-IA-Backups/session-migration-20260715T060847-before-apply.db`

Güvenlik durumu:

- Backup SQLite integrity: `ok`
- Backup canonical session: `0`
- Backup canonical message: `0`
- Backup file mode: `600`
- Backup directory mode: `700`

Bu backup private runtime verisi içerir. Commit edilmemeli, paylaşılmamalı veya repo içine taşınmamalıdır.

## 4. Gerçek Apply Sonucu

- Insert edilen session: `95`
- Insert edilen message: `402`
- Atlanan tombstone: `0`
- Issue: `0`

Apply sonrası canonical state:

- Active session: `95`
- Message: `402`
- User message: `204`
- Assistant message: `198`
- SQLite integrity: `ok`
- Orphan message: `0`
- Duplicate message ID: `0`
- Assistant tabanlı turn-count mismatch: `0`

Apply dışındaki tabloların row count değerleri backup ile aynı kaldı.

## 5. Legacy Kaynak Koruması

Apply öncesi ve sonrası legacy chat ağacı fingerprint kontrolü:

- Legacy chat ağacı değişmedi: `true`
- Legacy kaynaklar silinmedi: `true`
- Legacy retention kararı ertelendi: `true`

Canonical migration başarılı olsa da rollback ve karşılaştırma süresi tamamlanmadan legacy kaynaklar kaldırılmamalıdır.

## 6. API Kabulü

Backend güncel kodla yeniden başlatıldı.

- Health: `200`
- Auth: `200`
- Session list: `200`
- Görünen session: `95`
- Unique session ID: `95`
- Session message route failure: `0`
- Görünen message: `402`
- Görünen user message: `204`
- Görünen assistant message: `198`
- Görünen duplicate message ID: `0`

Operator, project, memory ve action read-only endpoint aileleri de `200` döndü.

## 7. Browser Kabulü

Credential değeri göstermeden sentetik auth kullanan ikinci local backend ile gerçek canonical state salt okunur UI smoke'a bağlandı.

- Service ready: `true`
- Session rail yüklendi: `true`
- Representative historical session seçildi: `true`
- Session loading tamamlandı: `true`
- Session error: `0`
- Composer enabled: `true`
- Reload sonrası active session korundu: `true`
- Reload sonrası message count değişmedi: `true`
- Browser console error: `0`

Session başlığı veya mesaj içeriği rapora alınmadı.

## 8. Post-Apply Release Gate

Migration sonrasında tam izole V1 kapısı yeniden çalıştırıldı. İlk çalıştırma, `AYEX_DATA_DIR` açıkken açık test path override'larının yok sayıldığı bir action/patch yol çözümleme regresyonunu yakaladı. Bu sorun session verisi veya migration bütünlüğüyle ilgili değildi.

Dar kapsamlı düzeltme ve regression testi sonrasında:

- Backend: `956 passed`
- Frontend: `96 passed`
- Python compile: geçti
- Frontend production build: geçti
- Scoped `git diff --check`: geçti

## 9. Rollback Sınırı

Rollback yalnız migration kaynaklı gerçek bir hata tespit edilirse değerlendirilmelidir.

Rollback ön koşulları:

1. Backend'i durdur.
2. Mevcut migrated DB'nin ayrı incident kopyasını al.
3. Backup integrity değerinin `ok` olduğunu tekrar doğrula.
4. Backup'ı state DB yerine kontrollü biçimde restore et.
5. Backend'i başlat ve session dry-run/API smoke çalıştır.

Bu rapor sırasında rollback yapılmadı; migration kabulü başarılıdır.

## 10. Kalan Kararlar

- Backup retention süresi
- Legacy JSONL ve `session_memory` retention süresi
- Memory/action write lifecycle owner acceptance daha sonra tamamlandı; [ayrı kabul raporuna](ayex-ia-memory-action-owner-acceptance-2026-07-15.md) bakın.
- Secret history ve push/release kararı
- Release tag ve deployment kararı

## 11. Net Verdict

AYEX-IA real session migration completed successfully: 95 sessions and 402 messages are canonical, the pre-apply backup is valid, and API/browser acceptance passed without exposing private content.
