# Seed data

## 1. Purpose

The drug list does three jobs: match a dictated name to a known brand, show the generic composition beside it, and supply a spoken form for each language. It is not used to judge doses or strengths.

## 2. Status and licence

- The table in section 4 was written from general knowledge for a prototype. **Every row must be checked against the product's own label or the manufacturer's page before any real use.** Treat it as **VERIFY**.
- Large scraped datasets of Indian brands exist, but their licences are unconfirmed. Do not bundle them.
- Public sources suitable for extending the list later: the Jan Aushadhi product list and the National List of Essential Medicines, both of generic names.

## 3. File formats

### 3.1 `app/data/drugs.csv`

| Column | Meaning |
|---|---|
| `brand` | Brand name as commonly written, without strength |
| `strengths` | Known strengths separated by `|`; may be empty |
| `generic` | Generic composition in English |
| `form` | Default form: tablet, capsule, syrup, inhaler, drops, ointment |
| `aliases` | Other spellings and common mishearings separated by `|` |
| `spoken_hi` | Devanagari spelling for speech and matching; may be empty |
| `spoken_bn` | Bengali-script spelling; may be empty |

Marathi uses `spoken_hi`. When a spoken form is empty, the name is spoken as heard.

### 3.2 `app/data/flow-dictionary.csv`

One brand per line, taken from the `brand` column, with strength variants that speakers say as one word left out. This file is for import into Wispr Flow's personal dictionary on desktop, which then syncs to the account's other devices.

- Flow's documented import limit is 1,000 items and 3 MB.
- **VERIFY** the exact import file format in Flow's current help pages before generating it. If the format differs, generate what Flow accepts.
- The effect of the dictionary on recognition of Indian brand names is untested.

## 4. Starter list

| Brand | Strengths | Generic | Form | Aliases | Hindi spoken form |
|---|---|---|---|---|---|
| Pan | 40 | Pantoprazole | tablet | Pen, Paan | पैन |
| Pan D | | Pantoprazole + Domperidone | capsule | Pan-D, Pandee | पैन डी |
| Pantocid | 40 | Pantoprazole | tablet | Pantosid | पैंटोसिड |
| Omez | 20 | Omeprazole | capsule | Omes | ओमेज़ |
| Rantac | 150 | Ranitidine | tablet | Rantak | रैनटैक |
| Digene | | Antacid (magnesium and aluminium hydroxide, simethicone) | syrup | Dijin, Digen | डाइजीन |
| Crocin | 500, 650 | Paracetamol | tablet | Crosin, Krocin | क्रोसिन |
| Dolo | 650 | Paracetamol | tablet | Dollo | डोलो |
| Calpol | 500, 650 | Paracetamol | tablet | Kalpol | कालपोल |
| Combiflam | | Ibuprofen + Paracetamol | tablet | Combiflame, Kombiflam | कॉम्बिफ्लेम |
| Voveran | 50 | Diclofenac | tablet | Voveron | वोवेरान |
| Azee | 250, 500 | Azithromycin | tablet | Azi, Azy | एज़ी |
| Azithral | 250, 500 | Azithromycin | tablet | Azitral | एज़िथ्रल |
| Augmentin | 375, 625 | Amoxicillin + Clavulanic acid | tablet | Augmentine, Ogmentin | ऑगमेंटिन |
| Mox | 250, 500 | Amoxicillin | capsule | Moks | मॉक्स |
| Zifi | 100, 200 | Cefixime | tablet | Ziffy, Zifee | ज़िफ़ी |
| Taxim-O | 100, 200 | Cefixime | tablet | Taxim O, Taximo | टैक्सिम ओ |
| Ciplox | 250, 500 | Ciprofloxacin | tablet | Siplox | सिप्लॉक्स |
| Metrogyl | 200, 400 | Metronidazole | tablet | Metrojil | मेट्रोजिल |
| Allegra | 120, 180 | Fexofenadine | tablet | Alegra | एलेग्रा |
| Cetzine | 10 | Cetirizine | tablet | Cetzin, Setzine | सेटज़ीन |
| CTZ | 10 | Cetirizine | tablet | C T Z, C.T.Z, Ctz 10, Si Ti Zed | सीटीज़ेड |
| Montair LC | | Montelukast + Levocetirizine | tablet | Monter LC, Montair-LC | मॉन्टेयर एल सी |
| Ascoril | | Cough syrup (combination; check label) | syrup | Ascoryl, Askoril | एस्कोरिल |
| Asthalin | | Salbutamol | inhaler | Asthaline | एस्थालिन |
| Telma | 20, 40, 80 | Telmisartan | tablet | Telmah | टेल्मा |
| Amlong | 2.5, 5, 10 | Amlodipine | tablet | Amlang | एमलॉन्ग |
| Losar | 25, 50 | Losartan | tablet | Lozar | लोसार |
| Ecosprin | 75, 150 | Aspirin | tablet | Ecospirin, Ekosprin | इकोस्प्रिन |
| Atorva | 10, 20, 40 | Atorvastatin | tablet | Atorvah | एटोर्वा |
| Glycomet | 250, 500, 850, 1000 | Metformin | tablet | Glycomate, Glikomet | ग्लाइकोमेट |
| Janumet | | Sitagliptin + Metformin | tablet | Janumate | जैनुमेट |
| Thyronorm | 25, 50, 75, 100 | Levothyroxine | tablet | Thyronom | थायरोनॉर्म |
| Shelcal | 500 | Calcium + Vitamin D3 | tablet | Shelkal, Selcal | शेलकैल |
| Becosules | | B-complex with Vitamin C | capsule | Becosul, Bikosules | बीकोसूल |
| Zincovit | | Multivitamin with zinc | tablet | Zinkovit | ज़िंकोविट |
| Electral | | Oral rehydration salts | other | Electrol | इलेक्ट्राल |
| Folitrax | 2.5, 5, 7.5, 10 | Methotrexate | tablet | Folitrex | फोलिट्रैक्स |

Notes:

- Strength in the Thyronorm row is in micrograms; elsewhere in milligrams. The app stores strength as written and does not convert.
- Folitrax is included so that fixture F12 (weekly schedule, marked special) has a matched name.
- Bengali spoken forms are left empty in the starter list. Names are spoken as heard in Bengali until a Bengali speaker supplies them.
- Keep the list small and correct. A wrong generic name shown to the next doctor is worse than none.

## 5. Name collisions

Indian brand names sometimes cover different drugs under one name or near-identical names. The matching rules handle this by returning `ambiguous` and making the speaker choose. When extending the list, add both entries of any known collision so that the chooser appears, and do not merge them.
