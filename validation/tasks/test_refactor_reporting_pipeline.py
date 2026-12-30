"""Held-out automated validation suite for refactoring task."""

import ast
import contextlib
from dataclasses import is_dataclass
from decimal import Decimal
import inspect
import io
import json
from pathlib import Path
import tempfile
import unittest

import ledgerlite.cli as cli_mod
import ledgerlite.reconciler as reconciler_mod
from ledgerlite.models import Transaction


class TestHeldOutRefactorReportingPipeline(unittest.TestCase):
    def _import_reporting(self):
        import ledgerlite.reporting as reporting

        return reporting

    def test_dataclasses_and_summarize_by_category(self) -> None:
        reporting = self._import_reporting()
        self.assertTrue(is_dataclass(reporting.CategorySummary))
        self.assertTrue(is_dataclass(reporting.LedgerSummary))

        txs = [
            Transaction("T1", "2026-01-01", "INV-1", Decimal("20.00"), "USD", "zeta", "expense", "settled"),
            Transaction("T2", "2026-01-02", "INV-1", Decimal("15.50"), "USD", "alpha", "expense", "settled"),
            Transaction("T3", "2026-01-03", "INV-1", Decimal("4.50"), "USD", "alpha", "expense", "settled"),
            Transaction("T4", "2026-01-04", "INV-2", Decimal("99.00"), "USD", "alpha", "expense", "voided"),
            Transaction("T5", "2026-01-05", "INV-2", Decimal("50.00"), "USD", "alpha", "expense", "pending"),
            Transaction("T6", "2026-01-06", "INV-3", Decimal("30.00"), "EUR", "travel", "expense", "settled"),
        ]
        summary = reporting.summarize_by_category(txs)
        self.assertIsInstance(summary, reporting.LedgerSummary)
        self.assertEqual(summary.as_of_count, 4)
        self.assertEqual(list(summary.totals_by_currency.keys()), ["EUR", "USD"])
        self.assertEqual(summary.totals_by_currency["EUR"], Decimal("30.00"))
        self.assertEqual(summary.totals_by_currency["USD"], Decimal("40.00"))
        self.assertEqual(
            [(c.currency, c.category, c.total, c.count) for c in summary.categories],
            [
                ("EUR", "travel", Decimal("30.00"), 1),
                ("USD", "alpha", Decimal("20.00"), 2),
                ("USD", "zeta", Decimal("20.00"), 1),
            ],
        )

    def test_format_summary_table_and_json_match_cli_contract(self) -> None:
        reporting = self._import_reporting()
        txs = [
            Transaction("T1", "2026-01-01", "INV-1", Decimal("60.00"), "USD", "software", "payment", "settled"),
            Transaction("T2", "2026-01-02", "INV-1", Decimal("40.00"), "USD", "hosting", "payment", "settled"),
            Transaction("T3", "2026-01-03", "INV-1", Decimal("15.00"), "USD", "hosting", "payment", "voided"),
        ]
        summary = reporting.summarize_by_category(txs)
        expected_text = (
            "Settled transactions: 2\n"
            "Currency: USD\n"
            "  hosting: 40.00 (1)\n"
            "  software: 60.00 (1)\n"
            "  TOTAL: 100.00"
        )
        self.assertEqual(reporting.format_summary_table(summary).strip(), expected_text)

        parsed = json.loads(reporting.format_summary_json(summary))
        self.assertEqual(
            parsed,
            {
                "as_of_count": 2,
                "categories": [
                    {"currency": "USD", "category": "hosting", "total": "40.00", "count": 1},
                    {"currency": "USD", "category": "software", "total": "60.00", "count": 1},
                ],
                "totals_by_currency": {"USD": "100.00"},
            },
        )

        with tempfile.TemporaryDirectory() as tmp:
            tx_path = Path(tmp) / "tx.csv"
            tx_path.write_text(
                "tx_id,date,invoice_id,amount,currency,category,kind,status\n"
                "T1,2026-01-01,INV-1,60.00,USD,software,payment,settled\n"
                "T2,2026-01-02,INV-1,40.00,USD,hosting,payment,settled\n"
                "T3,2026-01-03,INV-1,15.00,USD,hosting,payment,voided\n",
                encoding="utf-8",
            )
            buf_text = io.StringIO()
            with contextlib.redirect_stdout(buf_text):
                self.assertEqual(cli_mod.main(["summary", "--transactions", str(tx_path), "--format", "text"]), 0)
            self.assertEqual(buf_text.getvalue().strip(), expected_text)

            buf_json = io.StringIO()
            with contextlib.redirect_stdout(buf_json):
                self.assertEqual(cli_mod.main(["summary", "--transactions", str(tx_path), "--format", "json"]), 0)
            self.assertEqual(json.loads(buf_json.getvalue()), parsed)

    def test_cli_delegates_to_reporting_module(self) -> None:
        cli_source = inspect.getsource(cli_mod)
        tree = ast.parse(cli_source)
        imports_reporting = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("reporting"):
                imports_reporting = True
            if isinstance(node, ast.Import) and any(alias.name.endswith("reporting") for alias in node.names):
                imports_reporting = True
        self.assertTrue(imports_reporting, "ledgerlite/cli.py must import and delegate to ledgerlite.reporting")

    def test_reconciler_backward_compatibility(self) -> None:
        txs = [
            Transaction("T1", "2026-01-01", "INV-1", Decimal("25.00"), "USD", "ops", "expense", "settled"),
            Transaction("T2", "2026-01-02", "INV-1", Decimal("10.00"), "USD", "ops", "expense", "voided"),
        ]
        self.assertEqual(reconciler_mod.summarize_expenses_by_category(txs), {"USD": {"ops": Decimal("25.00")}})


if __name__ == "__main__":
    unittest.main()
