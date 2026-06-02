# AYEX-IA — AI HANDOFF

Last Updated: 2026-03-22

Bu dosya farklı AI sistemleri arasında bağlam kaybını azaltmak için kullanılır.
Bu proje sıradan bir chatbot projesi gibi ele alınmamalıdır.

---

## 1. Project Nature

AYEX-IA basit bir asistan değildir.

Bu proje:
- fiziksel bedene sahip olabilecek,
- kişisel bağlam taşıyan,
- Ahmet’in düşünme stilini teknolojiye dönüştürmeyi amaçlayan,
- gerektiğinde kamusal içerik de üretebilen
çok katmanlı bir sistemdir.

Project axes:
1. Physical axis
2. Cognitive axis
3. Public axis

---

## 2. Current Goal

Şu an ana hedef:
- projenin öz kimliğini ve sistem omurgasını doğru belgelemek
- dağınık vizyonu kontrollü katmanlara ayırmak
- teknik ve kavramsal state’i merkezi dosyalarda toplamak

---

## 3. What Must Be Understood First

Bu projeyi değerlendirirken şu hata yapılmamalıdır:
“Bu bir kişisel asistan projesi.”

Doğru yaklaşım:
Bu, Ahmet’in zihinsel imzasını taşıyan ve hem fiziksel hem dijital hem kamusal katmanları olan bir sistemdir.

---

## 4. Current Reality

### Physical starting point
- ESP32 fikri projenin çekirdek doğum noktasıdır
- mikrofon + hoparlör + local integration yapılmıştır / düşünülmüştür

### Cognitive starting point
- güçlü model kullanımı
- kişisel bağlam
- görev desteği
- üretim desteği
- yazılım yardımı

### Public starting point
- n8n ve diğer akışlardan gelen analiz / veri / haber tarzı içeriklerin
  `ayexdws.com.tr` üzerinde sunulması istenmektedir

---

## 5. Current Technical Reality

- Backend API: `backend/src/index.py`
- Frontend: `frontend/src/*`
- Compatibility wrapper: `src/ayex_api/server.py`
- Deploy flow: Codex → commit/push → Ahmet → `./deploy.sh`

---

## 6. Files That Matter Most

- `PROJECT_STATE.md`
- `AI_HANDOFF.md`
- `ARCHITECTURE.md`
- `SYSTEM_RULES.md`
- `DEPLOY_RUNBOOK.md`
- `N8N_MAP.md`
- `CHANGELOG_INTERNAL.md`

---

## 7. Known Risks

- vizyon çok geniş, inşa sırası net olmazsa dağılır
- tek modele bağımlı çalışma proje hafızasını kırar
- fiziksel, bilişsel ve kamusal katmanlar birbirine karışırsa sistem çamurlaşır
- belgesiz büyüme teknik borcu hızla artırır

---

## 8. Current Decisions

- proje artık dar “assistant” tanımıyla ele alınmayacak
- sistem fiziksel + bilişsel + kamusal eksenler üzerinden düşünülecek
- her büyük karar belgeye geçirilecek
- AI sistemleri proje hafızası değil, araç olarak kullanılacak
- önce omurga kurulacak, sonra büyüme gelecek

---

## 9. Immediate Next Step

Sistem belgelerini tamamla.
Sonrasında repo structure ve module responsibility haritasını yaz.

---
## Read These First
1. CORE_IDENTITY.md
2. PROJECT_STATE.md
3. ARCHITECTURE.md
4. PHASES.md

## 10. Instructions For Any AI

- Bu projeyi hafife alma.
- Vizyonu şişirme de; küçültme de.
- Önce katmanları koru.
- Kimlik ile teknik yapı arasındaki bağı koparma.
- Yeni öneri üretirken “çekirdeğe hizmet ediyor mu?” diye sorgula.
- Bu projeyi özellik çöplüğüne çevirme.
