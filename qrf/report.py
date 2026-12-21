"""Portable research artifacts with no network calls or JavaScript."""

from __future__ import annotations

import csv
import json
from html import escape
from pathlib import Path

import numpy as np

from .engine import Result
from .metrics import drawdown

INK = "#142f42"
GREEN = "#00796d"
BLUE = "#5267ad"
LABELS = {
    "ending_equity": ("Final equity", ",.2f"),
    "total_return": ("Total return", ".2%"),
    "annualized_return": ("Annualized return", ".2%"),
    "annualized_volatility": ("Annualized volatility", ".2%"),
    "sharpe": ("Sharpe ratio", ".2f"),
    "max_drawdown": ("Maximum drawdown", ".2%"),
    "total_turnover": ("Cumulative turnover", ".2f"),
    "fees_paid": ("Fees paid", ",.2f"),
    "trade_days": ("Trade days", "d"),
}


def chart(portfolio: Result, baseline: Result, title: str, synthetic: bool) -> str:
    """Two aligned panels, both using the same observation index."""
    sessions = portfolio.sessions
    n = len(sessions)
    source = "SYNTHETIC DATA" if synthetic else "CSV INPUT"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 480" role="img">',
        f'<title>{escape(title)} and equal weight on {source.lower()}</title>',
        '<rect width="900" height="480" rx="15" fill="#f6f8fa"/>',
        f'<g font-family="Arial, sans-serif" font-size="14" fill="{INK}">',
        f'<text x="24" y="34" font-size="15" font-weight="bold">{source}</text>',
        f'<text x="24" y="68" font-size="19" font-weight="bold">Wealth · start = 100</text>',
        f'<text x="24" y="312" font-size="19" font-weight="bold">Drawdown</text>',
    ]
    for x, color, label in ((410, GREEN, title), (695, BLUE, "Equal weight")):
        svg.append(f'<circle cx="{x}" cy="30" r="5" fill="{color}"/>')
        svg.append(f'<text x="{x + 12}" y="35">{escape(label)}</text>')

    def xpos(i: int) -> float:
        return 82 + i * 771 / (n - 1)

    for top, height, is_drawdown in ((88, 182, False), (332, 94, True)):
        paths = [
            drawdown(run) * 100 if is_drawdown else run.equity / run.equity[0] * 100
            for run in (baseline, portfolio)
        ]
        low = min(float(path.min()) for path in paths)
        high = max(float(path.max()) for path in paths)
        if high == low:
            low -= 1
        for i in range(3 if is_drawdown else 5):
            f = i / (2 if is_drawdown else 4)
            y = top + f * height
            label = f"{high - f * (high - low):.1f}" + ("%" if is_drawdown else "")
            svg.append(f'<path d="M82 {y}H853" stroke="#d7e0e5"/>')
            svg.append(f'<text text-anchor="end" x="73" y="{y + 5}">{label}</text>')
        for values, color in zip(paths, (BLUE, GREEN)):
            ys = top + (high - values) * height / (high - low)
            points = " ".join(f"{xpos(i):.2f},{y:.2f}" for i, y in enumerate(ys))
            svg.append(
                f'<polyline points="{points}" stroke="{color}" stroke-width="2.2" '
                'fill="none" stroke-linejoin="round"/>'
            )
    for i in np.linspace(0, n - 1, min(n, 5), dtype=int):
        svg.append(
            f'<text x="{xpos(i)}" y="458" text-anchor="middle">{sessions[i].date}</text>'
        )
    return "".join(svg) + "</g></svg>"


def _ledger(path: Path, run: Result) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        write = csv.writer(f).writerow
        write([
            "date", "order_from", "equity", "cash", "gross_return", "net_return",
            "turnover", "fee", "drawdown",
            *("weight_" + name for name in run.symbols),
            *("trade_" + name for name in run.symbols),
        ])
        for row, depth in zip(run.sessions, drawdown(run)):
            write([
                row.date, row.order_from, row.equity, row.cash, row.gross_return,
                row.net_return, row.turnover, row.fee, float(depth), *row.weights, *row.trades,
            ])


def _page(summary: dict, graphic: str) -> str:
    config = summary["config"]
    label = escape(config["strategy"])
    description = (
        "Fictional prices · illustrative simulation only"
        if config["seed"] is not None else "User-supplied prices · historical simulation"
    )
    rows = []
    for key, (name, spec) in LABELS.items():
        cells = []
        for series in ("portfolio", "benchmark"):
            value = summary[series][key]
            cells.append("—" if value is None else format(value, spec))
        rows.append(f"<tr><th>{name}</th><td>{cells[0]}</td><td>{cells[1]}</td></tr>")
    details = escape(json.dumps(config, indent=2, sort_keys=True))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Research report · {label}</title>
<style>
body{{margin:32px auto;max-width:900px;padding:0 14px;font:16px/1.5 system-ui;color:{INK}}}
h1{{margin:.3em 0;font-size:clamp(24px,5vw,39px);line-height:1.2}}
strong{{color:{GREEN}}} svg,table{{width:100%;margin:12px 0}} table{{border-collapse:collapse}}
th,td{{text-align:right;border-bottom:1px solid #d7e0e5;padding:9px 4px}}
th:first-child{{text-align:left;font-weight:500}}td{{font-variant-numeric:tabular-nums}}
td:nth-child(2){{color:{GREEN};font-weight:bold}}summary{{cursor:pointer}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f6f8fa;padding:16px}}
@media(max-width:520px){{table{{font-size:13px}}}}
</style></head><body>
<strong>QUANT RESEARCH FRAMEWORK</strong><h1>{label} vs. equal weight</h1>
<p>{description}<br>{summary["start"]} to {summary["end"]} · {config["fee_bps"]:g} bps per
traded amount · Rebalance every {config["rebalance_every"]} sessions</p>
{graphic}
<table><thead><tr><th>Net results</th><th>{label}</th><th>Equal weight</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p>Both portfolios start in cash and fill at the next close. Wealth is indexed to 100.
Turnover counts buys and sells. Returns include fees. Sharpe assumes a zero risk-free rate.</p>
<details><summary>Inputs and reproducibility</summary><pre>{details}</pre></details>
</body></html>"""


def export(directory: Path, portfolio: Result, benchmark: Result, summary: dict) -> None:
    """Require a fresh destination so a new run cannot overwrite prior evidence."""
    config = summary["config"]
    svg = chart(portfolio, benchmark, config["strategy"], config["seed"] is not None)
    page = _page(summary, svg)
    payload = json.dumps(summary, indent=2, allow_nan=False, sort_keys=True)
    directory.mkdir(exist_ok=False, parents=True)
    (directory / "summary.json").write_text(payload + "\n", encoding="utf-8")
    (directory / "chart.svg").write_text(svg, encoding="utf-8")
    (directory / "report.html").write_text(page, encoding="utf-8")
    _ledger(directory / "ledger.csv", portfolio)
    _ledger(directory / "benchmark.csv", benchmark)
