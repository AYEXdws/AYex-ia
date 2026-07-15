# AYEX-IA — V1 IMPLEMENTATION PLAN

Last Updated: 2026-07-15

## 1. Product Thesis

AYEX-IA, Ahmet için geliştirilen local-first kişisel bilişsel ve operasyonel sistemdir. Chat ürünün kendisi değil; canonical proje durumu, onaylı hafıza, güvenli aksiyon ve repo farkındalığına erişen komut yüzeyidir.

Başarı ölçütü daha fazla panel veya daha uzun cevap değildir. Sistem her açıldığında şu üç soruyu güvenilir biçimde cevaplamalıdır:
- Bugün ne önemli?
- Neden önemli?
- Tek sonraki doğru hamle nedir?

## 2. Completed Reset

2026-04 reset aşaması tamamlandı:
- public-intel ve n8n yönü ürün merkezinden çıkarıldı
- personal cognitive OS tezi ana ürün kimliği oldu
- React operator yüzeyi ve FastAPI runtime canonical ürün hattı olarak sabitlendi
- memory, project, action ve repo intelligence aynı trust boundary etrafında toplandı

Legacy/frozen alanlar açıkça migrate edilmeden yeni sorumluluk almaz.

## 3. Current Technical State

AYEX-IA şu anda `v1.0 local operator candidate` seviyesindedir:
- canonical `SystemSnapshot`
- version-bound `ProjectState` proposal/apply/reject/undo
- fixed-precedence `ChatContextPacket`
- reviewed Memory apply/audit/reconciliation/undo
- yalnız `document.create` için approval-bound Action execute/retry/undo
- bounded ve freshness doğrulamalı Repo Observation
- proposal-only self-improvement direction
- session restore, responsive operator UI ve local fast replies

Bu seviye yayınlanmış ürün, genel amaçlı agent veya otonom self-coding sistemi anlamına gelmez.

## 4. Active Workstream Order

### Workstream 1 — Canonical Truth Cleanup

Status: completed on the local integration branch.

Goal:
- README, PHASES, PROJECT_STATE, ARCHITECTURE ve bu planın aynı mevcut durumu anlatması
- tamamlanmış işleri sıradaki iş gibi gösteren stale maddelerin kaldırılması

### Workstream 2 — Chat Quality & Performance v1.1

Status: v1.1A stabilization completed; v1.1B native streaming and stage telemetry remain.

Goal:
- provider/model sürelerini ayrı ölçmek
- first-token deneyimini iyileştirmek
- intent ve context seçim kalitesini gerçek kullanıcı senaryolarıyla değerlendirmek
- debug veya mekanik dil yerine kısa, doğal ve karar odaklı cevap üretmek

### Workstream 3 — Daily Operator Acceptance

Goal:
- gerçek günlük senaryolarda session, project, memory, action ve operator continuity'yi doğrulamak
- teknik doğruluk ile kullanıcı tatminini ayrı ölçmek

### Workstream 4 — Security & Release Gate

Goal:
- secret-history kararını push öncesi kesinleştirmek
- valuesız doğrulama, clean branch ve release checklist tamamlandıktan sonra kullanıcı kararıyla push yapmak

### Workstream 5 — Personal State Domains

Goal:
- Goals, Routines ve Tasks alanlarını proposal-first eklemek
- chat'in bu state'leri sessizce değiştirmemesini sağlamak

### Workstream 6 — Controlled Capability Expansion

Goal:
- yalnız geri alınabilir ve audit edilebilir düşük riskli action türlerini tek tek açmak
- repo observation → proposal → approval → isolated verification zincirini güçlendirmek

## 5. Immediate Priority Queue

1. Daily Operator kalite değerlendirme setini gerçek kullanıcı senaryolarıyla çalıştır
2. Context, model, postprocess ve persistence sürelerini ayrı ölç
3. Provider-native streaming için cancellation ve partial-persistence sözleşmesini dondur
4. v1.1B streaming uygulamasını bounded provider adapter'larla aç
5. Push öncesi secret/history release kararını uygula
6. Goals, Routines ve Tasks proposal sözleşmesini dondur

## 6. Non-Goals

Şimdilik yapılmayacaklar:
- onaysız memory veya state mutation
- genel amaçlı filesystem/action execution
- otomatik patch apply, commit veya push
- agent swarm ve kontrolsüz self-edit
- public publishing büyütmesi
- n8n'i yeniden ürün merkezi yapmak
- fiziksel cihazı bilişsel çekirdeğin önüne koymak

## 7. Definition of Progress

İlerleme şu şekilde ölçülür:
- daha düşük first-token ve toplam yanıt süresi
- daha yüksek gerçek-senaryo cevap kalitesi
- tek canonical project/operator gerçeği
- görünür approval, audit, reconciliation ve undo
- daha az stale belge ve compatibility bağımlılığı
- Ahmet'in gününü ve projelerini daha az zihinsel yükle yönetebilmesi

## 8. Release Rule

Her release adayı backend full suite, frontend test/build, desktop/mobile browser smoke, privacy kontrolü, `git diff --check`, gerçek kullanıcı kabulü ve secret-history kararını geçer. Push ayrı ve açık kullanıcı kararıdır.
