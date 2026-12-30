"""Command-line interface for ledgerlite."""

from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

from .parser import parse_invoices_json, parse_transactions_csv


def _json_default(value: object) -> str:
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ledgerlite", description="Multi-currency ledger CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="Validate invoices JSON and transactions CSV.")
    p_validate.add_argument("--invoices", required=True)
    p_validate.add_argument("--transactions", required=True)

    p_reconcile = sub.add_parser("reconcile", help="Reconcile invoices against transactions.")
    p_reconcile.add_argument("--invoices", required=True)
    p_reconcile.add_argument("--transactions", required=True)

    p_summary = sub.add_parser("summary", help="Summarize settled transactions by category.")
    p_summary.add_argument("--transactions", required=True)
    p_summary.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            invoices = parse_invoices_json(Path(args.invoices).read_text(encoding="utf-8"))
            transactions = parse_transactions_csv(Path(args.transactions).read_text(encoding="utf-8"))
            print(f"OK: {len(invoices)} invoices, {len(transactions)} transactions")
            return 0

        if args.command == "reconcile":
            from .reconciler import reconcile_invoices

            invoices = parse_invoices_json(Path(args.invoices).read_text(encoding="utf-8"))
            transactions = parse_transactions_csv(Path(args.transactions).read_text(encoding="utf-8"))
            rows = reconcile_invoices(invoices, transactions)
            print(json.dumps(rows, indent=2, default=_json_default))
            return 0

        if args.command == "summary":
            transactions = parse_transactions_csv(Path(args.transactions).read_text(encoding="utf-8"))
            # Intentionally duplicated aggregation/formatting for refactoring task.
            by_currency: dict[str, dict[str, dict[str, object]]] = {}
            tx_count = 0
            for tx in transactions:
                if tx.status == "voided" or tx.status != "settled":
                    continue
                tx_count += 1
                cat_map = by_currency.setdefault(tx.currency, {})
                entry = cat_map.setdefault(tx.category, {"total": Decimal("0.00"), "count": 0})
                entry["total"] = entry["total"] + tx.amount  # type: ignore[operator]
                entry["count"] = int(entry["count"]) + 1  # type: ignore[arg-type]

            if args.format == "json":
                payload = {
                    "as_of_count": tx_count,
                    "categories": [
                        {
                            "currency": currency,
                            "category": category,
                            "total": f"{entry['total']:.2f}",
                            "count": entry["count"],
                        }
                        for currency in sorted(by_currency)
                        for category, entry in sorted(by_currency[currency].items())
                    ],
                    "totals_by_currency": {
                        currency: f"{sum((e['total'] for e in cat_map.values()), Decimal('0.00')):.2f}"
                        for currency, cat_map in sorted(by_currency.items())
                    },
                }
                print(json.dumps(payload, indent=2))
            else:
                lines = [f"Settled transactions: {tx_count}"]
                for currency in sorted(by_currency):
                    cat_map = by_currency[currency]
                    lines.append(f"Currency: {currency}")
                    cur_total = Decimal("0.00")
                    for category in sorted(cat_map):
                        entry = cat_map[category]
                        total = entry["total"]
                        count = entry["count"]
                        cur_total += total  # type: ignore[operator]
                        lines.append(f"  {category}: {total:.2f} ({count})")
                    lines.append(f"  TOTAL: {cur_total:.2f}")
                print("\n".join(lines))
            return 0
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
