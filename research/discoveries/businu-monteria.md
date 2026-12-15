# Businú – Montería (candidate, 15 December 2026)

Businú started regular service on 14 December 2026. This is a separate longitudinal river service, not the existing cross-river planchones feed.

## Sources
- Municipal station addresses (16 January 2025): https://www.monteria.gov.co/publicaciones/5406/alcalde-hugo-kerguelen-firmo-convenio-para-la-construccion-de-embarcaciones-de-businu-y-recibio-embarcaderos/
- Timetable, free initial service, both directions, 36 passengers, eight bicycles and maximum two-hour round trip: https://www.elespectador.com/economia/businu-asi-funciona-el-primer-transporte-fluvial-publico-en-monteria/
- Boarding pass announcement: https://www.chicanoticias.com/2026/12/13/businu-horarios-gratis/
- Existing local Supertransporte references: infraestructura_no_concesionada.geojson object 426 (old Villa Nueva planchón, right bank), 429 (duplicate coordinates, left bank); tourism route 18 and passenger routes 488/489 as historical river geometry references, not Businú shapes.

## Model
- Centro Verde (Carrera 1W / Calle 35, left bank), Calle 22 (Avenida Primera, right bank), Rancho Grande (Carrera 3W / Calles 8 and 9, left bank).
- Six confirmed departures from each terminal (06, 08, 10, 12, 14, 16), Monday through Friday. Twelve one-way trips, route_type 4, local timezone America/Bogota.
- No published intermediate timetable or verified travel time. Provisional 55 minutes one way, 2 minute intermediate dwell, remaining time distributed by river distance. Only origin departure is exact (timepoint=1); intermediate and destination times are timepoint=0. This is a modeling assumption, not an observed duration.
- Free initial fare; boarding pass required according to published announcement.
- Rolling three-month validity from the build date (not before start of service); weekday Colombian holidays excluded conservatively pending confirmation.
- Geometry from organization Overpass (OSM, ODbL). Addresses are projected to riverbank; reject distant or wrong-bank matches, discontinuous river centerline, implausible distances or wrong station order. Old Calle 22 planchón reference only checks vicinity, not exact new pier.
- The main GTFS validation/release workflow builds Businú on every run, retains the geometry review as an artifact, validates the generated ZIP with the other feeds and publishes the exact validated ZIP on main. The separate candidate workflow is available for manual diagnosis. Geometry remains address-derived and times estimated; publication does not imply field verification. Bikes are allowed (eight per vessel). Existing planchones are unchanged.
