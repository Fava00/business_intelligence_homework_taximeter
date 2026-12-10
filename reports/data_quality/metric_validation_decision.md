# A kizárási szabályok értékelése metrikánként

## Döntés

A vizsgálat alapján **egyelőre megtartjuk a jelenlegi szigorú szabályokat** a közzétett dashboardon és az előrejelzés bemenetében. A negatív viteldíjú, illetve azonos időbélyegű sorok között sok olyan található, amely egyéb mezői alapján fuvarnak tűnhet. A rendelkezésre álló adatokból azonban nem állapítható meg megbízhatóan, melyik sor tényleges fuvar, korrekció vagy más típusú rekord. Az automatikus visszavétel ezért kettős számlálást vagy hibás órához rendelést is okozhatna.

Ez óvatos, ideiglenes döntés, nem annak bizonyítása, hogy a kizárt sorok hibásak. A jelenlegi mutatók az **elfogadott rekordok** jellemzői; a forgalom tényleges mértékét alulbecsülhetik. Az alábbi alternatívák érzékenységvizsgálatok, nem kijavított igaz értékek. A warehouse, a Metabase és az előrejelzés ehhez a vizsgálathoz nem változott meg.

| Metrika | Jelenlegi döntés | Indok és korlát |
| --- | --- | --- |
| Fuvarszám, napi és órás kereslet, zónatérkép | Maradnak az összes ellenőrzésnek megfelelő rekordok. | A negatív díjas Flex Fare sorok egy része valódi fuvar lehet, de a sorok azonosítása és a negatív összeg értelme nem bizonyított. Az azonos időbélyegű sorok felvételi időpontja is bizonytalan lehet. Az eltérő havi és szolgáltatási kizárási arány torzíthatja az összehasonlításokat. |
| Átlagos viteldíj | Marad a nem negatív `fare_amount` átlaga az elfogadott rekordokon. A negatív értékeket nem alakítjuk pozitívvá vagy nullává. | A [TLC adatszótára](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) szerint a `fare_amount` a taxióra szerinti idő- és távolságalapú viteldíj. A `total_amount` más jelentésű, ezért nem helyettesítheti automatikusan. A Flex Fare esetében sem igazolt a negatív érték jelentése. |
| Átlagos időtartam | Marad a pozitív, legfeljebb 24 órás időtartam átlaga az elfogadott rekordokon. | Az azonos időbélyegből számított nulla perc nem értelmezhető megbízható utazási időként. A negatív viteldíjas sorok egy részének időtartama használható lehetne, de csak akkor, ha a sor valódi fuvar jellege tisztázódik. |
| Időjárás és kereslet összehasonlítása | Marad az elfogadott rekordokon alapuló összehasonlítás; az eltérő kizárás értelmezési korlát. | A kizárások időben és szolgáltatásonként eltérnek, ezért befolyásolhatják az összehasonlítást. A jelenlegi mutató az aktív órákat méri, és nem bizonyít oksági kapcsolatot. |
| Előrejelzés és kapacitási rangsor | Egyelőre a változatlan, elfogadott keresletsor marad a bemenet és a célérték. | A modell ugyanazt a szűrt keresletet tanulja és értékeli; ha a számolási szabály változik, az adatokat, az előrejelzést és a MAE-összehasonlítást is újra kell számolni. |

## A negatív viteldíjak jelentése és jellemzői

A 12 teljes, 2025. január–júniusi forrásfájlban **1 323 979** sorban negatív a `fare_amount`, és mindegyik `VendorID=2`. Ezekből **1 323 904** esetben az `invalid_fare` volt az első kizárási ok; további 75 sort korábbi szabály már kizárt. Az első hibán alapuló szám nem tartalmazza szükségképpen az összes többi hibát.

A [TLC sárga](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) és [zöld](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_green.pdf) adatszótára szerint a `payment_type=0` Flex Fare, a `4` vitatott fizetés. Nem találtunk a negatív `fare_amount` értelmét egyértelműen meghatározó hivatalos szabályt. A TLC [közlése szerint](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) az adatokat a szolgáltatók küldik be, és a pontosságuk nem garantált. Ezért sem egyetlen negatív értéket, sem az egész csoportot nem lehet bizonyított visszatérítésnek, hibának vagy tényleges fuvarnak nevezni.

