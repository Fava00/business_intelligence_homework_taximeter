# A kizárt taxifuvarok elemzése

A negatív viteldíjak és azonos időbélyegek további vizsgálata, valamint a metrikánkénti döntés és az alternatívák hatása külön olvasható: [A kizárási szabályok értékelése](metric_validation_decision.md).

A 2025. január–júniusi teljes sárga- és zöldtaxi-állomány, a 2026. november 24-én felépített helyi adattárház alapján. A tizenkét forrásfájl 24 386 791 sorából a nyers réteg mindet betöltötte; nyers betöltési hiba nem volt. A warehouse szabályai 22 861 477 sort fogadtak el és **1 525 314 sort (6,25%)** zártak ki. A két szám összege egyezik a betöltött forrássorok számával.

Az első hibás szabály kerül a `rejection_reason` mezőbe. Ezért a kategóriák összeadhatók, de egy sor több szabályt is megsérthet; a táblázat nem mutatja az összes lehetséges hibát. A százalékok nevezője a nyers rétegbe sikeresen betöltött megfelelő forráscsoport sorainak száma. A hónap a **forrásfájl hónapja**, nem feltétlenül a felvétel naptári hónapja.

## Az elsőként észlelt kizárási okok

| Ok | Kizárt sor | A kizárt sorok aránya | Az összes betöltött sor aránya |
| --- | ---: | ---: | ---: |
| `invalid_fare` | 1 323 904 | 86,80% | 5,429% |
| `nonpositive_local_duration` | 198 792 | 13,03% | 0,815% |
| `invalid_total_amount` | 2 465 | 0,16% | 0,010% |
| `duration_over_24_hours` | 119 | 0,0078% | 0,00049% |
| `pickup_outside_period` | 34 | 0,0022% | 0,00014% |
| **Összesen** | **1 525 314** | **100%** | **6,25%** |

A többi definiált okból a megvizsgált állományban nem volt elsőként rögzített kizárás. Ez nem bizonyítja, hogy az ilyen problémák egyáltalán nem fordulnak elő: korábbi szabály eltakarhatja őket.

A `fare_amount` külön, szabálysorrendtől független vizsgálatában **1 323 979 negatív**, **0 hiányzó** és **0 nem véges** érték szerepelt. A negatív viteldíjas sorokból 1 323 904-nél az `invalid_fare` volt az első hiba; a fennmaradó **75 sort** egy korábbi szabály már kizárta. A negatív érték jelentése további forrásvizsgálatot igényelhet; önmagában nem bizonyítja, hogy hibás mérés vagy ténylegesen megtörtént fuvar.

Minden negatív viteldíjas sorban a `VendorID` értéke `2`. A **1 323 048** negatív viteldíjas sárga sor közül **917 352** esetben a `payment_type` `0` (69,34%), **256 965** esetben `4` (19,42%), **96 344** esetben `2`, **52 036** esetben `3`, és **351** esetben `1`. A [TLC 2025. márciusi sárga-taxi adatszótára](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) a `VendorID=2` értéket Curb Mobilityként, a `payment_type=0` értéket Flex Fare-ként, a `4` értéket vitatott fizetésként definiálja. Ezek a mezők szerinti megoszlások **nem bizonyítják**, miért negatív egy adott összeg, és nem állapítanak meg ok-okozati kapcsolatot. A negatív viteldíjas kategóriák gyakorisága ismert; a szolgáltató- és fizetési csoportokon belüli negatív arányt ez az elemzés nem állapította meg.

A 198 792 `nonpositive_local_duration` közül **196 658** esetben megegyezik a felvétel és a leadás időbélyege (98,93%), **2 134** esetben a leadás korábbi (1,07%). Ez a bontás minden forrásfájlra külön egyezik az elsőhibás kategória számával. Az `invalid_total_amount` az ismert, negatív vagy nem véges teljes összeget zárja ki; a hiányzó `total_amount` önmagában nem kizárási ok. A `duration_over_24_hours` a 24 óránál hosszabb UTC-ben számított időtartamra vonatkozik.

## Szolgáltatásonként és forráshónaponként

A cellákban a kizárt darabszám és az adott fájl betöltött soraihoz viszonyított arány szerepel.

