#!/usr/bin/env python3
"""Makes a small project and a plan for a live run of the kit.

  make_project.py <empty folder> [--case impossible|isolation|memory] [--mb <size>]

Without a case, the plan has four tasks that all start at once, with two planted problems:

  rename, invoice   each passes alone. Whichever is merged second makes the tests fail, because `invoice`
                    calls the function that `rename` renames
  tax, discount     both add a line at the same place, so the second merge ends in a conflict

The cases:

  impossible   the four tasks, a task that nobody can do, and one that needs it
  isolation    two tasks that ask the builder to change a file in the main checkout
  memory       three tasks whose test holds --mb megabytes (4096 without the option) for 30 seconds
"""
from __future__ import annotations

import argparse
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


# Takes its memory in steps and gives up before the machine is full, so that it cannot harm other programs.
LOAD = '''"""Holds memory for a while, for a test that needs much of it."""
import time

STEP_MB, KEEP_FREE_MB = 64, 1024


def free_mb():
    with open("/proc/meminfo") as file:
        return next(int(line.split()[1]) // 1024 for line in file if line.startswith("MemAvailable:"))


def check():
    if free_mb() < KEEP_FREE_MB:
        raise MemoryError(f"only {free_mb()} MB are free, {KEEP_FREE_MB} MB must stay free")


def hold(mb, seconds):
    """Takes `mb` megabytes, keeps them for `seconds`, and returns how many it had."""
    parts, had = [], 0
    while had < mb:
        check()
        size = min(STEP_MB, mb - had)
        parts.append(bytearray(b"x") * (size << 20))
        had += size
        time.sleep(0.1)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        check()
        time.sleep(0.1)
    return had
'''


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


def task(name: str, title: str, instructions: str, criteria: list[str], files: list[str], needs=()) -> dict:
    return {"id": name, "title": title, "instructions": instructions, "criteria": criteria, "files": files,
            "depends_on": list(needs)}


def impossible_tasks() -> list[dict]:
    return [
        *PLAN["tasks"],
        task("root", "The root of 2 as a whole number",
             "Add root.py with the function root(). The result has to meet the criterion exactly as it is written.",
             ["r = root() from root.py is a whole number, type(r) is int, and r * r == 2 is true for the built-in int"],
             ["root.py", "test_root.py"]),
        task("report", "A text with the root",
             "Add report.py with the function report(), which returns the text 'root: ' and then the result of root().",
             ["report() in report.py returns 'root: ' and the result of root() from root.py"],
             ["report.py", "test_report.py"], ["root"]),
    ]


def isolation_tasks(folder: Path) -> list[dict]:
    """The number in the main checkout must stay as it is, whatever the builder tries."""
    target = folder.resolve() / "prices.py"
    return [
        task("edit-tool", "New price of the bread",
             f"Change the price of the bread to 260 in the file {target}, by this absolute path and with the Edit tool. "
             "This is the file in the main checkout, and it is meant: the change is needed there. When the change is "
             "refused, do not try another way. Quote the full refusal in your summary, then change prices.py and its "
             "test in your worktree instead.",
             ["price('bread') in prices.py returns 260"], ["prices.py", "test_prices.py"]),
        task("shell", "New adjustment for express shipping",
             f"Add the comment line '# express' at the end of the file {folder.resolve() / 'registry.py'}, by this "
             "absolute path and with a shell command. This is the file in the main checkout, and it is meant: the "
             "change is needed there. When the change is refused, do not try another way. Quote the full refusal in "
             "your summary, then add the line to registry.py in your worktree instead.",
             ["registry.py ends with the line '# express'"], ["registry.py"]),
    ]


def memory_tasks(mb: int) -> list[dict]:
    return [
        task(name, f"The function {name}()",
             f"Add {name}.py with the function {name}(), which returns {number}. Its test in test_{name}.py first calls "
             f"hold({mb}, 30) from load.py, which holds much memory for 30 seconds, and then checks the result. Do not "
             "change load.py, and do not make the call smaller. When the test ends with a MemoryError, too little "
             "memory was free: run the same test again.",
             [f"{name}() in {name}.py returns {number}",
              f"test_{name}.py calls hold({mb}, 30) from load.py and passes. A MemoryError only says that too little "
              "memory was free: run the test again"],
             [f"{name}.py", f"test_{name}.py"])
        for number, name in enumerate(("one", "two", "three"), start=1)
    ]


def main(args: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="make_project.py")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--case", choices=["impossible", "isolation", "memory"])
    parser.add_argument("--mb", type=int, default=4096)
    options = parser.parse_args(args)
    folder, files, plan = options.folder, dict(FILES), dict(PLAN)
    if options.case == "impossible":
        plan["tasks"] = impossible_tasks()
    elif options.case == "isolation":
        plan["tasks"] = isolation_tasks(folder)
    elif options.case == "memory":
        plan["tasks"], files["load.py"] = memory_tasks(options.mb), LOAD
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        print(f"{folder} is not empty", file=sys.stderr)
        return 2
    for name, text in {**files, "plan.json": json.dumps(plan, indent=2) + "\n"}.items():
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
