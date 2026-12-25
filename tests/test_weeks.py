"""Several weeks in a row, with a person who corrects things. Does the swarm learn, and does it listen?

    python tests/test_weeks.py --seed 344 --business shops
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from made_up import HERE, as_known, business, put, whole
import pandas as pd


def tries(run):
    return (run.read("marks").quick == "no").sum()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=344)
    parser.add_argument("--business", default="shops")
    args = parser.parse_args()
    results = []

    def check(what, fine, more=""):
        results.append(bool(fine))
        print(f"{'fine' if fine else 'BAD ':5}{what}{f' ({more})' if more != '' else ''}")
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files, keep, all_ = folder / "files", folder / "keep", business(args.business, args.seed)[0]
        week = lambda back, settings=(): whole(put(as_known(all_, back), files), keep, settings)
        table = lambda name: pd.read_csv(keep / name, dtype=str, keep_default_na=False)
        first = week(6, [("copy to", folder / "second place")])
        second = week(4)
        check("the second run needs far fewer tries", tries(second) < tries(first) / 2, f"{tries(first)}, then {tries(second)}")
        was, now = (r.read("chosen").set_index("number").method for r in (first, second))
        check("most methods keep their job", (was.reindex(now.index) == now).mean() >= .7, f"{(was.reindex(now.index) == now).sum()} of {len(now)}")

        memory = table("memory.csv")
        links = memory[memory.kind == "link"].index
        wrong, gone, method = links[0], links[-1], memory[memory.kind == "method"].index[-1]
        said, lost, number = (memory.loc[k, ["about", "says"]].tolist() for k in (wrong, gone, method))
        memory.loc[wrong, "yours"], memory.loc[method, "yours"] = "no", "recent average"
        memory.drop(index=gone).to_csv(keep / "memory.csv", index=False)
        third = week(2)
        used = {(r.number, f"{r.kind}: {r.other}") for r in third.read("connections").itertuples()}
        check("a line with “no” is not used any more", tuple(said) not in used, " ".join(said))
        check("and stays in the memory", (table("memory.csv").query("kind == 'link' and about == @said[0] and says == @said[1]").yours == "no").all())
        check("a line that was taken out stays away", tuple(lost) not in used and tuple(lost) not in set(zip(table("memory.csv").about, table("memory.csv").says)), " ".join(lost))
        check("a person's own method is used", third.read("chosen").set_index("number").method[number[0]] == "recent average", number[0])
        fourth = week(0)
        used = {(r.number, f"{r.kind}: {r.other}") for r in fourth.read("connections").itertuples()}
        check("all of that also holds two weeks later", tuple(said) not in used and tuple(lost) not in used and fourth.read("chosen").set_index("number").method[number[0]] == "recent average")
        again = week(0)
        check("a second run on the same day has a folder of its own", again.folder != fourth.folder, again.folder.name)
        a, b = (r.read("slices").set_index(["number", "by", "group"]).next.sort_index() for r in (fourth, again))
        check("and says the same", len(a) == len(b) and ((a - b).abs() <= .02 * a.abs() + .01).mean() > .95, f"{((a - b).abs() <= .02 * a.abs() + .01).mean():.0%} of the numbers")
        copied = folder / "second place" / "keep"
        check("there is a copy in a second place", (copied / "memory.csv").exists() and (copied / "page.html").exists() and not list(copied.rglob("tried")), (copied / "checked.txt").read_text().strip() if (copied / "checked.txt").exists() else "")
        check("only the runs that are still needed keep their tables", len([f for f in (keep / "runs").iterdir() if (f / "rows").exists()]) <= 2)
        for bad in (HERE / "my files", HERE):
            done = subprocess.run([sys.executable, "-m", "swarm", str(files), str(bad)], cwd=HERE, capture_output=True, text=True)
            check("it refuses to keep anything in the folder of the code", done.returncode and "public" in done.stderr and not (HERE / "my files").exists(), done.stderr.strip()[:80])
    print(f"\n{sum(results)} of {len(results)}")


if __name__ == "__main__":
    main()
