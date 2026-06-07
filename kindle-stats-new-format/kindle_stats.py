#!/usr/bin/env python3
"""Kindle reading statistics for the *new* Amazon data-export format.

The original project (https://github.com/arpanghosh8453/kindle-stats) reads an
older export file named ``Kindle.Devices.ReadingSession.csv`` which Amazon no
longer ships. Recent "Request my data" exports instead provide:

    Kindle.ReadingInsights/datasets/
        Kindle.reading-insights-sessions_with_adjustments/
            Kindle.reading-insights-sessions_with_adjustments.csv

with the columns::

    ASIN, end_time, personal_document_id, product_name,
    reading_marketplace, start_time, total_reading_milliseconds

This script reproduces the spirit of the original notebook against that new
file: overall totals plus per-day / per-year / per-book / per-weekday /
per-hour / per-month breakdowns, exported as PNG charts and CSV tables.

Note: the new format no longer contains page-flip counts or the device family,
so those metrics from the original notebook are not available.

Usage::

    python kindle_stats.py /path/to/Kindle_export_folder [--out ./output] \
        [--tz Europe/Paris] [--min-seconds 60]

You can point ``--sessions`` directly at the CSV if you prefer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import dates as mdates
    HAVE_MPL = True
except ImportError:  # charts are optional; CSV/JSON still work without matplotlib
    HAVE_MPL = False

ACCENT = "#FF9900"  # Amazon orange
SESSIONS_GLOB = "**/Kindle.reading-insights-sessions_with_adjustments.csv"
COMPLETED_GLOB = "**/Kindle.UserUniqueTitlesCompleted.csv"
DAYS_FR = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


def find_one(root: Path, pattern: str) -> Path | None:
    matches = sorted(root.glob(pattern))
    return matches[0] if matches else None


def clean_title(series: pd.Series) -> pd.Series:
    return (
        series.str.replace(r"_?\s*\(Z-Library\)", "", regex=True)
        .str.replace(r"\s*\(French Edition\)", "", regex=True)
        .str.strip()
    )


def load_sessions(path: Path, tz: str, min_seconds: int) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["start"] = pd.to_datetime(df["start_time"], utc=True, errors="coerce").dt.tz_convert(tz)
    df["ms"] = pd.to_numeric(df["total_reading_milliseconds"], errors="coerce").fillna(0)
    df["minutes"] = df["ms"] / 60000.0
    real = df[(df["ms"] >= min_seconds * 1000) & (df["start"].notna())].copy()
    real["book"] = clean_title(real["product_name"].astype(str))
    real["date"] = real["start"].dt.date
    real["year"] = real["start"].dt.year
    real["weekday"] = real["start"].dt.weekday.astype(int)
    real["hour"] = real["start"].dt.hour.astype(int)
    return real


def completed_count(root: Path | None) -> int:
    if root is None:
        return 0
    path = find_one(root, COMPLETED_GLOB)
    if path is None:
        return 0
    return len(pd.read_csv(path))


def save_bar(out: Path, name: str, x, y, title: str, ylabel: str,
             horizontal: bool = False, fmt: str | None = None, figsize=(9, 4.5)):
    if not HAVE_MPL:
        return
    plt.rcParams.update({
        "figure.autolayout": True, "axes.grid": True, "grid.alpha": .3,
        "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
    })
    fig, ax = plt.subplots(figsize=figsize)
    bars = ax.barh(x, y, color=ACCENT) if horizontal else ax.bar(x, y, color=ACCENT)
    if fmt:
        ax.bar_label(bars, fmt=fmt, padding=2)
    ax.set_title(title)
    (ax.set_xlabel if horizontal else ax.set_ylabel)(ylabel)
    fig.savefig(out / name, dpi=130)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("export", nargs="?", help="Path to the unzipped Kindle export folder")
    p.add_argument("--sessions", help="Path directly to the sessions CSV (overrides auto-detect)")
    p.add_argument("--out", default="./kindle_stats_output", help="Output directory")
    p.add_argument("--tz", default="Europe/Paris", help="Timezone for local times")
    p.add_argument("--min-seconds", type=int, default=60,
                   help="Ignore sessions shorter than this (default 60s)")
    args = p.parse_args(argv)

    root = Path(args.export) if args.export else None
    if args.sessions:
        sessions_path = Path(args.sessions)
    elif root is not None:
        sessions_path = find_one(root, SESSIONS_GLOB)
    else:
        p.error("provide the export folder or --sessions <csv>")

    if sessions_path is None or not sessions_path.exists():
        print(f"ERROR: sessions CSV not found (looked for {SESSIONS_GLOB}).", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    real = load_sessions(sessions_path, args.tz, args.min_seconds)
    if real.empty:
        print("No reading sessions found after filtering.", file=sys.stderr)
        return 1

    total_h = real["minutes"].sum() / 60
    summary = {
        "total_hours": round(total_h, 1),
        "sessions": int(len(real)),
        "reading_days": int(real["date"].nunique()),
        "books_with_sessions": int(real["book"].nunique()),
        "books_completed": completed_count(root),
        "first_session": str(real["start"].min().date()),
        "last_session": str(real["start"].max().date()),
        "avg_minutes_per_reading_day": round(real["minutes"].sum() / real["date"].nunique(), 1),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))

    # Per-book table
    books = real.groupby("book")["minutes"].agg(["sum", "count"]).sort_values("sum", ascending=False)
    books["hours"] = (books["sum"] / 60).round(1)
    books = books.rename(columns={"count": "sessions"})[["hours", "sessions"]]
    books.to_csv(out / "books_stats.csv")

    # Charts
    daily = real.groupby("date")["minutes"].sum()
    daily.index = pd.to_datetime(daily.index)
    if HAVE_MPL:
        fig, ax = plt.subplots(figsize=(12, 4))
        ax.bar(daily.index, daily.values / 60, width=2, color=ACCENT)
        ax.set_title("Temps de lecture par jour"); ax.set_ylabel("Heures")
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        fig.savefig(out / "01_per_day.png", dpi=130); plt.close(fig)

    yr = real.groupby("year")["minutes"].sum() / 60
    save_bar(out, "02_per_year.png", yr.index.astype(str), yr.values,
             "Heures de lecture par année", "Heures", fmt="%.0f h")

    top = real.groupby("book")["minutes"].sum().sort_values(ascending=False).head(15) / 60
    save_bar(out, "03_top_books.png", top.index[::-1], top.values[::-1],
             "Top 15 des livres par temps de lecture", "Heures",
             horizontal=True, fmt="%.1f h", figsize=(9, 6))

    wd = (real.groupby("weekday")["minutes"].sum() / 60).reindex(range(7), fill_value=0)
    save_bar(out, "04_weekday.png", DAYS_FR, wd.values,
             "Lecture par jour de la semaine", "Heures", fmt="%.0f h", figsize=(7, 4))

    hr = (real.groupby("hour")["minutes"].sum() / 60).reindex(range(24), fill_value=0)
    save_bar(out, "05_hour.png", hr.index, hr.values,
             "Lecture par heure de la journée", "Heures", figsize=(10, 4))

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nOutputs written to {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
