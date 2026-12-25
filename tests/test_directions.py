"""A person gives directions in every way there is. Does the swarm follow each one? What a person corrects in the memory is in test_weeks.py too.

    python tests/test_directions.py --seed 381
"""
import argparse
import tempfile
from datetime import datetime
from pathlib import Path

from made_up import TODAY, as_known, business, put, whole
import numpy as np
import pandas as pd

NOW = datetime(TODAY.year, TODAY.month, TODAY.day, 8)
MINE = "my forecast"


def with_my_forecast(files, family, seed):
    """Only one family, and a forecast of a person: always 10% too high, and for the next twelve weeks a plain average."""
    items = files["items"][files["items"].family == family]
    sales = files["sales"][files["sales"].item.isin(items.item)]
    past = sales.rename(columns={"units": "forecast"}).assign(forecast=(sales.units * 1.1 * np.random.default_rng(seed).lognormal(0, .08, len(sales))).round(1))
    days, lately = pd.to_datetime(sales.when), sales[pd.to_datetime(sales.when) > TODAY - pd.Timedelta(weeks=12)]
    usual = lately.groupby(["store", "item"], as_index=False).units.mean()
    ahead = [usual.assign(when=str((days.max() + pd.Timedelta(weeks=k)).date()), forecast=(usual.units * 1.1).round(1)) for k in range(1, 13)]
    promotions = files["promotions"]
    return {"items": items, "sales": sales, "promotions": promotions[promotions.item.isin(items.item)], MINE: pd.concat([past, *ahead])[[*sales.columns[:-1], "forecast"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=381)
    seed, results = parser.parse_args().seed, []

    def check(what, fine, more=""):
        results.append(bool(fine))
        print(f"{'fine' if fine else 'BAD ':5}{what}{f' ({more})' if more != '' else ''}")
    with tempfile.TemporaryDirectory() as folder:
        folder, files = Path(folder), as_known(business("shops", seed)[0])
        method, week = lambda run, number="sales.units": run.read("chosen").set_index("number").method[number], lambda run: run.forecast("sales.units").sum(axis=1)
        started = lambda run: set(pd.read_csv(run.folder / "jobs.csv").agent)
        plain = whole(put(files, folder / "plain"), folder / "a", now=NOW)

        rows, until = files["promotions"].copy(), TODAY + pd.Timedelta(weeks=4)
        soon = pd.to_datetime(rows.when).between(TODAY - pd.Timedelta(days=1), until)
        rows.loc[soon, "discount"] = rows.discount.max()
        planned = whole(put({**files, "promotions": rows}, folder / "planned"), folder / "b", now=NOW)
        a, b = week(plain), week(planned)
        near = pd.DatetimeIndex(a.index).isin(pd.to_datetime(rows.when[soon]))
        check("a promotion that is planned raises those weeks", near.any() and (b[near] > 1.2 * a[near]).all(), f"{b[near].sum() / a[near].sum() - 1:+.0%}")
        check("and no other week", np.allclose(a[~near], b[~near], rtol=.02))

        family = files["items"].family.iloc[0]
        mine = whole(put(with_my_forecast(files, family, seed), folder / "mine"), folder / "c", now=NOW)
        check("only what is in the folder is looked at", mine.forecast("sales.units").shape[1] < plain.forecast("sales.units").shape[1])
        check("a person's own forecast is found and used", "plan" in method(mine), method(mine))
        real, said = with_my_forecast(files, family, seed)["sales"], week(mine)
        lately = real[pd.to_datetime(real.when) > TODAY - pd.Timedelta(weeks=12)].groupby("when").units.sum().mean()
        check("after its lean was taken out", abs(said.mean() / lately - 1) < .05, f"{said.mean() / lately - 1:+.0%} from what was sold lately, it said +10%")

        memory = pd.read_csv(folder / "a" / "memory.csv", dtype=str, keep_default_na=False)
        memory.loc[(memory.kind == "method") & (memory.about == "sales.units"), "yours"] = "pattern of each one"
        link = memory[(memory.kind == "link") & memory.says.str.startswith("moves")].index[0]
        about, says = memory.loc[link, ["about", "says"]]
        memory.loc[link, "yours"] = "no"
        memory.loc[(memory.kind == "column") & (memory.about == "production.planned"), "yours"] = "amount"
        memory = memory[memory.about != "exchange rate.euro"]
        memory.loc[len(memory) + 1000, ["kind", "about", "yours"]] = "column", "exchange rate.euro", "amount"        # a line that a person adds
        memory = memory.fillna("")
        memory.to_csv(folder / "a" / "memory.csv", index=False)
        directed = whole(folder / "plain", folder / "a", [("days ahead", "28"), ("switched off", "Measurer"), ("not allowed", "what comes in and goes out"), ("what counts", "every single number")], NOW)
        check("it looks as far ahead as was asked", len(week(directed)) == 4 < len(a), f"{len(week(directed))} weeks, {len(a)} before")
        check("an agent that is switched off does not start", "Measurer" in started(plain) and "Measurer" not in started(directed))
        check("a method that is not allowed is not used", "comes in and goes out" in method(plain, "stock.on_hand") and "comes in and goes out" not in method(directed, "stock.on_hand"), method(directed, "stock.on_hand"))
        lean = lambda run: run.read("chosen").lean.abs().max()
        check("what counts is every single number", lean(directed) == 0 < lean(plain))
        check("a method that a person picked has the job", method(directed) == "pattern of each one")
        used = {(r.number, f"{r.kind}: {r.other}") for r in directed.read("connections").itertuples()}
        check("a line with “no” in the memory is not used", (about, says) not in used, f"{about} {says}")
        kind = lambda run: {f"{c.file}.{c.column}": c.kind for c in run.read("columns").itertuples()}
        check("a column is what a person says it is", (kind(plain)["production.planned"], kind(directed)["production.planned"]) == ("ahead", "amount"))
        check("also in a line that a person added", (kind(plain)["exchange rate.euro"], kind(directed)["exchange rate.euro"]) == ("level", "amount"))

        less = put({n: t for n, t in files.items() if n != "exchange rate"}, folder / "less")
        asks = whole(less, folder / "b", now=NOW)
        questions = pd.read_csv(folder / "b" / "questions.csv", dtype=str, keep_default_na=False)
        gone = questions.question.str.contains("exchange rate")
        check("it asks about a file that is gone, and goes on with the old one", gone.sum() == 1 and "exchange rate" in asks.names(), questions.question[gone].iloc[0] if gone.any() else "")
        questions.loc[gone, "answer"] = "yes"
        questions.to_csv(folder / "b" / "questions.csv", index=False)
        check("an answer is followed", "exchange rate" not in whole(less, folder / "b", now=NOW).names())
    print(f"\n{sum(results)} of {len(results)}")


if __name__ == "__main__":
    main()
