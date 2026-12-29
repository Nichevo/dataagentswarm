"""Do the shared tools still get a small made-up business right? The Runner asks this once after every change, before it uses them on your files.

Every answer below is known, because the files are made here. Exit code 0 means that everything is right.
"""
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from .tools import cells, codes, costs, dates, lasting, layouts, nests, packed, periods, playing, scores, season, sums, trips, understand, unpacked, wanted, words
from .tools.days import with_year
from .tools.folder import Cut
from .tools.network import Map
from .tools.rows import lone_dates, one_line_each, onto_steps, put_together, too_large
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


def with_mistakes():
    """140 weeks of three items, with one line twice, one date in the wrong year, one on a Tuesday, and one number that is far too large. And the same after the repairs."""
    rows = pd.DataFrame([(d, i, 10. + j) for d in DAYS for j, i in enumerate("ABC")], columns=["week", "item", "units"])
    rows.loc[[4, 200, 419], ["week"]] = [[DAYS[1] + pd.Timedelta(days=1)], [DAYS[66]], [DAYS[-1] + pd.Timedelta(days=364)]]
    rows.loc[7, "units"] = 1e9
    t, none = Table("sales", cells_of(pd.concat([rows, rows.iloc[[50]]], ignore_index=True), "item"), dict(week="when", item="thing", units="number"), "series", 7.), lambda question: ""
    onto_steps(t)
    lone_dates(t, ["week"], none)
    put_together(t, none)
    too_large(t, none)
    return t


def cells_of(rows, *things):
    return rows.assign(**{c: cells.labels(rows[c]) for c in things})


def network(folder):
    """A store that sells 10 F a week, a plant that makes it out of 2 R, and a supplier. Every week is the same, so the next one is too."""
    run, week, end = Run(folder), len(DAYS), DAYS[-1] + pd.Timedelta(days=6)
    run.write("about", [("today", f"{end:%Y-%m-%d}"), ("days ahead", "28")])
    many = lambda rows, name: pd.concat([pd.DataFrame(dict(week=DAYS, item=i, place=p) | {name: float(x)}) for i, p, x in rows], ignore_index=True)
    way = lambda i, a, b, days, x, paid: pd.DataFrame(dict(ordered=DAYS, came=(DAYS + pd.Timedelta(days=days)).where(DAYS + pd.Timedelta(days=days) <= end), item=i, source=a, place=b, pieces=float(x), paid=float(x * paid)))
    series = lambda name, rows, value: Table(name, cells_of(many(rows, value), "item", "place"), {"week": "when", "item": "thing", "place": "thing", value: "level" if name == "stock" else "amount"}, "series", 7.)
    prices = pd.DataFrame(dict(item=["R", "F"], place=["S", "P"], price=[3., np.nan], cost=[np.nan, 5.]))
    tables = [series("stock", [("F", "T", 40), ("F", "P", 30), ("R", "P", 60)], "units"), series("sales", [("F", "T", 10)], "sold"), series("made", [("F", "P", 10)], "out"),
              Table("moves", cells_of(pd.concat([way("R", "S", "P", 14, 20, 1), way("F", "P", "T", 7, 10, 2)], ignore_index=True), "item", "source", "place"),
                    dict(ordered="when", came="when", item="thing", source="thing", place="thing", pieces="amount", paid="amount"), "events"),
              Table("prices", cells_of(prices, "item", "place"), dict(item="thing", place="thing", price="amount", cost="amount"), "facts")]
    for t in tables:
        run.put(t)
    run.describe(tables)
    run.write("recipes", [("F", "R", 2)])
    column = {"item column": "item", "from": "source", "to": "place", "pieces": "pieces", "freight": "paid", "leaves": "stage 0", "lag": "1"}
    run.write("reading", [("item", "", "item"), ("place", "", "place"), ("moves", "moves", ""), *((k, "moves", c) for k, c in column.items()), ("stock", "stock", "units"), ("sold", "sales", "sold"), ("made", "made", "out"),
                          *((f"{what}{c and ' '}{c}", "prices", c or what) for what in ("price", "cost") for c in ("", "item", "place"))])
    return Run(folder)


def plan():
    """The plan of a system that sends whole cases of 12 to three stores, one week earlier, so that at least 20 are left."""
    rows, rng, dates = [], np.random.default_rng(1), DAYS[-30:]
    for item, place in [(i, p) for i in "ABCD" for p in ("S1", "S2", "S3")]:
        need, left, come = rng.integers(3, 30, len(dates)), [30], []
        for x in need:
            come.append(int(np.ceil(max(20 - left[-1] + x, 0) / 12)) * 12)
            left.append(left[-1] + come[-1] - x)
        rows.append(pd.DataFrame(dict(week=dates, item=item, place=place, need=need, come=come, send=[*come[1:], 0], left=left[1:]), dtype=object))
    rows = pd.concat(rows, ignore_index=True)
    number = {c: float for c in ("need", "come", "send", "left")}
    return Table("plan", cells_of(rows.astype(number), "item", "place"), dict(week="when", item="thing", place="thing") | dict.fromkeys(number, "ahead"), "series", 7.)


