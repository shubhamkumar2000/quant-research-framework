from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from unittest import TestCase

from qrf import synthetic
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

    def test_missing_session(self):
        lines = self.path.read_text().splitlines(keepends=True)
        self.path.write_text("".join(lines[:-1]))
        with self.assertRaisesRegex(ValueError, "length"):
            reconcile(self.path, self.summary, "portfolio", self.prices)

    def test_altered_cash_balance(self):
        lines = self.path.read_text().splitlines(keepends=True)
        cells = lines[2].split(",")
        cells[3] = "99999"
        lines[2] = ",".join(cells)
        self.path.write_text("".join(lines))
        with self.assertRaisesRegex(ValueError, "cash mismatch"):
            reconcile(self.path, self.summary, "portfolio", self.prices)

    def test_incorrect_summary(self):
        self.summary["portfolio"]["fees_paid"] += 1
        with self.assertRaisesRegex(ValueError, "fees_paid"):
            reconcile(self.path, self.summary, "portfolio", self.prices)
