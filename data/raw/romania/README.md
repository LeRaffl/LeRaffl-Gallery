# APIA's monthly releases, Romania

`apia.csv` holds one row per press release of APIA (apia.ro), written by
`scripts/fetch_romania.py`: the month's total, registrations since January for
BEV, plug-in (`phev`), full (`fhev`) and mild hybrids (`mhev`), the same columns
for the year before (`*_prior`), the shares printed in the text, and the PDF's
address. `phev_month` / `phev_month_prior` exist for February to December 2023
only, when APIA also printed the month. Months are derived from the differences:
[docs/architecture/68-source-romania.md](../../../docs/architecture/68-source-romania.md).
