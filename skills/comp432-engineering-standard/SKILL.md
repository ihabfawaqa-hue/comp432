---
name: comp432-engineering-standard
version: "1.0.0"
description: "Engineering workflow, minimal-diff coding discipline, and unittest verification checklist for tasks inside the ledgerlite Python repository (bug fixing, feature implementation, and refactoring). Load this skill before editing code in ledgerlite."
---

# ledgerlite Engineering Standard (v1.0.0)

Follow this checklist when implementing bug fixes, features, or refactorings inside the `ledgerlite` repository.

## Workflow Checklist

1. **Read before editing**: Inspect the relevant module(s) in `ledgerlite/` and their corresponding unit tests in `tests/` before modifying code.
2. **Minimal, focused changes**: Keep diffs scoped strictly to the requested task. Avoid unrelated formatting churn or speculative refactors.
3. **Decimal monetary arithmetic**: Use `decimal.Decimal` for all currency amounts, subtotals, balances, and comparisons. Do not convert monetary amounts to `float`.
4. **Backward compatibility**: Preserve existing public function names, parameter contracts, return shapes, and CLI subcommands unless the task explicitly specifies changing them.
5. **No external dependencies**: Use the Python 3.12 standard library only.
6. **Input validation**: Validate dates in ISO `YYYY-MM-DD` format and normalize currency codes to uppercase when parsing or handling user inputs.
7. **Automated unit tests**: Add or update focused unit tests in `tests/` covering normal cases and relevant edge cases for your change.
8. **Verify test suite**: Run `python3 -m unittest discover -s tests -v` from the repository root and confirm all tests pass before finishing.
9. **Concise handoff summary**: Report the files modified, the key behavior changes, and the exact test command outcome.
