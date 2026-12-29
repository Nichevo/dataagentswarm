"""What happens when somebody simply uses it, week after week, with files and names as they are.

    python tests/test_everyday.py --seed 994               # about one minute

None of these are damaged files. They are a name with a comma in it, a copy of a file that is still in the folder, a file that is not there one week, an answer in a whole
sentence, and so on. Twelve of the fifteen once went wrong, most of them without a word on the page.
"""
import argparse
import csv
import gzip
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import READING, as_known, business, put, start, whole, work

from swarm.runner import run as runner
from swarm.safety import NotApart

HEADS = {"units": "Qty. sold", "store": "Store No.", "item": "Item #", "on_hand": "SOH | units", "family": "Family | group"}
STORES = {"S1": "O'Brien & Sons", "S2": 'Store "Two", North', "S3": "Smith, J. <b>", "S4": "Ünïcødé 店"}
FILES = {"sales": "sales v1.2 (final), east", "stock": "stock.2026"}
WRONG = [("days ahead", "soon"), ("time limit in minutes", "-5"), ("what counts", "everything"), ("switched off", "Nobody")]


def names(seed):
    """Names that hold the signs that the swarm writes itself, and a settings.csv of an older version with values that cannot be right."""
    with tempfile.TemporaryDirectory() as folder:
        files = {FILES.get(n, n): t.assign(**({"store": t.store.map(STORES)} if "store" in t else {})).rename(columns=HEADS) for n, t in as_known(business("shops", seed)[0]).items()}
        keep = Path(folder) / "keep"
        run = whole(put(files, Path(folder) / "files"), keep, WRONG)
        boards, said, page = run.read("boards_checked"), list(run.read("problems").what), (run.folder / "page.html").read_text(encoding="utf-8").replace("\u00a0", " ")
        settings = (keep / "settings.csv").read_text(encoding="utf-8-sig")
        return [("with a comma, a dot or an upright line in names, every number is on the dashboard", len(boards) == len(run.read("numbers")) > 3 and (boards.fine == "yes").all(), f"{(boards.fine == 'yes').sum()} of {len(run.read('numbers'))}"),
                ("no line of the story is wrong", (run.read("checked").fine == "yes").all(), ""),
                ("a name with a comma is on the page as it was", "Store &quot;Two&quot;, North" in page or 'Store "Two", North' in page, ""),
                ("a wrong value in settings.csv is said, and the usual one is used", sum("settings.csv" in s for s in said) == len(WRONG) and all("could not finish" not in s for s in said), len(said)),
                ("a setting that is new gets a line in settings.csv", "\ndates," in settings and "days ahead,soon" in settings, "")]


