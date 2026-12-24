"""Does the storyteller tell the truth, and would the checker notice if it did not?

    python test_story.py --seeds 1 2

First the checker reads the story about each made-up business as it is. Then mistakes are put in on purpose, one at a time:

    in the words        another size, the other way round, another thing, other weeks, another reason, or a number out of nowhere
    in the results      a total counted twice, two groups mixed up, a forecast that was changed later, or results of four weeks ago.
                        The storyteller then writes down in good faith what is not true
"""
import argparse
import json
import re
import shutil
import tempfile
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from businesses import BUSINESSES, TODAY
from checking import Checker
from remembering import Memory, think
from telling import Storyteller, named, one_of
from test_memory import on
from writing import write

warnings.filterwarnings("ignore")
OPPOSITE = {"higher": "lower", "lower": "higher", "late": "early", "early": "late"}
REASONS = ("ran out", "as unusual", "every year", "not explained")


def results(files, day, folder):
    memory = Memory()
    data, found, ask = think(on(files, day)[0], memory)
    write(folder, data, found, ask)
    memory.save(folder)
    return list(data.tables.values()), data.today


def change(line, i, **new):
    """The same line with something else in one of its claims, and in its words."""
    claim, text = line.claims[i], line.text
    for part, words in new.items():
        old = getattr(claim, part)
        at = text.lower().rfind(old.lower()) if part in ("says", "than") else text.lower().find(old.lower())
        text = text[:at] + words + text[at + len(old):]
    return replace(line, text=text, claims=(*line.claims[:i], replace(claim, **new), *line.claims[i + 1:]))


def notices(checker, line):
    """What the checker has against a line, by itself or because it says two different things about one question."""
    return checker.check(line) or list(checker.check_page([line]).values())


def in_words(line, teller, rng):
    """Every mistake that fits this line, as (what was done, the line)."""
    for i, c in enumerate(line.claims):
        if found := re.search(r"\d+", c.says) if c.asks not in REASONS + ("first to run out", "believed") else None:
            size = int(found[0])
            other = round(size * rng.choice([.3, .5, 1.6, 2.2]))
            other = other if abs(other - size) >= 3 else size + 3
            yield "another size", c, change(line, i, says=c.says.replace(found[0], str(other), 1))
        if way := next((w for w in OPPOSITE if re.search(rf"\b{w}\b", c.says)), None):
            yield "the other way round", c, change(line, i, says=c.says.replace(way, OPPOSITE[way]))
        if c.than:
            n = teller.numbers[teller.numbers.about == line.detail["about"]].iloc[0]
            r = teller.totals[(teller.totals.about == n.about) & (teller.totals.level == "everything")].iloc[0]
            _, last, year = teller.periods(n)
            if not c.place and r.year_before > 0 and abs(r.next / r["last"] - r.next / r.year_before) > .04:
                yield "other weeks", c, change(line, i, than=year if c.than == last else last)
        if c.asks == "odd":
            day = pd.to_datetime(re.search(r"\d+ \w{3} \d{4}", c.when)[0], format="%d %b %Y") - pd.Timedelta(days=70)
            when = re.sub(r"\d+ \w{3} \d{4}", f"{day.day} {day:%b %Y}", c.when)
            near = teller.odd[(teller.odd.about == line.detail["about"]) & (teller.odd["last"] >= day - pd.Timedelta(days=14)) & (teller.odd["first"] <= day + pd.Timedelta(days=28))]
            if near.empty:
                yield "other weeks", c, replace(change(line, i, when=when), claims=(replace(c, when=when),) + tuple(replace(x, when=when) for x in line.claims[1:]))
        if c.asks in ("biggest change", "odd", "first to run out", "latest", "off together") and c.place:
            for place, members in other_places(line, c, teller, rng):
                claims = tuple(replace(x, place=place, members=members) if x.place == c.place else x for x in line.claims)
                yield "another thing", c, replace(line, text=line.text.replace(c.place, place), claims=claims)
        if c.asks == "not explained" and (numbers := [n for n in teller.numbers.about if n != line.detail["about"]]):
            other = named(str(rng.choice(numbers)))
            says = f"{other} had run out"
            yield "another reason", c, replace(line, text=line.text.replace(f", and {c.says}", f", because {says}"), claims=(*line.claims[:i], replace(c, asks="ran out", says=says)))
        if c.asks == "ran out":
            says = "nothing in the files explains it"
            yield "another reason", c, replace(line, text=line.text.replace(f"because {c.says}", f"and {says}"), claims=(*line.claims[:i], replace(c, asks="not explained", says=says)))
    yield "a number out of nowhere", line.claims[0], replace(line, text=line.text[:-1] + f", or about {rng.integers(12, 900)} a day.")


