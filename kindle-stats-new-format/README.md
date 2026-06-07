# Kindle Stats — new export format

A drop-in companion to [arpanghosh8453/kindle-stats](https://github.com/arpanghosh8453/kindle-stats)
that works with the **current** Amazon "Request my data" Kindle export.

## Why

The original `Kindle_Book_Stat.ipynb` reads a file named
`Kindle.Devices.ReadingSession.csv`. Amazon no longer ships that file. Recent
exports instead provide reading sessions under:

```
Kindle.ReadingInsights/datasets/
  Kindle.reading-insights-sessions_with_adjustments/
    Kindle.reading-insights-sessions_with_adjustments.csv
```

with columns:

```
ASIN, end_time, personal_document_id, product_name,
reading_marketplace, start_time, total_reading_milliseconds
```

This script targets that new file and reproduces the spirit of the original:
overall totals plus per-day, per-year, per-book, per-weekday and per-hour
breakdowns.

## Caveats vs. the original notebook

The new format **no longer includes**:

- page-flip counts (so "pages read" charts are not available)
- the `device_family` / `content_type` columns used for filtering

The script therefore focuses on **reading time** and keeps only sessions of at
least 60 seconds (configurable with `--min-seconds`).

## Usage

```bash
pip install -r requirements.txt

# Point it at the unzipped export folder (auto-detects the CSV)
python kindle_stats.py /path/to/Kindle_export_folder --out ./output

# ...or point straight at the CSV
python kindle_stats.py --sessions path/to/...sessions_with_adjustments.csv --out ./output

# Other options
python kindle_stats.py EXPORT --tz Europe/Paris --min-seconds 60
```

## Outputs

- `summary.json` — overall totals (hours, sessions, reading days, books, etc.)
- `books_stats.csv` — hours + session count per book
- `01_per_day.png`, `02_per_year.png`, `03_top_books.png`,
  `04_weekday.png`, `05_hour.png` — charts (require matplotlib)

`matplotlib` is optional: without it, the CSV/JSON tables are still produced.
