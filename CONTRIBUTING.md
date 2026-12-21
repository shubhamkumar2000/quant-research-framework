# Contributing

Start with a small, reproducible case. A four-row price panel that exposes
a timing error is often more useful than a large market dataset.

1. Create a virtual environment with Python 3.10 or newer.
2. From the root, run `python -m pip install -e .`.
3. Add a regression test for the behavior and run `python -m unittest discover -v`.
4. Run `python -m qrf --cap 0.35 --out runs/check` with a fresh output path.
5. Explain any accounting, timing or metric changes in the pull request.

Put price validation in `qrf/data.py`, fills in `qrf/engine.py`, allocation
rules in `qrf/strategies.py`, statistics in `qrf/metrics.py` and export logic
in `qrf/report.py`. Keep strategy examples deterministic and network-free.

Use fictional fixtures only. Do not include credentials, nonpublic signals,
broker account details or restricted market data in code, issues or logs.
If a change affects the demo, regenerate the chart and update the result table
with the same settings. Document why the numbers changed.
