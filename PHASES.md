# AYEX-IA — PHASES

Last Updated: 2026-07-15

---

## 1. Purpose Of This File

Bu dosya, AYEX-IA’nın “her şeyi aynı anda yapma” hatasına düşmemesi için inşa sırasını tanımlar.

Vizyon büyük olabilir.
Ama inşa evreleri kontrollü olmak zorundadır.

Bu dosyanın amacı:
- neyin önce yapılacağını belirlemek,
- neyin daha sonra geleceğini ayırmak,
- projeyi dağılmadan büyütmektir.

---

## 2. Core Rule

AYEX-IA şu sırayla büyütülmelidir:

1. Omurga
2. Çekirdek işlev
3. Kontrollü entegrasyon
4. Kamusal yüzey
5. Gelişmiş otomasyon
6. Fiziksel derinleşme

Bu sıra bozulursa sistem erken dağılır.

---

## 3. Phase 0 — Identity & Spine

### Goal
Projenin ne olduğunu kesinleştirmek ve sistem omurgasını kurmak.

### Includes
- core identity
- vision
- phases
- architecture
- project state
- AI handoff
- system rules
- repo sorumluluk haritası

### Success Condition
- proje tanımı nettir
- herkes aynı projeden bahsetmektedir
- sistem belgeleri vardır
- teknik ve kavramsal omurga oluşmuştur

### Why This Matters
Bu evre olmadan yapılan her teknik iş, sonradan dağılma riski taşır.

---

## 4. Phase 1 — Core Cognitive System

### Goal
Kişisel çekirdeği çalışan hale getirmek.

### Includes
- chat interaction
- memory/context discipline
- kişisel yardımcı mantığı
- temel görev desteği
- proje konuşmaları ve üretim yardımı
- kullanıcı odaklı davranış düzeni

### Success Condition
- sistem yalnızca cevap veren değil, bağlamlı davranan hale gelir
- Ahmet ile sürdürülebilir şekilde çalışabilir
- kişisel çekirdek netleşir

### Notes
Bu evrede amaç her şeyi yapmak değil;
çekirdeğin gerçekten işlemesini sağlamaktır.

---

## 5. Phase 2 — Operational / Tool Layer

### Goal
Sistemin dış araçlar ve görev zincirleriyle kontrollü şekilde çalışmasını sağlamak.

### Includes
- n8n rolünün netleşmesi
- veri akışları
- execution yardımcıları
- entegrasyon katmanı
- araç sınırları
- güvenli iş akışları

### Success Condition
- sistem bazı görevleri dış araçlarla düzenli şekilde yürütebilir
- entegrasyonlar belgelenmiştir
- kaotik değil, kontrollü otomasyon kurulmuştur

### Notes
Bu evrede “tam otomasyon” değil,
“kontrollü araç kullanımı” hedeflenmelidir.

---

## 6. Phase 3 — Public Insight Surface

### Goal
AYEX-IA’nın kamusal yüzünü kurmak.

### Includes
- ayexdws.com.tr üzerinde anlamlı sunum alanları
- piyasa/haber/içgörü panelleri
- seçilmiş veri sunumu
- görsel kimlik ve sunum dili
- public output formatting

### Success Condition
- site boş vitrin değildir
- kamuya sunulan bilgi anlamlıdır
- sistem dış dünyada görünür bir değer üretmeye başlar

### Notes
Bu evrede amaç içerik kusmak değil;
seçilmiş ve güçlü sunum yapmaktır.

---

## 7. Phase 4 — Production Assistance

### Goal
AYEX-IA’nın yazılım ve üretim desteğini güçlendirmek.

### Includes
- proje planlama desteği
- kod geliştirme yardım akışları
- dosya/sistem düzenleme desteği
- yarı-otonom üretim görevleri
- daha güçlü operasyonel yardımcı rol

### Success Condition
- sistem geliştirme süreçlerinde gerçek zamanlı fayda sağlar
- Ahmet’in üretim kapasitesini hissedilir biçimde artırır