def weeks(seed):
    """A file is not there in the second week. In the third, a person says that it is gone for good. Then the same private folder gets the files of a clinic."""
    with tempfile.TemporaryDirectory() as folder:
        shops, keep, out = business("shops", seed)[0], Path(folder) / "keep", []
        first = whole(put(as_known(shops, 2), Path(folder) / "files"), keep)
        second = whole(put({n: t for n, t in as_known(shops, 1).items() if n != "promotions"}, Path(folder) / "files"), keep)
        guarded = second.read("guarded")
        mine = guarded[guarded.file == "promotions"]
        out.append(("a file that is gone does not hold the others up", second.today > first.today and not guarded.what.str.contains("waits").any(), f"{first.today:%d %b} and {second.today:%d %b}"))
        out.append(("the one of last time is used for it, with a question", "promotions" in second.names() and mine.then.str.contains("last good").any() and "promotions" in (keep / "questions.csv").read_text(encoding="utf-8-sig"), ""))
        with open(keep / "questions.csv", encoding="utf-8-sig", newline="") as f:
            lines = [[about, question, "Yes, we stopped that export." if about == "promotions" else answer] for about, question, answer in csv.reader(f)]
        with open(keep / "questions.csv", "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(lines)
        third = whole(put({n: t for n, t in as_known(shops, 0).items() if n != "promotions"}, Path(folder) / "files"), keep)
        out.append(("an answer in a whole sentence is understood", "promotions" not in third.names() and third.today > second.today, ""))
        clinic = as_known(business("clinic", seed)[0])
        other = whole(put(clinic, Path(folder) / "files"), keep)
        said = list(other.read("problems").what)
        out.append(("other files in the same private folder are a new start", set(other.names()) <= set(clinic) and len(other.names()) > 3 and any("new start" in s for s in said), ", ".join(other.names())))
        out.append(("and every agent finished its work", not any("could not finish" in s for s in said), ""))
        try:
            runner(Path(folder) / "files", Path(folder) / "files", tell=lambda _: None)
            out.append(("the folder of the files cannot be the private folder too", False, ""))
        except NotApart:
            out.append(("the folder of the files cannot be the private folder too", True, ""))
        return out


def reading(seed):
    """What only takes reading the files."""
    with tempfile.TemporaryDirectory() as folder:
        shops, out, rng = as_known(business("shops", seed)[0]), [], np.random.default_rng(seed)
        sales = shops["sales"]

        def read(name, files, more=lambda where: None):
            where = put(files, Path(folder) / name / "files")
            more(where)
            return work(start(str(where), str(Path(folder) / name / "keep")), *READING)
        units = lambda run, name="sales": float(run.table(name).rows[[c for c, k in run.table(name).kind.items() if c == "units"][0]].sum())

        def copies(where):
            sales.to_csv(where / "sales - Copy.csv", index=False)
            (where / "old").mkdir()
            sales[sales.when < sales.when.max()].to_csv(where / "old" / "sales.csv", index=False)
        run = read("copies", shops, copies)
        out.append(("a copy of a file, and an older one in a folder, are not more data", [n for n in run.names() if "sales" in n] == ["sales"] and np.isclose(units(run), sales.units.sum()), ", ".join(run.names())))
        out.append(("and the page says that they were left out", run.read("arranged").did.str.contains("left out").any(), ""))

        def packed(where):
            with zipfile.ZipFile(where / "export of Monday.zip", "w", zipfile.ZIP_DEFLATED) as z:
                for name in ("stock", "deliveries"):
                    z.write(where / f"{name}.csv", f"out/{name}.csv")
                    (where / f"{name}.csv").unlink()
            (where / "sales.csv.gz").write_bytes(gzip.compress((where / "sales.csv").read_bytes()))
            (where / "sales.csv").unlink()
            (where / "broken.zip").write_bytes(b"PK\x03\x04 and then nothing that makes sense")
            (where / "notes.pdf").write_bytes(b"%PDF")
        run = read("packed", shops, packed)
        asked, inside = list(run.questions().question), {"sales", "stock", "deliveries"} <= set(run.names()) and np.isclose(units(run), sales.units.sum())
        out.append(("what is in a zip or gz file is read, one that does not open gets a question, and a text for people does not", inside and any("broken.zip" in q for q in asked) and not any("notes.pdf" in q for q in asked),
                    ", ".join(run.names())))

        many = rng.integers(2, 6, len(sales))                   # pallets: a few lines of the same size for each week, store and item, on some day of that week, without a number of their own
        lines = sales.loc[sales.index.repeat(many)].reset_index(drop=True)
        lines = lines.assign(units=np.round(lines.units / np.repeat(many, many), 1), when=(pd.to_datetime(lines.when) + pd.to_timedelta(rng.integers(0, 7, len(lines)), unit="D")).dt.strftime("%Y-%m-%d"))
        run = read("pallets", shops | {"sales": lines})
        out.append(("separate lines of the same size on one day are all counted", np.isclose(units(run), lines.units.sum()), f"{units(run):,.0f} of {lines.units.sum():,.0f}"))
        return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=994)
    args = parser.parse_args()
    with ProcessPoolExecutor(3) as pool:
        results = [r for some in [pool.submit(do, args.seed) for do in (weeks, names, reading)] for r in some.result()]
    for what, fine, more in results:
        print(f"{'fine' if fine else 'BAD ':5}{what}{f' ({more})' if more != '' else ''}")
    print(f"\n{sum(bool(fine) for _, fine, _ in results)} of {len(results)} are fine")
    return all(fine for _, fine, _ in results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