Azonos szolgáltatóazonosító, felvételi és leadási időpont, két zóna, távolság, valamint ellentétes előjelű viteldíj alapján ugyanazon forrásfájlon belül **362 259** negatív díjas sorhoz találtunk pozitív díjas sort. Ebből **358 579** esetben a teljes összeg is ellentétes előjelű. Ez korrekciós jelleggel összeegyeztethető minta, de nem bizonyítja azt: nincs egyedi fuvarazonosító, ugyanaz a pozitív sor több negatív sorhoz is illeszkedhet, és más fájlban lévő párok kimaradhatnak.

A szigorú szabály szerint `invalid_fare` miatt elsőként kizárt sorokból **879 127** sárga Flex Fare rekordnak pozitív a `total_amount` értéke, és a többi jelenlegi vizsgált feltételnek is megfelel. E csoportban a medián időtartam **15,57 perc**, a medián távolság **2,31 mérföld**; az összehasonlításként vizsgált, egyéb feltételeknek megfelelő, pozitív teljes összegű és nem negatív viteldíjú **4 499 632** sárga Flex Fare rekordban ezek **15,38 perc**, illetve **2,40 mérföld**. Ugyanakkor a medián teljes összeg a két csoportban **3,97 USD**, illetve **22,87 USD**. Az eltérés magyarázata nem ismert; nem bizonyít hibát, viszont nem támasztja alá, hogy a negatív díj egyszerűen hiányzó érték. A vizsgált 879 127 sorból 589 521 viteldíja −4,75 USD. Ezek nem kontrollált, azonos időre vagy útvonalra illesztett csoportok.

Az összes negatív viteldíjú, pozitív teljes összegű Flex Fare sorhoz nem találtunk a fenti kulccsal pozitív díjas párt ugyanabban a fájlban. Ez nem bizonyítja, hogy mindegyik külön fuvar: a nem talált pár lehet más fájlban, eltérő mezőértéken vagy egyáltalán nem azonosítható módon is.

## Azonos időbélyegű sorok

A `nonpositive_local_duration` első kizárási ok **198 792** rekordot érint: ezek közül **196 658** esetben a felvétel és a leadás időbélyege azonos, **2 134** esetben a leadás korábbi. Az azonos időbélyegűek közül **196 586** sor a többi jelenlegi feltételnek megfelelne; közülük **189 900** pozitív távolságot, **181 226** pedig pozitív távolságot és eltérő felvételi és leadási zónát tartalmaz. Ezek tényleges mozgással összeegyeztethető jelek, de nem igazolják a rögzített időpontot vagy az önálló fuvar létét. E csoport mind a 24 órában előfordul, és 172 sor időpontja esik pontosan egész órára. A nulla percet nem használjuk időtartamként.

## Kiválasztott alternatívák hatása

Az alábbi összehasonlítás a felvételi időpont szerinti 2025. január–júniusra és mindkét szolgáltatásra vonatkozik. A kiindulás **22 861 477 elfogadott rekord**, átlagosan **19,521 USD** `fare_amount` és **16,654 perc**. A változtatott feltételen túl a jelenlegi többi ellenőrzést is megtartottuk. A negatív viteldíjat egyetlen alternatívában sem vesszük bele a viteldíjátlagba, és a nulla időtartamot sem az időtartamátlagba. A metrikák lehetséges eltérő nevezőit a CSV külön tartalmazza.

| Érzékenységi forgatókönyv | Számlált rekord | Változás | Átlagos viteldíj (USD) | Átlagos időtartam (perc) |
| --- | ---: | ---: | ---: | ---: |
| Jelenlegi szigorú szabály | 22 861 477 | – | 19,521 | 16,654 |
| A fenti 879 127 Flex Fare sor hozzáadása a számhoz és időtartamhoz | 23 740 604 | +3,85% | 19,521 | 16,678 |
| Minden elsőként negatív viteldíj miatt kizárt sor hozzáadása a számhoz és időtartamhoz, a negatív teljes összegtől is eltekintve | 24 185 381 | +5,79% | 19,521 | 16,660 |
| Az egyébként megfelelő, azonos időbélyegű sorok hozzáadása a számhoz és viteldíjhoz | 23 058 063 | +0,86% | 19,495 | 16,654 |
| A Flex Fare és azonos időbélyegű alternatíva együtt | 23 937 190 | +4,71% | 19,495 | 16,678 |

