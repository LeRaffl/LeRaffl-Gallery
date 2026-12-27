# BEV Trajectories Gallery — Architektur-Brief für EAM-Modellierung in ADOIT

> **Auftrag an die nächste Claude-Session:** Modelliere das unten beschriebene System in ADOIT als ArchiMate-konformes Architekturbild. Erzeuge Application Components, Application Interfaces, Data Objects, Business Processes, Technology Services und Actors mit den entsprechenden Beziehungen. Ziel: ein vollumfängliches Übersichtsdiagramm das technische **und** fachliche Sicht abbildet. Bei Unklarheiten frag nach — der ursprüngliche Architekt ist verfügbar.

---

## 1. Zweck und Geschäftskontext

**Was das System tut:** Veröffentlicht für ~61 Länder visuelle Extrapolationen zur Marktdurchdringung von Elektrofahrzeugen (BEV/PHEV/ICE) bei Neuzulassungen, basierend auf monatlichen Registrierungsdaten. Pro Land werden vier Charts erzeugt (BEV-Trajektorie, ICE/BEV/PHEV-Kombination, Transition-Time-Erwartung, 12-Monats-Trailing Marktanteile pro Antriebsart). Die Charts laufen auf einer öffentlichen GitHub-Pages-Seite, sind monatlich aktualisiert, und werden über soziale Medien (X, Bluesky) referenziert.

**Wer es nutzt:**
- **Öffentlichkeit / Datenjournalismus / Forschung:** Konsumiert Charts auf der Page, kann Threshold-Tabellen vergleichen, FAQs lesen, Feedback geben, Datenkorrekturen einreichen.
- **Maintainer (eine Person, GitHub-User `LeRaffl`):** Pflegt Rohdaten, reviewt eingereichte PRs, mergt, triggert Re-Renders, betreut den FontAwesome/Flag-Asset-Bestand.
- **Automatisierte Bots:** GitHub Actions (Manifest-Build, Render-Action), Cloudflare Worker (Feedback-Proxy, Submit-Proxy).

**Geschäftsfähigkeiten:**
1. *Datenerfassung* (Maintainer + Public-Submit)
2. *Modellbildung* (gewichtete Regression pro Land, byte-stabil reproduzierbar)
3. *Visualisierung* (vier kanonische Plots pro Land/Variante)
4. *Publikation* (statische Seite via GitHub Pages)
5. *Community-Interaktion* (Feedback, Q&A, Datenkorrektur-Vorschläge)

---

## 2. Actors / Akteure

| Actor | Typ | Rolle |
|---|---|---|
| Public Visitor | Human, anonym | Konsumiert Charts; kann Feedback und Submits absenden |
| Maintainer (`LeRaffl`) | Human, autorisiert | Merge-Rechte, Action-Trigger, PAT-Inhaber |
| GitHub Actions Runner | Automation | Führt Manifest-Build und Country-Render aus |
| Cloudflare Worker | Automation, hosted | Vermittelt Page ↔ GitHub API |
| ACEA (live) | Externe Datenquelle | `fetch-acea.yml` (Whole) und `fetch-acea-cv.yml` (Vans/HDV/Buses) für viele EU-Länder |
| Sonstige nationale Quellen | Externe Datenquelle | Pro-Land-spezifisch (KBA für DE, ofv.no für NO, JADA für JP, etc.) |

---

## 3. Application Components (das System-Inventar)

