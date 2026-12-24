"""Runs both swarms on one of the made-up businesses, from its files to one page.

    python show.py shops
    python show.py gym --runs 3         three runs, four weeks apart, so that there is something to remember

Everything ends up in the folder out/shops: the files it was given, the results, the memory, and page.html, which opens in any browser.
"""
import argparse
import warnings
from pathlib import Path

import libraries

libraries.check()
import numpy as np                                      # noqa: E402
import pandas as pd                                     # noqa: E402

from businesses import BUSINESSES, TODAY                # noqa: E402
from checking import Checker                            # noqa: E402
from page import Page                                   # noqa: E402
from reading import read                                # noqa: E402
from remembering import Memory, think                   # noqa: E402
from telling import Storyteller                         # noqa: E402
from test_memory import on                              # noqa: E402
from writing import write                               # noqa: E402

warnings.filterwarnings("ignore")


def run(files, memory, folder, title):
    """One run: the analysis swarm writes its results in the folder, and the story swarm turns them into a page."""
    data, found, ask = think(files, memory)
    write(folder, data, found, ask)
    memory.save(folder)
    teller, checker = Storyteller(folder), Checker(*read(files), folder)           # the checker reads the files again by itself
    (folder / "page.html").write_text(Page(teller, checker).make(title), encoding="utf-8")
    return teller, checker


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("business", choices=list(BUSINESSES), nargs="?", default="shops")
    parser.add_argument("--seed", type=int, default=1, help="another number makes another business of the same kind")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    folder, memory = args.out / args.business.replace(" ", "-"), Memory()
    (folder / "files").mkdir(parents=True, exist_ok=True)
    (folder / "told.csv").unlink(missing_ok=True)
    made, _ = BUSINESSES[args.business](np.random.default_rng(args.seed))
    for back in reversed(range(args.runs)):
        files, _ = on(made, TODAY - pd.Timedelta(days=28 * back))
        for name, rows in files.items():
            rows.to_csv(folder / "files" / f"{name}.csv", index=False)
        teller, checker = run(files, memory, folder, f"What stands out: {args.business} (made-up data)")
    print("\n".join(f"{'' if not checker.check(line) else '(left out) '}{line.text}" for line in teller.lines()[:6]))
    print(f"\nThe page: {folder / 'page.html'}\nWhat the brains believe: {folder / 'memory.csv'}")


if __name__ == "__main__":
    main()
