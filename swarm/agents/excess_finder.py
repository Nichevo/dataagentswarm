"""Excess finder: which stock will not be sold, and how much of it is too much?

Reads   connections, arrivals, reading, the forecast of what is taken from every stock, and what the same method said on earlier days
Writes  too_much: what lies there for longer than it should, how many pieces are too many, and how often that was right before
Cares   about not crying wolf. It only names what stays even if sales turn out as high next to the forecast as they seldom did before

    too much        more than will be sold in the weeks that the forecast covers, and far more weeks of it than most things here have
    not selling     nothing of it was sold for a quarter of a year, while it was there all that time
"""
import numpy as np
import pandas as pd

from ..tools.dates import DAY, ends
from ..tools.network import index_of
from ..tools.wanted import about_the_same, added_up
from ..tools.words import percent

HIGH = .9                                       # sales stay below the high end this often
USUAL = 2                                       # times as many weeks of stock as most things here have
QUIET = 91                                      # days without a sale
ENOUGH, BINS = 30, 5                            # earlier forecasts for one size of things, and how many sizes are told apart
SEEN, WRONG = 5, .5                             # lines on earlier days, and the share of them that has to be right
UNKNOWN = 1.                                    # how far sales can be above the forecast if no earlier day says so, as roots: 9 next to a forecast of 4
LINES = 5000                                    # that are written down


def work(run):
    rows, failed = [], []
    for n in run.numbers("level"):
        try:
            if n.things and not n.events:
                rows += look(run, n)
        except Exception as error:              # one stock that goes wrong is no reason to say nothing about the others
            failed.append(error)
    run.write("too_much", sorted(rows, key=lambda r: -r[12])[:LINES])
    if failed and not rows:
        raise failed[0]


def out_of(run, n):
    """The amounts that are taken from a stock, such as sales: what the Connector found, or else the only forecast about the same things."""
    c = run.read("connections")
    found = [o for o in c.other[(c.kind == "in and out") & (c.number == str(n)) & (c["size"] < 0)] if run.forecast(o) is not None]       # a number without a forecast may not be there any more
    found = [run.number(o) for o in found] or about_the_same(run, n)
    return found if len(found) == 1 or len(found) > 1 and all(shared(run, n, m) == shared(run, n, found[0]) for m in found) else []


def shared(run, n, m):
    """The columns of the stock that the other number also has, by the things in them."""
    theirs = {run.family(m.table, c) for c in m.things}
    return [c for c in n.things if run.family(n.table, c) in theirs]


def look(run, n):
    """Everything in one stock that will not be sold: number, thing, by, item, place, kind, what is taken from it, stock, on the way, what should be sold, at most, weeks of stock, pieces too many, chance, last sale, and why."""
    uses = out_of(run, n)
    now = run.wide(n).ffill().iloc[-1].fillna(0)
    if not uses or now.min() < 0:
        return []
    columns = shared(run, n, uses[0])
    if not columns:
        return []
    like = [run.family(n.table, c) for c in columns]
    add = lambda tables: sum(tables[1:], tables[0]).fillna(0) if len(tables) > 1 else tables[0]
    ahead = add([added_up(run, m, run.forecast(str(m)), like) for m in uses])
    ahead, sold = ahead[ahead.index > run.today], add([added_up(run, m, run.history(m), like) for m in uses])
    if not len(ahead) or not len(sold):
        return []
    stock, held = added_up(run, n, now, like), added_up(run, n, run.history(n), like)
    days = (ends(ahead.index, run.step(uses[0]))[-1] - run.today).days
    past = [earlier(run, m, like) for m in uses]
    tests = [(day, add([p[day][0] for p in past]), add([p[day][1] for p in past]), all(p[day][2] for p in past)) for day in past[0] if all(day in p for p in past)]
    said = ahead.sum().reindex(stock.index).fillna(0)
    high = at_most(said, tests)
    way = coming(run, n, stock.index) if columns == list(n.things) else None
    too_many, weeks = judge(stock + (way if way is not None else 0), said, high, days)
    there = (held[held.index > run.today - QUIET * DAY] > 0).all() if len(held) > 1 else pd.Series(False, stock.index)
    quiet = (sold[sold.index > run.today - QUIET * DAY].sum().reindex(stock.index).fillna(0) <= 0) & there.reindex(stock.index).fillna(False)
    quiet &= high < stock                                           # unless more is expected than there is, such as a part for something that will be made again
    too_many = too_many.where(~quiet, stock.round())               # a forecast that still hopes for a few sales after a quarter of a year without any is not believed
    listed = (too_many > 0) & ((said > 0) | quiet)                  # something new that never sold yet is not known to be too much
    if not listed.any():
        return []
    right, of = came_true(held, tests, days) if len(held) > 1 else (0, 0)
    if of >= SEEN and right < WRONG * of:        # a list that was mostly wrong before is not worth reading now
        return []
    usual = np.nanmedian(weeks[(stock > 0) & (said > 0)]) if ((stock > 0) & (said > 0)).any() else np.nan
    any_ = (sold > 0).to_numpy()
    last = pd.Series(sold.index[len(sold) - 1 - any_[::-1].argmax(axis=0)], sold.columns).where(any_.any(axis=0)).reindex(stock.index)
    cells = dict(zip(stock.index, index_of(run, n, stock.index, *place_of(run)))) if way is not None else {}
    why = (f"most things here have {usual:.0f} week{'' if round(usual) == 1 else 's'} of stock; " if usual >= 1 else "") + (f"on earlier days such a line was right {right} of {of} times" if of else "this could not be tried on earlier days") + \
        ("" if way is not None else "; what is still on its way is not counted")
    name = lambda thing: ", ".join(map(str, thing)) if isinstance(thing, tuple) else str(thing)
    return [(str(n), name(thing), "|".join(columns), *cells.get(thing, ("", "")), "not selling" if quiet[thing] else "too much", "|".join(map(str, uses)), stock[thing], way[thing] if way is not None else np.nan, said[thing], high[thing],
             weeks[thing], too_many[thing], (right + 1) / (of + 2) if of else np.nan, last[thing], why) for thing in stock.index[listed.to_numpy()]]


