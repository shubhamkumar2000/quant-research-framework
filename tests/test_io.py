import csv
import io
import json
import tempfile
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest import TestCase

import numpy as np

from qrf import Prices, read_csv, synthetic
from qrf.__main__ import fingerprint, main


class IOTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.csv = Path(folder.name) / "prices.csv"
        self.out = Path(folder.name) / "output"

    def test_reproducible_data(self):
        self.assertEqual(fingerprint(synthetic(0)), fingerprint(synthetic(0)))
        self.assertNotEqual(fingerprint(synthetic(0)), fingerprint(synthetic(1)))

    def test_copy_is_isolated(self):
        data = synthetic()
        raw = data.close.copy()
        prices = Prices(data.dates, data.symbols, raw)
        raw[:] = 0
        np.testing.assert_array_equal(prices.close, data.close)
        with self.assertRaises(ValueError):
            prices.close[0, 0] = 5

    def test_bad_csv_is_rejected(self):
        for header, first, second in [
            ("ticker,A", "2024-01-01,1", "2024-01-02,2"),
            ("date,A,A", "2024-01-01,1,3", "2024-01-02,2,4"),
            ("date,=A", "2024-01-01,1", "2024-01-02,2"),
            ("date,A", "2024-01-01,1", "2024-01-01,2"),
            ("date,A", "2024-01-02,1", "2024-01-01,2"),
            ("date,A", "2024-01-01,1", "2024-01-02,"),
            ("date,A", "2024-01-01,1", "2024-01-02"),
            ("date,A", "2024-01-01,1", "2024-01-02,0"),
            ("date,A", "2024-01-01,1", "2024-01-02,nan"),
            ("date,A", "2024-01-01,1", "2024-01-02,inf"),
            ("date,A", "2024-01-01,1", "20240102,1"),
        ]:
            self.csv.write_text(f"{header}\n{first}\n{second}\n", encoding="utf-8")
            with self.subTest(header=header, second=second), self.assertRaises(ValueError):
                read_csv(self.csv)

    def test_csv_to_report(self):
        self.csv.write_text(
            "date,AAA,BBB\n2024-01-01,1,1\n2024-01-02,2,1\n"
            "2024-01-03,3,1\n2024-01-04,6,1\n", encoding="utf-8-sig"
        )
        output = io.StringIO()
        with redirect_stdout(output):
            main(["--prices", str(self.csv), "--out", str(self.out), "--strategy",
                  "momentum", "--lookback", "1", "--fee-bps", "0"])
        summary = json.loads((self.out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary, json.loads(output.getvalue()))
        self.assertEqual(summary["portfolio"]["total_return"], 1.0)
        self.assertEqual(summary["benchmark"]["total_return"], 0.5)
        self.assertIsNone(summary["config"]["seed"])
        self.assertNotIn(str(self.csv), output.getvalue())
        with (self.out / "ledger.csv").open(encoding="utf-8", newline="") as handle:
            ledger = list(csv.DictReader(handle))
        self.assertEqual(ledger[1]["order_from"], "2024-01-02")
        self.assertEqual(float(ledger[-1]["equity"]), 20_000)
        self.assertEqual(float(ledger[1]["trade_AAA"]), 10_000)
        self.assertTrue((self.out / "benchmark.csv").is_file())
        ET.parse(self.out / "chart.svg")
        self.assertIn("CSV INPUT", (self.out / "report.html").read_text(encoding="utf-8"))

    def test_existing_output_is_preserved(self):
        self.out.mkdir()
        file = self.out / "summary.json"
        file.write_text("old")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main(["--out", str(self.out)])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(file.read_text(), "old")

    def test_incompatible_flags_are_rejected(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main(["--strategy", "momentum", "--cap", "0.5"])
        self.assertEqual(caught.exception.code, 2)

    def test_cli_default_uses_synthetic_prices(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            main(["--out", str(self.out), "--vol-target", "0.08"])
        self.assertEqual(json.loads(stream.getvalue())["config"]["seed"], 17)
        html = (self.out / "report.html").read_text(encoding="utf-8")
        self.assertIn("SYNTHETIC DATA", html)
        self.assertNotIn("<script", html)
