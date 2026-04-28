"""
Moon Dev's Limitless Historical Price Fetcher
=============================================
Pulls historical prices for any Limitless market via:
  GET /markets/{slug}/historical-price?interval={1h|6h|1d|1w|1m|all}

NO API KEY NEEDED. Public read-only endpoint.

Interval = LOOKBACK WINDOW (not bucket size). Empirical mapping:
  1h  → ~60   points (1-min buckets)
  6h  → ~72   points (5-min buckets)
  1d  → ~96   points (15-min buckets)
  1w  → ~336  points (30-min buckets)
  1m  → ~180  points (4-hour buckets)
  all → full market lifetime (12-hour buckets ~ since open)

Run it:
    python examples/fetch_history.py
    python examples/fetch_history.py --slug some-other-slug --interval 1w

Built by Moon Dev 🌙
"""

import argparse
from datetime import datetime, timezone

import httpx
import pandas as pd
from rich.console import Console
from rich.table import Table

console = Console()
API = "https://api.limitless.exchange"

DEFAULT_SLUG = "democratic-presidential-nominee-2028-1768929458278"
DEFAULT_INTERVAL = "all"  # Moon Dev — max history


def fetch(slug: str, interval: str) -> list[dict]:
    """Returns list of {title, prices: [{timestamp, price}, ...]}."""
    r = httpx.get(f"{API}/markets/{slug}/historical-price", params={"interval": interval}, timeout=15)
    r.raise_for_status()
    return r.json()


def to_dataframe(series: list[dict]) -> pd.DataFrame:
    """Pivot multi-outcome series into one DataFrame: index=time, cols=outcomes."""
    frames = []
    for s in series:
        title = s["title"]
        rows = [
            {"time": pd.to_datetime(int(p["timestamp"]), unit="ms", utc=True), title: float(p["price"])}
            for p in s["prices"]
        ]
        frames.append(pd.DataFrame(rows).set_index("time"))
    df = pd.concat(frames, axis=1).sort_index()
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default=DEFAULT_SLUG)
    ap.add_argument("--interval", default=DEFAULT_INTERVAL,
                    choices=["1h", "6h", "1d", "1w", "1m", "all"])
    args = ap.parse_args()

    console.print(f"[cyan]🌙 Moon Dev — fetching history[/]")
    console.print(f"  slug:     [yellow]{args.slug}[/]")
    console.print(f"  interval: [yellow]{args.interval}[/]")
    console.print()

    raw = fetch(args.slug, args.interval)
    df = to_dataframe(raw)

    # ---- summary ----
    summary = Table(title="📊 Market History Summary", border_style="cyan")
    summary.add_column("Field", style="bold")
    summary.add_column("Value")
    summary.add_row("Outcomes", str(len(raw)))
    summary.add_row("Total rows", str(len(df)))
    summary.add_row("Start time", df.index.min().isoformat())
    summary.add_row("End time", df.index.max().isoformat())
    summary.add_row("Span", str(df.index.max() - df.index.min()))
    summary.add_row("Median bucket", str(pd.Series(df.index).diff().median()))
    console.print(summary)

    # ---- per-outcome row counts ----
    counts = Table(title="Rows per Outcome", border_style="magenta")
    counts.add_column("Outcome", style="bold")
    counts.add_column("Rows", justify="right")
    counts.add_column("Latest Price", justify="right")
    for s in raw:
        title = s["title"]
        latest = s["prices"][0]["price"] if s["prices"] else None
        counts.add_row(title, str(len(s["prices"])), f"{latest:.3f}" if latest is not None else "---")
    console.print(counts)

    # ---- TAIL: last 10 rows ----
    console.print(f"\n[bold green]🐕 Tail (last 10 frames):[/]")
    tail = df.tail(10).round(4)
    print(tail.to_string())

    # save full dataset
    out = f"data/history_{args.slug}_{args.interval}.csv"
    import os
    os.makedirs("data", exist_ok=True)
    df.to_csv(out)
    console.print(f"\n[dim]→ full history saved to {out} ({len(df)} rows)[/]")


if __name__ == "__main__":
    main()
