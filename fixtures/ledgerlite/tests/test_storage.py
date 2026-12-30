from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from ledgerlite.models import Invoice, Transaction
from ledgerlite.storage import LedgerStore


class TestStorage(unittest.TestCase):
    def test_save_and_load_roundtrip(self) -> None:
        invoices = [
            Invoice("INV-1", "Acme", "2026-01-01", "2026-01-31", Decimal("150.25"), "USD")
        ]
        transactions = [
            Transaction("TX-1", "2026-01-05", "INV-1", Decimal("150.25"), "USD", "sales", "payment", "settled")
        ]
        with tempfile.TemporaryDirectory() as tmp:
            store = LedgerStore(Path(tmp) / "ledger.json")
            store.save(invoices, transactions)
            loaded_inv, loaded_tx = store.load()
            self.assertEqual(loaded_inv, invoices)
            self.assertEqual(loaded_tx, transactions)

    def test_save_creates_parent_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "dir" / "ledger.json"
            store = LedgerStore(target)
            store.save([], [])
            self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