def other_places(line, c, teller, rng):
    """Another part of the same number that the line would not be true for."""
    d = line.detail
    if c.asks == "latest":
        rows = d["rows"][d["rows"].late < d["rows"].late.max()]
        return [(str(rng.choice(rows.row)), ())] if len(rows) else []
    rows = teller.totals[teller.totals.about == d["about"]]
    if c.asks == "first to run out":
        things = teller.numbers[teller.numbers.about == d["about"]].things.iloc[0].split(", ")
        others = [g for g in rows[rows.level == ", ".join(things)].group if g not in set(d["rows"].thing)]
        return [(" in ".join(one_of(k, v) for k, v in reversed(list(zip(things, str(rng.choice(others)).split(", "))))), ())] if others else []
    if c.asks == "odd":
        level = next((k for k in str(teller.numbers[teller.numbers.about == d["about"]].things.iloc[0]).split(", ") if d["thing"] in set(rows[rows.level == k].group)), None)
        busy = set(teller.odd[(teller.odd.about == d["about"]) & (teller.odd["last"] >= d["first"] - pd.Timedelta(days=14)) & (teller.odd["first"] <= d["last"] + pd.Timedelta(days=14))].thing)
        others = [g for g in rows[(rows.level == level) & (rows["last"] > 0)].group if g not in busy] if "all" not in busy else []
        return [(one_of(level, str(rng.choice(others))), ())] if others else []
    mine = rows[(rows.level == d["level"]) & (rows.group == d["group"])].iloc[0]
    size = (lambda r: r.next / r["last"] - 1) if c.asks == "biggest change" else (lambda r: r.misses_by)
    others = [r for _, r in rows[(rows.level == d["level"]) & (rows["last"] > 0)].iterrows() if abs(size(r) - size(mine)) > .02]
    return [teller.place(d["level"], others[rng.integers(len(others))])] if others else []


def in_results(folder, rng):
    """Every mistake in the results, as (what was done, the folder with that mistake in it)."""
    for what in ("a total counted twice", "two groups mixed up", "a forecast changed later"):
        with tempfile.TemporaryDirectory() as other:
            shutil.copytree(folder, other, dirs_exist_ok=True)
            totals = pd.read_csv(f"{other}/totals.csv", dtype=dict(group=str))
            if what == "a total counted twice":
                totals["last"] *= 2
            elif what == "two groups mixed up":
                for _, rows in totals.groupby(["about", "level"], sort=False):
                    totals.loc[rows.index, ["last", "next"]] = np.roll(rows[["last", "next"]].to_numpy(), 1, axis=0)
            totals.to_csv(f"{other}/totals.csv", index=False)
            if what == "a forecast changed later":
                for file in Path(other, "forecast").glob("*.csv"):
                    forecast = pd.read_csv(file)
                    forecast.loc[forecast.made_on == forecast.made_on.max(), [c for c in forecast if c[:2].isdigit()]] *= 1.25
                    forecast.to_csv(file, index=False)
            yield what, other


def one(job):
    name, seed = job
    files, _ = BUSINESSES[name](np.random.default_rng(seed))
    rng, out = np.random.default_rng([seed, 3]), dict(lines=[], planted=[])
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as old:
        tables, today = results(files, TODAY, folder)
        teller, checker = Storyteller(folder), Checker(tables, today, folder)
        lines = teller.lines()
        for line in lines:
            problems, simpler = checker.check(line), line.instead
            while simpler and problems and checker.check(simpler):
                simpler = simpler.instead
            out["lines"].append(dict(kind=line.kind, text=line.text, problems=problems, instead=simpler.text if problems and simpler else None))
            for what, claim, wrong in in_words(line, teller, rng) if not problems else []:
                out["planted"].append(dict(what=what, asks=claim.asks, text=wrong.text, caught=notices(checker, wrong)))
        told = {line.text for line in lines}
        for what, other in in_results(folder, rng):
            for line in Storyteller(other).lines():
                wrong = "biggest change" in line.text if what == "two groups mixed up" else True         # the totals are still right then
                if line.kind == "change" and wrong and (what == "a forecast changed later" or line.text not in told):
                    out["planted"].append(dict(what=what, asks=line.kind, text=line.text, caught=notices(Checker(tables, today, other), line)))
        results(files, TODAY - pd.Timedelta(days=28), old)
        for line in Storyteller(old).lines():
            out["planted"].append(dict(what="results of four weeks ago", asks=line.kind, text=line.text, caught=notices(Checker(tables, today, old), line)))
    return job, out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--save", type=Path, help="file to write the results to")
    parser.add_argument("--show", action="store_true", help="also print what the checker missed, and what it did not agree with")
    args = parser.parse_args()
    out = {}
    with ProcessPoolExecutor(4) as pool:
        for (name, seed), result in pool.map(one, [(b, s) for b in args.businesses for s in args.seeds]):
            out.setdefault(name, {})[f"seed-{seed}"] = result
    if args.save:
        args.save.write_text(json.dumps(out, indent=1) + "\n")
    lines, planted = ([x for seeds in out.values() for r in seeds.values() for x in r[k]] for k in ("lines", "planted"))
    fine = [x for x in lines if not x["problems"]]
    print(f"The story as it is: {len(fine)} of {len(lines)} lines passed, {sum(x['instead'] is not None for x in lines)} were replaced by a simpler one, and {sum(bool(x['problems']) and x['instead'] is None for x in lines)} were left out")
    print(f"Mistakes put in on purpose: {sum(bool(x['caught']) for x in planted)} of {len(planted)} caught")
    for what in dict.fromkeys(x["what"] for x in planted):
        some = [x for x in planted if x["what"] == what]
        print(f"  {what:28s}{sum(bool(x['caught']) for x in some):5d} of {len(some)}")
    if args.show:
        print("\nNot caught\n" + "\n".join(f"  {x['what']}: {x['text']}" for x in planted if not x["caught"]))
        print("\nNot agreed with\n" + "\n".join(f"  {x['text']}\n      {'; '.join(x['problems'])}" for x in lines if x["problems"]))


if __name__ == "__main__":
    main()
