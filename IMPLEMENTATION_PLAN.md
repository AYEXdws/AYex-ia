# AYEX-IA - RESET IMPLEMENTATION PLAN

Last Updated: 2026-04-12

## 1. Product Thesis

AYEX-IA:
- sadece Ahmet icin vardir
- Ahmet'i taniyan ve Ahmet'e hizali dusunen bir sistemdir
- projeler yurutebilen bir personal cognitive OS olacaktir

Bu planin amaci:
- eski yonu tasfiye etmek
- cekirdegi sadelemek
- yeni urun omurgasini hazirlamaktir

## 2. Current Reset Stage

Su an asama:
- eski n8n/public-intel yonunu sokme
- public urun izlerini temizleme
- yeni tez etrafinda repo sadeleme

Bu nedenle oncelik:
- yeni feature degil
- reset hazirligi

## 3. Workstream Order

### Workstream 1 - Product Reset

Goal:
- ne oldugunu netlestirmek
- ne olmadigini netlestirmek

Required outcomes:
- public intel urunu repo merkezinden cikar
- personal AI OS tezi ana referans olur

### Workstream 2 - Core Runtime Simplification

Goal:
- sadece gerekli runtime kalsin

Required outcomes:
- n8n bagimliligi kalksin
- gereksiz public feed surface kaldirilsin
- IA tek cekirdek yuzey olarak kalsin

### Workstream 3 - Personal Cognitive Core

Goal:
- hafiza
- karar
- operator modu
- proje modu

tek omurgada tanimlansin

### Workstream 4 - Permissioned Action Layer

Goal:
- hesaplar, mesajlasma, dosyalar ve sosyal sistemlere erisim
- ancak izinli, sinirli ve audit edilebilir sekilde

### Workstream 5 - Self-Model

Goal:
- sistem kendi durumunu gorebilsin
- kendini analiz edebilsin
- nerede zayif oldugunu anlayabilsin

## 4. Immediate Priority Queue

1. n8n/public-intel katmaninin repo merkezinden cikarilmasi
2. yeni urun tezinin dokumante edilmesi
3. IA surface'in tek ana yuzey olarak birakilmasi
4. memory / decision / action mimarisinin yeniden tasarimi

## 5. Non-Goals

Simdilik yapilmayacaklar:
- public publishing surface geri kurmak
- yeni feed workflow acmak
- dashboard buyutmek
- intel site urunu yapmak

## 6. Definition of Progress

Ilerleme su sekilde olculecek:
- daha fazla panel ile degil
- daha az daginiklik ile
- daha net urun kimligi ile
- Ahmet'e daha yakin bir sistem davranisi ile