def judge(stock, said, high, days):
    """How many pieces are still there at the end, even if sales are at the high end, for things that have far more weeks of stock than most. And how many weeks each one lasts."""
    weeks = (stock / (said * 7 / days).where(said > 0)).where(stock > 0)
    usual = weeks.median() if weeks.notna().any() else 0
    left = (stock - high).where((weeks.isna() & (stock > 0)) | (weeks > max(USUAL * usual, days / 7)), 0)
    return left.clip(lower=0).round(), weeks


def earlier(run, m, like):
    """What the method that got the job said on earlier days about the same dates ahead, and what came: {day: (said, real, whether all of those dates are known by now)}, each for every thing of the stock."""
    y, out = run.history(m), {}
    method, marks = run.read("chosen").set_index("number").method.get(str(m)), run.read("marks")
    for day in marks.day[(marks.number == str(m)) & (marks.method == method) & (marks.quick == "no")].unique():
        file = run.try_file(str(m), method, day)
        if not file.exists():
            continue
        then = pd.read_pickle(file)
        then = then[then.index > day]
        known = then.index[then.index <= y.index[-1]]
        if 2 * len(known) >= len(then) > 0:
            out[pd.Timestamp(day)] = added_up(run, m, then.loc[known], like).sum(), added_up(run, m, y.reindex(known).fillna(0), like).sum(), len(known) == len(then)
    return out


def at_most(said, tests):
    """The high end of what will be sold: the forecast, and as much more as sales were above it on earlier days for things of that size, nine times out of ten. In roots, where a few pieces count as much as many."""
    root = lambda x: np.sqrt(np.clip(x.to_numpy(float), 0, None))
    then = np.concatenate([root(s) for _, s, _, _ in tests]) if tests else np.zeros(0)
    over = np.concatenate([root(r.reindex(s.index).fillna(0)) - root(s) for _, s, r, _ in tests]) if tests else np.zeros(0)
    if len(then) < ENOUGH:
        return pd.Series((root(said) + UNKNOWN) ** 2, said.index)
    order = np.argsort(then)
    parts = np.array_split(order, max(1, min(BINS, len(order) // ENOUGH)))
    edges, more = [then[p[0]] for p in parts[1:]], np.array([max(np.quantile(over[p], HIGH), 0) for p in parts])
    return pd.Series((root(said) + more[np.searchsorted(edges, root(said), side="right")]) ** 2, said.index)


def came_true(held, tests, days):
    """On earlier days, how often would the same list have been right: was less sold in the weeks after it than there was in stock? The high end comes from the other days."""
    right, of = 0, 0
    for day, said, real, whole in tests:
        if not whole or not (held.index <= day).any():
            continue
        stock = held[held.index <= day].iloc[-1]
        said, real = said.reindex(stock.index).fillna(0), real.reindex(stock.index).fillna(0)
        too_many, _ = judge(stock, said, at_most(said, [t for t in tests if t[0] != day]), days)
        listed = (too_many > 0) & (said > 0)
        of += int(listed.sum())
        right += int((real[listed] < stock[listed]).sum())
    return right, of


def place_of(run):
    reading = {r.what: r.column for r in run.read("reading").itertuples()}
    return reading.get("item", ""), reading.get("place", "")


def coming(run, n, things):
    """What is on its way to each thing, if the Shipper knows. None if nobody knows what is on its way."""
    reading, comes = {r.what: (r.file, r.column) for r in run.read("reading").itertuples()}, run.read("arrivals")
    if reading.get("stock") != (n.table, n.column) or "item" not in reading or not len(comes):
        return None
    cells = index_of(run, n, things, reading["item"][1], reading.get("place", ("", ""))[1])
    total = comes.assign(item=comes["item"].astype(str), to=comes.to.astype(str)).groupby(["item", "to"]).pieces.sum()
    return pd.Series(total.reindex(cells).fillna(0).to_numpy(), things)
