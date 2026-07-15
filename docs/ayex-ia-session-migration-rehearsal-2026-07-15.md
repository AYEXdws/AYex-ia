# AYEX-IA Session Migration Rehearsal — 2026-07-15

> Sonraki durum: Gerçek apply daha sonra kullanıcı onayıyla tamamlandı. Güncel sonuç için [Session Migration Apply](ayex-ia-session-migration-apply-2026-07-15.md) raporuna bakın.

## 1. Amaç

Gerçek AYEX-IA session kaynaklarını değiştirmeden, canonical SQLite session migration akışının geçici bir yerel kopyada güvenli, bütünlüklü ve idempotent çalıştığını doğrulamak.

Bu çalışma gerçek migration değildir. Gerçek `.ayex` üzerinde apply, delete, restore veya payload değişikliği yapılmadı.

## 2. Güvenlik Sınırları

- Gerçek SQLite kaynağı read-only SQLite backup API ile geçici alana kopyalandı.
- Legacy chat kaynağı yalnız yerel ve izinleri kısıtlı geçici alanda tutuldu.
- Mesaj metni, session başlığı, kullanıcı payload'ı, memory içeriği veya credential yazdırılmadı.
- Terminal ve bu rapor yalnız count, integrity ve boolean doğrulama sonucu içerir.
- Apply yalnız geçici SQLite kopyasında çalıştırıldı.
- Prova sonunda geçici özel veri ve backup kopyaları silindi.
- Backend gerçek runtime üzerinde çalışmaya devam etti.

## 3. Başlangıç Dry-run Sonucu

| Alan | Sayı |
| --- | ---: |
| Legacy chat session | 95 |
| Legacy chat message | 382 |
| State-memory session | 54 |
| State-memory message | 224 |
| Seçilen migration session | 95 |
| Seçilen migration message | 402 |
| Canonical active session | 0 |
| Canonical message | 0 |
| Issue | 0 |

Migration her session için file-backed chat mesajlarını öncelikli kaynak olarak seçer; file-backed mesaj bulunmadığında state-memory fallback kullanır. Bu nedenle seçilen `402` mesaj, iki legacy kaynağın toplamı değildir.

## 4. Geçici Apply Sonucu

İlk apply:

- Insert edilen session: `95`
- Insert edilen message: `402`
- Atlanan tombstone: `0`
- Issue: `0`

Apply sonrası canonical durum:

- Active session: `95`
- Message: `402`
- SQLite integrity: `ok`
- Orphan message: `0`
- Duplicate message ID: `0`
- Assistant tabanlı turn-count mismatch: `0`

## 5. Turn-count Açıklaması

Canonical `turn_count`, user mesajı sayısı değil tamamlanmış assistant cevabı sayısıdır.

Geçici migration sonucunda:

- User message: `204`
- Assistant message: `198`
- Cevapsız legacy user turn farkı: `6`

İlk kontrol user mesajı sayısını turn-count kabul ettiği için `6` fark göstermiştir. Kod sözleşmesi incelendiğinde doğru ölçütün assistant mesajı olduğu doğrulandı; gerçek mismatch `0` oldu. Migration kodunda bu nedenle değişiklik gerekmedi.

## 6. İkinci Apply / Idempotency

Aynı migrated geçici kopyada ikinci apply:

- Yeni session: `0`
- Yeni message: `0`
- Issue: `0`

Sonuç: migration aynı kaynak üzerinde tekrarlandığında duplicate canonical kayıt üretmiyor.

## 7. Backup ve Restore Provası

Apply öncesi backup ayrı bir restore kopyası olarak açıldı.

- Restore SQLite integrity: `ok`
- Restore canonical session: `0`
- Restore canonical message: `0`
- Restore dry-run migration candidate session: `95`
- Restore dry-run migration candidate message: `402`
- Restore dry-run issue: `0`

Backup, apply öncesi kanonik durumu yeniden üretebildi.

## 8. Gerçek Kaynak Doğrulaması

Prova öncesi ve sonrası güvenli fingerprint/metadata kontrolü:

- Gerçek SQLite değişmedi: `true`
- Gerçek legacy chat ağacı değişmedi: `true`
- Gerçek canonical session sayısı: `0`
- Gerçek canonical message sayısı: `0`
- Geçici özel kopya silindi: `true`

## 9. Karar

Session migration aracı geçici kopyada teknik kabulü geçti:

- dry-run temiz
- apply temiz
- SQLite bütünlüğü temiz
- duplicate ve orphan yok
- turn-count sözleşmesi tutarlı
- ikinci apply idempotent
- backup restore başlangıç durumunu geri getiriyor

Gerçek apply yine de otomatik olarak güvenli kabul edilmez. Gerçek migration öncesinde ayrı owner onayı, kalıcı backup hedefi, rollback kararı ve exact confirmation token gerekir.

## 10. Önerilen Gerçek Apply Sırası

1. Backend'i kontrollü durdur.
2. Gerçek SQLite için repo dışında, mevcut olmayan kalıcı backup yolu belirle.
3. Backup dosyasının oluştuğunu ve `PRAGMA integrity_check=ok` olduğunu doğrula.
4. Migration apply'ı exact confirmation ile bir kez çalıştır.
5. `95` session ve `402` message sonucunu doğrula.
6. Full session API ve browser reload smoke çalıştır.
7. Sorun varsa backend kapalıyken doğrulanmış backup'tan rollback yap.
8. Legacy kaynakları hemen silme; ayrı retention kararı al.

## 11. Net Verdict

Bu rehearsal tamamlandığı anda gerçek migration henüz yapılmamıştı. Sonraki approval-gated apply ayrı raporda kaydedilmiştir.
