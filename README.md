# Taximeter

Üzleti intelligencia házi feladat: a New York-i taxikereslet időbeli és térbeli változásainak elemzése, az időjárással való összefüggések feltárása és a kapacitástervezés támogatása.

[Bemutatóvideó](VIDEO/BI_video_D150JG.mp4)

[Dokumentáció](Uzleti_int_dokumentacio_D150JG.pdf)

## Specifikáció

### Adatforrások és időszak

- A NYC TLC sárga és zöld taxikra vonatkozó havi Parquet-fuvaradatai, 2025 januárjától júniusáig.
- TLC Taxi Zone Lookup CSV: zónák és kerületek.
- Open-Meteo Historical Weather API: óránkénti hőmérséklet, csapadék és szél, JSON formátumban.

### Adattárolás és modell

- Az eredeti Parquet-, CSV- és JSON-állományok archiválása.
- PostgreSQL-adattárház raw, staging és DWH/data mart rétegekkel.
- Dimenzionális modell: `fact_trip`, `fact_weather_hour`, `dim_date`, `dim_hour`, `dim_zone`, `dim_service`.
- Óránkénti, zóna és szolgáltatástípus szerinti aggregátumok.

### ETL/ELT

- A sárga és zöld taxiállományok paraméterezett, havi betöltése.
- A zónatörzs betöltése és a historikus időjárás lekérdezése.
- A sémák és időzónák egységesítése.
- Aggregátumok, dimenzió- és ténytáblák készítése, kulcsok feloldása.
- A kereslet-előrejelzés eredményének betöltése.
- Újrafuttatható időszakos betöltés, függőségkezelés és ütemezés.

### Riportok és döntéstámogatás

- Fuvarszám, utazási idő és átlagos viteldíj szolgáltatás, időszak és zóna szerint.
- Az időjárás és a kereslet kapcsolatának elemzése, napok és napszakok összehasonlításával.
- Tényleges és előre jelzett kereslet összevetése óránként és zónánként.
- Kiugró terhelési pontok, interaktív szűrők, KPI-k, térképes megjelenítés és lefúrás hónap → nap → óra, illetve kerület → zóna irányban.
- Napszaki, heti szezonális és időjárásalapú keresletbecslés; historikus baseline és gépi tanulási modell összehasonlítása MAE alapján.
- A kapacitás növelésére esetleg alkalmas zóna–idősáv párok azonosítása.

### Ellenőrzések

- Nyers és betöltött rekordszámok egyeztetése; hibás rekordok naplózása.
- Az ismételt futtatás duplikációmentességének ellenőrzése.
- dbt adatminőségi és referenciaintegritási ellenőrzések: egyediség, kapcsolatok, megengedett tartományok és nem null értékek.

### Technológiák

Dagster az ütemezéshez, függőségkezeléshez és futtatáshoz; Python és PyArrow a forrásadapterekhez; PostgreSQL a rétegzett adattárházhoz; dbt az inkrementális ELT-hez és adatminőséghez; scikit-learn az előrejelzéshez; Metabase a riportokhoz; Docker Compose a reprodukálható helyi futtatáshoz.

## Helyi futtatás

A futtatáshoz Docker Desktop (Linux-konténerek), Docker Compose, Python 3 és internetkapcsolat szükséges. A parancsok PowerShellben, a projekt gyökérkönyvtárából futtathatók.

### 1. Környezet indítása

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

A felhasználónak a `.env` fájlban meg kell adnia a `POSTGRES_PASSWORD`, a `METABASE_ADMIN_EMAIL` és a `METABASE_ADMIN_PASSWORD` értékét. Az utóbbi kettőt a dashboard importja használja. Meglévő Metabase-példány esetén a meglévő adminisztrátori fiók adatai szükségesek.

```powershell
docker compose up --build -d --wait
```

A [Dagster](http://localhost:3001) és a [Metabase](http://localhost:3002) helyben érhető el.

### 2. Adatbetöltés és feldolgozás

Az alábbi parancsok betöltik a zónatörzset és a teljes 2025. január–júniusi taxi- és időjárási adatokat. Ezután a dbt felépíti és ellenőrzi az adattárházat, a forecast job pedig elkészíti a másnapi keresletbecslést.

```powershell
docker compose exec -T dagster python -m dagster_project.run zones
if ($LASTEXITCODE -ne 0) { throw 'A zónatörzs betöltése sikertelen.' }

foreach ($index in 1..6) {
    $month = '2025-{0:D2}' -f $index
    docker compose exec -T -e TAXIMETER_TRIP_ROW_LIMIT=0 dagster python -m dagster_project.run monthly --month $month
    if ($LASTEXITCODE -ne 0) { throw "Sikertelen havi betöltés ($month)" }
}

docker compose exec -T dagster python -m dagster_project.run warehouse
if ($LASTEXITCODE -ne 0) { throw 'Az adattárház építése vagy ellenőrzése sikertelen.' }
docker compose exec -T dagster python -m dagster_project.run forecast
```

A teljes feldolgozás több tíz percig tarthat. A forrásfájlok a `data/archive/` könyvtárba kerülnek. A teljes állományon a dashboard szűrés nélküli fuvarszáma **22 861 477**.

### 3. Dashboard importálása

Az öthelyes időjárási összehasonlításhoz szükséges adatokat az import előtt kell betölteni.

```powershell
python scripts/fetch_weather_multisite.py
if ($LASTEXITCODE -ne 0) { throw 'Az öthelyes időjárás letöltése sikertelen.' }
docker compose exec -T dagster python -m dagster_project.run weather-sites
if ($LASTEXITCODE -ne 0) { throw 'Az öthelyes időjárás betöltése sikertelen.' }
python scripts/metabase_dashboard.py import
```

Az import létrehozza az adattárházi kapcsolatot és a dashboardot. A megnyitási címet a parancs kiírja. A Metabase felületén a **Taximeter** gyűjteményben található a dashboard.

### Újrafuttatás és mentés

A már betöltött teljes időszakon a `docker compose exec -T dagster python -m dagster_project.run historical-refresh --month 2025-06` parancs újratölti júniust, ellenőrzi az adattárházat, majd újraszámolja a becslést. A `refresh_historical_pipeline` havi ütemezés a Dagster felületén kapcsolható be.

A Metabase állapota a `python scripts/metabase_backup.py backup data/backups/metabase.dump` paranccsal menthető. A `python scripts/metabase_backup.py restore data/backups/metabase.dump` elkülönített adatbázisba tölti a mentést. Az élő példány átállításához a `--activate` kapcsoló szükséges.
