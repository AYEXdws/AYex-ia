# AYEX-IA — PROJECT STATE

Last Updated: 2026-07-14
Owner: Ahmet / AYEXdws
Status: V1 local operator candidate; not released
Project Type: Layered cognitive system with physical, personal, and public surfaces

---
Related Core Docs:
- CORE_IDENTITY.md
- VISION.md
- PHASES.md
- ARCHITECTURE.md

## 1. Project Definition

AYEX-IA, sıradan bir yapay zeka asistanı değildir.
AYEX-IA aynı zamanda yalnızca bir project manager, project executor veya Codex clone değildir.

Bu proje; fiziksel donanım (ESP32, mikrofon, hoparlör ve ileride sensörler), dijital bilişsel çekirdek (hafıza, analiz, görev yürütme, araç kullanımı) ve kamusal çıktı yüzeyi (ayexdws.com.tr üzerinde analiz, haber, içgörü ve sunum katmanı) arasında kurulan çok katmanlı bir varlık sistemidir.

Ana kimlik:
AYEX-IA, Ahmet'in personal IA operating core'udur. Bu çekirdek context, memory, decisions, tasks, safe actions, digital workflows, personal reasoning ve gelecekteki device/tool entegrasyonlarını yönetir.

Bu sistemin amacı yalnızca cevap vermek değil:
- Ahmet’in düşünme stilini teknolojiye dönüştürmek,
- Ahmet’in zihinsel ve operasyonel kapasitesini genişletmek,
- Ahmet'in en net stratejik düşünme stiline doğru hareket etmek,
- bağlamı ve hafızayı güvenilir taşımak,
- karar ve task state'lerini yönetmek,
- dış dünyadan veri toplayıp anlamlı içgörüye çevirmek,
- gerektiğinde Ahmet’e yardımcı olmak,
- gerektiğinde Ahmet’i temsil etmek,
- gerektiğinde kamusal yüzeyde değer üretmektir.

---

## 2. Origin Story

Projenin çıkış noktası, YouTube’da görülen bir örnekten sonra fiziksel bir sesli zihin arayüzü kurma fikridir.

İlk kıvılcım:
- ESP32
- mikrofon modülü
- hoparlör modülü
- yerel cihazla entegrasyon
- sesli AI etkileşimi

Ahmet bu sistemi yalnızca tekrar etmek istemedi.
Zamanla fikir büyüdü ve sistem, tek bir konuşan cihaz olmaktan çıkarak:
- fiziksel bedeni olan,
- dijital zekâ katmanına sahip,
- kişisel bağlamla çalışan,
- kamusal içerik üretebilen
bir yapıya evrildi.

---

## 3. Core Identity

AYEX-IA:
- sadece araç değildir,
- sadece chatbot değildir,
- sadece otomasyon sistemi değildir,
- sadece haber motoru değildir.
- sadece proje takip sistemi değildir.
- sadece Codex benzeri proje executor'ı değildir.

AYEX-IA, Ahmet’in dikkat tarzını, estetik imzasını, anlam arayışını, kurucu iradesini ve seçici zihinsel filtresini teknoloji içinde taşıyan bir çekirdek sistemdir.

Sistem Ahmet’in karikatürü olmayacak;
onun değer yapısını ve zihinsel ilkesini taşıyacaktır.

Proje yürütme ve kod üretimi bu sistemde önemli bir capability module'dur; fakat project-state bütün sistemin kendisi değil, state domain'lerinden biridir.

---

## 4. System Axes

### A. Physical Axis
Dünyayla doğrudan temas eden beden.

Current / possible elements:
- ESP32
- microphone module
- speaker module
- MacBook local integration
- future Raspberry Pi integration
- future sensors for expanded context reading

### B. Cognitive Axis
Düşünme, analiz, hafıza ve görev yürütme çekirdeği.

Includes:
- models
- memory/context logic
- reasoning
- personal decisions
- tasks and routines
- task execution
- tool usage
- project assistance
- software production support
- user-aware interaction

Primary runtime surfaces:
- `/chat`: düşünme, konuşma, context, memory ve karar yüzeyi
- `/action`: güvenli execution, tool kullanımı ve onaylı aksiyon yüzeyi

Future state domains:
- goals
- routines
- personal decisions
- business ops
- devices
- creative work
- research
- projects

### C. Public Axis
Dış dünyaya sunulan değer ve görünür yüz.

Main surface:
- `ayexdws.com.tr`

Possible public outputs:
- crypto/piyasa analizi
- haber akışları
- anlamlandırılmış veri sunumları
- gösterim panelleri
- curated insight pages

---

## 5. Current Vision

Uzun vadede AYEX-IA:
- Ahmet’in kişisel sistem çekirdeği olacak,
- context, memory, decisions, tasks ve safe actions yönetecek,
- yazılım ve araştırma işlerinde destek verecek,
- kamusal bilgi yüzeyi üretecek,
- fiziksel cihaz üzerinden de etkileşim kuracak,
- ileride daha otonom iş akışları üstlenebilecek.

Ancak bu vizyonun tamamı tek seferde inşa edilmeyecek.
Sistem, çekirdekten dış halkalara doğru büyütülecek.

---

## 6. Current Technical Reality

### Physical Reality
- ESP32 modülü alındı
- mikrofon ve hoparlör modülleri bağlandı
- MacBook üzerinde lokal entegrasyon denendi / kuruldu

### Server Reality
- ayrı bir sunucu satın alındı / kullanılmak isteniyor
- amaç: fiziksel cihaz + güçlü model + web yüzeyi arasında birleşik yapı kurmak

