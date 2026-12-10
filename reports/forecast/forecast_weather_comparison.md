# Előrejelzési és időjárási összehasonlítás

A 2025. január–júniusi teljes taxi- és időjárási adatokon, 263 földrajzi zónára és mindkét taxitípusra készült kísérlet. A célváltozó az elfogadott felvételi fuvarok száma zóna–szolgáltatás–helyi óra egységenként, a nulla keresletű órákat is beleértve. A MAE ezeknek az egységeknek az átlagos abszolút hibája; nem a teljes városra összegzett görbe hibája.

## Időrendi kísérlet és döntés

- **Validáció:** tanítás 2025. május 31-ig, értékelés június 1–16. között (201 984 egység). Ezen választottuk ki külön a heti átlagot vagy mediánt, illetve a vizsgált ML-változatokat.
- **Teszt:** azonos módszereket újratanítva június 16-ig, értékelés június 17–30. között (176 736 egység). Minden napon az azt megelőző nap tényleges keresletét ismertnek feltételezzük; a korábban tanított tesztmodell súlyai a teszt során nem változnak. A történeti időjárás korabeli elérhetősége és a TLC-adatok késleltetése miatt ez nem igazolt valós idejű üzemi helyzet.
- A heti baseline az előző négy azonos hétköznap és óra megfelelő zóna–szolgáltatás fuvarszámából készül. A medián a két középső érték átlaga négy rendelkezésre álló hét esetén; hiányzó óra kimarad.

| Módszer | Validációs MAE | Teszt MAE |
| --- | ---: | ---: |
| Négy hét átlaga – korábbi baseline | 1,986 | 2,217 |
| Négy hét mediánja – új baseline | **1,964** | **2,195** |
| Eredeti ML, egy időjárási pont | 2,196 | 2,251 |
| Ugyanaz az ML, öt időjárási pont | 2,217 | 2,273 |

A heti medián kiválasztása a teszt eredményének megtekintése előtt, a validáción történt. A teszten a korábbi baseline-hoz képest a MAE mintegy **1,0%-kal** kisebb. Ez kis, egyetlen 14 napos tesztből származó javulás, nem garantált jövőbeli teljesítmény. A dashboard és a július 1-jei becslés az új baseline-t használja, mert az összesített teszten az ML-nél is kisebb volt a hibája.

A négy vizsgált ML-változat között a validáción az eredeti egyhelyes, négyzetes hibára tanított modell volt a legjobb. A kerületi időjárás ugyanennél a modellnél rontotta az összesített MAE-t, ezért a közzétett ML továbbra is az eredeti egyhelyes változat. Az abszolút hibára tanított változatok validációs eredménye a [részletes táblázatban](validation.csv) látható; ezek nem kerültek tovább a végső modellbe.

A teszt eredményeinek első áttekintése után kísérletként az egyhelyes modell és a medián súlyozott átlagait is kipróbáltuk. A 25%-os modellarány eredménye validáción 1,959, a júniusi teszten 2,178. Mivel ezt a kísérletet az első teszteredmények ismeretében vetettük fel, ez a teszt már nem független bizonyíték erre a változatra. További, korábban nem vizsgált időszak szükséges; ezért a keverék nem került a dashboard előrejelzésébe.

## Zónák és időszakok

A dashboard új hibatáblája a tesztdátum-, kerület-, zóna- és taxitípusszűrőre újraszámítja a két közzétett módszer MAE-jét zónánként és szolgáltatásonként. A táblában helyileg jobb módszer különbözhet a július 1-i rangsorétól: az utóbbi továbbra is a teljes teszten győztes módszert választja. A teszt összesített MAE-táblája változatlanul a teljes 14 napot mutatja.

| Szolgáltatás | Régi heti átlag | Új heti medián | Egyhelyes ML | Öthelyes ML |
| --- | ---: | ---: | ---: | ---: |
| Green | 0,158 | 0,143 | 0,198 | 0,202 |
| Yellow | 4,276 | 4,247 | 4,304 | 4,345 |