| Forráshónap | Sárga | Zöld | Együtt |
| --- | ---: | ---: | ---: |
| 2025-01 | 146 518 (4,22%) | 207 (0,43%) | 146 725 (4,16%) |
| 2025-02 | 188 213 (5,26%) | 422 (0,91%) | 188 635 (5,20%) |
| 2025-03 | 231 417 (5,58%) | 532 (1,03%) | 231 949 (5,53%) |
| 2025-04 | 221 801 (5,59%) | 486 (0,93%) | 222 287 (5,53%) |
| 2025-05 | 390 087 (8,50%) | 507 (0,92%) | 390 594 (8,40%) |
| 2025-06 | 344 646 (7,97%) | 478 (0,97%) | 345 124 (7,89%) |
| **Összesen** | **1 522 682 / 24 083 384 (6,32%)** | **2 632 / 303 407 (0,87%)** | **1 525 314 / 24 386 791 (6,25%)** |

A sárga állomány kizárási aránya nagyobb; a két szolgáltatás összehasonlítását ez befolyásolhatja. A magasabb teljes májusi és júniusi arányt elsősorban a sárga állomány adja. A nullás vagy negatív időtartam elsőhibás aránya az összes forrássoron belül januárban 0,060%, júniusban 1,576%; ezért a havi változás nem vezethető vissza egyszerűen csak a növekvő fájlméretre. E számok önmagukban nem magyarázzák meg a változás okát.

## Az eredmények értelmezése

- **Fuvarszám és térkép:** a szabály bármelyik hibája az egész sort kiveszi a ténytáblából, így a KPI, az idősor és a térkép az elfogadott sorokat mutatja. A 6,25% kizárás nem bizonyítja, hogy ugyanekkora arányú tényleges kereslet hiányzik: különösen a negatív viteldíj lehet korrekció vagy más különleges forrásrekord.
- **Havi és szolgáltatási összehasonlítás:** az eltérő kizárási arányok miatt a nyers és a tisztított trendek, illetve a sárga–zöld arány eltérhetnek. Ennek pontos hatása idő- és zónaszinten külön vizsgálatot igényel.
- **Átlagos viteldíj és időtartam:** mindkét átlag ugyanazon elfogadott fuvarokból készül. A negatív viteldíjak és a nem pozitív időtartamok eltávolítása közvetlenül megváltoztatja az átlagok bemenetét; a torzítás iránya és helyes értelmezése a rekordok valódi jelentésétől függ.
- **Időjárás és előrejelzés:** a bemeneti kereslet az elfogadott fuvarok száma. Egy zóna–órában, ahol minden forrássor kiesik, a forecast rácsa nulla elfogadott fuvarral számolhat; ez nem bizonyítja a tényleges kereslet hiányát. Az időjárási kapcsolat és az előrejelzés is örökölheti a kiválasztás torzítását.

Nem módosítottuk automatikusan a szűrési szabályokat. Mielőtt egy kizárt kategóriát a fuvarszámba visszaengednénk, tisztázni kell, hogy az adott forrásrekord valódi utazást, korrekciót vagy hiányos mérést jelöl-e. Megfontolható külön elfogadási szabály a fuvarszámhoz, a viteldíjhoz és az időtartamhoz, de ezt a forrás értelmezése és további tesztek nélkül nem szabad tényként kezelni.

## Reprodukálás és ellenőrzés

A [részletes kategóriaszámok](rejection_counts.csv) a `service`, `source_month` és első hibás szabály szerinti számot tartalmazzák; a [viteldíjbontás](invalid_fare_components.csv) és a [negatív viteldíjak szolgáltató és fizetési kód szerinti megoszlása](negative_fare_attributes.csv) szabálysorrendtől független, ezért más kategóriákkal átfedhet; az [időtartambontás](nonpositive_duration_components.csv) a korábbi szabályoknak megfelelő sorokat bontja. A megfelelő SQL-lekérdezések a `reports/sql/rejection_analysis.sql`, `invalid_fare_components.sql`, `negative_fare_attributes.sql` és `nonpositive_duration_components.sql` fájlokban vannak. A teljes elsőhibás lekérdezés a helyi gépen körülbelül 8 percig tartott.