### Notes
Bu evre, “her şeyi kendi yapan AI” fantezisiyle değil,
“çok güçlü üretim destek sistemi” yaklaşımıyla kurulmalıdır.

---

## 8. Phase 5 — Physical Presence Expansion

### Goal
Fiziksel cihaz tarafını daha ciddi ve sürdürülebilir hale getirmek.

### Includes
- ESP32 iletişim mantığının netleşmesi
- sesli giriş/çıkış stabilitesi
- Raspberry Pi veya benzeri köprüler
- cihaz tarafı görev ayrımı
- fiziksel bedenin daha yetenekli hale getirilmesi

### Success Condition
- AYEX-IA fiziksel olarak erişilebilir ve kararlı bir etkileşim yüzeyi kazanır
- cihaz tarafı çekirdeğe hizmet eder, onun yerine geçmez

### Notes
Bu evre erken zorlanmamalıdır.
Fiziksel katman, çekirdek hazır olmadan büyütülürse zaman ve enerji yer.

---

## 9. Phase 6 — Advanced Context & Signal Layer

### Goal
Daha gelişmiş bağlam ve durum sinyallerini sisteme dahil etmek.

### Includes
- sensör düşünceleri
- durum sinyalleri
- çevresel bağlam
- belki ruh hali veya durum çıkarımı için dolaylı veriler
- daha derin kişiselleştirme

### Success Condition
- sistem bağlamı daha zengin okuyabilir
- bu katman etik, kontrollü ve yararlı kalır

### Notes
Bu evre şu an için erken ve deneysel kabul edilmelidir.

---

## 10. Phase 7 — Higher Autonomy

### Goal
Sistemin bazı görevleri daha bağımsız yürütebilmesini sağlamak.

### Includes
- gelişmiş görev zincirleri
- yarı-otonom üretim akışları
- önceden tanımlanmış karar sınırları
- daha bağımsız ama güvenli görev yürütme

### Success Condition
- sistem daha güçlü işler çıkarır
- ama kontrolden çıkmaz
- kimlik ve güvenlik korunur

### Notes
Bu evre en son gelir.
Omurga zayıfken otonomi açmak hatadır.

---

## 11. What Must Never Happen

Şunlar yasaktır:
- tüm evreleri aynı anda yapmaya çalışmak
- omurga eksikken kamuya büyük yüzey açmak
- araç katmanını zihin sanmak
- fiziksel cihazı erken aşamada merkeze koymak
- belgelenmeden entegrasyon büyütmek
- sırf heyecan veriyor diye yeni katman eklemek

---

## 12. Current Phase

Current dominant phase:

### Phase 1 — Core Cognitive System / Local V1 Hardening

Phase 0 tamamlandı. Kimlik, vizyon, mimari sınırlar, canonical operator gerçeği ve güvenlik ilkeleri artık tanımlı.

Yerel v1 release line içindeki şu dilimler uygulanmıştır:
- `v0.3` Truth Baseline
- `v0.4` Project State v1
- `v0.5` Chat Quality v1 temel sözleşmesi
- `v0.6` reviewed Memory v1
- `v0.7` approval-bound Safe Actions v1
- `v0.8` bounded Repo Intelligence
- `v1.0` local hardening ve owner acceptance

Bu anki iş:
- Daily Operator cevap kalitesini gerçek kullanıcı senaryolarıyla ölçmek
- chat context/model/persistence aşamalarını ayrı telemetriyle görünür yapmak
- provider-native streaming'i yarım cevap ve persistence güvenliğiyle birlikte tasarlamak
- release/push öncesi secret-history kararını kesinleştirmek
- Goals, Routines ve Tasks alanlarını proposal-first tasarlamak

Bu aşamada tam otonom self-edit, onaysız mutation, genel amaçlı action execution, public expansion ve fiziksel katman büyütmesi açılmaz.

---

## 13. Final Rule

AYEX-IA büyük düşünülmeli, ama sırayla inşa edilmelidir.

Aksi halde ortaya büyük bir sistem değil,
büyük bir dağınıklık çıkar.
