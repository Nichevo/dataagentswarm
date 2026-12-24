"""Does a run go on if a file is too strange?

    python test_strange.py

One file is spoiled at a time, next to the files of a made-up business. Every run has to end with a page. What the brains can work out they should work out, and what they
cannot should be a question on that page. `today` spoils a file that was fine on the last run.
"""
import argparse
import tempfile
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import swarm
from test_running import on_paper

warnings.filterwarnings("ignore")
STOCK = [f"S{i % 4 + 1},{1001 + i % 25},{i}" for i in range(100)]
NEW = {                                         # what is in the extra file, and if it takes a person to settle it
    "empty": (b"", True),
    "headings alone": (b"store,item,units\n", True),
    "a picture with the wrong name": (bytes(np.random.default_rng(1).integers(0, 256, 5000, dtype=np.uint8)), True),
    "rows of different length": (("a,b\n" + "1,2\n3,4,5,6\n7\n" * 5).encode(), True),
    "one column with notes": (("note\n" + "\n".join(f"call {i} about the late truck" for i in range(40))).encode(), False),
    "semicolons": ("\n".join(["store,item,stock", *STOCK]).replace(",", ";").encode(), False),
    "a title above the table": ("\n".join(["Stock report,,", "made on Monday,,", ",,", "store,item,stock", *STOCK]).encode(), False),
    "letters of an old program": (("store,name\n" + "\n".join(f"S{i % 4 + 1},Café {i}" for i in range(50))).encode("latin-1"), False),
    "two headings the same": (("store,units,units\n" + "\n".join(f"S{i % 4 + 1},{i},{i * 2}" for i in range(50))).encode(), False),
}
TODAY = {"empty today": lambda old: b"", "cut off today": lambda old: old[:len(old) // 2] + b"\n1,2,3,4,5,6,7,8,9\n" * 400, "a picture today": lambda old: NEW["a picture with the wrong name"][0]}


def one(job):
    name, seed, what = job
    with tempfile.TemporaryDirectory() as t:
        files, out = Path(t) / "files", Path(t) / "out"
        shown = on_paper(name, seed, files)
        if what in NEW:
            strange, (inside, asks) = files / "extra.csv", NEW[what]
        else:
            swarm.run(files, out, at_once=1, first=True)
            (out / "page.html").unlink()
            strange = files / f"{max(shown, key=lambda n: len(shown[n]))}.csv"          # the largest one, so everything hangs on it
            inside, asks = TODAY[what](strange.read_bytes()), True
        strange.write_bytes(inside)
        r = swarm.run(files, out, at_once=1)
        questions = pd.read_csv(out / "questions.csv").question.tolist() if r.said else [r.problem]
        about = [q for q in questions if strange.name in q or strange.stem in q]
        numbers = pd.read_csv(out / "numbers.csv") if r.said else []
        return job, r.said is not None and (out / "page.html").exists(), asks, about[0] if about else "", len(numbers)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--businesses", nargs="+", default=["shops"])
    parser.add_argument("--seeds", type=int, nargs="+", default=[81])
    parser.add_argument("--what", nargs="+", default=[*NEW, *TODAY])
    parser.add_argument("--processes", type=int, default=3)
    args = parser.parse_args()
    with ThreadPoolExecutor(args.processes) as pool:                                    # every run starts processes of its own
        results = list(pool.map(one, [(b, s, w) for w in args.what for b in args.businesses for s in args.seeds]))
    for (name, seed, what), page, asks, question, numbers in results:
        print(f"{what:32} {name} {seed}: {'a page about ' + str(numbers) + ' numbers' if page else 'NO PAGE'}{'' if bool(question) == asks else ', NOT AS IT SHOULD BE'}{'. ' + question if question else ''}")
    print(f"{sum(r[1] for r in results)} of {len(results)} runs ended with a page. A question was asked in {sum(bool(r[3]) for r in results if r[2])} of the {sum(r[2] for r in results)} that need one, "
          f"and in {sum(bool(r[3]) for r in results if not r[2])} of the others")


if __name__ == "__main__":
    main()