A fenti szolgáltatásonkénti MAE-k az összes megfelelő tesztbeli zóna–óra átlagai. A green értéke alacsony, mert sok zóna–órában kevés vagy nulla fuvar van, nem azért, mert minden aktív zónában pontos. A heti medián 263 green zónából 217-ben, és 263 yellow zónából 156-ban adott kisebb MAE-t a heti átlagnál; az eltérések a további zónákban egyezhetnek vagy fordítva alakulhatnak. A zónák rangsora egy rövid periódust tükröz.

Részletek: [zóna és szolgáltatás](test_by_zone_service.csv), [nap és szolgáltatás](test_by_day_service.csv), [validáció](validation.csv), [teszt](test_overall.csv), [módszertani metaadatok](metadata.json).

## Öt időjárási hely összevetése

Az Open-Meteo történeti archívumból külön reprezentatív Manhattan, Bronx, Brooklyn, Queens és Staten Island pontot kértünk. A szolgáltató által visszaadott **rácspontok mind különböznek**; ezek modellezett/reanalízis-adatok, nem szükségképpen helyi mérőállomási mérések. A forrás és a visszaadott rácspontok elvét a [szolgáltató dokumentálja](https://open-meteo.com/en/docs/historical-weather-api). Minden 1–263 zónához kerülete pontját rendeljük; az EWR zóna Manhattan pontját kapja, a 264–265 nem földrajzi zóna kimarad ebből a vizsgálatból. Egy kerületen belül minden zóna ugyanazt az időjárást kapja.

A Manhattan-archívum óránként és a napi összesítésekben egyezik az eredeti warehouse-adattal; így az egy- és öthelyes kísérletek összevetése nem egy megváltozott Manhattan-adatsor különbségét méri. Az öthelyes betöltés `analysis.weather_site_hour` táblája 5 × 4 368 UTC-órát tartalmaz. A 2025. július 1-jei UTC-nap a június 30-i New York-i helyi nap végének lefedéséhez szükséges. A forrás-URL és SHA-256 a `analysis.weather_site_source` táblában található. A zóna–hely hozzárendelés külön táblában tárolt pillanatkép; a zónatörzs módosítása után a `weather-sites` jobot is újra kell futtatni.

Az ugyanazon **756 504 aktív földrajzi zóna–szolgáltatás–óra** közül **23 280-nál (3,08%)** más száraz/csapadékos besorolás adódott az egy- és öthelyes módszerrel. A dashboard időjárás-összehasonlítása mindkét módszernél ugyanazokat az aktív egységeket csoportosítja és az adott csoport átlagos fuvarszámát adja meg. A csoportok eltérő összetétele és egyéb tényezők miatt az eltérés nem bizonyítja az időjárás oksági hatását. Az új nézet nevezője aktív **zóna–szolgáltatás–óra**, így nem azonos a korábbi időjárásdiagram aktív órára számolt nevezőjével.

## Újrafuttatás

```powershell
python scripts/fetch_weather_multisite.py
docker compose exec dagster python -m dagster_project.run weather-sites
docker compose exec dagster python -m dagster_project.forecast_experiment
docker compose exec dagster python -m dagster_project.run forecast
Get-Content -Raw tests/test_multisite_weather.py | docker compose exec -T dagster python -
```

A letöltő meglévő archívumot nem ír felül; újrahasználáskor lenyomatot ír ki. A `forecast_experiment` a `data/archive/forecast_experiment/` mappába írja az eredményeket, és nem módosítja a közzétett forecast táblákat. A `forecast` job ettől külön frissíti azokat. A `reports/forecast` változat a dokumentált futás eredménye. Új forrásváltozat, más időszak vagy validáció esetén a kísérlet és a döntés újraértékelendő.