A teljes negatív díjas csoport felvétele nem javasolt: sok sor negatív teljes összegű és a fenti párosítás korrekciós mintát mutat. A Flex Fare-re szűkített változat hihetőbb vizsgálati forgatókönyv, de a jelentés bizonytalansága miatt ezt sem alkalmazzuk automatikusan. A két együttes csoport itt nem fedi egymást: az időbélyeg-forgatókönyv érvényes, nem negatív viteldíjat követel meg.

| Felvétel hónapja | Szigorú darabszám | További Flex Fare sor | További azonos időbélyegű sor |
| --- | ---: | ---: | ---: |
| 2025-01 | 3 376 825 | 81 393 (+2,41%) | 1 964 (+0,06%) |
| 2025-02 | 3 435 551 | 127 855 (+3,72%) | 5 108 (+0,15%) |
| 2025-03 | 3 964 832 | 140 442 (+3,54%) | 22 254 (+0,56%) |
| 2025-04 | 3 800 415 | 114 401 (+3,01%) | 34 638 (+0,91%) |
| 2025-05 | 4 256 655 | 213 248 (+5,01%) | 64 229 (+1,51%) |
| 2025-06 | 4 027 199 | 201 788 (+5,01%) | 68 393 (+1,70%) |

Az eltérés időben változik, így a szűrés a havi trendet is érintheti. Ez a táblázat **felvételi hónap**, míg a korábbi kizárási jelentés forrásfájl-hónap szerinti; ezek kis mértékben eltérhetnek. Szolgáltatás és felvételi hónap szerinti részletek: [metric_policy_comparison.csv](metric_policy_comparison.csv).

## Módszer, ellenőrzés és újrafuttatás

A PostgreSQL-ben a jelenlegi tény- és elutasítási nézetből készültek összegek. A 12 archivált Parquet-fájl SHA-256 lenyomata egyezett a sikeres teljes betöltés nyilvántartásával. A DuckDB-vel a fájlokból függetlenül számolt negatív viteldíjas és azonos időbélyegű csoportszámok a PostgreSQL-lel szolgáltatás és felvételi hónap szerint egyeztek; a megfelelő negatív díjas időtartamösszegek is egyeztek. A párosítás fájlonként történt. A reprodukció a jelenlegi forrásokra és dbt-szabályokra vonatkozik; új adatok vagy módosított szabályok esetén a számok és a vizsgálati SQL is felülvizsgálandó.

Dockerben futó PostgreSQL és a teljes, eredeti archívum mellett, a projekt gyökeréből:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r scripts/requirements-quality.txt
.\.venv\Scripts\python scripts/run_metric_sensitivity.py
.\.venv\Scripts\python scripts/run_quality_analysis.py
.\.venv\Scripts\python scripts/summarize_metric_policy.py
```

A PostgreSQL-szkript az alapértelmezett `taximeter` adatbázis-felhasználót használja; eltérő konfigurációnál módosítani kell. Csak tranzakciós ideiglenes táblát használ; a forrásfájlos elemzés olvasásorientált, a `reports/data_quality` eredményeit frissíti. A teljes futtatás hosszú lehet; a PostgreSQL- és DuckDB-lekérdezések ideiglenes tárhelye külön-külön 2 GB-ra korlátozott. Egyes forrásfájlos elemzések kiválaszthatók, például `python scripts/run_quality_analysis.py flex_policy`.

Ha később megbízható forrás tisztázza az érintett rekordok jelentését, a következő lépés metrikánkénti érvényességi jelzők és külön érvényes darabszámok/összegek bevezetése. Különösen fontos, hogy a jelenlegi átlagok `trip_count`-tal súlyoznak: ha a fuvarszám és a viteldíj vagy időtartam nevezője eltér, ezt a képletet is módosítani kell. Ezt követően a warehouse-t, dashboardot, teszteket, előrejelzést és MAE-értékelést együtt kell újraépíteni; a régi és új MAE eltérő célváltozó mellett nem hasonlítható közvetlenül össze.
