# ledgerlite

`ledgerlite` is a small, zero-dependency Python 3.12 standard-library tool for parsing, validating, reconciling, and summarizing multi-currency invoices and transactions.

## Modules

- `ledgerlite/models.py`: `Transaction` and `Invoice` dataclasses and domain constants.
- `ledgerlite/parser.py`: Strict CSV/JSON parsers using `decimal.Decimal` and ISO `YYYY-MM-DD` date validation.
- `ledgerlite/reconciler.py`: Invoice balance calculation, batch reconciliation, and category expense summaries.
- `ledgerlite/storage.py`: Atomic JSON ledger persistence.
- `ledgerlite/cli.py`: Command-line interface (`summary`, `reconcile`, `validate`).

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## CLI Examples

```bash
python3 -m ledgerlite.cli validate --invoices invoices.json --transactions transactions.csv
python3 -m ledgerlite.cli reconcile --invoices invoices.json --transactions transactions.csv
python3 -m ledgerlite.cli summary --transactions transactions.csv --format text
```
