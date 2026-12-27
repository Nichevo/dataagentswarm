"""Does a run go on if a file is too strange?

    python tests/test_strange_files.py

One strange file at a time goes next to the files of a made-up business, or takes the place of one that was fine on the last run. And some folders have very little in them.
Every run has to end with a page. What cannot be worked out has to be a question, and the other files still have to be used.
"""
import argparse
import csv
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import HERE, as_known, business, put
from test_layouts import lay

STOCK = [f"S{i % 4 + 1},{1001 + i % 25},{i}" for i in range(100)]
PICTURE = bytes(np.random.default_rng(1).integers(0, 256, 5000, dtype=np.uint8))
WEEKS = np.arange("2025-01-06", "2026-06-29", 7, dtype="datetime64[D]")
lines = lambda *some: "\n".join(some).encode()

NEXT_TO_IT = {                                  # what is in the extra file, and if it takes a person to settle it
    "empty": (b"", True),
    "headings alone": (b"store,item,units\n", True),
    "a picture with the wrong name": (PICTURE, True),
    "rows of different length": (("a,b\n" + "1,2\n3,4,5,6\n7\n" * 5).encode(), True),
    "one column with notes": (lines("note", *(f"call {i} about the late truck" for i in range(40))), False),
    "semicolons": (lines("store,item,stock", *STOCK).replace(b",", b";"), False),
    "a title above the table": (lines("Stock report,,", "made on Monday,,", ",,", "store,item,stock", *STOCK), False),
    "letters of an old program": (("store,name\n" + "\n".join(f"S{i % 4 + 1},Café {i}" for i in range(50))).encode("latin-1"), False),
    "two headings the same": (lines("store,units,units", *(f"S{i % 4 + 1},{i},{i * 2}" for i in range(50))), False),
    "a column without anything": (lines("week,kwh,remark", *(f"{d},{100 + k % 9}," for k, d in enumerate(WEEKS))), False),
    "one number that is far too large": (lines("week,kwh", *(f"{d},{1e15 if k == 40 else 100 + k % 9:.0f}" for k, d in enumerate(WEEKS))), False),
    "always zero": (lines("week,kwh", *(f"{d},0" for d in WEEKS)), False),
    "a date in the year 2999": (lines("week,kwh", *(f"{d},{100 + k % 9}" for k, d in enumerate(WEEKS)), "2999-01-01,100"), False),
}
INSTEAD = {"empty today": lambda old: b"", "cut off today": lambda old: old[:len(old) // 2] + b"\n1,2,3,4,5,6,7,8,9\n" * 400, "a picture today": lambda old: PICTURE}
ALONE = {                                       # all that is in the folder
    "nothing at all": {},
    "one list": {"items.csv": lines("item,family", *(f"{i},f{i % 3}" for i in range(30)))},
    "one short file": {"sales.csv": lines("week,units", *(f"{d},{k}" for k, d in enumerate(WEEKS[-5:])))},
    "one number for each week": {"sales.csv": lines("week,units", *(f"{d},{100 + k % 7}" for k, d in enumerate(WEEKS)))},
    "a damaged Excel file": {"sales.xlsx": PICTURE},
    "an Excel file": {"sales.xlsx": pd.DataFrame({"week": WEEKS, "units": 100 + np.arange(len(WEEKS)) % 7})},
    "two sheets": {"book.xlsx": {"sales": pd.DataFrame({"week": WEEKS, "units": 100 + np.arange(len(WEEKS)) % 7}), "notes": pd.DataFrame({"note": ["ask Kim"]})}},
}


def run(files, keep):
    done = subprocess.run([sys.executable, "-W", "ignore", "-m", "swarm", str(files), str(keep)], cwd=HERE, capture_output=True, text=True, timeout=300)
    page = keep / "page.html"
    text = page.read_text(encoding="utf-8") if page.exists() else ""
    with open(keep / "questions.csv", encoding="utf-8-sig", newline="") as f:
        questions = [r["question"] for r in csv.DictReader(f)]
    folder = max((keep / "runs").iterdir(), key=lambda f: (f.name[:10], len(f.name), f.name))
    chosen = len(list((folder / "chosen").glob("*.csv"))) if (folder / "chosen").exists() else 0
    return done.returncode == 0 and bool(text), "plainest form" in text, "went wrong" in text, questions, chosen, done.stderr[-400:]


def one(job):
    kind, what, seed = job
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files, keep, asks, name = folder / "files", folder / "keep", False, "extra"
        if kind == "alone":
            files.mkdir()
            lay(ALONE[what], files)
            asks, name = what in ("nothing at all", "a damaged Excel file"), "sales" if ALONE[what] else ""
        else:
            shown = put(as_known(business("clinic", seed)[0]), files)
            if kind == "next to it":
                inside, asks = NEXT_TO_IT[what]
                (files / "extra.csv").write_bytes(inside)
            else:
                run(files, keep)
                (keep / "page.html").unlink()
                file = max(shown.glob("*.csv"), key=lambda f: f.stat().st_size)         # the largest one, so everything hangs on it
                name, asks = file.stem, True
                file.write_bytes(INSTEAD[what](file.read_bytes()))
        page, plain, wrong, questions, many, error = run(files, keep)
        with open(max((keep / "runs").iterdir(), key=lambda f: (f.name[:10], len(f.name), f.name)) / "problems.csv", encoding="utf-8") as f:
            wrong = f.read().split("\n", 1)[1].strip()
        about = [q for q in questions if name in q]
        fine = page and not plain and not wrong and (bool(about) or not asks) and (kind == "alone" or many >= 5)
        return fine, kind, what, many, about[0] if about else "", wrong + ("plain " if plain else "") + error


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=342)
    parser.add_argument("--what", nargs="+")
    args = parser.parse_args()
    jobs = [(kind, what, args.seed) for kind, some in (("next to it", NEXT_TO_IT), ("instead", INSTEAD), ("alone", ALONE)) for what in some if not args.what or what in args.what]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(one, jobs))
    for fine, kind, what, many, question, error in results:
        print(f"{'fine' if fine else 'BAD ':5}{kind:12}{what:34}{many:3} numbers forecast   {question or 'nothing asked'}{'   ' + error if not fine else ''}")
    print(f"\n{sum(r[0] for r in results)} of {len(results)} runs went as they should")
    return all(r[0] for r in results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
