# AYEX-IA Seven-Track Integration Verification — 2026-07-15

## Verdict

AYEX-IA'nın State & Trust, Cognition ve Product katmanları aynı canonical operator gerçeğine bağlandı. Sistem artık oturum sürekliliği, intent ayrımı, context precedence, Project State review, güvenli mutation sınırları ve responsive operator yüzeyi açısından doğrulanmış bir local v1 candidate'tır. Henüz otonom self-editing sistem veya yayınlanmış ürün değildir.

## Integrated Tracks

1. **Truth and startup:** `SystemSnapshot` ile session yükleme birlikte doğrulanmadan UI “hazır” demez; eksik kaynaklar sıfır gibi gösterilmez.
2. **Chat quality:** kişisel günlük yönlendirme soruları operator status'a yanlış yönlenmez; typed intent model seçimine ulaşır; project/operator/action soruları ilgisiz power preflight çalıştırmaz.
3. **Context contract:** provider prompt tek canonical `ChatContextPacket` üzerinden current message, recent session, active project, approved memory, profile ve optional repo/intel sırasını korur.
4. **Project State lifecycle:** teklifler listelenir, redacted incelenir ve yalnızca açık onay + expected version ile atomik apply/reject edilir.
5. **Product reliability:** API deadline, stream deadline, abort propagation, session race koruması, fail-soft hata durumları ve mobil konuşma çekmecesi eklendi.
6. **Operator continuity:** günlük özet memory, approval, patch ve düşük riskli action tekliflerini aynı güvenli pending sözleşmesinden gösterir; seçili çalışma bağlamı canonical aktif projeden ayrıdır.
7. **Repo and safety boundary:** repo observation/proposal hattı read-only metadata ve verified observation sınırında kalır; bu entegrasyon patch apply, commit, push veya otomatik state mutation açmaz.

## Public Project State Interfaces

- `POST /projects/{id}/state-proposals`
- `GET /projects/{id}/state-proposals`
- `POST /projects/{id}/state-proposals/{proposal_id}/apply`
- `POST /projects/{id}/state-proposals/{proposal_id}/reject`
- `POST /projects/{id}/state-proposals/{proposal_id}/undo`

Apply; pending status, project binding, canonical version, sensitive-looking content ve private local reference kontrollerinden geçer. Canonical state, compatibility projection, proposal status ve audit aynı SQLite transaction içinde güncellenir. Undo; hash doğrulamalı apply öncesi snapshot, açık neden ve exact applied version ister. Replay ve stale version fail-closed davranır.

## Live Acceptance

- Desktop operator surface: session rail, daily briefing, chat ve Project State review birlikte açıldı.
- Mobile `390x430`: composer görünür kaldı; bottom navigation ve konuşma çekmecesi çalıştı; geçmiş session listesi yüklendi.
- Hızlı cevap: `merhaba` local fast path üzerinden cevaplandı.
- Intent negative: kişisel ders odağı sorusu cockpit status cevabına dönüşmedi.
- Cockpit-aware chat: sistem durumu sorusu canonical odak, risk, pending counts ve tek sonraki adımı döndürdü.
- Session persistence: canlı test mesajları reload sonrasında hem konuşmada hem session listesinde kaldı.
- Project review: eski `v0.4` teklifi reddedildi; doğrulanmış v1 operator state'i uygulandı, gerçek runtime'da undo edildi ve yeni teklif olarak yeniden uygulandı. Recovery kabulünden sonra canonical kayıt `v5` oldu ve pending sayısı `0` kaldı.
- Memory owner acceptance: izole geçici store'da `pending_review → approved_for_persistence → active → rolled_back` zinciri synchronized olarak tamamlandı; kalıcı test artifact bırakılmadı.
- Action owner acceptance: gerçek runtime UI'da teklif oluşturuldu, oturuma bağlandı, çalıştırıldı, reload sonrası backend execution metadata ile geri alma bağı yeniden bulundu ve belge geri alındı; eşleşen dosya kalmadı.
- Recovery truth: degraded snapshot sıfırları artık doğrulanmış sonuç gibi gösterilmiyor; incomplete Memory/Action reconciliation başarı olarak etiketlenmiyor.
- Browser console: doğrulanan akışta error/warn yoktu.

## Automated Verification

- Backend full suite: `818 passed`, deprecation warning yok.
- Frontend suite: `65 passed`.
- Frontend production build: başarılı; ayrı lazy workspace chunk korunuyor.
- `git diff --check`: temiz.
- Sensitive/private Project State create ve apply regresyon testleri: başarılı.

## Explicit Safety Boundaries

- Raw memory evidence, action payload, patch diff/content, credential veya `.env/.ayex` içeriği UI'ya taşınmaz.
- Project State apply kullanıcı onayı ve canonical version olmadan çalışmaz.
- Repo intelligence patch üretmez veya uygulamaz.
- Memory/action mutation sınırları yalnız mevcut lifecycle recovery'sini güvenli ve reload-safe yapmak için dar biçimde genişletildi; yeni operation türü açılmadı.
- Hiçbir otomatik commit, push veya deployment yolu açılmadı.

## Remaining Risks

1. Eski session mesajları korunur ancak artık tek bir arşiv bildirimi ve `Arşiv` metasıyla güncel gerçeklikten ayrılır.
2. Project State undo yalnız uygulanan sürüm hâlâ canonical ise çalışır; araya başka mutation girdiyse yeni proposal gerekir.
3. `/chat/stream` provider-native first-token streaming değildir.
4. JSONL compatibility ve SQLite canonical store tek fiziksel transaction değildir.
5. Memory queue kararı ile review audit dosyası tek fiziksel transaction değildir; audit I/O failure için operator reconciliation runbook'u henüz yoktur.
6. Secret history ve remote release kararı bu entegrasyonun dışında kalır.

## Next Safe Move

Project State ve Memory/Action recovery kabul kapıları tamamlandı. Sıradaki güvenli iş değişiklikleri atomik commitlere ayırmak, secret/history release kararını kesinleştirmek ve ardından provider-native streaming performans fazına geçmektir. Push bu rapor aşamasında yapılmaz.
