"""Does a run go on if a library is not there, does not start, or fails while it works?

    python test_libraries.py            every library that has a way around, about two minutes

It takes one library away at a time, by putting an empty one with the same name in front of it. Each run has to end with a page, and to say on it what is missing.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

HOW = {
    "not there": "raise ModuleNotFoundError(\"No module named '{0}'\", name='{0}')\n",
    "damaged": "raise OSError('{0}: a file of this library could not be loaded')\n",
    "fails while it works": "class Dataset:\n    def __init__(self, *_, **__):\n        raise RuntimeError('{0} stopped')\n",
}
HOW_PSUTIL = "raise ImportError('DLL load failed while importing _psutil_windows')\n"      # what a damaged one says on Windows
CASES = {"everything there": ({}, ""), "scipy not there": ({"scipy": "not there", "sklearn": "not there", "lightgbm": "not there"}, "lightgbm"), "lightgbm not there": ({"lightgbm": "not there"}, ""), "lightgbm damaged": ({"lightgbm": "damaged"}, ""),
         "lightgbm fails while it works": ({"lightgbm": "fails while it works"}, ""), "lightgbm and scikit-learn not there": ({"lightgbm": "not there", "sklearn": "not there"}, "lightgbm"),
         "psutil not there": ({"psutil": "not there"}, ""), "psutil damaged": ({"psutil": "damaged"}, "")}


def without(folder, away):
    """The folder of a PC on which these libraries are not as they should be, to be put before all others."""
    for name, how in away.items():
        (folder / name).mkdir(parents=True)
        (folder / name / "__init__.py").write_text(HOW_PSUTIL if (name, how) == ("psutil", "damaged") else HOW[how].format(name))
    return os.environ | {"PYTHONPATH": str(folder), "PYTHONWARNINGS": "ignore"}


def here(folder):
    """One run in this process, with whatever is there."""
    import swarm
    from test_running import on_paper
    folder = Path(folder)
    on_paper("shops", 83, folder / "files")
    began = time.perf_counter()
    swarm.run(folder / "files", folder / "out", at_once=2, first=True)
    (folder / "took").write_text(str(time.perf_counter() - began))


def one(case):
    away, asks = CASES[case]
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        done = subprocess.run([sys.executable, __file__, "--here", str(t)], env=without(t / "libraries", away), capture_output=True, text=True, cwd=Path(__file__).parent)
        page = t / "out" / "page.html"
        if not page.exists():
            return case, None, 0, False, done.stderr.strip().splitlines()[-1:]
        numbers, questions = pd.read_csv(t / "out" / "numbers.csv"), pd.read_csv(t / "out" / "questions.csv").to_string()
        own = " ".join(p.read_text(encoding="utf-8") for p in (t / "out").glob("*.html") if p != page)
        told = all(f"The library {name}" in own for name in away if name in ("lightgbm", "psutil")) and (f"The library {asks}" in questions if asks else "The library" not in questions)
        if done.returncode:                 # the page is there, but something after it went wrong
            return case, None, 0, False, done.stderr.strip().splitlines()[-1:]
        return case, numbers, float((t / "took").read_text()), told, []


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--at-once", type=int, default=3, help="how many runs next to each other")
    parser.add_argument("--here", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.here:
        return here(args.here)
    with ThreadPoolExecutor(args.at_once) as pool:
        for case, numbers, took, told, error in pool.map(one, CASES):
            print(f"{case:38}" + (f"a page about {len(numbers)} numbers in {took:.0f} s, expected to be {100 * numbers.misses_by.mean():.1f}% off. {'It says what is missing' if told and CASES[case][0] else 'Nothing to say' if told else 'IT DOES NOT SAY WHAT IS MISSING'}" if numbers is not None else f"NO PAGE {error}"), flush=True)


if __name__ == "__main__":
    main()
