"""Do the shared tools still get a small made-up business right? The Runner asks this once after every change, before it uses them on your files.

Every answer below is known, because the files are made here. Exit code 0 means that everything is right.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from .tools import cells, dates, lasting, nests, packed, scores, season, sums, wanted, words
from .tools.tables import Number, Run, Table

DAYS = pd.date_range("2024-01-01", periods=140, freq="7D")


def business(folder):
    run = Run(folder)
    run.write("about", [("today", "2026-09-06"), ("days ahead", "28")])
    items, k = ["A", "B", "C"], np.arange(len(DAYS))
    sold = pd.DataFrame([(d, i, 10. * (j + 1) + t % 2) for t, d in enumerate(DAYS) for j, i in enumerate(items)], columns=["week", "item", "units"])
    lists = pd.DataFrame(dict(item=items, family=["x", "x", "y"]))
    orders = pd.DataFrame(dict(item=np.resize(items, 60), ordered=DAYS[:60], came=DAYS[:60] + pd.Timedelta(days=10)))
    tables = [Table("sales", cells_of(sold, "item"), dict(week="when", item="thing", units="amount"), "series", 7.), Table("list", cells_of(lists, "item", "family"), dict(item="thing", family="thing"), "facts"),
              Table("orders", cells_of(orders, "item"), dict(item="thing", ordered="when", came="when"), "events")]
    for t in tables:
        run.put(t)
    run.describe(tables)
    return Run(folder), k


def cells_of(rows, *things):
    return rows.assign(**{c: cells.labels(rows[c]) for c in things})


def check():
    same = lambda a, b: np.allclose(np.asarray(a, float), np.asarray(b, float), atol=1e-6)
    with tempfile.TemporaryDirectory() as folder:
        run, k = business(Path(folder))
        n = Number("sales", "units", "week", ("item",))
        y = run.history(n)
        yield "a table of dates and things", y.shape == (140, 3) and same(y["B"], 20 + k % 2)
        yield "an earlier day", len(run.at("2024-02-04").history(n)) == 5 and same(run.at("2024-02-04").history(n).iloc[-1], [10, 20, 30])
        yield "the groups in a list", list(run.groups(n)["family"]) == ["x", "x", "y"]
        yield "orders in each week", same(run.history(Number("orders", "", "ordered", (), True)).sum(), 60)
        yield "what a run writes, it reads", list(run.read("tables").file) == ["sales", "list", "orders"]
        yield "how long something takes", same(run.table("orders").rows.pipe(lambda r: (r.came - r.ordered).dt.days), 10) and lasting.USUAL in lasting.ways(run, "orders", "came")
    yield "the steps to come", list(dates.dates_after(DAYS, 7, DAYS[-1] + pd.Timedelta(days=21))) == list(DAYS[-1] + pd.to_timedelta([7, 14], unit="D")) and dates.step_of(DAYS) == 7
    days = pd.Series(1., pd.date_range(DAYS[0], periods=24)).drop(DAYS[0] + pd.Timedelta(days=15))
    yield "days in weeks", list(dates.in_weeks(days, days.index[-1], "sum")) == [7, 6, 7] and dates.in_weeks(days, days.index[-1], "mean").index[0] == DAYS[0] + pd.Timedelta(days=3)
    yield "numbers and dates in text", cells.read_column(pd.Series(["1,5", "2,25", "3,0", "4,75"] * 5))[0] == "number" and cells.read_column(pd.Series(["2024-01-31", "2024-02-01"] * 9))[0] == "when"
    a = pd.DataFrame(dict(a=[10., 10], b=[30., 30]), DAYS[:2])
    yield "how far off", same(scores.mark(a * 1.1, a, False, 7)[:3], (.1, .1, 2 * .1 / 2.1)) and scores.pick(dict(x=[(.1, 0)], y=[(.05, 0)])) == "y"
    wave = pd.DataFrame(100 + 30 * np.sin(2 * np.pi * DAYS.dayofyear.to_numpy() / 365.25), DAYS)
    yield "the shape of the year", np.corrcoef(season.pattern(wave, DAYS[-1:])[0][:, 0], wave[0])[0, 1] > .99
    yield "a recipe", same(sums.recipe(np.array([[1., 0], [0, 1], [1, 1]]), np.array([2., 3, 5])), [2, 3])
    yield "what fits inside what", nests.nests(dict(store=np.array(list("abcdef")), region=np.array(list("xxxyyy"))))["store"] == ["region"]
    was = pd.DataFrame(dict(a=[5.] * 9 + [0]), DAYS[:10])
    yield "what was wanted", same(wanted.wanted(was, was == 0).iloc[-1], 5)
    way = dict(key="item", column="item", names=["A", "B", "C"], own=True)
    board = dict(ways=[way, dict(key="family", column="family", names=["x", "y"], own=False)], codes=packed.squeeze(np.array([[0, 1, 2], [0, 0, 1]], np.int32)),
                 values=packed.squeeze(np.arange(6, dtype=np.float32).reshape(3, 2)), things=3, miss={"": {"everything": .1}, "family": {"x": .2, "y": .3}, "item": {"A": .4, "B": .5, "C": .6}}, out={"1": "2026-01-01"})
    x = packed.part(board, "family", "x")
    yield "the numbers of one family", same(packed.opened(x)[0], [[0, 1], [2, 3]]) and x["ways"] == [way | dict(names=["A", "B"])] and x["miss"][""] == {"x": .2} and x["miss"]["item"] == {"A": .4, "B": .5} and x["out"] == {"1": "2026-01-01"}
    yield "words", words.change(.094) == "about 9% higher" and words.named("stock.on_hand") == "stock (on hand)" and words.amount(1234.5) == "1,234" and words.period(7) == "in 4 weeks" and words.days(1) == "1 day" and words.date(DAYS[0]) == "1 Jan 2024"
    yield "names", words.place("store|item", "S1, A") == "item A in store S1" and words.kinds(("store", "item")) == "pairs of store and item" and words.a_list("abcde") == "a, b, c and 2 more" and words.percent(.123) == "12%"


def main():
    wrong = []
    try:
        wrong = [what for what, fine in check() if not fine]
    except Exception as error:
        wrong = [f"something stopped them ({type(error).__name__}: {error})"]
    print("The shared tools are fine." if not wrong else "The shared tools got this wrong: " + ", ".join(wrong))
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
