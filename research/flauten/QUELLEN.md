# Quellen zur Flauten-Seite

Abgerufen am 29. Dezember 2026. „Im Original gelesen“ heißt: Die genannte Seite oder Studie lag vor, der Wert steht dort.

## Definitionen

| Quelle | Was dort steht | Geprüft |
|---|---|---|
| **stromnetz-live.de**, Flauten-Kalender. <https://stromnetz-live.de/strommix> | „A-Flaute (Dunkelflaute): Wind < 12 % und Solar < 8 %“, je Kalendertag, bezogen auf die öffentliche Netzlast. Eine Begründung der Werte wird nicht genannt. | im Original gelesen |
| **Bundesnetzagentur** (2025): Study of electricity price peaks completed, SMARD, 3. November 2025. <https://www.smard.de/en/study-of-electricity-price-peaks-completed-218346> | „the generating capacity of wind and PV installations is continuously less than 15% of their installed capacity over a period of at least 48 hours“ | im Original gelesen |
| **Deutscher Wetterdienst** (2018): Pressemitteilung zur Klima-Pressekonferenz, 6. März 2018. <https://www.dwd.de/DE/presse/pressemitteilungen/DE/2018/20180306_pressemitteilung_klima_pk_news.html> | Ausgewertet wurde, wie oft „über einen Zeitraum von 48 Stunden […] die mittlere Energieproduktion aus Wind und Sonne unter zehn Prozent der Nennleistung blieb“. Für Deutschland mit Wind an Land, auf See und Photovoltaik im Mittel 2 Fälle pro Jahr. Die zitierte Stelle nennt das einen Musterfall, keine amtliche Definition der Dunkelflaute. | im Original gelesen |
| **Kaspar, F. et al.** (2019): A climatological assessment of balancing effects and shortfall risks of photovoltaics and wind energy in Germany and Europe. Adv. Sci. Res. 16, 119–128. <https://doi.org/10.5194/asr-16-119-2019> | Studie des Wetterdienstes: Auslastung unter 10 %, Zeitraum 1995 bis 2015, gleichmäßig verteilte Anlagen, je zur Hälfte Wind und Photovoltaik. | im Original gelesen |
| **Mockert, F., Grams, C. M., Brown, T., Neumann, F.** (2023): Meteorological conditions during periods of low wind speed and insolation in Germany. Meteorol. Appl. 30, e2141. <https://doi.org/10.1002/met.2141>, Vorabfassung <https://arxiv.org/abs/2212.04870> | „we define Dunkelflauten as periods with 48 h running mean capacity factors below a threshold of 0.06“. Die Grenze wurde so gesetzt, dass ähnlich viele Fälle pro Jahr herauskommen wie bei Kaspar et al. mit 0,1. | Vorabfassung gelesen |
| **Fraunhofer ISE**, zitiert bei ingenieur.de (2025). <https://www.ingenieur.de/technik/fachbereiche/energie/dunkelflaute-in-deutschland-das-passiert-ohne-wind-und-sonne/> | „wenn Wind- und Solaranlagen an zwei aufeinanderfolgenden Tagen weniger als 10 % des deutschen Strombedarfs decken“ | nur der Bericht; eine eigene Veröffentlichung des ISE mit diesem Wert wurde nicht gefunden |

## Daten

- **Erzeugung, Netzlast, installierte Leistung ab 2015:** Bundesnetzagentur | SMARD.de, CC BY 4.0. <https://www.smard.de>
- **Wind in 100 m Höhe und Einstrahlung:** ERA5, Copernicus Climate Change Service, über Open-Meteo, CC BY 4.0. <https://open-meteo.com>
- **Leistung 2000 bis 2014:** IRENA über Our World in Data. <https://ourworldindata.org>

## Speicher-Ansicht

| Annahme | Quelle | Geprüft |
|---|---|---|
| Speicherbestand rund 37 GWh | Mehr als 36 GWh laut Solarserver, 21. Dezember 2026. <https://www.solarserver.de/2026/12/21/deutschland-mehr-als-drei-millionen-batteriespeicher-installiert/> | im Original gelesen |
| 329 € je kWh | RWE Gundremmingen: 700 MWh, rund 230 Mio. €. <https://www.rwe.com/presse/rwe-generation/2025-10-29-im-bayerischen-gundremmingen-errichtet-rwe-den-groessten-batteriespeicher-deutschlands/> | im Original gelesen |
| 213 € je kWh | LichtBlick Röhrsdorf: bis zu 470 MWh, 100 Mio. €. <https://www.iwr.de/ticker/lichtblick-investiert-100-mio-euro-in-speicher-startschuss-fuer-lichtblicks-4-stunden-grossbatteriespeicher-in-sachsen-artikel7855> | im Original gelesen |
| Wallbox 1.995 € | Elli BiDi Charger, ohne Einbau. <https://www.electrive.net/2026/11/24/vw-und-elli-starten-v2g-angebot-bidi-wallbox-kostet-1-995-euro/> | im Original gelesen |
| Wallbox 2.095 € | BMW Wallbox Professional. <https://www.bmw.de/de/shop/ls/dp/physical-goods/903171> | nur als Suchtreffer, Seite nicht abrufbar |
| Industrie 3,5 GW | Umweltbundesamt (2015): Potentiale regelbarer Lasten, Climate Change 19/2015. <https://www.umweltbundesamt.de/publikationen/potentiale-regelbarer-lasten-in-einem> | im Original gelesen |
| 2,6 Mio. E-Autos | Kraftfahrt-Bundesamt, FZ 27.2, Stand 1. Oktober 2026 (`fleet/fleet_stock_periodic.csv`) | aus dem Datenbestand der Gallery |
| 15 Mio. E-Autos um 2035 | Fleet-Modell der Gallery, Deutschland, Pkw, Standardeinstellungen, Stand Dezember 2026: 14,6 Mio. Ende 2034, 16,6 Mio. Ende 2035. Modellrechnung, gesamter Bestand unabhängig von V2G. <https://leraffl.github.io/LeRaffl-Gallery/sources/fleet.html> | eigene Modellrechnung |
| 30 kWh je Auto, 4 Stunden Industrie je Flautentag, Marke von 60 % | eigene Annahmen | |
