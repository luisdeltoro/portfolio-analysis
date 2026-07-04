# Technical Analysis Tools

Decoupled Python scripts for stock portfolio technical analysis.

| Script | Purpose |
|--------|---------|
| `indicators.py` | Compute indicators from price data, write JSON |
| `chart.py` | Read indicator JSON, generate static PNG chart |
| `chart_interactive.py` | Read indicator JSON, generate interactive HTML chart |
| `analyse_portfolio.py` | Parse portfolio files, run indicators + charts for all stocks |

## Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
make setup    # creates .venv and installs all dependencies
```

Or manually:
```bash
uv sync
```

## Quick start

```bash
make analyse                              # full portfolio analysis
make analyse END_DATE=2026-01-15          # as of a past date
make indicators TICKER=AMZN              # single ticker
make chart-interactive TICKER=AMZN       # interactive HTML chart
make summary                              # print assessment table
make test                                 # run tests
make help                                 # show all commands
```

## Usage (direct)

All commands below use `uv run` to ensure the venv is active.

### Compute indicators

```bash
uv run python tools/indicators.py AMZN
uv run python tools/indicators.py AAPL --file data/aapl_daily.csv
uv run python tools/indicators.py AMZN --no-cache
uv run python tools/indicators.py AMZN --cache-ttl 7200
uv run python tools/indicators.py AMZN --end-date 2026-01-15
```

Output: `output/<TICKER>_indicators.json`

### Generate charts

```bash
# Static PNG
uv run python tools/chart.py AMZN

# Interactive HTML (fullscreen, hover tooltips, line/candlestick toggle)
uv run python tools/chart_interactive.py AMZN
```

Output: `output/<TICKER>_technical.png` and `output/<TICKER>_technical.html`

### Analyse full portfolio

```bash
uv run python tools/analyse_portfolio.py portfolio/
uv run python tools/analyse_portfolio.py portfolio/ --end-date 2026-01-15
uv run python tools/analyse_portfolio.py portfolio/ --no-cache
uv run python tools/analyse_portfolio.py portfolio/ --skip-chart
```

### Run tests

```bash
make test
# or: uv run pytest tools/tests/ -v
```

## CLI flags

| Flag | Default | Scripts | Description |
|------|---------|---------|-------------|
| `--no-cache` | off | indicators, analyse | Bypass cache, force fresh download |
| `--cache-ttl SECONDS` | 3600 (indicators), 86400 (analyse) | indicators, analyse | Cache time-to-live |
| `--end-date YYYY-MM-DD` | today | indicators, analyse | Analyse as of a past date |
| `--file PATH` | — | indicators, chart, chart_interactive | Use explicit file path |
| `--skip-chart` | off | analyse | Only compute indicators |

## Caching

Downloaded data is cached as parquet files in `output/.cache/`. When `--end-date` is used, caches are keyed by date (`AMZN_2026-01-15.parquet`) so different date queries don't interfere.

```bash
make clean-cache   # clear all cached data
make clean         # clear output (keeps cache)
make clean-all     # clear everything
```

## Input CSV format

When using `--file`, the CSV must have these columns:

| Column | Type | Description |
|--------|------|-------------|
| Date | string | `YYYY-MM-DD` format |
| Open | float | Opening price |
| High | float | High price |
| Low | float | Low price |
| Close | float | Closing price |
| Volume | int | Trading volume |

## Indicators computed

Via [`pandas-ta`](https://github.com/twopirllc/pandas-ta):
- **EMAs**: 21, 50, 100, 200
- **Bollinger Bands**: 20-period, 2 std dev
- **RSI**: 14-period
- **MACD**: 12/26/9
- **Stochastic**: 14/3/3

Custom (floor pivots from resampled data):
- **Yearly Pivot**: PP, R1, R2, S1, S2 from prior year's H/L/C
- **Quarterly Pivot**: PP, R1, R2, S1, S2 from prior quarter's H/L/C

## Charts

**Static PNG** (`chart.py`): Dark theme, price + EMAs + Bollinger Bands + pivots (top 75%), RSI (bottom 25%).

**Interactive HTML** (`chart_interactive.py`): Light theme, fullscreen, hover tooltips with exact values, line/candlestick toggle button, 1M/3M/6M/All range selector, zoomable.
