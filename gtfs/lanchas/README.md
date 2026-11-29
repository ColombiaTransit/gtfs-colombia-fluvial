# Lancha-feeds (statisch)

Bijgewerkte versies van drie lancha-feeds van ColombiaInfo (planner.colombiainfo.org, 2022). De oorspronkelijke feeds waren verlopen (calendar tot 31-12-2025).

**Geldigheid:** 1 december 2026 t/m 31 december 2027 · feed_version `2026-11-29`

> ⚠️ Voorlopig: deze feeds zijn nog niet door de MobilityData GTFS-validator gehaald. Een eigen controle (verwijzingen tussen bestanden, tijdsvolgorde, shape-eindpunten bij haltes) gaf geen fouten. Tijden komen uit reisgidsen en boekingssites, niet van de vervoerders zelf; boten vertrekken vaak pas als ze vol zijn. Let op: dit zijn maritieme diensten, buiten de fluviale scope van deze repo.

## Lancha_Taganga_Tayrona.gtfs.zip
- route_type 1000 → 4; "Tyrona" → Tayrona; haltenamen verbeterd (Taganga muelle, Cabo San Juan del Guía).
- Taganga 10:00 → Cabo San Juan 11:00; terug 16:00 → 17:00.
- `calendar_dates.txt`: sluitingen "Respira Tayrona" 2027 (1–15 feb, 1–15 jun, 19 okt–2 nov). **Aanname** volgens het patroon van 2025–2026; 2027 is nog niet officieel aangekondigd.
- Geen tarief (bronnen 100.000–150.000 COP).

## Lancha_Cartagena_Isla_Grande.gtfs.zip
- Muelle de la Bodeguita 09:00 → Isla Grande; terug 14:00 en 15:00 (~1 u, ~10 min tussen Isla Grande-muelle en Playa Libre).
- Tarief 65.000 COP enkele reis (`fare_attributes.txt`); havenbelasting ~29.000 COP bij vertrek niet inbegrepen.
- Ongebruikte shape `hl0e` verwijderd.

## Lancha_Tolu_Rincon_Mucura.gtfs.zip
- **Fout hersteld:** beide Rincón-ritten voeren Múcura → Rincón. Nu 08:00 Rincón → Múcura, 14:00 terug (omgekeerde shape). Rincón-tijden niet bevestigd in 2026.
- Tolú 08:30 → Múcura (via Isla Salamanquilla); terug 14:00 en 15:00.
- Nieuw: Múcura Express (Hotel Isla Múcura), Tolú 12:00, terug 10:00, USD 22 enkele reis.

## Bronnen
- geckoroutes.com Cartagena–Isla Grande (bijgewerkt 1 nov 2025); ferryscanner.com (2026)
- hotelislamucura.com (Múcura Express); colombiamove.com gids Tolú/San Bernardo (jun 2026)
- Parques Nacionales / Infobae / parquetayrona.org over sluitingen en heropening Tayrona (2026)

`enrich.py` is het script waarmee de feeds uit de originelen zijn gebouwd.
