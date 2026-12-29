# Flauten-Kalender 1996–2026

Erzeugt `flauten/index.html`: eigenständige Seite, `noindex`, nirgends verlinkt, einmaliger Stand (Dezember 2026).

Aus einem Arbeitsordner mit den Skripten in `code/`, der Reihe nach:

1. `smard.py`: SMARD-Tageswerte nach `smard/daily.csv`; `smard_h.py`: Stundenwerte nach `smard/hourly.csv`
2. `era5.py`: ERA5-Wind (100 m) und Einstrahlung, 47,5–55° N, 6–15° O, nach `era/`
3. `model.py`: Anpassung an SMARD, schreibt `model.csv` und `model_hourly.csv`
4. `stats.py`: Trefferquote, Trend und die Faktoren, die in `build.py` stehen
5. `defs.py`: Dunkelflauten-Tage nach Wetterdienst, KIT und Bundesnetzagentur nach `defs.json`
6. `build.py <ziel.html>`: Seite schreiben
7. `zahlen.py`: Auswertungen nach `daten/`; `bilder.js`: Bilder zum Artikel aus `daten/` und der fertigen Seite
8. `artikel.py`: Artikelentwurf `flauten/artikel/dunkelflauten.md` als Seite `flauten/artikel/` (ebenfalls `noindex`, nirgends verlinkt; Bilder aus `bilder.js`)

Pakete: numpy, pandas, scipy, omfiles, fsspec.

## Daten

- `daten/tage.csv`: ein Tag je Zeile. Anteile am Verbrauch in Prozent, `damals` = mit den Anlagen von damals (ab 2015 gemessen), `heute` = mit den Anlagen von 2026. Je Definition 1 = Dunkelflaute. `wind_solar_park2015_pct` und `wind_solar_park2026_pct`: gleiches Wetter und gleicher Verbrauch, nur der Anlagenbestand unterscheidet sich.
- `daten/jahre.csv`: Dunkelflauten-Tage je Jahr und Definition.
- `daten/leistung.csv`: installierte Leistung zu Jahresbeginn, 15-%-Grenze der Bundesnetzagentur, mittlerer Verbrauch.

Quellen mit Wortlaut und Fundstelle: [`QUELLEN.md`](QUELLEN.md).