def in_parts(run, folder):
    """Seven things to do in three parts. The second part never comes, so that has to be done after all."""
    job, did = SimpleNamespace(hands=3, idle=True, mine=None, cut={}, folder=folder, inside=False), []
    def share(**now):
        vars(job).update(now, inside=False)
        return run.share("squares", range(7), lambda x: did.append(x) or x * x, heavy=True)
    run.job = job
    try:
        share()
    except Cut as cut:
        job.cut = {cut.args[0]: cut.args[1]}
    for part in (0, 2):
        try:
            share(mine=("squares", part))
        except Cut:
            pass
    right = share(mine=None) == [x * x for x in range(7)]
    run.job = None
    return right and did == [0, 3, 6, 2, 5, 1, 4]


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
        yield "who belongs to a group", list(run.belongs(n, "family", "x", y.columns)) == [True, True, False]
        yield "how long something takes", same(run.table("orders").rows.pipe(lambda r: (r.came - r.ordered).dt.days), 10) and lasting.USUAL in lasting.ways(run, "orders", "came")
        yield "a job in parts", in_parts(run, Path(folder) / "pieces")
    with tempfile.TemporaryDirectory() as folder:
        m = Map(network(Path(folder)))
        at = lambda x: [float(x[m.at([i], [p])[0]]) for i, p in (("F", "T"), ("F", "P"), ("R", "P"))]
        yield "who sends what to whom", m.role == dict(S="supplier", P="plant", T="store") and same(m.links.share, [1, 1]) and same(m.ways.days, [7, 14]) and same(at(m.keeps), [6, 4, 6])
        f = playing.play(m, 10, 8)
        low, middle, high = playing.ranges(f.sent.sum(axis=2))
        yield "the weeks to come", same(middle, [100, 200]) and same(f.made.sum(axis=2)[:, m.at(["F"], ["P"])], 100) and not f.missed.any() and same(low, high)
        yield "another split", same(playing.play(m, 10, 4, links=m.links.copy()).sent.sum(axis=2), [[100, 200]] * 4)
        some = playing.play(m, 10, 8, closed=[(m.names.index("P"), 0, 9)])
        yield "a plant that stands still", not some.made.any() and some.missed.sum() > 0
        demand = np.where(m.sells.any(axis=1), 100., 0)
        new = costs.cheapest(m, demand, np.full(3, 1e6))
        yield "what a split costs", same(costs.steady(m, demand, m.links)[0], 1500) and (new is None or same(costs.steady(m, demand, new)[0], 1500))                    # it is None without scipy
        rows, days = trips.arrivals(m.shipments, m.begin, m.stages, ["from", "to"], 20)
        yield "when things arrive", len(rows) == 3 and same(np.median(days, axis=1).max(), 7)
    yield "the steps to come", list(dates.dates_after(DAYS, 7, DAYS[-1] + pd.Timedelta(days=21))) == list(DAYS[-1] + pd.to_timedelta([7, 14], unit="D")) and dates.step_of(DAYS) == 7
    days = pd.Series(1., pd.date_range(DAYS[0], periods=24)).drop(DAYS[0] + pd.Timedelta(days=15))
    yield "days in weeks", list(dates.in_weeks(days, days.index[-1], "sum")) == [7, 6, 7] and dates.in_weeks(days, days.index[-1], "mean").index[0] == DAYS[0] + pd.Timedelta(days=3)
    yield "codes that look like huge numbers", cells.to_numbers(pd.Series(["3e2147483648abc", "3e2147483648", "9.5e-05"])).notna().tolist() == [False, False, True]
    yield "numbers and dates in text", cells.read_column(pd.Series(["1,5", "2,25", "3,0", "4,75"] * 5))[0] == "number" and cells.read_column(pd.Series(["2024-01-31", "2024-02-01"] * 9))[0] == "when"
    empty = cells.emptied(pd.DataFrame({"when": ["2024-01-31", "2024-02-01", "NULL"], "item": ["a", "-", "b"], "units": ["5", "-", "1,200.00"]}).astype("category"))[0]
    yield "empty cells", list(empty.when)[2] == "" and list(empty["item"])[1] == "-" and list(empty.units) == ["5", "0", "1,200.00"]
    ways = ["25/01/2026", "05/01/2026", "20260105", "5-Jan-26", "Mon 05/01/2026", "2026-01-05T11:20:00", "31/02/2026"]
    yield "days in many ways", [f"{d:%y%m%d}" if pd.notna(d) else "" for d in cells.read_dates(pd.Series(ways * 2, dtype=object), .5).iloc[:7]] == ["260125", *["260105"] * 5, ""]
    t = with_mistakes()
    yield "a few lines that are not right", len(t.asks) == 2 and len(t.rows) == 419 and t.rows.week.nunique() == 140 and t.rows.units.max() == 12 and one_line_each(t.rows, ["week", "item"])
    some = pd.DataFrame(dict(item=np.tile(np.arange(1, 13), 30), units=np.tile([3, 5, 9, 1, 4, 2, 7], 52)[:360], week=np.repeat(DAYS[:30], 12)))
    t = Table("sales", some, dict(week="when", item="number", units="number"))
    codes.find_codes(t, codes.Look(some), [], [], [], True)
    yield "which numbers are codes", t.kind == dict(week="when", item="thing", units="number")
    yield "days without a year", list(with_year(pd.Series(["29-Dec", "5-Jan", "12-Jan"]), pd.Timestamp("2026-01-14"))) == ["2025-12-29", "2026-01-05", "2026-01-12"]
    yield "numbers and months in other ways", list(cells.read_column(pd.Series(["1.234,5", "12-", "3,25"] * 6))[1][:3]) == [1234.5, -12, 3.25] and \
        list(cells.read_column(pd.Series(["01.2024", "02.2024"] * 9))[1][:2]) == [pd.Timestamp(2024, 1, 1), pd.Timestamp(2024, 2, 1)]
    months = pd.DataFrame({"a": [31., 29.]}, index=pd.to_datetime(["2024-01-01", "2024-02-01"]))
    spread, known = dates.spread(months, 31, pd.Timestamp(2024, 3, 4), np.arange(-9, -1))
    yield "months in weeks", same(spread[0], 7) and known.all()
    wide = pd.DataFrame({"item": ["A", "B"]} | {f"W{k:02d} 2024": [str(k), str(k + 5)] for k in range(1, 11)})
    yield "a column for each week", layouts.plain(wide, [], "sales")[0].shape == (20, 3)
    yield "a part of the steps", same(dates.share_within(DAYS[:4], 7, DAYS[1], DAYS[2] + pd.Timedelta(days=3)), [0, 1, 4 / 7, 0])
    a = pd.DataFrame(dict(a=[10., 10], b=[30., 30]), DAYS[:2])
    yield "how far off", same(scores.mark(a * 1.1, a, False, 7)[:3], (.1, .1, 2 * .1 / 2.1)) and scores.pick(dict(x=[(.1, 0)], y=[(.05, 0)])) == "y"
    wave = pd.DataFrame(100 + 30 * np.sin(2 * np.pi * DAYS.dayofyear.to_numpy() / 365.25), DAYS)
    yield "the shape of the year", np.corrcoef(season.pattern(wave, DAYS[-1:])[0][:, 0], wave[0])[0, 1] > .99
    chain = understand.understand([plan()], DAYS[-31])
    yield "how a planning system works", chain.right()["places"] > .99 and same(chain.play(np.full(12, 2.))["places"][:, :9].sum() > 1.8 * chain.usual["places"][:, :9].sum(), 1)
    yield "a recipe", same(sums.recipe(np.array([[1., 0], [0, 1], [1, 1]]), np.array([2., 3, 5])), [2, 3])
    yield "what fits inside what", nests.nests(dict(store=np.array(list("abcdef")), region=np.array(list("xxxyyy"))))["store"] == ["region"]
    was = pd.DataFrame(dict(a=[5.] * 9 + [0]), DAYS[:10])
    yield "what was wanted", same(wanted.wanted(was, was == 0).iloc[-1], 5)
    way = dict(key="item", column="item", names=["A", "B", "C"], own=True)
    board = dict(ways=[way, dict(key="family", column="family", names=["x", "y"], own=False)], codes=packed.squeeze(np.array([[0, 1, 2], [0, 0, 1]], np.int32)),
                 values=packed.squeeze(np.arange(6, dtype=np.float32).reshape(3, 2)), things=3, miss={"": {"everything": .1}, "family": {"x": .2, "y": .3}, "item": {"A": .4, "B": .5, "C": .6}}, reach={"family": {"x": [.1, .2]}}, out={"1": "2026-01-01"})
    x = packed.part(board, "family", "x")
    yield "the numbers of one family", same(packed.opened(x)[0], [[0, 1], [2, 3]]) and x["ways"] == [way | dict(names=["A", "B"])] and x["miss"][""] == {"x": .2} and x["miss"]["item"] == {"A": .4, "B": .5} and x["reach"] == {"": {"x": [.1, .2]}} and x["out"] == {"1": "2026-01-01"}
    yield "numbers as 1'234", same(cells.read_numbers(pd.Series(["1'234.50", "12"])), [1234.5, 12])
    july = periods.fiscal(pd.Series(["FY2026 P03", "FY2026 P04"]), periods.year_begins("FY2026 = July 2025"))
    yield "periods of a financial year", list(july) == list(pd.to_datetime(["2025-09-01", "2025-10-01"])) and periods.year_begins("") == (1, 0) and periods.year_begins("soon") is None
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(Path(folder) / "week.zip", "w") as packed_:
            packed_.writestr("in/sales.csv", "a,b\n1,2\n")
            packed_.writestr("../notes.exe", "x")
        out = unpacked.unpack(Path(folder) / "week.zip", Path(folder) / "out", {".csv"})
        yield "what is in a zip file", [f.name for f in out] == ["sales.csv"] and out[0].read_text() == "a,b\n1,2\n" and unpacked.unpack(Path(folder) / "out" / "week.zip" / "sales.csv", Path(folder) / "again", {".csv"}) is None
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
