import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from ledgerlite.cli import main


INVOICES_JSON = """[
  {
    "invoice_id": "INV-1",
    "customer": "Acme",
    "issue_date": "2026-01-01",
    "due_date": "2026-01-31",
    "total_amount": "100.00",
    "currency": "USD"
  }
]"""

TX_CSV = """tx_id,date,invoice_id,amount,currency,category,kind,status
TX-1,2026-01-05,INV-1,60.00,USD,software,payment,settled
TX-2,2026-01-06,INV-1,40.00,USD,hosting,payment,settled
TX-3,2026-01-07,INV-1,15.00,USD,hosting,payment,voided
"""


class TestCLI(unittest.TestCase):
    def _write_inputs(self, tmpdir: str) -> tuple[Path, Path]:
        inv_path = Path(tmpdir) / "invoices.json"
        tx_path = Path(tmpdir) / "tx.csv"
        inv_path.write_text(INVOICES_JSON, encoding="utf-8")
        tx_path.write_text(TX_CSV, encoding="utf-8")
        return inv_path, tx_path

    def test_validate_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inv_path, tx_path = self._write_inputs(tmp)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["validate", "--invoices", str(inv_path), "--transactions", str(tx_path)])
            self.assertEqual(rc, 0)
            self.assertIn("1 invoices, 3 transactions", buf.getvalue())

    def test_summary_json_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, tx_path = self._write_inputs(tmp)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["summary", "--transactions", str(tx_path), "--format", "json"])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["as_of_count"], 2)
            self.assertEqual(data["totals_by_currency"], {"USD": "100.00"})

    def test_summary_text_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, tx_path = self._write_inputs(tmp)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["summary", "--transactions", str(tx_path), "--format", "text"])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("Settled transactions: 2", out)
            self.assertIn("hosting: 40.00 (1)", out)
            self.assertIn("TOTAL: 100.00", out)

    def test_reconcile_command_normal_payments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inv_path, tx_path = self._write_inputs(tmp)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["reconcile", "--invoices", str(inv_path), "--transactions", str(tx_path)])
            self.assertEqual(rc, 0)
            rows = json.loads(buf.getvalue())
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["invoice_id"], "INV-1")


if __name__ == "__main__":
    unittest.main()
