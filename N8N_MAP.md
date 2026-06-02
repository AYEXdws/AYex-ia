# AYEX-IA — N8N MAP

Last Updated: 2026-03-22

Bu dosya, n8n’nin AYEX-IA içindeki rolünü belgelemek için vardır.

---

## 1. N8N Role In AYEX-IA

n8n, AYEX-IA’nın kendisi değildir.
n8n, sistemin execution / integration / orchestration yardımcı katmanlarından biridir.

n8n’nin görevi şunlar olabilir:
- veri akışı yönetmek
- webhook işlemleri yapmak
- dış kaynaklardan bilgi almak
- scheduled automation çalıştırmak
- dönüşüm ve yönlendirme yapmak
- public output için besleme hattı sağlamak

---

## 2. Critical Boundary

n8n:
- zihnin yerine geçmez
- kimlik katmanı değildir
- proje hafızası değildir
- ana karar motoru değildir

n8n:
- akış motorudur
- bağlayıcıdır
- entegrasyon yüzeyidir
- otomasyon yardımcısıdır

---

## 3. How N8N Fits The System

n8n çoğunlukla şu eksenlere hizmet eder:

### A. Cognitive Support
- dış veri toplama
- bilgi taşıma
- tetikleme
- bazı görev zincirleri

### B. Public Support
- siteye aktarılacak içeriklerin beslenmesi
- haber/piyasa/veri sunumlarının hammaddesi
- yayın öncesi veri akışı

### C. Operational Support
- workflow orchestration
- scheduled routines
- external connectors

---

## 4. Documentation Rule For Each Workflow

Her workflow için şu alanlar doldurulmalı:

### Workflow Name
...

### Purpose
Bu workflow ne yapıyor?

### Axis Served
- cognitive
- public
- operational
- mixed

### Trigger Type
- webhook
- schedule
- manual
- other

### Input
...

### Output
...

### Destination
Nereye veri gönderiyor?

### Depends On
Hangi servis / kaynak / API’ye bağlı?

### Risk Level
- low
- medium
- high

### Failure Effect
Bozulursa ne etkilenir?

### Notes
...

---

## 5. Workflow Index

### Workflow 1
Name: TBD  
Purpose: TBD  
Axis: TBD  
Status: Unknown

### Workflow 2
Name: TBD  
Purpose: TBD  
Axis: TBD  
Status: Unknown

### Workflow 3
Name: TBD  
Purpose: TBD  
Axis: TBD  
Status: Unknown

---

## 6. Current Reality

Şu an n8n tarafının tam güncel state’i merkezi biçimde belgelenmiş değil.
Bu dosya daha sonra mevcut workflow’lar tek tek çıkarılarak doldurulmalı.

---

## 7. Rule For Future

Bir workflow eklendiğinde önce şu soru sorulmalı:
“Bu workflow çekirdeğe mi hizmet ediyor, public yüzeye mi, yoksa operasyonel kolaylığa mı?”

Bu soru sorulmadan n8n büyütülmemeli.