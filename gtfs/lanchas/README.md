# Lanchas en planchones – statische GTFS-feeds

Statische GTFS-feeds voor boten in Colombia: drie maritieme lancha-diensten, drie rivierdiensten (chalupa's) en de kabelponten (planchones) van Montería. De zips zijn direct bruikbaar; de scripts in deze map bouwen ze opnieuw.

**Geldigheid:** bestaande statische feeds 1 december 2026 t/m 31 december 2027 · `feed_version` `2026-11-29` · tijdzone `America/Bogota` · route_type 4 (veerboot). Businú wordt per build gegenereerd met drie maanden geldigheid.

> ⚠️ **Validatie:** elke wijziging in `gtfs/` wordt door de MobilityData GTFS-validator gehaald (workflow `gtfs-validate-release.yml`). Daarnaast is er een eigen controle (unieke id's, verwijzingen tussen bestanden, tijdsvolgorde, shape-eindpunten bij haltes). Geen enkele dienstregeling komt rechtstreeks van een vervoerder. Boten vertrekken in de praktijk vaak pas als ze vol zijn.

## Overzicht

| Feed | Gebied | Soort | Routes | Ritten | Haltes | Tarief | Bron van de tijden |
|---|---|---|---:|---:|---:|---|---|
| `Lancha_Taganga_Tayrona.gtfs.zip` | Santa Marta – Parque Tayrona | maritiem | 1 | 2 | 2 | – | reisgidsen, boekingssites |
| `Lancha_Cartagena_Isla_Grande.gtfs.zip` | Cartagena – Islas del Rosario | maritiem | 1 | 3 | 3 | ✓ | boekingssites (2025–2026) |
| `Lancha_Tolu_Rincon_Mucura.gtfs.zip` | Golfo de Morrosquillo – San Bernardo | maritiem | 3 | 7 | 4 | ✓ | reisgids, hotel (2026) |
| `Businu_Monteria.gtfs.zip` | Río Sinú, Montería | fluviaal (rivierbus) | 1 | 12 | 3 | gratis | gepubliceerde afvaarten; geschatte vaartijden |
| `Planchones_Monteria.gtfs.zip` | Río Sinú, Montería | fluviaal (kabelpont) | 14 | 56 | 28 | – | frequentie (elke 5 min), deels aangenomen |
| `Lancha_Leticia_Puerto_Narino.gtfs.zip` | Amazone | fluviaal | 1 | 6 | 2 | – | makelaar (2026) |
| `Lancha_Barrancabermeja.gtfs.zip` | Magdalena Medio | fluviaal | 15 | 41 | 11 | – | vergunningen Supertransporte (zonder datum) |
| `Lancha_El_Banco.gtfs.zip` | Magdalena, El Banco en brazo de Loba | fluviaal | 12 | 37 | 11 | – | vergunningen Supertransporte (zonder datum) |

De drie maritieme feeds vallen buiten de fluviale scope van deze repo, maar staan hier omdat ze uit dezelfde ColombiaInfo-bron komen.

## Opnieuw bouwen

Alle scripts met `python3 -I`, vanuit de root van de repo.

| Feed | Script | Invoer |
|---|---|---|
| Taganga, Cartagena, Tolú | `enrich.py <feeds_dir> <out_dir>` | de uitgepakte ColombiaInfo-feeds (2022), niet in de repo |
| Businú | `build_businu.py <out_dir>` | eigen Overpass, Supertransporte object 426 als referentie; zie [bronnen](../../research/discoveries/businu-monteria.md) |
| Planchones | `planchon_landings.py <overpass.json> <landings.json>` en `build_planchones.py <oude_feed_dir> <landings.json> <out_zip>` | ColombiaInfo-feed "Planchon" en een Overpass-export van straten en rivier in Montería |
| Leticia – Puerto Nariño | `build_leticia.py <out_zip>` | `data/processed/supertransporte/` |
| Barrancabermeja | `build_barrancabermeja.py <out_zip>` | `data/processed/supertransporte/`, `research/generated/candidate_routes.csv` |
| El Banco | `build_el_banco.py <out_zip>` | `data/processed/supertransporte/`, `research/generated/candidate_routes.csv` |

## Validatie en releases

De workflow `.github/workflows/gtfs-validate-release.yml` haalt de nieuwste MobilityData GTFS-validator op en genereert Businú, verzamelt de bestaande zips en valideert alle acht feeds met `scripts/validate_gtfs.py`.
- **Pull request:** alleen validatie. De samenvatting staat op de jobpagina; de volledige rapporten (report.html per feed) staan bij de run als artifact `gtfs-validation`.
- **Push naar main of handmatig starten:** als geen enkele feed een ERROR heeft, publiceert de workflow een release `gtfs-<datum>-<run>` met alle exact gevalideerde zips (inclusief Businú), de validatierapporten en de samenvatting. Waarschuwingen houden een release niet tegen.
- Heeft één feed een ERROR, dan komt er geen release.

## Afspraken

- **Bronnen per feed** staan hieronder; elke aanname is **vet** als aanname gemarkeerd.
- **Geen verzonnen ritten.** Waar een bron maar één richting geeft, ontbreekt de andere (Barrancabermeja, El Banco).
- **Vaartijden** komen uit een bron waar die er is; anders geschat en zo vermeld.
- **Laagwater** is geen reden om ritten weg te laten; opschortingen met een bron wel.
- **Agencies:** waar niet bekend is welk bedrijf welke afvaart vaart, staan de vervoerders samen als één agency. Een `agency_url` is verplicht in GTFS; zonder eigen website verwijst die naar planner.colombiainfo.org.
- **Geen persoonsgegevens:** geen namen van natuurlijke personen of NIT's.

## Open punten

- Waarschuwingen uit de validator nalopen (vooral `missing_bike_allowance` en `missing_feed_contact_email_and_url`).
- El Banco: terugritten (ook op de uurdiensten naar Barranco de Loba en El Peñón); de dorpsroutes zonder gevonden aanlegplaats (Palenquito, Los Cerritos, Puerto Rico).
- Barrancabermeja: terugritten uit Puerto Berrío, El Banco, Magangué en San Rafael; actuele vertrektijden (bijv. via een derecho de petición); tussenstops.
- Leticia – Puerto Nariño: tarief, en of de terugvaart korter duurt.
- Tayrona: sluitingsdata 2027 bevestigen zodra Parques Nacionales ze aankondigt.
- Fijnere shapes langs de rivier (OSM).

## Details per feed

### Lancha_Taganga_Tayrona.gtfs.zip
- route_type 1000 → 4; "Tyrona" → Tayrona; haltenamen verbeterd (Taganga muelle, Cabo San Juan del Guía).
- Taganga 10:00 → Cabo San Juan 11:00; terug 16:00 → 17:00.
- `calendar_dates.txt`: sluitingen "Respira Tayrona" 2027 (1–15 feb, 1–15 jun, 19 okt–2 nov). **Aanname** volgens het patroon van 2025–2026; 2027 is nog niet officieel aangekondigd.
- Geen tarief (bronnen 100.000–150.000 COP).

### Lancha_Cartagena_Isla_Grande.gtfs.zip
- Muelle de la Bodeguita 09:00 → Isla Grande; terug 14:00 en 15:00 (~1 u, ~10 min tussen Isla Grande-muelle en Playa Libre).
- Tarief 65.000 COP enkele reis (`fare_attributes.txt`); havenbelasting ~29.000 COP bij vertrek niet inbegrepen.
- Ongebruikte shape `hl0e` verwijderd.

### Lancha_Tolu_Rincon_Mucura.gtfs.zip
- **Fout hersteld:** beide Rincón-ritten voeren Múcura → Rincón. Nu 08:00 Rincón → Múcura, 14:00 terug (omgekeerde shape). Rincón-tijden niet bevestigd in 2026.
- Tolú 08:30 → Múcura (via Isla Salamanquilla); terug 14:00 en 15:00.
- Nieuw: Múcura Express (Hotel Isla Múcura), Tolú 12:00, terug 10:00, USD 22 enkele reis.

### Planchones_Monteria.gtfs.zip (fluviaal)
Planchones zijn houten kabelponten zonder motor die de río Sinú in Montería oversteken; de stroming duwt ze langs een staalkabel naar de overkant. Ze varen zodra er passagiers zijn, zonder dienstregeling, en worden stilgelegd bij hoog water.
- Bron: ColombiaInfo-feed "Planchon" (2022; 3 planchones, verlopen 1-8-2025, tarief 500 **USD**, ontbrekende richtingen).
- **14 planchones** (was 3) op het malecón uit Supertransporte, *Caracterización fluvial Córdoba* (bezoeken 2020–2022), met straatverwijzing (calle N met Avenida Primera / Carrera 1W). "El Sinú" uit de oude feed is weggelaten: niet in de Supertransporte-lijst en vrijwel op dezelfde plek als La Esmeralda.
- Haltes rechteroever: kruising Calle N × Avenida 1 in OSM, geprojecteerd op de rivieroever. Linkeroever: loodrecht over de rivier (kabelpont), omdat de straatnummering op de linkeroever niet gelijkloopt. Oversteek 120–215 m. **Afgeleid, niet ingemeten.**
- Agencies: Transbordamos Sinú S.A.S. (8 planchones volgens Supertransporte) en planchoneros independientes.
- Beide richtingen; `frequencies.txt` elke 5 min (`exact_times=0`), rit 5 min. Bedrijfstijden van La Esmeralda en Estrella del Sinú uit de oude feed; voor de overige 12 is ma–za 05:00–22:00 en zo 06:00–21:00 een **aanname**.
- Feestdagen 2026–2027 (Ley Emiliani, zelf berekend) rijden als zondag (`calendar_dates.txt`).
- Tarief verwijderd: geen actuele bron gevonden. route_short_name 287/222 uit de oude feed behouden.
- Niet gemodelleerd: Businú (rivierbus Rancho Grande – Calle 22 – Centro Verde, start aangekondigd voor de eerste week van december 2026).
- Scripts: `planchon_landings.py` (haltes uit Overpass-export van straten en rivier) en `build_planchones.py`.

### Lancha_Leticia_Puerto_Narino.gtfs.zip (fluviaal)
Nieuwe feed, niet uit ColombiaInfo. Expreso fluvial (chalupa) Leticia – Puerto Nariño, ongeveer 70 km over de Amazone en de Loretoyacu.
- **Agency:** één agency voor de drie vervoerders die de route in 2026 bedienen: Transfluviam, Expresos Unidos Tres Fronteras en Líneas Amazonas (Supertransporte, brief van 22 juli 2026). Een reisgids zegt dat ze om beurten varen; welk bedrijf welke afvaart heeft, is niet bekend.
- **Tijden (dagelijks):** Leticia 09:00, 12:00 en 14:00; Puerto Nariño 10:00, 13:30 en 15:30. Bron: makelaar getmyboat (aanbod 2026).
- **Vaartijd:** 1 u 45. Voor de terugweg (stroomafwaarts, vermoedelijk sneller) is dezelfde tijd **aangenomen**.
- **Andere tijden in de bronnen:** de vergunde dienstregeling van Transportes Amazónicos in de Supertransporte-routelaag noemt 08:00, 10:00 en 14:00. Een oudere reisgids noemt vertrek uit Puerto Nariño om 07:30, 11:00, 14:00 en 16:00.
- **Haltes:** Malecón turístico de Leticia en Muelle flotante de pasajeros in Puerto Nariño (Supertransporte, infraestructura no concesionada).
- **Shape:** Supertransporte-routelaag, 13 punten. **Grof**: de lijn snijdt bochten af.
- **Geen tarief:** geen actuele bron gevonden. Een reisgids noemt 24.000 COP (oud), een hostelsite 31.000 COP (zonder datum). Toeristenbelasting Puerto Nariño apart, ongeveer 20.000 COP.
- **Niet gemodelleerd:** verstoringen bij laagwater (ongeveer aug–okt) en stops onderweg (Macedonia, Mocagua, Amacayacu).
- Script: `build_leticia.py` (leest `data/processed/supertransporte/`).

### Lancha_Barrancabermeja.gtfs.zip (fluviaal)
Nieuwe feed: de chalupa's van en naar Barrancabermeja op de Magdalena (Magdalena Medio). Het is de eerste feed voor de Magdalena-corridor.
- **Inhoud:** 15 routes, 41 dagelijkse ritten, 11 haltes.
- **Agencies:** Cootransfluviales, Transportadora San Pablo Ltda. en Cootragam.
- **Tijden:** de vergunde dienstregeling per route uit de Supertransporte-routelaag. De laag heeft geen datum; de tijden zijn niet met een actuele bron vergeleken. Op de website van Cootransfluviales staan geen vertrektijden.
- **Richtingen:** de tijden zijn vertrektijden vanaf de eerste plaats van de vergunning.
  - Voor heen-en-terugroutes geeft de laag maar één reeks tijden. Er is **geen terugrit verzonnen**.
  - Richting Barrancabermeja staan alleen de ritten die een eigen vergunning met tijden hebben: Cantagallo, Puerto Wilches, Cerro de Burgos/Simití (Cootragam) en Gamarra (Cootragam).
  - Vanuit Puerto Berrío, El Banco, Magangué en San Rafael ontbreekt de terugweg dus.
- **Vaartijd:** **aangenomen** 40 km/u over de routelijn, afgerond op 5 minuten. Bijvoorbeeld Barrancabermeja – San Pablo 1 u 15, – El Banco 6 u 25, – Magangué ongeveer 10 u. Er zijn geen tussenstops gemodelleerd.
- **Haltes:**
  - Terminal fluvial Yuma, met een nieuwe drijvende steiger sinds 2024. Voor de route van Transportadora San Pablo begint de routelijn 1,3 km verderop; die rit is toch aan Yuma gekoppeld.
  - Overige haltes zijn geregistreerde aanlegplaatsen van Supertransporte of aanlegplaatsen uit OSM.
  - San Rafael de Chucurí ligt bij benadering: de plaatsnaam op de rivier.
  - Simití wordt bediend via de haven van Cerro de Burgos.
- **Shapes:** de routelijnen uit de laag, grof (tot ~8 km tussen punten).
- **Laagwater:** niet als reden genomen dat er niet gevaren wordt; er zijn geen ritten weggelaten.
- **Bekende kanttekeningen:**
  - De steiger (boya) van Puerto Wilches is in februari 2025 gezonken; herstel is niet bevestigd.
  - De terminal van Magangué is sinds 2021 dicht; daar wordt van informele punten gevaren.
- **Niet opgenomen:**
  - Cootraimag Magangué – Barrancabermeja (om de dag, onduidelijk welke dagen).
  - Gamarra – Cerro Burgos (Cootragam), opgeschort sinds september 2026.
  - Geen tarieven.
- Script: `build_barrancabermeja.py` (leest `data/processed/supertransporte/`, `research/generated/candidate_routes.csv`).

### Lancha_El_Banco.gtfs.zip (fluviaal)
Nieuwe feed: de chalupa's van en naar El Banco (Magdalena) en de dorpen langs de brazo de Loba. De werkwijze is dezelfde als bij Barrancabermeja.
- **Inhoud:** 12 routes, 37 ritten, 11 haltes.
- **Agencies:** Cootraflucap, Astrapacape, Cootransfluter, Cootraflurmag en Cootragam.
- **Uurdiensten:**
  - El Banco → Barranco de Loba van 06:00 tot 17:00 (Cootraflucap).
  - El Peñón → El Banco van 06:00 tot 16:00, een oversteek van ongeveer 3 km (Astrapacape).
- **Dorpsroutes (één ochtendboot naar El Banco):**
  - 05:00 uit El Pozón, La Victoria en Las Cochitas.
  - 06:00 uit El Sudán.
  - 06:30 uit Altos del Rosario en La Pacha.
  - 07:30 uit Río Viejo.
  - 10:00 uit Las Minas de Santa Cruz, alleen op maandag, woensdag en vrijdag.
- **Verder:** El Banco → Magangué om 07:00, 09:00, 11:00 en 13:00 (Cootraflurmag), en Gamarra → El Banco om 07:00 en 15:15 (Cootragam).
- **Tijden en richtingen:** de vergunde dienstregeling uit de Supertransporte-laag, zonder datum. Het zijn vertrektijden vanaf de eerste plaats van de vergunning; **er zijn geen terugritten verzonnen**. Ook de uurdiensten staan er dus maar in één richting in.
- **Vaartijd:** **aangenomen** 40 km/u over de routelijn, minimaal 10 minuten. Barranco de Loba 25 min, Magangué 3 u 30, Gamarra 2 u 20.
- **Haltes:**
  - **El Banco:** één halte, het muelle van Cootraflucap (met wachtruimte en taquilla). Daar liggen meerdere aanlegplaatsen binnen 300 m van elkaar.
  - **Altos del Rosario:** La Pacha en Altos del Rosario vertrekken volgens de routelijnen van dezelfde aanlegplaats.
  - **Las Minas de Santa Cruz:** de routelijn begint bij het muelle van Barranco de Loba, dus die halte is gebruikt.
  - **Bij benadering:** El Pozón, La Victoria en El Sudán liggen op de plaatsnaam aan de oever (OSM). Las Cochitas ligt op het beginpunt van de routelijn; in OSM heet de dichtstbijzijnde plaats Las Conchitas, ruim 2 km verderop.
  - **Magangué:** het Embarcadero Sector Naviera. De terminal is sinds 2021 dicht, er wordt van informele punten gevaren.
- **Niet opgenomen:**
  - Barrancabermeja – El Banco, die al in `Lancha_Barrancabermeja.gtfs.zip` zit.
  - Cootraimag Magangué – El Banco (om de dag, onduidelijk welke dagen).
  - De dorpsroutes uit Palenquito, Los Cerritos en Puerto Rico (geen aanlegplaats of plaats gevonden).
  - Tarieven.
- Script: `build_el_banco.py`.

## Bronnen
- Supertransporte, Caracterización Córdoba (https://www.supertransporte.gov.co/documentos/2022/Julio/Puertos_05/13.Cordoba.pdf); El Heraldo (2017, 2019) over werking en aantallen planchones; OpenStreetMap (© OSM-bijdragers, ODbL)
- geckoroutes.com Cartagena–Isla Grande (bijgewerkt 1 nov 2025); ferryscanner.com (2026)
- hotelislamucura.com (Múcura Express); colombiamove.com gids Tolú/San Bernardo (jun 2026)
- Parques Nacionales / Infobae / parquetayrona.org over sluitingen en heropening Tayrona (2026)
- Supertransporte, brief 22 juli 2026 over de route Puerto Nariño – Leticia (https://www.supertransporte.gov.co/documentos/2026/Septiembre/DPPP_01/20266300465041.pdf); getmyboat.com (Leticia – Puerto Nariño, 2026); Supertransporte-routelaag en infraestructura no concesionada (data/processed)
- Supertransporte-routelaag rutas_fluvial_pasajeros (vergunde tijden Magdalena Medio); cootransfluviales.com (kantooruren Terminal Yuma, geen dienstregeling); Vanguardia (2024, muelle flotante Yuma; 2025, boya Puerto Wilches)