### Runtime Reality
- Backend API: `backend/src/index.py`
- Frontend: `frontend/src/*`
- Compatibility wrapper: `src/ayex_api/server.py`
- Canonical operator packet: `GET /operator/snapshot`
- Session continuity: chat JSONL + SQLite fallback
- Project, decision, permission and action state: SQLite + audited local metadata
- Memory lifecycle: candidate review, approve/reject, explicit apply, audit, cross-store reconciliation ve undo çalışır
- Safe Actions v1: yalnızca `document.create` için proposal, exact session-bound approval, execute, reconciliation ve hash-guarded undo çalışır
- Self-observation: dosya/byte/süre bütçeli, symlink-safe, on-demand repo observation; freshness/fingerprint doğrulaması; optional model-assisted Reader/Architect ve proposal-only change direction çalışır

### Important Top-Level Folders
- `backend/src` → API, routes, services, middleware, intel-style logic
- `frontend/src` → login + chat UI + user interaction surface
- `src/ayex_core` → core / legacy logic
- `src/ayex_api` → compatibility surface

### Deployment Flow
- Üç ajan ayrı worktree/branch alanında çalışır
- State & Trust Lead sözleşmeyi dondurur ve entegrasyonu yapar
- Backend full suite, frontend build ve browser smoke kapıları geçilir
- Push ve deployment yalnızca Ahmet'in açık kararıyla yapılır

---

## 7. Current Functional Intent

Sistem şu alanlarda rol alabilmeli:

### Personal Support
- konuşma
- düşünce yardımcılığı
- bilgi süzme
- karar desteği
- task ve rutin desteği
- proje desteği
- yazılım geliştirme yardımı
- günlük yaşamda bağlamsal yardımcı rol

### Operational Support
- veri toplama
- araç kullanımı
- akış yönetimi
- görev zinciri
- safe action boundary
- development assistance
- future semi-autonomous workflows

### Public Publishing
- n8n veya diğer akışlardan veri alma
- veriyi sadeleştirme
- anlamlandırılmış sunum üretme
- ayexdws.com.tr üzerinde yayınlama

---

## 8. Non-Negotiable Truths

- Bu proje basit bir chatbot değildir.
- Bu proje tek bir model üzerine kurulamaz.
- Bu proje yalnızca teknik değil, kimliksel bir projedir.
- Bu proje modüler olmak zorundadır.
- Bu proje Ahmet’in zihinsel imzasını taşırken kontrolünü kaybetmemelidir.
- Bu proje büyük olabilir, ama kaotik olmamalıdır.
- Project execution ana kimlik değil, modüldür.
- Project-state tek state domain'i değil, ilk görünür domain'lerden biridir.

---

## 9. Current Problems

- compatibility operator yüzeyleri korunuyor; yeni ürün akışı `SystemSnapshot` etrafında çalışıyor
- active project state güncelliği kullanıcı girdisine bağlıdır; stale state hâlâ yanlış yönlendirme riski taşır
- session, long memory, project memory ve review queue farklı persistence yollarında
- compatibility JSONL kaynakları ile canonical SQLite arasında geçiş borcu tamamen bitmedi
- provider-native token streaming yok; NDJSON taşıma status/heartbeat verir ve model cevabını hazır olduktan sonra buffered delta parçalarına böler
- model-assisted Reader/Architect opsiyoneldir ve deterministic sanitization tam DLP değildir
- repo observation stale, partial veya doğrulanamayan durumda change proposal fail-closed davranır
- JSONL compatibility kayıtları ile SQLite canonical state tek transaction değildir; reconciliation durumu ve recovery akışı bu borcu yönetir
- action yürütme genel amaçlı değildir; v1 yalnızca `document.create` operasyonunu açar
- self-edit proposal seviyesindedir; patch apply/commit/push bilinçli olarak kapalıdır

---

## 10. Current Priority

Immediate priority:
- 15 Temmuz canlı acceptance sonucunu kullanarak eski canonical AYEX-IA fazını açık bir Project State teklifiyle düzeltmek
- bekleyen Project State teklifini içerik sahibi olarak Ahmet'in apply veya reject etmesi; sistemin kendiliğinden karar vermemesi
- memory/action gerçek mutation recovery senaryolarını owner acceptance ile doğrulamak
- release/push kararından önce secret-safe diff ve history kararını yeniden kontrol etmek

Near-term priority:
- provider-native streaming veya daha iyi first-token deneyimi
- memory/action lifecycle için daha açık audit geçmişi ve recovery UX
- repo observation performansını cache/fingerprint ile iyileştirmek

Later priority:
- n8n orchestration
- stronger automation
- physical layer expansion
- deeper public publishing system

---

## 11. Next Actions

1. Ahmet gerçek runtime üzerinde login, session restore, aktif proje, memory ve action recovery kabulünü doğrular
2. Bekleyen eski Project State teklifi açıkça uygulanır veya reddedilir; canonical kayıt güncel gerçeklikle yeniden teklif edilir
3. Secret/history cleanup kararı release öncesi kesinleştirilir
4. Local integration branch için release commit/push kararı alınır
5. Goals, routines ve tasks domain'leri proposal-first tasarlanır; provider-native streaming ayrı performans fazında ele alınır

---

## 12. Status Summary

This project is not a toy assistant.
This is the early structural phase of a layered system that aims to become:

- a personal cognitive extension,
- a physical interaction body,
- and a public insight surface.

The main danger is not lack of ambition.
The main danger is uncontrolled sprawl.

The current task is to make the existing spine truthful, current, and usable every day.
