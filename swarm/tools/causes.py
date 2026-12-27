"""What goes into somebody else's plan that the files do not bear out: a forecast that is too high or too low, and things that take longer than the plan says.

    Cause       one of them, with what it does to the input of the plan
    forecasts   compares their forecast with the swarm's, for everything, each family, each store, each item, and so on
    late        compares how long things take in the plan with how long they really took
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .cells import same_things
from .dates import DAY, ends, share_within
from .wanted import went_short

GROUPS, WORTH, SMALL = 12, .03, .05             # causes in the forecast at most, how much of the difference one of them has to explain, and what is too little to say anything about
LIKE = 3                                        # a forecast that is this many times more or less is about something else
STRETCHES, LEANS = 6, .1                         # parts of the last half year. A forecast that was off by this much in the same way in all of them but one is always wrong like that
AGREES = 1 / 3                                  # share of the difference that their earlier forecasts should show too
BACK, TRIPS, MOST = 182, 5, .6                  # days to look back, arrivals that it takes, and how many of them have to be late
SAME_TRIPS = 1 / 3                              # share of the things that have to come when the plan says, or else it is about something else


@dataclass
class Cause:
    kind: str                                   # "forecast", "late", "asks" for one that is only a question, or "compared" for the number that their whole forecast was held against
    by: str
    group: str
    theirs: float
    ours: float
    dates: tuple = (pd.NaT, pd.NaT)             # the first and the last day that the two are added up over
    low: float = np.nan
    high: float = np.nan
    lean: float = np.nan                        # how much too high their earlier forecasts of it were
    factor: np.ndarray = None                   # for each row that sells
    slower: dict = field(default_factory=dict)  # plan -> steps more for each row


def buckets(dates, plan):
    """In which step of the plan each date falls. Those before it have negative numbers."""
    if (plan[1] - plan[0]).days >= 28:
        months = lambda d: d.year * 12 + d.month
        return ((months(dates.dt) - months(plan[0])) / max(months(plan[1]) - months(plan[0]), 1)).apply(np.floor)
    return ((dates - plan[0]).dt.days / (plan[1] - plan[0]).days).apply(np.floor)


def sells(chain):
    """The rows of the first plan that a sales forecast is for, and that forecast: which things, and rows x steps."""
    if chain.places:
        rows = chain.places.rules["sells"][0]
        return chain.places, rows, chain.places.sheet.x[chain.places.expected][rows]
    rows = np.flatnonzero(~chain.parts.recipe.any(axis=0))
    return chain.parts, rows, chain.parts.demand()[rows]


def matched(run, chain):
    """The number of yours that their forecast is about, as (number, the swarm's forecast of it, its column for each row, theirs and ours in the steps that both know, and the first and last day of those). None if there is none.

    What is sent to the stores also looks like it, but that comes out of their plan. So a number that they had a forecast of before goes first, then one that knows as much about each thing as the plan does, and then what the Mapper says is sold.
    """
    plan, rows, said = sells(chain)
    names, dates, best = plan.sheet.rows.iloc[rows].astype(str), plan.sheet.dates, ((9,), None)
    before = {r.number for r in run.read("connections").itertuples() if r.kind == "forecast of"}
    sold = {f"{r.file}.{r.column}" for r in run.read("reading").itertuples() if r.what == "sold"}
    for n in run.numbers("amount"):
        ahead = run.forecast(str(n))
        if ahead is None or not n.things or not len(ahead):
            continue
        known = [ahead.columns.get_level_values(k).astype(str) for k in range(len(n.things))]
        match = [next((c for c in names if same_things(set(names[c]), set(k))), None) for k in known]
        if None in match or len(set(match)) < len(match):
            continue
        index = lambda parts: pd.MultiIndex.from_arrays(parts) if len(parts) > 1 else pd.Index(parts[0])
        at = index(known).get_indexer(index([names[c].to_numpy() for c in match]))
        step, last = run.step(n), ends(ahead.index, run.step(n))[-1]
        steps = [(a, b) for a, b in zip(dates, ends(dates, plan.sheet.step)) if a >= ahead.index[0] and b <= last]
        if (at < 0).all() or not steps or (steps[-1][1] - steps[0][0]).days < 20:
            continue
        there = np.flatnonzero(dates >= steps[0][0])[:len(steps)]
        ours = share_within(ahead.index, step, steps[0][0], steps[-1][1]) @ np.nan_to_num(ahead.to_numpy(float))
        theirs = np.bincount(at[at >= 0], said[at >= 0][:, there].sum(axis=1), len(ours))
        off = np.abs(theirs - ours).sum() / max(theirs.sum() + ours.sum(), 1e-9)
        if (likely := (str(n) not in before, -len(match), str(n) not in sold, n.events, off)) < best[0] and 1 / LIKE < theirs.sum() / max(ours.sum(), 1e-9) < LIKE:
            best = likely, (n, ahead, at, theirs, ours, (steps[0][0], steps[-1][1]))
    return best[1]


def past_lean(run, n, columns, days):
    """What they said before and what came, as two tables of parts of the last half year x things. None if the files do not hold it."""
    other = next((r for r in run.read("connections").itertuples() if r.kind == "forecast of" and r.number == str(n)), None)
    if other is None:
        return None
    y, said = run.history(n), run.wide(run.other(other))
    both = y.index.intersection(said.index)
    both = both[both > run.today - days * DAY]
    said, came = (np.nan_to_num(x.reindex(index=both, columns=columns).to_numpy(float)) for x in (said, y))
    if (short := went_short(run, n, y)) is not None:            # what an empty shelf sold says nothing about a forecast
        open_ = ~short.reindex(index=both, columns=columns, fill_value=False).to_numpy()
        said, came = said * open_, came * open_
    return [np.stack([x.sum(axis=0) for x in np.array_split(x, STRETCHES)]) for x in (said, came)] if len(both) >= STRETCHES else None


def closer(cell, past, theirs, ours):
    """A forecast that was always wrong in the same way, and seems to be so again, does not get the benefit of the doubt. So for those groups the range is a small one."""
    by, groups, code, low, high = cell
    into = lambda x: np.stack([np.bincount(code[code >= 0], row[code >= 0], len(groups)) for row in np.atleast_2d(x)])
    said, came = map(into, past)
    lean, off = said.sum(axis=0) / np.maximum(came.sum(axis=0), 1e-9) - 1, into(theirs)[0] / np.maximum(into(ours)[0], 1e-9) - 1
    always = (np.sign(said - came) == np.sign(lean)).sum(axis=0) >= STRETCHES - 1
    known = always & (np.abs(lean) >= LEANS) & (lean * off > 0)
    near = np.abs(lean) * AGREES
    return by, groups, code, np.where(known, np.maximum(low, 1 - near), low), np.where(known, np.minimum(high, 1 + near), high)


def forecasts(run, chain):
    """Where their forecast is outside the range in which the swarm expects what will really be sold: the few groups that explain most of it.

    If the files also hold their earlier forecasts, and those were not wrong in the same way, they may know something that is not in the files. Then it is only a question.
    """
    if (found := matched(run, chain)) is None:
        return []
    n, ahead, at, theirs, ours, dates = found
    s, ways = run.read("slices"), run.called(n, ahead.columns)
    s, single, cells = s[(s.number == str(n)) & s.low.notna() & (s.next > 0)], "|".join(n.things), []
    for by, mine in s.groupby(s.by.fillna(""), sort=False):
        label = pd.Series("everything", range(len(ours))) if not by else pd.Series(ways[(names := by.split("|"))[0]]).astype(str)
        for way in names[1:] if by else ():
            label = label + ", " + pd.Series(ways[way]).astype(str)
        groups = list(mine.group.astype(str))
        cells.append((by, groups, pd.Index(groups).get_indexer(label), (mine.low / mine.next).to_numpy(float), (mine.high / mine.next).to_numpy(float)))
    now, past, out = theirs.copy(), past_lean(run, n, ahead.columns, BACK), [Cause("compared", str(n), "", theirs.sum(), ours.sum(), dates)]
    if past:
        cells = [closer(c, past, theirs, ours) for c in cells]
    sums = lambda x, code, groups: np.bincount(code[code >= 0], x[code >= 0], len(groups))
    outside = lambda total, mean, low, high: np.maximum(np.maximum(total - mean * high, mean * low - total), 0)

    def gains(k):
        """How much closer everything gets, if each group of one kind has the swarm's total."""
        by, groups, code, *_ = cells[k]
        total, use = sums(now, code, groups), code >= 0
        factor = np.where(total > 0, sums(ours, code, groups) / np.maximum(total, 1e-9), 1)
        gain = np.zeros(len(groups))
        for _, others, other, low, high in cells:
            was, mean = sums(now, other, others), sums(ours, other, others)
            before, both = outside(was, mean, low, high), use & (other >= 0)
            pair, where = np.unique(code[both] * len(others) + other[both], return_inverse=True)
            g, o = pair // len(others), pair % len(others)
            after = outside(was[o] + (factor[g] - 1) * np.bincount(where, now[both], len(pair)), mean[o], low[o], high[o])
            gain += np.bincount(g, before[o] - after, len(groups))
        return np.where(np.abs(factor - 1) < SMALL, 0, gain), factor

    def cause(k, g, factor):
        by, groups, code, low, high = cells[k]
        mine, mean = code == g, ours[code == g].sum()
        size, lean = now[mine].sum() / max(mean, 1e-9) - 1, past[0][:, mine].sum() / max(past[1][:, mine].sum(), 1e-9) - 1 if past else np.nan
        sure = np.isnan(lean) or lean * size > 0 and abs(lean) >= AGREES * abs(size)
        rows = np.where((at >= 0) & mine[at], factor, 1.)
        out.append(Cause("forecast" if sure else "asks", by, groups[g], now[mine].sum(), mean, dates, mean * low[g], mean * high[g], lean, rows))
        if sure:
            now[mine] *= factor
        else:                                                   # in this they are right, until somebody says something else
            ours[mine] /= factor
    start = sum(outside(sums(now, c, g), sums(ours, c, g), low, high).sum() for _, g, c, low, high in cells)
    wide = [k for k, c in enumerate(cells) if c[0] != single or len(n.things) == 1]            # one item in one store is mostly chance, and to put that right made the plans no better
    while wide and len(out) <= GROUPS:
        gain, k, g, factor = max(((v := gains(k))[0].max(), k, int(v[0].argmax()), v[1][int(v[0].argmax())]) for k in wide)
        if gain <= WORTH * start:
            break
        cause(k, g, factor)
    return out


def to_many_places(t, rows, known):
    """Does each of these things go to several places? Then these trips say nothing about how long it takes to make or to buy it."""
    others = [c for c in t.columns("thing") if c not in known and rows[c].nunique() < .1 * len(rows)]            # not the number of an order
    return any(rows.groupby(known, observed=True)[c].nunique().mean() > 2 for c in others)


def late(run, chain):
    """What takes longer than the plan says. The plan has to be right for some of the things, or else these are not the same trips."""
    out = []
    for name, plan in chain.plans.items():
        for t in map(run.table, run.names()):
            if t.shape != "events" or len(t.stages()) < 2:
                continue
            first, last = t.stages()[0], t.stages()[-1]
            rows = t.rows[(t.rows[first] > run.today - 2 * BACK * DAY) & t.rows[last].notna()]
            match = {c: k for c in plan.sheet.rows for k in t.columns("thing") if same_things(set(plan.sheet.rows[c].astype(str)), set(rows[k].astype(str)))}
            if len(match) < plan.sheet.rows.shape[1] or not len(rows) or to_many_places(t, rows, list(match.values())):
                continue
            index = lambda x: pd.MultiIndex.from_frame(x.astype(str)) if x.shape[1] > 1 else pd.Index(x.iloc[:, 0].astype(str))
            at = index(plan.sheet.rows).get_indexer(index(rows[[match[c] for c in plan.sheet.rows]]))
            more = (buckets(rows[last], plan.sheet.dates) - buckets(rows[first], plan.sheet.dates)).to_numpy()[at >= 0] - plan.takes[at[at >= 0]]
            by = plan.by_place if name == "places" else np.arange(len(plan.takes))
            trips = pd.DataFrame(dict(group=by[at[at >= 0]], more=more)).groupby("group").more.agg(["size", "median", lambda x: (x >= 1).mean()]).set_axis(["many", "more", "share"], axis=1)
            trips = trips[trips.many >= TRIPS]
            if not len(trips) or (trips.more.abs() < 1).mean() < SAME_TRIPS:
                continue
            for r in trips[(trips.more >= 1) & (trips.share >= MOST)].itertuples():
                mine = by == r.Index
                out.append(Cause("late", plan.sheet.rows.columns[plan.place if name == "places" else 0], str(plan.sheet.rows.iloc[:, plan.place if name == "places" else 0][mine].iloc[0]), float(np.median(plan.takes[mine])),
                                 float(np.median(plan.takes[mine]) + r.more), lean=r.share, slower={name: np.where(mine, int(r.more), 0)}))
            break
    return out
