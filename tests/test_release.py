import csv
import io
import json
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase

from qrf import read_csv, synthetic
from qrf.__main__ import main
from tools.check_release import reconcile


class LedgerAuditTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "run"
        with redirect_stdout(io.StringIO()):
            main(["--strategy", "momentum", "--every", "5", "--out", str(self.dest)])
        self.summary = json.loads((self.dest / "summary.json").read_text(encoding="utf-8"))
        self.prices = synthetic()
        self.path = self.dest / "ledger.csv"

    def test_valid_ledger(self):
        reconcile(self.path, self.summary, "portfolio", self.prices)
        reconcile(self.dest / "benchmark.csv", self.summary, "benchmark", self.prices)

    def test_missing_session(self):
        lines = self.path.read_text().splitlines(keepends=True)
        self.path.write_text("".join(lines[:-1]))
        with self.assertRaisesRegex(ValueError, "length"):
            reconcile(self.path, self.summary, "portfolio", self.prices)

    def test_altered_fields_report_book_field_and_date(self):
        for book, filename in (("portfolio", "ledger.csv"), ("benchmark", "benchmark.csv")):
            path = self.dest / filename
            with path.open(newline="") as handle:
                rows = list(csv.reader(handle))
            for key in ("cash", "equity", "fee", "gross_return", "net_return", "turnover",
                        "drawdown", "weight_A", "weight_E"):
                with self.subTest(book=book, field=key):
                    i = rows[0].index(key)
                    changed = rows[2].copy()
                    changed[i] = str(float(changed[i]) + 0.42)
                    with path.open("w", newline="") as handle:
                        csv.writer(handle).writerows([*rows[:2], changed, *rows[3:]])
                    message = f"{book}: {key} mismatch at {changed[0]}"
                    with self.assertRaisesRegex(ValueError, message):
                        reconcile(path, self.summary, book, self.prices)

    def test_incorrect_summary(self):
        for key, value in self.summary["portfolio"].items():
            with self.subTest(metric=key):
                altered = {**self.summary["portfolio"], key: value + 1}
                with self.assertRaisesRegex(ValueError, key):
                    reconcile(self.path, {**self.summary, "portfolio": altered},
                              "portfolio", self.prices)

    def test_incorrect_symbol_order(self):
        self.summary["config"]["symbols"].reverse()
        with self.assertRaisesRegex(ValueError, "symbols"):
            reconcile(self.path, self.summary, "portfolio", self.prices)

    def test_daily_fills_with_near_zero_cash(self):
        dest = self.dest / "daily"
        with redirect_stdout(io.StringIO()):
            main(["--strategy", "momentum", "--fee-bps", "0", "--every", "1",
                  "--out", str(dest)])
        summary = json.loads((dest / "summary.json").read_text())
        reconcile(dest / "benchmark.csv", summary, "benchmark", self.prices)

    def test_overlapping_or_extra_fields(self):
        lines = self.path.read_text().splitlines(keepends=True)
        self.path.write_text("net_return," + "".join(lines))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            reconcile(self.path, self.summary, "portfolio", self.prices)
        self.path.write_text(lines[0] + "0," + "".join(lines[1:]))
        with self.assertRaisesRegex(ValueError, "extra ledger field"):
            reconcile(self.path, self.summary, "portfolio", self.prices)

    def test_incorrect_dates_or_lag(self):
        for key in ("start", "end"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "date range"):
                reconcile(self.path, {**self.summary, key: "2010-09-09"}, "portfolio", self.prices)
        self.summary["config"]["execution_lag"] = 0
        with self.assertRaisesRegex(ValueError, "execution lag"):
            reconcile(self.path, self.summary, "portfolio", self.prices)

    def test_flat_returns_allow_only_null_sharpe(self):
        path = self.dest / "flat.csv"
        path.write_text("date,A\n2026-01-01,2\n2026-01-02,2\n2026-01-03,2\n2026-01-04,2\n")
        output = self.dest / "flat"
        with redirect_stdout(io.StringIO()):
            main(["--prices", str(path), "--strategy", "momentum", "--lookback", "1",
                  "--out", str(output)])
        summary = json.loads((output / "summary.json").read_text())
        prices = read_csv(path)
        reconcile(output / "ledger.csv", summary, "portfolio", prices)
        summary["portfolio"]["sharpe"] = 0.0
        with self.assertRaisesRegex(ValueError, "sharpe"):
            reconcile(output / "ledger.csv", summary, "portfolio", prices)

    def test_nonfinite_or_missing_return_is_rejected(self):
        with self.path.open(newline="") as handle:
            rows = list(csv.reader(handle))
        for invalid in ("nan", "inf", "", "not-a-number"):
            with self.subTest(invalid=invalid):
                rows[1][rows[0].index("net_return")] = invalid
                with self.path.open("w", newline="") as handle:
                    csv.writer(handle).writerows(rows)
                with self.assertRaisesRegex(ValueError, "net_return"):
                    reconcile(self.path, self.summary, "portfolio", self.prices)
