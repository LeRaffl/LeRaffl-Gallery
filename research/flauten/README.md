# Flauten-Kalender 1996–2026

Erzeugt `flauten/index.html`: eigenständige Seite, `noindex`, nirgends verlinkt, einmaliger Stand (Dezember 2026).

Aus einem Arbeitsordner mit den Skripten in `code/`, der Reihe nach:

1. `smard.py`: SMARD-Tageswerte nach `smard/daily.csv`; `smard_h.py`: Stundenwerte nach `smard/hourly.csv`
2. `era5.py`: ERA5-Wind (100 m) und Einstrahlung, 47,5–55° N, 6–15° O, nach `era/`
3. `model.py`: Anpassung an SMARD, schreibt `model.csv` und `model_hourly.csv`
4. `stats.py`: Trefferquote, Trend und die Faktoren, die in `build.py` stehen
5. `defs.py`: Dunkelflauten-Tage nach Wetterdienst, KIT und Bundesnetzagentur nach `defs.json`
6. `build.py <ziel.html>`: Seite schreiben

Pakete: numpy, pandas, scipy, omfiles, fsspec.
