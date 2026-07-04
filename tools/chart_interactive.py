#!/usr/bin/env python3
"""Read a technical indicators JSON file and generate an interactive HTML chart."""

import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots


def load_indicators(path: str) -> dict:
    """Load indicator data from JSON file."""
    with open(path) as f:
        return json.load(f)


def build_interactive_chart(data: dict, output_path: Path):
    """Build and save an interactive Plotly HTML chart."""
    dates = data["price_data"]["dates"]
    close = data["price_data"]["close"]
    opn = data["price_data"]["open"]
    high = data["price_data"]["high"]
    low = data["price_data"]["low"]

    bg_color = "#ffffff"
    grid_color = "#e0e0e0"
    text_color = "#333333"

    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[0.70, 0.15, 0.15], vertical_spacing=0.03,
        subplot_titles=[f"{data['ticker']} - Technical Analysis", "MACD (12/26/9)", "RSI (14)"],
    )

    # --- Price panel ---
    # Trace 0: Candlestick (visible by default)
    fig.add_trace(go.Candlestick(
        x=dates, open=opn, high=high, low=low, close=close,
        name="OHLC",
        increasing_line_color="#27ae60", decreasing_line_color="#c0392b",
        increasing_fillcolor="#27ae60", decreasing_fillcolor="#c0392b",
        visible=True,
    ), row=1, col=1)

    # Trace 1: Close line (hidden by default)
    fig.add_trace(go.Scatter(
        x=dates, y=close, name="Close", line=dict(color="#1a1a2e", width=1.5),
        hovertemplate="%{x}<br>Close: %{y:.2f}<extra></extra>",
        visible=False,
    ), row=1, col=1)

    # EMAs (traces 2-5)
    ema_colors = {"21": "#e67e22", "50": "#2980b9", "100": "#8e44ad", "200": "#c0392b"}
    for period, color in ema_colors.items():
        series = data["ema"][period]["series"]
        fig.add_trace(go.Scatter(
            x=dates, y=series, name=f"EMA {period}",
            line=dict(color=color, width=1), opacity=0.85,
            hovertemplate=f"EMA {period}: %{{y:.2f}}<extra></extra>",
        ), row=1, col=1)

    # Bollinger Bands (traces 6-8)
    bb = data["bollinger_bands"]
    fig.add_trace(go.Scatter(
        x=dates, y=bb["upper"]["series"], name="BB Upper",
        line=dict(color="#8e44ad", width=0.8, dash="dash"), opacity=0.6,
        hovertemplate="BB Upper: %{y:.2f}<extra></extra>",
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=dates, y=bb["lower"]["series"], name="BB Lower",
        line=dict(color="#8e44ad", width=0.8, dash="dash"), opacity=0.6,
        fill="tonexty", fillcolor="rgba(142,68,173,0.06)",
        hovertemplate="BB Lower: %{y:.2f}<extra></extra>",
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=dates, y=bb["middle"]["series"], name="BB Mid",
        line=dict(color="#8e44ad", width=0.6, dash="dot"), opacity=0.4,
        hovertemplate="BB Mid: %{y:.2f}<extra></extra>",
    ), row=1, col=1)

    # --- MACD panel (row 2) ---
    macd_series = data["macd"].get("macd_series", [])
    signal_series = data["macd"].get("signal_series", [])
    hist_series = data["macd"].get("histogram_series", [])

    fig.add_trace(go.Scatter(
        x=dates, y=macd_series, name="MACD",
        line=dict(color="#2980b9", width=1.2),
        hovertemplate="MACD: %{y:.4f}<extra></extra>",
    ), row=2, col=1)

    fig.add_trace(go.Scatter(
        x=dates, y=signal_series, name="Signal",
        line=dict(color="#e67e22", width=1.2),
        hovertemplate="Signal: %{y:.4f}<extra></extra>",
    ), row=2, col=1)

    # Histogram as colored bars
    hist_colors = ["#27ae60" if (v or 0) >= 0 else "#c0392b" for v in hist_series]
    fig.add_trace(go.Bar(
        x=dates, y=hist_series, name="Histogram",
        marker_color=hist_colors, opacity=0.6,
        hovertemplate="Hist: %{y:.4f}<extra></extra>",
    ), row=2, col=1)

    # --- RSI panel (row 3) ---
    rsi_series = data["rsi"]["series"]
    fig.add_trace(go.Scatter(
        x=dates, y=rsi_series, name="RSI",
        line=dict(color="#2980b9", width=1.2),
        hovertemplate="RSI: %{y:.1f}<extra></extra>",
    ), row=3, col=1)

    n_traces = len(fig.data)  # total trace count

    # Build visibility arrays for toggle button
    # trace 0 = candle, trace 1 = line, traces 2..n-1 = always visible
    vis_candle = [True, False] + [True] * (n_traces - 2)
    vis_line = [False, True] + [True] * (n_traces - 2)

    # Pivot lines
    close_clean = [c for c in close if c is not None]
    y_min, y_max = min(close_clean) * 0.95, max(close_clean) * 1.05

    pivot_configs = [
        ("yearly", "Y", {"pp": "#b8860b", "r1": "#c0392b", "r2": "#e74c3c", "s1": "#27ae60", "s2": "#2ecc71"}, "solid"),
        ("quarterly", "Q", {"pp": "#d4a017", "r1": "#e57373", "r2": "#ef5350", "s1": "#66bb6a", "s2": "#81c784"}, "dashdot"),
    ]
    for pivot_key, prefix, colors, dash in pivot_configs:
        pdata = data["pivots"].get(pivot_key)
        if not pdata:
            continue
        for level, color in colors.items():
            val = pdata[level]
            if y_min <= val <= y_max:
                fig.add_hline(
                    y=val, row=1, col=1,
                    line=dict(color=color, width=1, dash=dash),
                    opacity=0.7,
                    annotation_text=f"{prefix}-{level.upper()} {val:.0f}",
                    annotation_position="right",
                    annotation_font=dict(size=9, color=color),
                )

    # MACD zero line
    fig.add_hline(y=0, row=2, col=1, line=dict(color="#999999", width=0.5, dash="dot"), opacity=0.4)

    # Overbought/oversold zones
    fig.add_hrect(y0=70, y1=100, row=3, col=1,
                  fillcolor="#e74c3c", opacity=0.06, line_width=0)
    fig.add_hrect(y0=0, y1=30, row=3, col=1,
                  fillcolor="#27ae60", opacity=0.06, line_width=0)
    fig.add_hline(y=70, row=3, col=1, line=dict(color="#e74c3c", width=0.8, dash="dash"), opacity=0.6)
    fig.add_hline(y=30, row=3, col=1, line=dict(color="#27ae60", width=0.8, dash="dash"), opacity=0.6)
    fig.add_hline(y=50, row=3, col=1, line=dict(color="#999999", width=0.5, dash="dot"), opacity=0.4)

    # --- Layout ---
    # Info annotation
    info_lines = [
        f"<b>{data['ticker']}</b>  ${data['current_price']:.2f}",
        f"RSI: {data['rsi']['current']}  |  MACD: {data['macd']['macd']} / Sig: {data['macd']['signal']}",
        f"Stoch: K={data['stochastic']['k']} D={data['stochastic']['d']}",
    ]
    for period in ["21", "50", "100", "200"]:
        info_lines.append(f"EMA{period}: {data['ema'][period]['current']}")
    info_text = "<br>".join(info_lines)

    fig.add_annotation(
        text=info_text, xref="paper", yref="paper",
        x=0.01, y=0.98, showarrow=False,
        font=dict(size=10, color=text_color, family="monospace"),
        bgcolor="#f8f8f8", bordercolor=grid_color, borderwidth=1,
        align="left",
    )

    fig.update_layout(
        template="plotly_white",
        paper_bgcolor=bg_color,
        plot_bgcolor=bg_color,
        font=dict(color=text_color),
        height=None,
        hovermode="x unified",
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
            font=dict(size=9),
        ),
        updatemenus=[
            dict(
                type="buttons",
                direction="left",
                x=0.5, xanchor="center",
                y=1.06, yanchor="bottom",
                buttons=[
                    dict(label="Candlestick", method="update",
                         args=[{"visible": vis_candle}]),
                    dict(label="Line", method="update",
                         args=[{"visible": vis_line}]),
                ],
                bgcolor="#f0f0f0", bordercolor="#cccccc",
                font=dict(size=11, color=text_color),
            ),
        ],
        xaxis=dict(rangeslider=dict(visible=False)),
        xaxis2=dict(rangeslider=dict(visible=False)),
        xaxis3=dict(
            rangeslider=dict(visible=False),
            rangeselector=dict(
                buttons=[
                    dict(count=1, label="1M", step="month", stepmode="backward"),
                    dict(count=3, label="3M", step="month", stepmode="backward"),
                    dict(count=6, label="6M", step="month", stepmode="backward"),
                    dict(step="all", label="All"),
                ],
                bgcolor="#f0f0f0", activecolor="#d0d0d0",
                font=dict(color=text_color),
            ),
        ),
        margin=dict(l=60, r=60, t=80, b=40),
    )

    fig.update_xaxes(gridcolor=grid_color, gridwidth=0.5)
    fig.update_yaxes(gridcolor=grid_color, gridwidth=0.5)
    fig.update_yaxes(range=[0, 100], row=3, col=1)

    # Update subplot title colors
    for ann in fig.layout.annotations:
        if ann.text in [f"{data['ticker']} - Technical Analysis", "RSI (14)", "MACD (12/26/9)"]:
            ann.font = dict(color=text_color, size=13)

    # Write with full-viewport sizing
    full_page_html = (
        '<html><head><meta charset="utf-8"><style>'
        'html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:#ffffff}'
        '.plotly-graph-div{width:100%!important;height:100vh!important}'
        '</style></head><body>'
    )
    chart_html = fig.to_html(include_plotlyjs=True, full_html=False)
    full_page_html += chart_html + '</body></html>'

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(full_page_html)
    print(f"Interactive chart saved: {output_path}")


def open_file(path: Path):
    """Open a file with the system default viewer."""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.Popen(["open", str(path)])
        elif system == "Linux":
            subprocess.Popen(["xdg-open", str(path)])
        elif system == "Windows":
            subprocess.Popen(["start", "", str(path)], shell=True)
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="Generate an interactive HTML chart from indicator JSON.")
    parser.add_argument("ticker", nargs="?", help="Ticker symbol (looks for output/<TICKER>_indicators.json)")
    parser.add_argument("--file", help="Explicit path to indicators JSON file")
    args = parser.parse_args()

    if args.file:
        json_path = Path(args.file)
    elif args.ticker:
        json_path = Path(__file__).resolve().parent.parent / "output" / f"{args.ticker.upper()}_indicators.json"
    else:
        parser.error("Provide a ticker or --file path")

    if not json_path.exists():
        raise SystemExit(f"File not found: {json_path}")

    data = load_indicators(str(json_path))
    ticker = data["ticker"]

    output_dir = Path(__file__).resolve().parent.parent / "output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / f"{ticker}_technical.html"

    build_interactive_chart(data, output_path)
    open_file(output_path)


if __name__ == "__main__":
    main()