### 3.1 Static Web Frontend
- **Name:** `LeRaffl-Gallery Page`
- **Tech:** Single-File HTML/CSS/JS (`index.html`, ~13.600 Zeilen), kein Build-Step, keine Frameworks
- **Hosted on:** GitHub Pages (`https://leraffl.github.io/LeRaffl-Gallery/`)
- **Navigation** *(Redesign 2026-09, PR #218)*: vier Haupteinträge mit Unterzeile statt der früheren flachen Leiste — **Charts** (`#gallery`), **Map** (`#worldmap`), **Rankings** (Thresholds / Durations / Time Interval), **Tools** (Builder / Compare / Raw Data / Fleet / Data freshness / Submit Data / Data sources). FAQ und Feedback stehen bewusst nicht in der Leiste (FAQ über About, Feedback über FAB und Emoji-Cluster). **Alle 14 Sections und sämtliche `#hash`-Anker sind unverändert** — deshalb funktionieren alte Links und die in Feedback-Issues gespeicherten `context.hash` weiterhin.
- **Tabs/Module:**
  - Gallery (rendert die PNGs aus `manifest.json`)
  - Thresholds (Tabelle: wann erreicht jedes Land 20%/50%/80% BEV-Anteil)
  - Durations (Tabelle: wie viele Jahre für Übergänge erwartet)
  - Time Interval (Intervall-Chart From%→To% je Land)
  - Builder (interaktiver "What-if"-Modus; plottet echte Monatsdaten, ICE und PHEV zeichnen immer — der frühere "Show ICE & PHEV"-Schalter ist entfallen)
  - Compare (beliebig viele Kurven; die ersten drei bleiben beschriftet, weitere nur als gefittete Kurve mit Namen im Hover)
  - Raw Data (die Messreihen hinter einem Land als Tabelle)
  - Fleet (Bestand-Extrapolationen, eigener CSV-Datensatz unter `fleet/`)
  - (Data freshness ist seit Dezember 2026 Teil des Quellen-Tabs `#sources`; `#schedule` leitet dorthin um.)
  - World Map (Choroplethe nach BEV-Anteil, **mit Variantenauswahl** — nicht mehr nur Whole-Market-Pkw)
  - About (Landing-Section, Default-Tab)
  - FAQ
  - **Submit Data** *(neu in PR #12)*: Formular für neue Datenpunkte und Korrekturen
  - Feedback & Questions (Issue-basierter Diskussions-Thread)
- **Entry Point:** `index.html` lädt `manifest.json` für die Galerie, `params.csv` für Modell-Parameter, `weights.csv` für gewichtete Aggregate und seit dem Redesign zusätzlich **`series/index.json` sowie `series/<slug>.json` zur Laufzeit** (Raw Data und der Hero-Chart). Damit hängt der Lesepfad an der Ausgabe von `scripts/build_series.py`. Compare liest dagegen weiterhin `data/<Country>.csv` direkt.
- **Landing/Hero:** handgeschriebener Inline-SVG-Chart (kein Plotly, damit der erste Paint nicht auf die Bibliothek wartet). Das „Heimatland" kommt aus der Browser-Zeitzone (`Intl.DateTimeFormat().resolvedOptions().timeZone`), Fallback Deutschland — **kein IP-Lookup, keine Standortabfrage**. Fällt `params.csv` aus, blendet sich die Figur aus und die Seite läuft weiter. Das Suchfeld daneben spiegelt in das echte Gallery-Filterfeld und springt bei Enter auf `#gallery`.

### 3.2 Cloudflare Worker — Edge-Vermittler
- **Name:** `leraffl-gallery-feedback` (Endpoint: `https://leraffl-gallery-feedback.xgwvfz7nrb.workers.dev`)
- **Rolle:** Einziger Brücken-Bauteil zwischen statischer Page und schreibenden GitHub-Operationen. Hält das GitHub-PAT-Secret. Macht CORS, Rate-Limiting (3/Stunde/IP über Cloudflare KV), Honeypot-Spam-Filter.
- **Endpoints:**
  - `GET /issues` — Listet Feedback-Issues, Cache 60 s
  - `POST /issues` — Nimmt Feedback-Formular entgegen, erstellt Issue
  - `POST /submissions` *(neu)* — Nimmt Datenpunkt-Submissions entgegen, upsertet in `data/<Country>.csv` per Branch + PR gegen master
- **Tech:** JavaScript (Workers Runtime), KV-Binding `RATE_KV`
- **Secrets:** `GITHUB_TOKEN` (Fine-grained PAT)

### 3.3 R Render-Pipeline
- **Name:** `Country Render Pipeline`
- **Standort:** Verzeichnis `R/`
- **Module:**
  - `R/data.R` — CSV-Loader, Share-Derivation, Trailing-12-Monate-Aggregation. Definiert Aggregations-Regeln: EREV→PHEV nur für 3-Kurven-Plot; HEV/MHEV/Petrol/Diesel/Gas/CNG/LPG → ICE. TTM startet erst wenn jede Spalte 12 vollständige Monate hat.
  - `R/fit.R` — Gewichtete Regression mit Time-History-Loop (`reg`/`reg_ice`/`optim` Aufrufe). **Mathematik byte-identisch zu historischer R-Implementation; darf nicht geändert werden** weil ältere Threshold-Werte reproduzierbar sein müssen.
  - `R/plots.R` — Vier ggplot2-Konstruktoren (BEV-Trajektorie, ICE/BEV/PHEV, Transition-Timer, TTM-Stack). Country-agnostisch über `meta`-Argument.
  - `R/upsert.R` — Line-level Upsert für `params.csv`/`weights.csv` (nur jeweils eine Zeile pro Lauf, kein Format-Drift in fremden Zeilen).
  - `R/render_country.R` — Entry-Point: `Rscript R/render_country.R <Country> [<Variant>]`. Lädt Daten, fittet, rendert vier PNGs nach `images/<period>/`, upsertet `params.csv` + `weights.csv` und schreibt `bands/<slug>.json` (Konfidenz-, Prognose- und Toleranzband fürs Frontend, `R/bands.R`; siehe `docs/architecture/44-uncertainty-bands.md`).
- **Lokale Ausführung:** Maintainer kann das Skript jederzeit in RStudio laufen lassen, Output landet identisch im Repo.
- **CI-Ausführung:** Über Render Action (siehe 3.5).

### 3.4 R Manifest-Builder
- **Name:** `Manifest Builder`
- **Datei:** `build_manifest.R`
- **Funktion:** Scannt `images/`, extrahiert Country/Variant/Period/Type pro PNG-Dateinamen, schreibt `manifest.json` (Index für die Gallery-Anzeige).

### 3.5 GitHub Actions
- **`Build manifest` (`.github/workflows/build-manifest.yml`):** Triggert auf Push zu `images/**` oder `build_manifest.R`. Installiert R, ruft `build_manifest.R`, committet `manifest.json`. Cron-Fallback täglich 03:17 UTC. Dispatcht nach dem Commit `build-source-pages.yml` (nur master), damit Quellseiten und Country Briefs jedem Render folgen.
- **`Render country charts` (`.github/workflows/render-country.yml`):** Manueller Trigger via Actions UI (`workflow_dispatch`) plus reusable `workflow_call`-Eintrittspunkt (nur noch vom Multi-**Country**-Fetcher ACEA genutzt). Inputs `country`, `variant` **und `variants`** (optionale pipe-separierte Liste — überschreibt `variant`; so schicken die Single-Country-Fetcher alle betroffenen Varianten in EINEM Dispatch). Installiert R + Pakete, rendert die Varianten der Liste **seriell in einem Lauf** (`R/render_country.R` je Variante), committet `images/`+`params.csv`+`weights.csv`+`posts/`+`bands/` einmal über `scripts/commit_render.py` (wiederholt einen abgelehnten Push und führt die gemeinsamen CSVs zeilenweise zusammen, damit parallele Renders sich nicht verdrängen), dispatcht `build-manifest.yml` explizit und färbt den Lauf rot, falls eine Variante failt (erfolgreiche werden trotzdem committet). Jeder Fetcher-Render erscheint dadurch als ein eigener `Render: <Land>`-Lauf in der Actions-Historie (statt als verschachtelte Matrix im Fetcher-Lauf).
- **`Build source pages` (`.github/workflows/build-source-pages.yml`):** Cron täglich 04:37 UTC plus Push auf Source-Docs, Stub-Registry, Generatoren, `index.html` oder `params.csv`. Baut `sources/*.html`, `sitemap.xml`, die Vorschaubilder für geteilte Links (`assets/og/`, `scripts/build_og_cards.py`) und `assets/theme.css`. Letzteres wird von `scripts/build_theme.py` aus dem `:root`-Block von `index.html` extrahiert — die Page ist die einzige Quelle der Wahrheit für Palette und Schriftpaar, die generierten Standalone-Seiten unter `sources/` verlinken die Datei und können deshalb nicht mehr auseinanderlaufen (Issue #221). Baut außerdem `sources/updates.json` für „Latest updates“ auf der Startseite (`scripts/build_updates.py`: neue Monate, Länder, Serien, Spalten und Revisionen aus den Diffs von `data/*.csv` der letzten 60 Tage, dazu die `Release:`-Zeilen gemergter PRs; Checkout deshalb `fetch-depth: 0` + `filter: blob:none`; Doku `docs/architecture/66-latest-updates.md`). Im Pull Request wird nur geprüft (`--check`), nie committet.
- **`Backfill uncertainty bands` (`.github/workflows/backfill-bands.yml`):** nur `workflow_dispatch` (optional `countries`, `;`-getrennt). Berechnet `bands/<slug>.json` für alle Serien bzw. die angegebenen Länder mit demselben Codepfad wie ein Render (`scripts/backfill_bands.R`) und committet nur `bands/` — keine PNGs, kein `params.csv`. Für die Erstbefüllung und nach Änderungen an `R/bands.R`.
- **`Refresh fleet data` (`.github/workflows/refresh-fleet-data.yml`):** Cron monatlich am 9. um 06:30 UTC plus `workflow_dispatch`. Holt alle Fleet-Eingaben mit offener API neu — Bestand nach Kraftstoff (Pkw über Eurostat, für Finnland über StatFin und für die Niederlande über CBS; Pkw, Transporter, Lkw und Busse für Norwegen über SSB; der Jahresendstand von Dänemark und Österreich aus `fleet/fleet_stock_periodic.csv`, `scripts/build_fleet_yearend.py`; Indien abgeleitet aus der letzten amtlichen Zählung und `data/India.csv`, `scripts/build_fleet_india.py`) und nach Alter sowie die Zulassungshistorie ab 1970 (Eurostat), Fahrleistung nach Kraftstoff (Eurostat, SSB), Strommix (Ember über OWID) —, baut danach `fleet/fleet_calibration.json` und `fleet/survival_fit.csv` neu und committet `fleet/`. Jeder Schritt idempotent; fällt eine Quelle aus, laufen die anderen weiter, der Lauf wird erst nach dem Commit rot.
- **`Fetch periodic fleet stock` (`.github/workflows/fetch-fleet-periodic.yml`):** Cron täglich vom 10. bis 25. um 07:40 UTC plus `workflow_dispatch`. Schreibt `fleet/fleet_stock_periodic.csv`: den Pkw-Bestand nach Antrieb feiner als jährlich — Deutschland (KBA FZ 27.2, quartalsweise, über die KBA-Relay-Secrets), Dänemark (Statbank BIL52, monatlich), Österreich (Statistik Austria, monatlich, vorläufig), Finnland (Traficom, quartalsweise, Fahrzeuge im Verkehr). Erst die Offline-Tests, dann Commit nur bei Änderung; löst nichts aus, weil keine Seite die Datei liest; den Dezember-Stand von Dänemark und Österreich übernimmt `refresh-fleet-data.yml`. Fällt eine Quelle aus, laufen die anderen weiter, der Lauf wird erst nach dem Commit rot.
- **`Build fleet calibration` (`.github/workflows/build-fleet-calibration.yml`):** Cron monatlich am 10. um 06:30 UTC plus `workflow_dispatch` und Push auf `fleet/fleet_initial.csv` bzw. das Skript. `scripts/build_fleet_calibration.py` leitet aus Bestand (`fleet/fleet_initial.csv`) und Neuzulassungen (`data/<Country>.csv`) je Land die beobachtete Netto-Abgangsrate, den Zulassungsmix der Verbrennerseite und die Altersstruktur ab und schreibt `fleet/fleet_calibration.json`, gegen das der Fleet-Tab seine Projektion standardmäßig kalibriert. Deterministisch, kein Render, kein Dispatch (`docs/architecture/37-fleet-data-harmonization.md` §7).
- **`Runner canary` (`.github/workflows/runner-canary.yml`):** Cron monatlich am 20. um 05:29 UTC plus `workflow_dispatch` und Push auf die eigenen Dateien. Lässt die gegen OS-Wechsel anfälligsten Jobs (OCR-/`pdftotext`-/Playwright-Fetcher, ein Render, das System-Python von `preview-render.yml`) parallel auf dem gepinnten Image (`ubuntu-24.04`) und dem nächsten laufen und vergleicht die Ergebnisse (`scripts/runner_canary.py`). Nur Leserechte, committet nie; rot, wenn das nächste Image etwas ändert oder bricht. Risikoregister und Umzugs-Checkliste: `docs/architecture/56-runner-upgrades.md`.
- **`Render preview` (`.github/workflows/preview-render.yml`):** bei jedem PR, der `R/**` berührt, plus `workflow_dispatch`. Rendert eine feste Serienliste (24 Serien, von stabil bis kollabiert) zweimal aus denselben Daten — mit dem `R/` des PRs und mit dem des Basis-Branches — und lädt Seite-an-Seite-PNGs, `index.html` und die `params.csv`-Zeile vorher/nachher als Artifact `render-preview` hoch; ein PR-Kommentar verlinkt es und wird bei jedem Push aktualisiert. Nur lesend: kein Commit, kein Dispatch.
- **`Check country integration` (`.github/workflows/check-country-integration.yml`):** bei jedem PR, der Daten, `index.html`, R, Flaggen, Docs, `backtest/params` oder einen Fetch-Workflow berührt: `scripts/check_country_integration.py` prüft, dass jedes Land überall verdrahtet ist (Checkliste: `docs/architecture/42-adding-a-country.md`).
- **`Snapshot Builder curves` (`.github/workflows/snapshot-builder.yml`):** Cron 25. jedes Monats 09:00 UTC plus `workflow_dispatch`. Zwei getrennte Aufgaben in einem Lauf: (1) dumpt die aggregierten Builder-Kurven nach `builder_history/<date>.csv` — das Protokoll dessen, was die Seite an dem Tag tatsaechlich zeigte, spaeter nicht rekonstruierbar; (2) verlaengert per `R/build_backtest.R` den Backtest um den neuen Monat und baut `backtest/series/` samt GIFs neu, das die Time-lapse-Ansicht im Builder-Tab liest. Eine Serie, die noch in keinem Backtest-Monat steht (neu aufgenommenes Land), wird dabei einmalig automatisch in alle bestehenden Monate nachgefittet (reine Zeilen-Einfuegungen); `backtest_only` beim Dispatch macht das sofort, ohne ausserplanmaessigen `builder_history/`-Snapshot. Eine unter demselben Schluessel neu definierte Serie wird nur auf Anforderung neu gefittet: der Dispatch-Input `refit` (`Land|Variante`, kommagetrennt) loescht ihre alten Zeilen in allen Monaten und fittet sie wie eine neue Serie nach. Der Backtest beantwortet eine andere Frage ("was haette dieses Modell zum Zeitpunkt X gesagt") und reicht bis 2015 zurueck, wo `builder_history/` nicht vor 2025-09 beginnen kann; beide duerfen nie in einer Serie gemischt werden.
- **Country Fetch Actions (Familie `.github/workflows/fetch-*.yml`):** Ein Workflow pro Datenquelle. Cron-getrieben, self-throttling über `latest_period(<CSV>) ≥ target`. Nach Schreib-Diff dispatcht ein Single-Country-Fetcher `render-country.yml` **einmal** mit der pipe-separierten Liste seiner betroffenen Varianten (ACEA als Multi-Country-Ausnahme fächert weiter per `workflow_call`-Matrix über die Länder auf). Aktueller Stand (Schedule in UTC):
  - `fetch-acea.yml` — täglich 08:00, 16.→EOM. Bis zu 18 EU-Länder (14 always + 4 conditional; Switzerland seit 2026-10 nicht mehr — ASTRA; Greece seit 2026-10 nur noch als Fallback, conditional — SEAA).
  - `fetch-acea-cv.yml` — täglich 10:15, vier Cron-Fenster (Jan/Apr/Jul-Aug/Okt), eins pro ACEA-Checkpoint. ACEA veröffentlicht seit ~2024 nur noch kumulierte YTD-Zwischenstände (Q1/H1/Q1-Q3/Volljahr); dieser Fetcher rekonstruiert daraus echte, nicht-überlappende Q1/Q2/Q3/Q4-Zeilen (Baseline = Summe der bereits erfassten Quartale in der CSV selbst — kein separates State-File nötig) und fällt nur auf eine jährliche Zeile zurück, wenn noch keine Quartals-Baseline existiert, siehe [38-source-acea-cv.md](../docs/architecture/38-source-acea-cv.md). Eigene, 21-Länder-Roster (nicht identisch mit `fetch-acea.yml`s Whole-Liste — z.B. Germany/France/Sweden zusätzlich rein, weil sie zwar eine eigene Whole-Quelle haben, aber keine für Vans/HDV/Buses; Austria/Denmark/Finland/Luxembourg/Netherlands/Spain raus, weil die schon eine eigene Vans/HDV/Buses-Quelle haben; siehe 38-source-acea-cv.md § 1a), schreibt `Vans`/`HDV`/`Buses`. Das kombinierte ACEA-Feld "Electrically Chargeable" (BEV+PHEV) landet in der BEV-Spalte, wird aber in Charts/Posts als "EV" statt "BEV" beschriftet (`bev_label` in R/plots.R, R/data.R, R/post_text.R, R/render_country.R).
  - `fetch-argentina.yml` — täglich 09:15 & 21:15, 8.→25. Argentina (DNRPA-Open-Microdata, Whole / Private / Industry gerendert, Pickups nur als Daten-CSV (kein Render); Antriebsart aus der Modellbezeichnung klassifiziert, gegen ACARA validiert — siehe [39-source-argentina.md](../docs/architecture/39-source-argentina.md)).
  - `fetch-brazil.yml` — monatlich 10. 08:50. Brazil (ANFAVEA „Central de Dados“ via admin-ajax, seit dem Relaunch 2026-09 statt der Jahres-Excel).
  - `fetch-chile.yml` — täglich 08:00, 14.→EOM. Chile.
  - `fetch-china.yml` — täglich 11:00, 1.→EOM. China (retail + wholesale).
  - `fetch-ecuador.yml` — täglich 14:05 & 23:05, 1.→14. Ecuador (Open Data der Steuerbehörde SRI «Vehículos Nuevos», `descargas.sri.gob.ec`: eine CSV pro Kalenderjahr, eine Zeile pro Verarbeitung eines fakturierten Neufahrzeugs — dasselbe Register, aus dem AEADE die offizielle Verkaufsstatistik macht). Jedes Fahrzeug zählt einmal, im Monat seiner ersten Verarbeitung (zwei Jahre Rückblick); Whole = AUTOMOVIL + JEEP, Vans = CAMIONETA; Antrieb aus dem Ende der SRI-Katalogbeschreibung (EV / HYBRID / DIESEL, e-POWER → Hybrid), sonst Kraftstoffcode der Rechnung; Hybride werden per handgepflegter Regeltabelle `classification/ecuador_rules.csv` in PHEV / EREV / HEV aufgeteilt (Zuordnung je Modell in `classification/ecuador_models.csv`, geprüft gegen ZEMO und AEADE). Jeder Lauf wird gegen das AEADE-Monatsbulletin geprüft; schreibt auch `market/ecuador_top.json`.
  - `fetch-france.yml` — täglich 07:40, 18.→EOM. France (SDES „motorisations“ série VP neuves, Whole; Média-Link wird von der Landing-Page aufgelöst).
  - `fetch-georgia.yml` — täglich 06:55, 10.→Monatsende in Jan/Feb, Apr/Mai, Jul/Aug, Okt/Nov. Georgia (Geostat-Portal „Automobile“, öffentliche JSON-API `autoapi.geostat.ge`; Quartalswerte der Erstzulassungen nach Kraftstoff — alle Fahrzeugklassen, neu und importiert gebraucht, wie die bisher händisch gepflegte Reihe; Hybride als ein Topf → HEV). Prüft die Jahreszahl gegen die Summe der Quartale; schreibt zusätzlich `market/georgia_top.json` (Marken/Modelle der letzten vier Quartale). Doku: `docs/architecture/52-source-georgia.md`.
  - `fetch-south-africa.yml` — täglich 12:25, 10.→Monatsende in Feb, Mai, Aug, Nov. Südafrika (naamsa „Quarterly Review of Business Conditions“, PDF über die WordPress-Media-API; NEV-Tabelle BEV/PHEV/HEV + Gesamtabsatz). **Gesamter Neufahrzeugmarkt (Pkw, Bakkies/Minibusse, Lkw, Busse), nicht M1**; ICE = Gesamt − NEV; quartalsweise. Doku: `docs/architecture/60-source-south-africa.md`.
  - `fetch-germany.yml` — täglich 06:00, 4.→9. Germany (KBA-Monatspressemitteilung `…_merkmale.xlsx`, Block „Kraftstoffarten“; Whole — Vans/HDV/Buses kommen aus ACEA-CV).
  - `fetch-hong-kong.yml` — täglich 03:20 & 11:20. Hong Kong (Transport Department, DATA.GOV.HK: eine CSV-Zeile pro erstzugelassenem Fahrzeug **mit Kraftstofffeld** und TD-Erstzulassungsstatus; Whole / Used / Vans; Plug-in-Hybride aus der Modellbezeichnung klassifiziert, jeder Lauf gegen TDs Tabelle 4.1(e) abgeglichen; `market/hong_kong_top.json`).
  - `fetch-israel.yml` — täglich 08:00, 10.→20. Israel (MoT-Fahrzeugregister auf data.gov.il, Whole / Vans; HEV/PHEV über den Modellkatalog-Join; dieselben Datensätze schreiben auch `market/israel_top.json` mit aus dem Hebräischen übersetzten Herstellern, ohne Render-Trigger).
  - `fetch-japan.yml` — täglich 08:00, 1.→EOM. Japan (JADA; die Herstellerzeilen derselben Datei schreiben auch `market/japan_top.json` + Monatsspeicher `japan_months.json`, ohne Render-Trigger).
  - `fetch-netherlands.yml` — täglich 06:30. Netherlands (Whole / Used / HDV; dieselben Läufe schreiben aus dem RDW-Open-Data-Register auch `market/netherlands_top.json` und `market/netherlands_used_top.json` (Whole / Used) samt Monatsspeichern `netherlands[_used]_months.json`, ohne Render-Trigger).
  - `fetch-peru.yml` — täglich 15:45. Peru (SUNARP-Erstzulassungen, von der AAP im öffentlichen Power-BI-Bericht „BI-AAP“ veröffentlicht und über dessen anonyme Query-API gelesen: Marke × Modell × Klasse × Aufbau × Antrieb ab 2019-01; Whole (M1) / Vans (N1); ein Monat wird erst geschrieben, wenn er vor dem Reload-Monat liegt, von der AAP klassifiziert und vom gedruckten AAP-Monatsbericht bestätigt ist (der jüngste Monat jedes Reloads ist ein Schnitt mitten im Monat); jeder echte Lauf liest die gesamte Historie neu, weil die AAP ältere Monate nachträglich umklassifiziert; `market/peru_top.json`).
  - `fetch-new-zealand.yml` — zweimal täglich 04:55 & 18:55, 3.→20. Neuseeland (offenes NZTA-Fahrzeugregister, ArcGIS-Feature-Service, nur gruppierte Zählabfragen; Erstzulassungen nach NZTA-Klasse und Importstatus: Whole = neue Pkw (MA/MB/MC = M1), Vans (neu, NA = N1), HDV (neu, NB/NC = N2+N3), Used (Gebrauchtimport-Pkw); die Altreihe bis 2026-10 (neu + Gebrauchtimport, leichte Fahrzeuge) liegt unverändert als Archiv in `data/New Zealand_legacy.csv`, wird weder geholt noch gerendert; EREV in PHEV; schreibt auch `market/new_zealand_top.json` und `market/new_zealand_used_top.json`). Ersetzt seit 2026-10 den transport.govt.nz-Fetcher (seit 2026-06 hinter Imperva).
  - `fetch-paraguay.yml` — täglich 16:55 & 22:55, 1.→7. Paraguay (Zoll-Open-Data der DNIT, `datosabiertos.aduana.gov.py`: eine CSV pro Monat mit jeder Position jeder Zollanmeldung, ≈ 300 MB, als 12 parallele Byte-Ranges geladen). Paraguay baut keine Autos — **Importe sind der Markt**: NCM 87.03 zum Verbrauch eingeführt, Whole = `NUEVO`, Used = `USADO` (nur Daten-CSV, kein Render), ab 2017-01; Antrieb aus der HS-2017-Unterposition (8703.80 BEV, .60/.70 PHEV, .40/.50 HEV inkl. Mild); `market/paraguay_top.json` + Monatsspeicher `paraguay_months.json`; siehe [47-source-paraguay.md](../docs/architecture/47-source-paraguay.md).
  - `fetch-south-korea.yml` — täglich 03:35 & 09:35, 12.→25. South Korea (MOTIR-Pressemitteilung «자동차산업 동향», PDF; Inlandsabsatz aller Fahrzeugarten nach Antrieb, Vormonat wird revidiert).
  - `fetch-switzerland.yml` — zweimal täglich 09:20 & 15:20, 1.→6. Switzerland (ASTRA, offene Auszüge des Fahrzeugregisters IVZ: ein Datensatz pro Fahrzeug **mit EU-Fahrzeugklasse, Kraftstoff und Hybridcode**; Whole / Vans / HDV / Buses / 2-Wheelers / Used, CH + FL; Monate nach der ACEA-Regel — Nachmeldungen fliessen in den nächsten geschriebenen Monat, nichts wird revidiert; schreibt auch `market/switzerland_top.json`). Gegencheck gegen ACEA: `check-switzerland-acea.yml`, täglich 10:50, 23.→28., nur Warnungen.
  - `fetch-czechia.yml` — zweimal täglich 05:25 & 13:25, 1.→8. Czechia (Fahrzeugregister RSV des Verkehrsministeriums, offener Gesamtauszug: ein Datensatz pro Fahrzeug mit EU-Kategorie, Kraftstoffzeile und Hybridklasse, ~7,5 GB gzip, einmal im Monat gestreamt; `Whole` + `Used` + `Vans` + `HDV` + `Buses`; HEV/PETROL/DIESEL von `Whole` geschätzt, bis ACEA den Monat überschreibt).
  - `fetch-greece.yml` — zweimal täglich 11:55 & 17:55, 8.→EOM. Greece `Whole` von SEAA (Importeursverband, ACEAs eigene Quelle für Griechenland; Dateien über die WordPress-Media-API gefunden): TOTAL aus `comp.xlsx`, BEV/PHEV aus den BEV/PHEV-PDFs exakt, HEV/PETROL/DIESEL/OTHERS aus den Kraftstoffanteilen der Pressemitteilung abgeleitet, bis ACEA den Monat veröffentlicht — dann ersetzen ACEAs gezählte HEV/PETROL/DIESEL die abgeleiteten (`scripts/acea_split.py`, Quelle `SEAA / ACEA`); ein Monat nur aus der Pressemitteilung ist provisorisch, bis die Statistikdateien da sind. Vans/HDV/Buses bleiben ACEA CV.
  - `fetch-romania.yml` — täglich 12:40, 2.→22. Romania (APIA-Pressemitteilung, PDF: Monat gut zwei Wochen vor ACEA, vorläufig; Plug-ins gezählt, die ACEA bei den Hybriden mitzählt. ACEA ersetzt danach alles außer PHEV; Quelle `ACEA / APIA`).
  - `fetch-lithuania.yml` — zweimal täglich 06:35 & 12:35. Lithuania (Regitra: Registerstatistik Tabelle 5, Erstzulassungen M1 nach neu/gebraucht × Kraftstofffeld, exakt gegen Regitras Monatssummen geprüft; `Whole` ab 2024-01 + neu `Used`; PHEV/HEV-Aufteilung abgeleitet — ACEAs gezählte Aufteilung, sonst der offene Registerauszug (OVC/NOVC), sonst vorläufig als `Regitra (provisional)`).
  - `fetch-belgium.yml` — 2.–20. des Monats täglich 17:10. Belgium (FÖD Mobilität / DIV: monatliche Zulassungs-CSVs von datafiles.mobilit.belgium.be, CC0, Dateiname wird vorwärts geprobt; deckungsgleich mit ACEA bis auf ~0,4 %; `Whole` + neu `Private`/`Industry`, `Vans`/`HDV`/`Buses` monatlich ab 2013-01; PHEV und HEV gezählt, HEV inkl. Mild-Hybride; ACEA nur noch Fallback).
  - `fetch-estonia.yml` — 1.–15. des Monats zweimal täglich 07:05 & 13:05. Estonia (Transpordiamet: monatliche «Infoleht»-Arbeitsmappe, Neuzulassungen auf Datensatzebene mit EU-Klasse, Antrieb, Hybridtyp, Haltertyp, Marke/Modell; gegen die Kraftstoff- und Summentabellen geprüft; `Whole` ab 2021-01 + neu `Private`/`Industry`/`Used`, `Vans`/`HDV`/`Buses` monatlich statt ACEA-Quartale; ACEA nur noch Fallback).
  - `fetch-latvia.yml` — 8.–25. des Monats zweimal täglich 06:20 & 12:20. Latvia (CSDD: Erstzulassungs-Datensätze aus dem Fahrzeugregister, Pkw nach Marke/Modell/Kraftstoff/neu-gebraucht/Haltertyp, Lkw/Busse nach EU-Klasse; gegen CSDDs Summentabelle geprüft und deckungsgleich mit ACEA; `Whole` + neu `Private`/`Industry`/`Used`, `Vans`/`HDV`/`Buses` monatlich ab 2015-01; HEV nicht ausgewiesen; ACEA nur noch Fallback; Abruf über das Relay auf Google Cloud Run in europe-north1, weil csdd.lv nur europäische IPs bedient).
  - `fetch-taiwan.yml` — zweimal täglich 01:45 & 09:45, 12.→28. Taiwan (Fahrzeugregister des Highway Bureau THB, wie es die Statistikdatenbank des Verkehrsministeriums MOTC veröffentlicht, `statis.motc.gov.tw`, Tabelle Seq 104 Neuzulassungen nach Fahrzeugart × Kraftstoff, gelesen über den JSON-Endpunkt der Seite selbst — THBs eigene Statistikseite sperrt Runner per Imperva). Whole = 小客車 (M1), Vans = 小貨車, HDV = 大貨車, Buses = 大客車; BEV / PHEV / EREV / HEV direkt aus THBs Kraftstoffkategorien, ab 2021-01 (erster Monat mit konsistenter Plug-in-Kodierung). Jeder Monat wird gegen THBs separat erstellte Markentabelle (Seq 118) geprüft; schreibt auch `market/taiwan_top.json` (Marken aller Antriebe, Klasse `ALL`).
  - `fetch-turkey.yml` — täglich 08:00, 15.→EOM. Türkiye (benötigt manuelles `press_id`).
  - `fetch-uk.yml` — zweimal täglich 10:25 & 16:25, 1.→15. UK (SMMT-Monatsmeldung, aus DVLA-Zulassungsdaten). Der Beitrag wird über die WordPress-REST-API der Website gefunden (Beiträge des Veröffentlichungsfensters, der mit der Kraftstofftabelle des Monats; Fallback die Vehicle-Data-Seite) und aus seinen HTML-Tabellen (seit 2024-11) nach Zeilenbeschriftung gelesen; Mild-Hybride stecken in PETROL / DIESEL. Prüft Summen, gedruckte Anteile und Veränderungen, YTD minus CSV-Monate und ×0,5–2 zum Vorjahresmonat; hängt nur neue Monate an (Handhistorie 2015-01 → 2026-09 bleibt unverändert). Schreibt auch `market/uk_top.json` (Marken aller Antriebe + SMMTs Top-10-Modelle, Klasse `ALL`).
  - `fetch-norway.yml` — zweimal täglich 07:10 & 15:10, 1.→12. Norwegen (OFV-Monatsmeldung, aus dem Fahrzeugregister von Statens vegvesen). Der Artikel wird über den RSS-Feed gefunden (Sitemap als Rückfall), geprüft exakt gegen OFVs offenen JSON-Export (CC BY 4.0); ohne Artikel bis zum 10. wird der Monat aus dem Export abgeleitet (in `notes` markiert). Schreibt auch `market/norway_top.json` (Top-30-Marken und -Modelle, alle Antriebe). ACEA bleibt nur Rückfall.
  - `fetch-ukraine.yml` — zweimal täglich den ganzen Monat (08:40 & 20:40 UTC am 1.→15., ab dem 16. um :55, weil ACEA den 08:40-Slot belegt) Ukraine (offenes MIA-Fahrzeugregister auf data.gov.ua, ein Datensatz pro Registrierungsvorgang **mit Kraftstofffeld**; Whole / Private / Industry / Used / Vans aus einem Download, neu/gebraucht über die Vorgangscodes des Registers, ab 2018-09; Hybride als ein kombinierter Hybrid-Topf ohne PHEV-Split; schreibt auch `market/ukraine_top.json`; `package_show` wird bei 403/429/5xx dreimal versucht, eine Quelle ohne Update seit über 45 Tagen gibt eine Warnung aus — siehe [40-source-ukraine.md](../docs/architecture/40-source-ukraine.md)).
  - `fetch-uruguay.yml` — täglich 08:00, 1.→EOM. Uruguay (ACAU; die Modellzeilen schreiben auch `market/uruguay_top.json` + `uruguay_months.json`).
  - `fetch-usa.yml` — täglich 10:00, 10.→EOM. USA (trailing 3-month window).
  - `fetch-vietnam.yml` — zweimal täglich 04:05 & 10:05, 8.→28. Vietnam (Pkw-**Verkäufe** ≈ M1, keine Zulassungen: VAMA-Begleitschreiben + Detail-Blatt als PDF, VinFasts Monatsmeldung auf vingroup.net, TC Groups Hyundai-Tabelle — die Summe ist genau die Marktzahl der Presse; BEV = VinFast + VAMA-BEV, HEV/MHEV je Modell, Nicht-Mitglieder-Importe = OTHERS; schreibt auch `market/vietnam_top.json`, `vietnam_all_top.json` und `vietnam_checks.json` — Abgleich mit den von Hand gepflegten Referenzzahlen in `checks/vietnam_reference.csv`; `vietnam-reference-reminder.yml` hält ein Issue offen, solange eine Referenzzahl fällig ist. Siehe [64-source-vietnam.md](../docs/architecture/64-source-vietnam.md)).

### 3.6 GitHub Pages
- **Rolle:** Static Hosting für die Gallery. `deploy-site.yml` baut die Seite mit `scripts/build_site.py` und veröffentlicht sie. Wegen der 1-GB-Grenze von Pages liegen nur die aktuellen Charts auf der Seite; ältere lädt die Galerie aus dem Repository, sie bleiben alle anzeigbar. Details: [02-components.md § 2.8](../docs/architecture/02-components.md#28-github-pages).

### 3.7 Cloudflare Workers Builds — Auto-Deploy-Pipeline für den Worker
- **Rolle:** Cloudflare-seitige CI/CD-Integration, die `worker/index.js` + `worker/wrangler.toml` bei jedem Push zu `master` automatisch deployt. Ersetzt den vorherigen rein-lokalen `wrangler deploy`-Pfad als Default; der lokale CLI-Pfad bleibt Fallback.
- **Konfiguration:** Cloudflare Dashboard → Workers → `leraffl-gallery-feedback` → Settings → Builds → "Connect to Git". Root directory `worker`, Deploy command `npx wrangler deploy`, Branch `master`.
- **Was deployt wird:** Code + `wrangler.toml`. **Secrets nicht.** Der `GITHUB_TOKEN` lebt weiterhin nur in der Worker-Runtime-Env und wird out-of-band rotiert.
- **Trust-Implikation:** Cloudflare hat ab jetzt Read-Access auf den GitHub-Repo via OAuth-App `Cloudflare Workers & Pages`. Scope ist auf das Repo begrenzt; kein Schreibzugriff. Im Disaster-Fall (revoked Integration) bleibt der Worker auf der letzten deployten Version und der manuelle `wrangler`-Pfad funktioniert weiter.

---

## 4. Data Objects (was wo gespeichert ist)

| Data Object | Standort | Format | Owner | Beschreibung |
|---|---|---|---|---|
| **Country Raw Data** | `data/<Country>.csv` (z.B. `data/Germany.csv`) | CSV (wide, sparse) | Maintainer / Submitter | Eine Zeile pro `(period, variant)`. Spalten: `period, time_interval, variant, source, BEV, PHEV, EREV, HEV, MHEV, PETROL, DIESEL, GAS, CNG, LPG, FLEXFUEL, ETHANOL, OTHERS, TOTAL, notes`. Pro Land nur die tatsächlich gemeldeten Spalten. **Single source of truth** für alle abgeleiteten Artefakte. |
| **Model Parameters** | `params.csv` (Repo-Root) | CSV | Render-Pipeline | Eine Zeile pro `(country, variant)` mit gewichteten Regressionsparametern: `v1, v2, t0` (BEV-Kurve) und `ice_v1, ice_v2, ice_t0` (ICE-Kurve), plus `data_per`, `model_date`, `source`, `baseline_date`. Wird vom Frontend für die Builder-Tab "What-if"-Berechnungen geladen. |
| **Aggregate Weights** | `weights.csv` (Repo-Root) | CSV | Render-Pipeline | Eine Zeile pro `(country, variant)` mit `weight` = Trailing-12-Months-Total. Wird für Welt-Aggregat-Berechnungen verwendet. |
| **Chart Images** | `images/<YYYY-MM>/<slug>_*.png` | PNG, 12.8×7.2 in @ 300 dpi (3840×2160 px für Trajektorie) | Render-Pipeline | Vier Plots pro Lauf: `<slug>.png`, `<slug>_ICE_BEV.png`, `<slug>_time.png`, `<slug>_ttm_shares.png`. `<slug>` = lower-case Country (+ Variant). Periode = neuester Datenpunkt. |
| **Image Manifest** | `manifest.json` (Repo-Root) | JSON | Manifest Builder | Indexed array of all images: `{country, variant, period, date, filename, url, alt}`. Vom Frontend bei jedem Page-Load gefetcht. |
| **Fleet Dataset** | `fleet/fleet_initial.csv` (Bestand), `fleet_calibration.json` + `grid_mix.csv` (generiert), Altlasten `fleet_observed.csv`, `fleet_meta.json`, `hazard_defaults.csv` | CSV/JSON | Maintainer | Bestandsdaten + Hazard-Modell für Fleet-Tab. Eigener Datenkreis, separater Lifecycle. |
| **Assets** | `assets/flags/<slug>.png`, `assets/fonts/fontawesome/otfs/*.otf`, `assets/variant/*.png` | Binary | Maintainer | Pro Land eine Flagge, FontAwesome OTF-Dateien für Caption-Icons (X, Bluesky). Werden zur Render-Zeit in die Plots eingebettet. |
| **Feedback Issues** | GitHub Issues mit Label `feedback` | GitHub Issues | öffentlich | Diskussions-Threads mit Labels für Kategorie (`question`/`bug`/`idea`/`data`/`comment`) und Status (`hidden`, `pinned`). |
| **Submission PRs** | GitHub Pull Requests mit Branch `submit/<country>-<variant>-<timestamp>` | GitHub PRs | öffentlich vorgeschlagen, Maintainer entscheidet | Diff in genau einer `data/<Country>.csv` plus menschen-lesbarer Body mit Vorher/Nachher pro korrigierter Zeile. |
| **Rate-Limit Counters** | Cloudflare KV Namespace `RATE_KV`, Keys `rl:<ip>` (Feedback) und `sub:<ip>` (Submit) | KV (TTL 1 h) | Worker | Counter pro IP zur Drosselung. |

---

## 5. Interfaces & Integrationen

| From | To | Interface | Protokoll | Auth |
|---|---|---|---|---|
| Browser | GitHub Pages | HTTP GET der statischen Page + Assets | HTTPS | keine |
| Browser | Cloudflare Worker `/issues` | GET (Issues lesen), POST (Feedback erstellen) | HTTPS + JSON | CORS, Origin-Check (`leraffl.github.io`), Honeypot, Math-Captcha |
| Browser | Cloudflare Worker `/submissions` | POST | HTTPS + JSON | CORS, Honeypot, Rate-Limit (3/h/IP), Inhaltsvalidierung (Periode-Format, Sum-Check, Spalten-Allowlist) |
| Browser | GitHub Raw Content | GET `data/<Country>.csv` | HTTPS | keine (öffentliche Repo-Datei; vom Submit-Tab gefetcht um Schema dynamisch zu lesen) |
| Cloudflare Worker | GitHub REST API | Issues API (R/W), Contents API (R/W für CSVs), Git Refs API (Branch erstellen), Pulls API (PR erstellen) | HTTPS + JSON | Bearer Token (`GITHUB_TOKEN` Secret) |
| GitHub Actions Runner | GitHub Repo | git checkout + git push, Releases-API | HTTPS + Git | `GITHUB_TOKEN` (Workflow-scoped, automatisch von GitHub Actions) |
| GitHub Actions Runner | Posit Public Package Manager | R-Package-Download | HTTPS | keine |
| Maintainer (lokal) | GitHub Repo | git push (R-Skript-Output direkt vom Mac) | HTTPS + git | OAuth über macOS Keychain |

---

## 6. Schlüssel-Datenflüsse (Sequenzen)

### Flow A: Public-Submit eines Datenpunkts (neu)
1. Visitor öffnet "Submit Data" Tab → JS fetched `data/Germany.csv` von raw.githubusercontent, parst Header für Spalten-Schema, baut Form-Felder dynamisch.
2. Visitor füllt Formular (Country, Source, ein oder mehrere Rows mit Period/Interval/Fuel-Werten/Notes), klickt "Submit".
3. Browser POSTet JSON an Worker `/submissions`.
4. Worker validiert (Rate-Limit, Honeypot, Period-Format, BEV+PHEV+EREV ≤ TOTAL, erlaubte Fuel-Spalten).
5. Worker GETet aktuelle CSV via Contents API.
6. Worker führt Upsert per `(period, variant)` durch — neue Zeilen einfügen, existierende ersetzen.
7. Worker erstellt Branch `submit/<slug>-<ts>`, PUTtet neue CSV per Contents API, öffnet PR mit Pulls API.
8. Worker antwortet mit `pr_url`. Browser zeigt Erfolgsmeldung mit Link.
9. *Maintainer reviewt → mergt → triggert manuell die Render Action für das Land.*

### Flow B: Render eines Landes (manuell oder nach Submit-Merge)
1. Maintainer klickt in GitHub Actions UI "Render country charts" → Inputs Country + Variant.
2. Runner: checkout, Setup R, Install Pakete.
3. Runner: `Rscript R/render_country.R <Country> <Variant>`
4. Skript: lädt `data/<Country>.csv`, fitted Modell (`fit_history`), baut TTM, erzeugt vier Plots, schreibt PNGs in `images/<period>/`, upsertet `params.csv` + `weights.csv` (line-level, ein Zeilen-Diff).
5. Runner: committet `images/` + `params.csv` + `weights.csv` + `posts/` + `bands/`.
6. Push auf master triggert Build-manifest Action.
7. Build-manifest scannt `images/`, schreibt `manifest.json`, committet.
8. Build-manifest dispatcht `build-source-pages.yml`, das am Ende `deploy-site.yml` startet → die Seite ist nach wenigen Minuten aktuell.

### Flow C: Lokales Rendern durch Maintainer (retired)

Die CSVs im Repo sind die Akte. Dieser Pfad liest keine Tabelle mehr.

### Flow D: Feedback einreichen
1. Visitor öffnet "Feedback & Questions" Tab oder klickt FAB-Button (überall sichtbar).
2. Modal mit Kategorie-Picker, Title, Body, Captcha.
3. POST an Worker `/issues` → Worker erstellt GitHub Issue mit Labels `feedback` + `feedback:<category>`.
4. Issue erscheint sofort im Tab (Worker invalidiert seinen 60-s-Cache).
5. Maintainer kann auf GitHub kommentieren → erscheint als Antwort im Tab; Status wird automatisch "answered" oder "resolved" (bei Issue-Close).

### Flow E: Manifest auto-rebuild
- Cron 03:17 UTC oder Push zu `images/**` → Action läuft → `manifest.json` neu geschrieben falls geändert. Selbstheilend wenn jemand manuell PNGs hinzufügt.

---

## 7. Technologie-Stack

| Layer | Technologie | Wo verwendet |
|---|---|---|
| Runtime: Edge | Cloudflare Workers (V8 isolate) | Worker `/issues` und `/submissions` |
| Runtime: CI | GitHub Actions (Ubuntu Runner) | Manifest-Build, Country-Render, Country-Fetcher (9 Workflows), Snapshot-Builder |
| Runtime: CI (extern) | Cloudflare Workers Builds | Auto-Deploy `worker/` bei Push zu `master` |
| Runtime: Static Hosting | GitHub Pages | Gallery |
| Sprache: Backend | JavaScript (ES Modules, Workers API) | Worker |
| Sprache: Frontend | Vanilla JS (ES2020), HTML5, CSS3 (kein Build) | `index.html` |
| Sprache: Datenpipeline | R 4.5+ | `R/*.R`, `build_manifest.R` |
| R-Pakete | `ggplot2, scales, grid, png, ggtext, viridis, showtext, sysfonts, glue, gert, readxl, dplyr, tidyr, patchwork, lubridate, jsonlite, fs, tibble` | siehe oben |
| Storage | Cloudflare KV | Rate-Limit Counter |
| Storage | Git LFS *(nicht im Einsatz)* | — |
| Storage | Repo-Files (CSV, JSON, PNG, OTF, R, JS, HTML) | alles dauerhafte |
| Auth | GitHub Fine-grained PAT | Worker → GitHub API |
| Auth | Cloudflare OAuth | Wrangler-CLI Auth lokal |

---

## 8. Externe Systeme

| System | Rolle | Owner | Vertrauensgrad |
|---|---|---|---|
| GitHub (Repo, Issues, PRs, Actions, Pages) | Source-of-Truth, CI/CD, Hosting, Diskussionsplattform | GitHub Inc. | hoch — Single Point of Failure für nahezu alles |
| Cloudflare (Workers, KV, OAuth) | Edge-Compute, Anti-Abuse | Cloudflare Inc. | hoch — ohne Worker keine Submit/Feedback-Funktionalität |
| Cloudflare Dashboard | Out-of-band Worker-Konfiguration (compatibility_date, observability, logs) **plus Workers-Builds-Konfiguration (Branch, Root directory, Deploy command, GitHub-OAuth-Verknüpfung)** | Maintainer | medium — Einstellungen werden in `wrangler.toml` gespiegelt; die Git-Integration ist OAuth-basiert und revoke-bar |
| Cloudflare ↔ GitHub OAuth-App | Read-Access auf das Repo für Workers Builds (Code-Checkout zum Bauen). Kein Schreibzugriff. | Maintainer (granted), Cloudflare Inc. (Konsument) | medium — Revoke macht Auto-Deploy unmöglich, ohne den Worker selbst zu beeinflussen; lokaler `wrangler` bleibt nutzbar |
| Posit Public Package Manager | R-Package-Quelle in CI | Posit | medium — Cache-fähig |
| ACEA (acea.auto) | Multi-Land-Quelle für Whole (bedingt) und CV-Varianten | ACEA | extern; gescraped von `fetch-acea.yml` / `fetch-acea-cv.yml` |
| Nationale Statistikquellen | Pro-Land-Rohdaten (KBA, ofv.no, statbank.dk, …) | jeweils national | extern, manuell ausgelesen |
| X (twitter.com), Bluesky | Outbound-Promotion + Spenden | extern | nur als Caption-Links |

---

## 9. Secrets & Trust Boundaries

| Secret | Standort | Inhalt | Reichweite |
|---|---|---|---|
| `GITHUB_TOKEN` (PAT) | Cloudflare Worker als Secret | Fine-grained PAT auf `LeRaffl/LeRaffl-Gallery` mit Scopes: Issues R/W, Contents R/W, Pull requests R/W, Metadata R | Worker kann Issues lesen/schreiben, CSVs ändern, Branches erstellen, PRs öffnen — aber **nicht direkt nach master pushen** (PR-only Pfad ist Architektur-Schutz) |
| `GITHUB_TOKEN` (workflow-scoped) | GitHub Actions Runner-Env | Auto-injected pro Workflow-Run | kann nach master pushen — Render-Action committet direkt; akzeptabel weil Action nur durch Maintainer triggerbar |
| Cloudflare API Token | macOS Keychain via Wrangler OAuth | Account-weite Worker-Verwaltung | nur Maintainer-Mac |
| Git Credentials | macOS Keychain | OAuth für `git push` | nur Maintainer-Mac |

**Trust-Boundaries:**
- *Public ↔ Worker*: Origin-Check, Rate-Limit, Honeypot, Captcha (für Feedback). Submit-Endpoint hat keinen Captcha aber Schema-Validierung + Rate-Limit. Maximaler Schaden eines Angreifers: Spam-PRs öffnen — Maintainer kann das durch Close ablehnen.
- *Worker ↔ GitHub*: Submit-Pfad öffnet ausschließlich PRs, nie direkter Push. Reviewer (Maintainer) ist menschliches Gate vor jedem Datenänderungs-Merge.
- *Action ↔ Repo*: Render-Action darf direkt pushen, weil sie nur durch authentifizierten Maintainer-Trigger läuft.

---

## 10. Was bewusst nicht (yet) im System ist

- **Auth/Login:** Nicht vorgesehen. Submitter sind anonym, Maintainer ist GitHub-User.
- **Datenbank:** Nicht im Einsatz, alles file-basiert in Git. Audit-Trail = `git log data/<Country>.csv`.
- **Ein Maintainer-Sheet als Primärquelle:** Die ~61 Country-CSVs unter `data/` (inkl. vieler `data/<Country>_<Variant>.csv` für Private/Industry/Rental/Used/Vans/HDV/Buses/…) kommen aus den Country-Fetch-Actions und Pflege-PRs — nicht mehr aus einem zentralen Sheet-Export.
- **ACEA als einzige EU-Quelle:** `fetch-acea.yml` und `fetch-acea-cv.yml` laufen live, aber viele Länder haben inzwischen eigene Primärquellen; ACEA ist oft nur noch Fallback oder CV-Ergänzung.

---

## 11. Naming-Konventionen für ADOIT

Damit das EAM-Modell konsistent wird:
- **Application Components** → benannt wie in §3 (`LeRaffl-Gallery Page`, `Cloudflare Worker`, `Country Render Pipeline`, `Manifest Builder`, `Build Manifest Action`, `Render Country Action`).
- **Data Objects** → benannt wie in §4 (`Country Raw Data`, `Model Parameters`, `Aggregate Weights`, `Chart Images`, `Image Manifest`, `Feedback Issues`, `Submission PRs`, `Rate-Limit Counters`).
- **Application Interfaces** → eindeutig per Endpoint (`Worker /issues GET`, `Worker /issues POST`, `Worker /submissions POST`, `GitHub REST Issues API`, etc.).
- **Business Processes** → die fünf Flows aus §6 (`Public-Submit`, `Country-Render`, `Local-Render-Legacy`, `Feedback-Submit`, `Manifest-Auto-Rebuild`).
- **Actors** wie in §2.
- **Technology Services** → `GitHub Pages Hosting`, `Cloudflare Workers Runtime`, `GitHub Actions Runtime`, `Cloudflare KV Storage`, `GitHub REST API`.

---

**Bei Rückfragen:** Architekt verfügbar im Originalprojekt-Chat. Repo: https://github.com/LeRaffl/LeRaffl-Gallery. Live: https://leraffl.github.io/LeRaffl-Gallery/. Worker: https://leraffl-gallery-feedback.xgwvfz7nrb.workers.dev.
