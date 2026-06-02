# AYEX-IA — DEPLOY RUNBOOK

Last Updated: 2026-03-22

---

## 1. Deployment Context

Bu proje sıradan bir web app deploy süreci gibi düşünülmemelidir.
Deploy edilen şey yalnızca kod değil;
AYEX-IA’nın aktif çalışan yüzeylerinden biridir.

Bu nedenle deploy:
- teknik yükleme,
- doğrulama,
- ve sistem bütünlüğü kontrolü
olarak ele alınmalıdır.

---

## 2. Current Deployment Flow

Current flow:
1. Codex writes/edits code
2. Codex commits and pushes changes
3. Ahmet connects to server
4. Ahmet runs `./deploy.sh`
5. latest code is deployed

---

## 3. What A Deploy Can Affect

Bir deploy aşağıdaki katmanları etkileyebilir:
- frontend interaction surface
- backend API/core coordination
- public-facing surfaces
- integration behavior
- future tool/execution layer compatibility

Bu yüzden deploy öncesi hangi eksenin etkilendiği bilinmelidir.

---

## 4. Pre-Deploy Checklist

Before deploy, confirm:

- bu değişiklik hangi ekseni etkiliyor?
  - physical
  - cognitive
  - public
  - integration
- hangi dosyalar değişti?
- bu değişiklik neden yapıldı?
- rollback düşünülüyor mu?
- test edilmeden production’a riskli bir şey gidiyor mu?
- state/changelog güncellendi mi?

---

## 5. Deploy Command

```bash
./deploy.sh


