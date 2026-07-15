# AYEX-IA Memory and Action Owner Acceptance — 2026-07-15

## 1. Amaç

Gerçek local runtime üzerinde Memory ve V1 `document.create` action yaşam döngülerinin açık onay, senkronizasyon, reload ve geri alma sınırlarını private içerik veya credential yazdırmadan doğrulamak.

Bu kabul kullanıcı onayıyla çalıştırıldı. Yeni action türü, otomatik apply, patch, commit, push veya deployment açılmadı.

## 2. Başlangıç Durumu

Valuesız başlangıç özeti:

- Bekleyen memory review: `0`
- Onaylı, apply bekleyen memory: `0`
- Aktif ve senkron memory record: `1`
- Önceki action proposal durumu: `undone`
- `docs/operator-output` dosya sayısı: `0`

Mevcut aktif memory kaydına dokunulmadı.

## 3. Memory Lifecycle Kabulü

Ayrı, düşük hassasiyetli bir owner-acceptance adayı kullanıldı.

Dry-run:

- Candidate: `1`
- Enqueueable: `1`
- Duplicate suppressed: `0`
- Malformed queue row: `0`
- Issue: `0`

Gerçek lifecycle:

1. Aday review queue'ya eklendi.
2. Açık review kararıyla `approved_for_persistence` durumuna geçti.
3. `confirm=false` apply çağrısı `409` ile reddedildi.
4. `confirm=true` apply çağrısı kaydı `active` yaptı.
5. Queue ve canonical state senkron kaldı; reconciliation gerekmedi.
6. Açık undo kararı kaydı `rolled_back` yaptı.
7. Queue ve canonical state undo sonrasında da senkron kaldı.

Son durum:

- Bekleyen review: `0`
- Apply bekleyen approved kayıt: `0`
- Aktif kayıt: `1` — başlangıçtaki mevcut kayıt
- Rolled-back kabul kaydı: `1`
- Reconciliation-required: `0`

## 4. Action Lifecycle Kabulü

Yalnız V1 allowlist'inde bulunan `document.create` kullanıldı.

Gerçek lifecycle:

1. Düşük riskli belge teklifi oluşturuldu.
2. Tek kullanımlık, session-bound approval üretildi.
3. `confirm=false` execute çağrısı `409` ile reddedildi.
4. `confirm=true` execute çağrısı geçici belgeyi oluşturdu.
5. Execution state senkron kaldı; reconciliation gerekmedi.
6. Approval-bound undo belgeyi kaldırdı.
7. Reload sonrasında proposal/execution durumu `undone` olarak yeniden bulundu.

Son durum:

- Undone action proposal: `2` — önceki kabul kaydı dahil
- Reconciliation-required: `0`
- `docs/operator-output` dosya sayısı: `0`
- Çalışan veya geri alınabilir geçici action: `0`

## 5. UI ve Reload Kabulü

Gerçek credential tarayıcı otomasyonuna taşınmadı. Aynı canonical state'i salt okunur gösteren sentetik-auth localhost servisi kullanıldı ve doğrulama sonunda kapatıldı.

Reload sonrası:

- Hafıza görünümü: review `0`, apply `0`, record `2`
- Hafıza kartları: active `1`, rolled-back `1`
- Aksiyon görünümü: undone `2`
- Reconciliation uyarısı: `0`
- Geçersiz mutation butonu: `0`
- Browser console error/warn: `0`

Gerçek backend `8000` ve frontend `5173` açık bırakıldı. Geçici kabul servisi kapatıldı.

## 6. Gizlilik ve Güvenlik

Rapor ve terminal özetlerinde şunlar gösterilmedi:

- Raw memory evidence veya özel mesaj
- Raw action payload veya belge içeriği
- Credential, token veya `.env` değeri
- Private session içeriği
- Patch diff/content

Memory ve action denetim kayıtları gerçek runtime'da lifecycle geçmişi olarak korunur. Geçici action dosyası undo ile kaldırılmıştır.

## 7. Kalan Release Kararları

- Session backup retention süresi
- Legacy JSONL ve `session_memory` retention süresi
- Secret-history ve remote paylaşım kararı
- Nihai owner release sign-off
- Push, tag ve deployment kararı

## 8. Net Verdict

AYEX-IA Memory ve V1 `document.create` action yaşam döngüleri gerçek local runtime üzerinde explicit confirmation, synchronized apply/execute, reload recovery ve verified undo kapılarını geçti. Sistem hâlâ release değildir; retention ve secret-history kararları açık kalır.
