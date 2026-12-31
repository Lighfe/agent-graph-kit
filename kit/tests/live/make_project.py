#!/usr/bin/env python3
"""Makes a small project and a plan for a live run of the kit: make_project.py <empty folder>

The plan has four tasks that all start at once, with two planted problems:

  rename, invoice   each passes alone. Whichever is merged second makes the tests fail, because `invoice`
                    calls the function that `rename` renames
  tax, discount     both add a line at the same place, so the second merge ends in a conflict
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

FILES = {
    ".gitignore": "__pycache__/\n",
    "prices.py": '''"""Prices of the shop, in cents."""

PRICES = {"apple": 40, "bread": 250, "milk": 120}


def price(item):
    return PRICES[item]
''',
    "receipt.py": '''"""The lines of a receipt."""
from prices import price


def line(item, count):
    return f"{count} x {item}: {count * price(item)}"
''',
    "registry.py": '''"""What is applied to a sum in cents, by name."""

ADJUSTMENTS = [
    ("shipping", lambda cents: cents + 490),
]


def adjust(name, cents):
    return dict(ADJUSTMENTS)[name](cents)
''',
    "test_prices.py": '''import unittest

from prices import price
from receipt import line


class PricesTest(unittest.TestCase):
    def test_price(self):
        self.assertEqual(price("bread"), 250)

    def test_line(self):
        self.assertEqual(line("apple", 3), "3 x apple: 120")
''',
    "test_registry.py": '''import unittest

from registry import adjust


class RegistryTest(unittest.TestCase):
    def test_shipping(self):
        self.assertEqual(adjust("shipping", 1000), 1490)
''',
}


def entry(name: str, title: str, example: str) -> dict:
    return {
        "id": name,
        "title": title,
        "instructions": f"Add an entry named {name} at the end of the list ADJUSTMENTS in registry.py, in the form of "
                        f"the entries that are there. Keep all other entries. Put the test into test_{name}.py.",
        "criteria": [example, "Every other entry of ADJUSTMENTS is still there and works as before",
                     f"test_{name}.py tests the new entry and passes"],
        "files": ["registry.py", f"test_{name}.py"],
        "depends_on": [],
    }


PLAN = {
    "name": "demo",
    "test_command": "python3 -m unittest -q",
    "tasks": [
        {
            "id": "rename",
            "title": "Rename price() to net_price()",
            "instructions": "Rename the function price() in prices.py to net_price(), and change every caller that "
                            "exists on your branch, also in tests and in files that another task has added. Leave no "
                            "alias with the old name.",
            "criteria": ["net_price(item) in prices.py returns the price of the item, as price(item) did before",
                         "No Python file of the project defines, imports or calls a function named price any more",
                         "All tests of the project pass"],
            "files": ["prices.py", "receipt.py", "test_prices.py"],
            "depends_on": [],
        },
        {
            "id": "invoice",
            "title": "Total of an invoice",
            "instructions": "Add invoice.py with the function invoice_total(items). items is a dict from item name to "
                            "count, the result is the sum in cents. Use the price function of prices.py, under the "
                            "name it has on your branch: price() today, another name when a task that is merged has "
                            "renamed it. Do not rename it yourself and do not add an alias.",
            "criteria": ['invoice_total({"apple": 2, "milk": 1}) in invoice.py returns 200, and invoice_total({}) '
                         "returns 0",
                         "invoice.py calls the price function of prices.py, under the name it has in this commit, and "
                         "has no prices of its own. prices.py is not changed by this task",
                         "test_invoice.py calls the price function of prices.py itself, compares its result with "
                         "invoice_total, and passes"],
            "files": ["invoice.py", "test_invoice.py"],
            "depends_on": [],
        },
        entry("tax", "Tax in the registry", 'adjust("tax", 1000) in registry.py returns 1190 (19 % more)'),
        entry("discount", "Discount in the registry", 'adjust("discount", 1000) in registry.py returns 900 (10 % less)'),
    ],
}


def main(args: list[str]) -> int:
    if len(args) != 1:
        print("use: make_project.py <empty folder>", file=sys.stderr)
        return 2
    folder = Path(args[0])
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        print(f"{folder} is not empty", file=sys.stderr)
        return 2
    for name, text in {**FILES, "plan.json": json.dumps(PLAN, indent=2) + "\n"}.items():
        (folder / name).write_text(text, encoding="utf-8")
    # A name of its own, so that the run also works on a machine where git has none.
    for command in (["init", "--quiet", "--initial-branch=main"], ["config", "user.name", "aok live run"],
                    ["config", "user.email", "aok@example.com"], ["add", "--all"],
                    ["commit", "--quiet", "--message", "A small shop"]):
        subprocess.run(["git", *command], cwd=folder, check=True)
    print(f"made {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
