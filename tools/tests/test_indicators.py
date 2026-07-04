"""Tests for indicators.py — pivot calculations and smoke tests."""

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from indicators import compute_pivots, compute_indicators, load_csv_data


# --- Pivot point calculation tests ---

def _make_df(records: list[dict]) -> pd.DataFrame:
    """Helper: build a DataFrame from date/OHLCV records."""
    df = pd.DataFrame(records)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    return df


class TestComputePivots:
    """Tests for the custom floor-pivot function."""

    def test_yearly_pivot_known_values(self):
        """Verify PP, R1, R2, S1, S2 from known H/L/C."""
        # Two years of data so we have a "prior year"
        records = []
        # 2024: H=200, L=100, C=180
        for day in pd.date_range("2024-01-02", "2024-12-31", freq="B"):
            records.append({"Date": day, "Open": 150, "High": 200, "Low": 100, "Close": 180, "Volume": 1000})
        # 2025: some data
        for day in pd.date_range("2025-01-02", "2025-06-30", freq="B"):
            records.append({"Date": day, "Open": 190, "High": 210, "Low": 170, "Close": 195, "Volume": 1000})

        df = _make_df(records)
        result = compute_pivots(df, "YE")

        h, l, c = 200, 100, 180
        pp = (h + l + c) / 3
        r1 = 2 * pp - l
        r2 = pp + (h - l)
        s1 = 2 * pp - h
        s2 = pp - (h - l)

        assert result["pp"] == round(pp, 2)
        assert result["r1"] == round(r1, 2)
        assert result["r2"] == round(r2, 2)
        assert result["s1"] == round(s1, 2)
        assert result["s2"] == round(s2, 2)
        assert result["source"]["year"] == 2024

    def test_quarterly_pivot_known_values(self):
        """Verify quarterly pivot from known prior quarter data."""
        records = []
        # Q3 2025: H=150, L=120, C=140
        for day in pd.date_range("2025-07-01", "2025-09-30", freq="B"):
            records.append({"Date": day, "Open": 130, "High": 150, "Low": 120, "Close": 140, "Volume": 500})
        # Q4 2025
        for day in pd.date_range("2025-10-01", "2025-12-31", freq="B"):
            records.append({"Date": day, "Open": 145, "High": 160, "Low": 130, "Close": 155, "Volume": 500})

        df = _make_df(records)
        result = compute_pivots(df, "QE")

        h, l, c = 150, 120, 140
        pp = (h + l + c) / 3
        r1 = 2 * pp - l
        r2 = pp + (h - l)
        s1 = 2 * pp - h
        s2 = pp - (h - l)

        assert result["pp"] == round(pp, 2)
        assert result["r1"] == round(r1, 2)
        assert result["s1"] == round(s1, 2)
        assert "Q3 2025" in result["source"]["quarter"]

    def test_insufficient_data_returns_none(self):
        """With only one period of data, no prior period exists."""
        records = []
        for day in pd.date_range("2025-01-02", "2025-03-31", freq="B"):
            records.append({"Date": day, "Open": 100, "High": 110, "Low": 90, "Close": 105, "Volume": 100})
        df = _make_df(records)
        assert compute_pivots(df, "YE") is None


# --- Smoke tests ---

def _sample_csv_path() -> Path:
    """Create a temporary CSV with enough data for indicator computation."""
    records = []
    base_price = 150.0
    for i, day in enumerate(pd.date_range("2024-01-02", "2025-06-30", freq="B")):
        noise = (i % 7 - 3) * 0.5
        c = base_price + noise + (i * 0.02)
        records.append({
            "Date": day.strftime("%Y-%m-%d"),
            "Open": round(c - 1, 2),
            "High": round(c + 2, 2),
            "Low": round(c - 2, 2),
            "Close": round(c, 2),
            "Volume": 1000000 + i * 100,
        })
    df = pd.DataFrame(records)
    tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="w")
    df.to_csv(tmp.name, index=False)
    return Path(tmp.name)


class TestSmoke:
    """End-to-end smoke tests."""

    def test_indicators_from_csv(self):
        """Run compute_indicators on sample CSV and verify JSON structure."""
        csv_path = _sample_csv_path()
        df = load_csv_data(str(csv_path))
        result = compute_indicators("TEST", df)

        assert result["ticker"] == "TEST"
        assert isinstance(result["current_price"], float)
        assert len(result["price_data"]["dates"]) == len(df)
        assert "21" in result["ema"]
        assert "upper" in result["bollinger_bands"]
        assert result["rsi"]["period"] == 14
        assert "macd" in result["macd"]
        assert "k" in result["stochastic"]
        assert "yearly" in result["pivots"]
        assert "quarterly" in result["pivots"]

        csv_path.unlink()

    def test_chart_generation(self):
        """Generate a chart from indicator JSON and verify PNG is created."""
        csv_path = _sample_csv_path()
        df = load_csv_data(str(csv_path))
        result = compute_indicators("TEST", df)

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as jf:
            json.dump(result, jf)
            json_path = Path(jf.name)

        # Import chart module
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from chart import build_chart

        png_path = json_path.with_suffix(".png")
        build_chart(result, png_path)

        assert png_path.exists()
        assert png_path.stat().st_size > 0

        csv_path.unlink()
        json_path.unlink()
        png_path.unlink()
