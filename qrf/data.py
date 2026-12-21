"""Input contract and reproducible artificial price paths."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np


@dataclass(frozen=True, eq=False)
class Prices:
    """Positive close prices. Rows are ordered sessions, columns are assets."""

    dates: tuple[date, ...]
    symbols: tuple[str, ...]
    close: np.ndarray

    def __post_init__(self) -> None:
        dates, symbols = tuple(self.dates), tuple(self.symbols)
        matrix = np.array(self.close, dtype=float, copy=True)
        if len(dates) < 2 or any(type(d) is not date for d in dates):
            raise ValueError("Provide at least two datetime.date values")
        if any(b <= a for a, b in zip(dates, dates[1:])):
            raise ValueError("Dates must be strictly increasing and unique")
        if not symbols or any(
            not isinstance(s, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", s)
            for s in symbols
        ):
            raise ValueError("Use simple asset symbols, for example ABC or BRK.B")
        if len(set(symbols)) != len(symbols):
            raise ValueError("Duplicate asset symbol")
        if matrix.shape != (len(dates), len(symbols)):
            raise ValueError("Price shape must match the number of dates and assets")
        if not np.isfinite(matrix).all() or np.any(matrix <= 0):
            raise ValueError("Prices must be finite and strictly positive")
        matrix.setflags(write=False)
        object.__setattr__(self, "close", matrix)
        object.__setattr__(self, "dates", dates)
        object.__setattr__(self, "symbols", symbols)


def read_csv(path: str | Path) -> Prices:
    """Read a wide UTF-8 CSV. Reject gaps within rows instead of imputing."""
    dates, rows = [], []
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        header = next(reader, [])
        if len(header) < 2 or header[0] != "date":
            raise ValueError("Expected a header like date,AAA,BBB")
        for line, row in enumerate(reader, 2):
            if len(row) != len(header):
                raise ValueError(f"Line {line}: expected {len(header)} fields")
            try:
                day = date.fromisoformat(row[0])
                if day.isoformat() != row[0]:
                    raise ValueError("Use YYYY-MM-DD")
                values = [float(item) for item in row[1:]]
            except ValueError as exc:
                raise ValueError(f"Line {line}: invalid date or price") from exc
            dates.append(day)
            rows.append(values)
    return Prices(tuple(dates), tuple(header[1:]), np.array(rows))


def synthetic(seed: int = 17) -> Prices:
    """Generate five fictional assets and a period of shared stress."""
    rng = np.random.default_rng(seed)
    sessions = 567
    dates = []
    day = date(2023, 1, 2)
    while len(dates) < sessions:
        if day.weekday() < 5:
            dates.append(day)
        day += timedelta(days=1)
    market = rng.normal(0.00025, 0.008, (sessions - 1, 1))
    market[240:275] = 1.8 * market[240:275] - 0.004
    beta = np.array([1.1, 0.7, 1.4, -0.2, 0.35])
    noise = rng.normal(size=(sessions - 1, 5)) * [0.011, 0.008, 0.015, 0.006, 0.005]
    increments = market * beta + noise + 0.00012
    levels = np.vstack([np.zeros(5), np.cumsum(increments, axis=0)])
    return Prices(tuple(dates), ("A", "B", "C", "D", "E"), 100 * np.exp(levels))
