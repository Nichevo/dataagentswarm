"""Is every line of directions.csv followed, exactly and nothing else, and does it say so when it cannot be?

    python tests/test_wishes.py --seed 422 --processes 2

Each made-up business gets lines with names, dates and amounts that are drawn at random. What should come of them is worked out here, from the forecast before and in a simpler way than
the swarm does it. Then the shops get the other kinds of lines, and lines with every kind of mistake in them.
"""
import argparse
import csv
import json
import re
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

from made_up import ALL, TODAY, as_known, business, put, whole
import numpy as np
import pandas as pd

NOW = datetime(TODAY.year, TODAY.month, TODAY.day, 8)
HEAD = ["do", "number", "who", "value", "from", "until"]
QUICK = [("not allowed", "what all of them teach, what a ready-made model says, a ready-made model that knows what is coming")]          # the methods that take long have nothing to do with this
say = lambda d: f"{d.day} {d:%b %Y}"


def write(keep, lines):
    keep.mkdir(parents=True, exist_ok=True)
    with open(keep / "directions.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([HEAD, *([*line, "", "", "", "", ""][:6] for line in lines)])


def answers(keep):
    return pd.read_csv(keep / "directions.csv", dtype=str, keep_default_na=False).understood.tolist()


def before(run, number):
    chosen = run.read("chosen").set_index("number")
    return run.tried(number, chosen.method[number])


def sums(x, k, name):
    """What one name adds up to in each step. `k` says which part of the names it is."""
    names = x.columns.get_level_values(k).astype(str)
    return x.loc[:, names == name].sum(axis=1).to_numpy()


def drawn(name, seed):
    """Lines about one number of a business, each about another name, and then what came of them."""
    rng, files = np.random.default_rng([seed, ALL.index(name)]), business(name, seed)[0]
    known, out = as_known(files), []
    some = [(f, c, [k for k in kinds if kinds[k] == "thing"]) for f, (rows, kinds) in files.items() if "when" in kinds.values() and "start" not in kinds.values() for c in kinds if kinds[c] == "amount"]
    some = [(f, c, k) for f, c, things in some for k in things if known[f][k].nunique() >= 6]
    if not some:
        return name, []
    file, column, thing = some[rng.integers(len(some))]
    names = [str(x) for x in rng.permutation(known[file][thing].dropna().unique())]
    number, week = f"{file}.{column}", pd.Timedelta(days=7)
    first, last = TODAY + pd.Timedelta(days=1) + week * int(rng.integers(1, 4)), TODAY + week * int(rng.integers(6, 10))
    size, share = int(rng.integers(-60, 90)) or 5, int(rng.integers(30, 150))
    rows = known[file]
    when = next(k for k, v in files[file][1].items() if v == "when")
    lately = rows[(pd.to_datetime(rows[when]) > TODAY - pd.Timedelta(weeks=12)) & (rows[thing].astype(str) == names[1])][column].sum()
    total, since = float(np.round(lately * rng.uniform(1.4, 2.2) + 10)), pd.Timestamp(TODAY.year, 1, 1)
    typo = names[5][:-1] + names[5][-1] * 2
    lines = [("expect a change", number, names[0], f"{size:+d}%", say(first), say(last)), ("keep a total", f"{file} {column}", names[1], f"{total:,.0f}", say(TODAY + pd.Timedelta(days=1)), say(last)),
             ("stops", number, names[2], "", say(first)), ("sells like", number, "BRAND NEW", f"{names[3]}, {share}%", say(first)), ("tell me when", number, names[4], "below 0.01"), ("tell me when", number, f"each {thing}", "above 0.01"),
             ("expect a change", number, typo, "+10%")]
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        write(folder / "keep", lines)
        run = whole(put(known, folder / "files"), folder / "keep", QUICK, NOW)
        heard, was, now = answers(folder / "keep"), before(run, number), run.forecast(number)
        k, steps = run.number(number).things.index(thing), was.index
        length = run.step(run.number(number))
        within = lambda a, b: np.array([max((min(d + pd.Timedelta(days=max(length, 1)), b + pd.Timedelta(days=1)) - max(d, a)).total_seconds(), 0) / 86400 / max(length, 1) for d in steps])
        monthly = length >= 28
        on, late = within(first, last), within(first, TODAY + pd.Timedelta(days=9999))
        fine = lambda what, yes: out.append((f"{name}: {what}", bool(yes)))
        close = lambda a, b: np.allclose(a, b, rtol=.02 if monthly else 1e-6, atol=1e-6)
        fine(f"{size:+d}% for {thing} {names[0]}", close(sums(now, k, names[0]), sums(was, k, names[0]) * (1 + size / 100 * on)))
        fine(f"a total for {names[1]}", abs((sums(now, k, names[1]) * within(TODAY + pd.Timedelta(days=1), last)).sum() / total - 1) < (.02 if monthly else .001))
        fine(f"{names[2]} stops", close(sums(now, k, names[2]), sums(was, k, names[2]) * (1 - late)))
        fine(f"a new one sells like {names[3]}", close(sums(now, k, "BRAND NEW"), sums(was, k, names[3]) * share / 100 * late))
        others = [c for c in was.columns if str(c[k] if isinstance(c, tuple) else c) not in names[:3]]
        fine("everything else stays the same", np.allclose(now[others], was[others]))
        low = sums(now, k, names[4]) < .01
        real = run.history(run.number(number))
        nothing = sums(real, k, names[4])[-1] < .01
        fine("tell me when", ("now" if nothing else say(steps[low.argmax()]) if low.any() else "is not below") in heard[4])
        high = sum(sums(now, k, x).max() > .01 for x in set(now.columns.get_level_values(k).astype(str)))
        fine("tell me when, for each", f"{high} of the" in heard[5])
        fine("a typing mistake", heard[6].startswith("Not followed.") and f"“{names[5]}”" in heard[6])
        fine("every line has an answer", all(heard) and not any(h.startswith("Not") for h in heard[:6]))
        check = run.read("checked").set_index("line").fine
        fine("the checkers agree", (check[run.read("story").query("kind in ['yours', 'asked', 'focus']").line] == "yes").all() and (run.read("boards_checked").fine == "yes").all())
        fine("every agent finished", "Every agent finished" in (run.folder / "report.txt").read_text())
        if not all(yes for _, yes in out):
            out.append((f"{name}: " + " | ".join(heard) + (run.folder / "report.txt").read_text()[80:400], None))
    return name, out


def shops(seed):
    """The other kinds of lines, and lines that cannot be followed."""
    out, known = [], as_known(business("shops", seed)[0])
    fine = lambda what, yes: out.append((f"shops: {what}", bool(yes)))
    items, family = known["items"].item.astype(str).tolist(), known["items"].set_index(known["items"].item.astype(str)).family
    a, b = sorted(set(family))[:2]
    in_a = [i for i in items if family[i] == a]
    old = next(i for i in items if family[i] == b)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files = put(known, folder / "files")
        plain = whole(files, folder / "plain", QUICK, NOW)
        told = lambda run: [n.split(".")[0] for n in run.read("story").query("kind not in ['count', 'yours', 'asked', 'focus']").number]
        hush = next((n for n in told(plain) if n != "sales"), "production")
        lines = [("focus on", "", f"{a}, S1"), ("leave out", "", "store S4"), ("stay quiet about", hush), ("expect", "sales", a, "50%"), ("keep a total", "sales", "S2", "9000", "", "Aug 2026"), ("keep a total", "sales", b, "6,000", "", "31/08/2026"),
                 ("replaces", "sales", "2001", old, "1 Aug 2026"), ("tell me when", "stock", "each store", "below 5000")]
        write(folder / "keep", lines)
        run = whole(files, folder / "keep", QUICK, NOW)
        heard, was, now, story = answers(folder / "keep"), before(run, "sales.units"), run.forecast("sales.units"), run.read("story")
        fine("all of them are followed", not any(h.startswith("Not") or not h for h in heard))
        page = (run.folder / "page.html").read_text(encoding="utf-8")
        focus = json.loads(re.search(r"id=focus>(.*?)</script>", page)[1])
        fine("the page begins with what to focus on", sorted(x for _, x in focus) == sorted([a, "S1"]) and (story.kind == "focus").any())
        fine("a store that is left out is nowhere", "S4" not in now.columns.get_level_values(0) and "S4" not in run.forecast("stock.on_hand").columns.get_level_values(0) and not story.text.str.contains("S4").any())
        fine("and is there without that line", "S4" in plain.forecast("sales.units").columns.get_level_values(0))
        fine(f"no lines about what to be quiet about ({hush})", hush not in told(run) and hush in told(plain))
        until = (now.index + pd.Timedelta(days=7) - pd.Timestamp("2026-09-01")).days.to_numpy()
        share = np.clip(1 - until / 7, 0, 1)
        group = now.columns.get_level_values(1).astype(str).map(family)
        both = (sums(now, 0, "S2") @ share, now.loc[:, group == b].sum(axis=1).to_numpy() @ share)
        fine(f"two totals that overlap are both kept ({both[0]:,.0f} and {both[1]:,.0f})", abs(both[0] / 9000 - 1) < .002 and abs(both[1] / 6000 - 1) < .002)
        fine("what takes over goes on where the other one ends", sums(now, 1, old)[now.index >= "2026-08-03"].sum() == 0 < sums(now, 1, "2001")[now.index >= "2026-08-03"].sum() and sums(now, 1, "2001")[now.index < "2026-07-20"].sum() == 0)
        stock = run.forecast("stock.on_hand")
        more = plain.forecast("stock.on_hand").loc[:, lambda x: x.columns.get_level_values(1).astype(str).isin(in_a) & (x.columns.get_level_values(0) == "S1")].sum(axis=1)
        less = stock.loc[:, stock.columns.get_level_values(1).astype(str).isin(in_a) & (stock.columns.get_level_values(0) == "S1")].sum(axis=1)
        fine(f"the stock goes along with the sales ({less.iloc[3]:,.0f} after four weeks, and not {more.iloc[3]:,.0f})", less.iloc[3] < more.iloc[3])
        fine("the checkers agree", (run.read("checked").set_index("line").fine[story.query("kind in ['yours', 'asked', 'focus']").line] == "yes").all() and (run.read("boards_checked").fine == "yes").all())

        wrong = [("hocus pocus",), ("expect a change", "sales", a, "a lot"), ("expect a change", "sales", a, "+10%", "31 Jun 2026"), ("expect a change", "sales", a, "+10%", "1 Aug 2026", "1 Jul 2026"), ("keep a total", "stock", "S1", "100"),
                 ("keep a total", "sales", "S1", "10", "1 Jan 2026", "31 Aug 2026"), ("keep a total", "sales", "S1", "10000", "", "2031"), ("expect a change", "sails", a, "+10%"), ("expect a change", "materials", "S1", "+10%"), ("stops", "sales", "nobody at all"),
                 ("tell me when", "stock", "S1", "soon"), ("tell me when", "stock", "each planet", "below 3"), ("focus on",), ("sells like", "sales", "2002", ""), ("leave out", "", "everything"), ("expect a change", "sales", a, "-300%"),
                 ("keep a total", "sales", "S1", "3000", "", "Aug 2026"), ("keep a total", "sales", "", "2000", "", "Aug 2026")]
        write(folder / "keep", wrong)
        run = whole(files, folder / "keep", QUICK, NOW)
        heard, same = answers(folder / "keep"), run.forecast("sales.units")
        fine("every mistake is explained", all(h.startswith("Not followed.") for h in heard[:16]) and any(h.startswith("Not followed.") for h in heard[16:]))
        fine("and every agent finished", "Every agent finished" in (run.folder / "report.txt").read_text())
        out.append(("\n".join(f"      {w}: {h}" for w, h in zip(wrong, heard)), None))
        write(folder / "keep", [])
        run = whole(files, folder / "keep", QUICK, NOW)
        fine("without lines everything is as before", np.allclose(run.forecast("sales.units"), before(run, "sales.units")) and "S4" in run.forecast("sales.units").columns.get_level_values(0) and same is not None)
    return "shops", out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=422)
    parser.add_argument("--businesses", nargs="+", default=ALL)
    parser.add_argument("--processes", type=int, default=2)
    a = parser.parse_args()
    with ProcessPoolExecutor(a.processes) as pool:
        jobs = [pool.submit(shops, a.seed), *(pool.submit(drawn, name, a.seed) for name in a.businesses)]
        results = [line for job in jobs for line in job.result()[1]]
    for what, yes in results:
        print(what if yes is None else f"{'fine' if yes else 'BAD ':5}{what}")
    told = [yes for _, yes in results if yes is not None]
    print(f"\n{sum(told)} of {len(told)}")


if __name__ == "__main__":
    main()
