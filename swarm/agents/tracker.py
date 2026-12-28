"""Tracker: what changed since last time?

Reads   the history of every number, connections, lists, and what the run before this one wrote down
Writes  changes
Cares   about telling each thing once, at the place where it belongs

Things move every week, and nobody wants to read that. So a change is only told if it is further than such things usually move. If one item sells twice as much, its family and
its region go up too, but there is only one thing to tell. When something is told, it is taken out, and what is left is looked at again.

    jumped      a number went up or down suddenly, in the last weeks
    expected    the forecast for the same weeks is not what it was in the last run
    list        a line of a list is new, gone or different
    file        a file is new or gone
"""
import numpy as np
import pandas as pd

from ..tools.nests import nests
from ..tools.season import pattern

WORTH = .1                                      # a forecast that changed by less than this is the same as before
FAR, CLEAR = .2, 5                              # a number has to be 20% off, and this many times further than it usually is by chance
WAYS = ((4, False), (8, False), (12, False), (6, True), (12, True))     # how many weeks say where something was heading, and whether it can have a direction
LONGEST = 12                                    # only what is sudden is news. A slow drift is for the forecast
OFTEN = .8                                      # of the weeks need something in them. What is only ordered now and then goes up and down all the time
LAST, MOST = 8, 3                               # weeks to look at, and changes to tell for one number
LINES = 200                                     # changes in lists that are written down


def work(run):
    before = run.before()
    told = before.read("changes") if before else run.read("changes")
    numbers = run.read("numbers")

    def one(k):
        number = numbers.iloc[k]
        out = jumped(run, run.number(number.number), told[(told.what == "jumped") & (told.number == number.number)]) if number.kind == "amount" and number.step <= 7 else []
        return out + ([change] if before and (change := expected(run, before, number.number)) else [])
    out = [change for some in run.share("numbers", range(len(numbers)), one) for change in some]
    if before:
        out += [("file", f, "", "", "", "new", 0, run.today, "") for f in sorted(set(run.names()) - set(before.names()))]
        out += [("file", f, "", "", "", "gone", 0, run.today, "") for f in sorted(set(before.names()) - set(run.names()))]
        for name in sorted(set(run.names()) & set(before.names())):
            if run.table(name).shape in ("facts", "links"):
                out += lists(run, name, before.table(name).rows, run.table(name).rows)[:LINES]
    run.write("changes", out)


def expected(run, before, number):
    """What was forecast for the same dates then and now."""
    then, now = before.forecast(number), run.forecast(number)
    if then is None or now is None:
        return None
    dates = then.index.intersection(now.index)
    was, is_ = then.loc[dates].sum().sum(), now.loc[dates].sum().sum()
    sure = max(WORTH, np.nan_to_num(run.read("chosen").set_index("number").miss.get(number, 0)))
    if not len(dates) or was <= 0 or abs(is_ / was - 1) < sure:
        return None
    return "expected", number, "", "", was, is_, is_ / was - 1, dates[0], ""


def lists(run, name, was, now):
    """Every cell of a list that is different, and every line that is new or gone."""
    was, now = (x.astype(object).astype(str).replace({"nan": "", "None": "", "NaT": ""}) for x in (was, now))
    key = next((list(was.columns[:k]) for k in (1, 2) if set(was.columns[:k]) <= set(now) and not was.duplicated(list(was.columns[:k])).any() and not now.duplicated(list(was.columns[:k])).any()), None)
    if key is None:
        return []
    was, now, words = was.set_index(key), now.set_index(key), lambda i: ", ".join(i) if isinstance(i, tuple) else i
    out = [("list", name, "", words(i), "", "new line", 0, run.today, "") for i in now.index.difference(was.index)]
    out += [("list", name, "", words(i), "", "line is gone", 0, run.today, "") for i in was.index.difference(now.index)]
    both, columns = was.index.intersection(now.index), was.columns.intersection(now.columns)
    x, y = was.loc[both, columns], now.loc[both, columns]
    return out + [("list", name, columns[c], words(both[i]), x.iat[i, c], y.iat[i, c], 0, run.today, "") for i, c in zip(*np.nonzero((x != y).to_numpy()))]


# Numbers that jumped

def jumped(run, n, told):
    """What went up or down suddenly in the last weeks. Each thing is told once, where it belongs. What an earlier run told about comes first, so that one change does not turn into other news every week."""
    y = run.history(n)
    if run.step(n) < 7:                         # weeks that end today
        week = (run.today - y.index).days // 7
        y = y[week < (len(y) and (run.today - y.index[0]).days + 1) // 7]
        y = y.groupby((run.today - y.index).days // 7).sum()[::-1].pipe(lambda x: x.set_axis(run.today - pd.to_timedelta(7 * x.index.to_numpy() + 6, unit="D")))
    if len(y) < LONGEST + 2 * LAST or (y.to_numpy() < 0).any() or not y.to_numpy().any():
        return []
    unit = 1
    if (y.to_numpy() % 1).any():                # it is measured and not counted, so luck does not depend on the unit
        unit = y.to_numpy()[y.to_numpy() > 0].mean() / 100
        y = y / unit
    labels = {way: pd.Series(g, run.wide(n).columns).reindex(y.columns).fillna("").to_numpy(str) for way, g in run.groups(n).items()}
    labels["|".join(n.things)] = np.array([", ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in y.columns])
    labels = {way: g for way, g in labels.items() if len(np.unique(g)) <= 2000} | {"": np.full(y.shape[1], "everything")}
    before = [(r.by, r.group, r.since, r.size_) for r in told.rename(columns=dict(size="size_")).itertuples()]
    return [("jumped", str(n), way, who, was * unit, now * unit, size, first, why(run, n, mine, first, size, who) if fresh else "told") for way, who, first, size, mine, was, now, fresh in moved(y, labels, before)]


def why(run, n, mine, first, size, who):
    """Is there a simple reason for it in the other files? The stock ran out, or it was planned, or what it follows from did the same."""
    c = run.read("connections")
    if size < 0:
        for r in run.read("successors").query("sure >= .5").itertuples():
            if r.old in who.split(", "):
                return f"replaced: {r.column} {r.new}"
        for r in c[(c.kind == "in and out") & (c.other == str(n)) & (c["size"] < 0)].itertuples():
            level = run.number(r.number)
            if level.things == n.things or len(level.things) == len(n.things):
                have = run.wide(level).reindex(columns=run.wide(n).columns).loc[:, mine]
                if (have[have.index >= first] <= .02 * have.mean()).to_numpy().mean() > .2:
                    return f"ran out: {r.number}"
    for r in c[c.kind.isin(["plan for", "goes into"]) & (c.number == str(n))].itertuples():
        x = run.wide(run.other(r))
        x = x.reindex(columns=run.wide(n).columns).loc[:, mine].sum(axis=1) if r.kind == "plan for" else x.sum(axis=1)
        x = x[x.index <= run.today]
        then, now = x[(x.index < first) & (x.index >= first - pd.Timedelta(days=56))].mean(), x[x.index >= first].mean()
        if then > 0 and (now / then - 1) * size > 0 and abs(now / then - 1) > abs(size) / 2:
            return f"{'planned' if r.kind == 'plan for' else 'follows'}: {r.other}"
    return ""


def even(y):
    """A scale on which luck is equally large for everything that is counted, much or little."""
    return 2 * np.sqrt(np.maximum(y, 0) + 3 / 8)


def headings(x, way):
    """The level and the direction of each column of x just before every date. A way is how many dates to look back, and whether a direction counts."""
    back, turns = way
    past = np.lib.stride_tricks.sliding_window_view(x, back, axis=0)                        # the first one is about the dates before number `back`
    level = past.mean(axis=2)
    if not turns:
        return level, np.zeros_like(level)
    t = np.arange(back) - (back - 1) / 2
    slope = past @ t / (t @ t)
    rest = ((past - level[..., None] - slope[..., None] * t) ** 2).sum(axis=2) / (back - 2)
    slope = slope * np.clip(1 - rest / (t @ t) / np.maximum(slope ** 2, 1e-12), 0, 1)               # a direction only counts as far as it is clearer than luck
    return level + t[-1] * slope, slope


def heading(x, s, ahead, way):
    """What each column of x would be from date number s on, if it went on as it was. No direction goes on for ever."""
    level, slope = (h[-1] for h in headings(x[s - way[0]:s], way))
    return level + np.cumsum(.9 ** np.arange(ahead))[:, None] * slope


def apart(x, k, way):
    """How far the average of k dates was from where things were heading, for every moment in the past. The last row is about now."""
    level, slope = (h[LONGEST - way[0]:len(x) - k + 1 - way[0]] for h in headings(x, way))
    after = np.lib.stride_tricks.sliding_window_view(x, k, axis=0)[LONGEST:].mean(axis=2)
    return after - level - np.cumsum(.9 ** np.arange(k)).mean() * slope


def usual(x, k, way, last):
    """How far that usually is, leaving out the last dates."""
    return np.maximum(1.4826 * np.median(np.abs(apart(x, k, way)[:-last]), axis=0), np.sqrt(1 / k + 1 / way[0]))


def best_ways(x, last=LAST):
    """What is steady is best compared with the last few dates, and what jumps up and down with more of them. The past says which."""
    return np.argmin([usual(x, 2, way, last) for way in WAYS], axis=0)


def jumps(y, last=LAST):
    """For each column: from which of the last dates on is it different from where it was heading, by how much, and how many times more than it ever is by chance?"""
    x, n, best = even(y.to_numpy(float)), len(y), [(0, None, 0)] * y.shape[1]
    ways = best_ways(x, last)
    for w in np.unique(ways):
        on = np.flatnonzero(ways == w)
        for k in range(2, last + 1):                                                        # so many dates since it began
            now, chance = apart(x[:, on], k, WAYS[w])[-1], usual(x[:, on], k, WAYS[w], last)
            want = np.maximum(heading(x[:, on], n - k, k, WAYS[w]), 0) ** 2 / 4 - 3 / 8
            for i, j in enumerate(on):
                if abs(now[i]) / chance[i] > best[j][0]:
                    best[j] = abs(now[i]) / chance[i], n - k, y.iloc[n - k:, j].sum() / max(want[:, i].sum(), 1e-9) - 1
    return best


def moved(y, labels, told=()):
    """What is more or less than expected lately? `y` has weeks x things, and `labels` the group of each thing for every way to group."""
    y, raw, out, quiet, up = y.astype(float).copy(), y, [], set(), nests(labels)
    up = {way: [*wide, ""] for way, wide in up.items()} | {"": []}
    y = y.div(np.clip(pattern(without_the_end(y.sum(axis=1).to_frame()), y.index[-1:])[0][:, 0], .05, None), axis=0)               # what the whole year does to everything is no news

    def far(mine, first):
        """How much more or less these things did than where they were heading."""
        x, s = y.loc[:, mine].sum(axis=1).to_numpy()[:, None], y.index.searchsorted(first)
        want = np.maximum(heading(even(x), s, len(y) - s, WAYS[best_ways(even(x))[0]]), 0) ** 2 / 4 - 3 / 8
        return x[s:].sum() / max(want.sum(), 1e-9) - 1

    def sudden(mine, first, size):
        """Did it happen at once? Something that slips a little every week is for the forecast."""
        x, s = y.loc[:, mine].sum(axis=1).to_numpy(), y.index.searchsorted(first)
        return np.log(max(x[s:s + 2].mean(), 1e-9) / max(x[s - 2:s].mean(), 1e-9)) * np.sign(size) >= abs(np.log1p(size)) / 2

    def tell(way, thing, first, size, fresh=True):
        nonlocal y
        mine = labels[way] == thing
        s = raw.index.searchsorted(first)
        out.append((way, thing, first, float(size), mine, float(raw.iloc[max(s - LAST, 0):s, mine].sum(axis=1).mean()), float(raw.iloc[s:, mine].sum(axis=1).mean()), fresh))
        values = y.to_numpy().copy()
        values[np.ix_(y.index >= first, mine)] /= max(1 + size, .01)
        y = pd.DataFrame(values, y.index, y.columns)

    for way, thing, first, size in sorted(told, key=lambda t: t[2]):
        if way in up and first > y.index[-LAST - 2 * LONGEST] and (labels[way] == thing).any():
            now = far(labels[way] == thing, first) if first >= y.index[-LAST] and first < y.index[-1] else size
            if now * size > 0:
                tell(way, thing, first, now, False)
    while sum(o[-1] for o in out) < MOST:
        found = []
        for way in up:
            totals = y.T.groupby(labels[way]).sum().T
            totals = totals.loc[:, (totals.iloc[:-LAST] > 0).mean() >= OFTEN]
            if not totals.shape[1]:
                continue
            found += [(score, way, thing, y.index[s], size) for thing, (score, s, size) in zip(totals, jumps(totals)) if score > CLEAR and abs(size) >= FAR and (way, thing) not in quiet]
        if not found:
            break
        score, way, thing, first, size = max(found, key=lambda f: f[0])
        quiet.add((way, thing))
        mine = labels[way] == thing
        for wide in sorted(up[way], key=lambda w: -len(np.unique(labels[w]))):                              # did the rest of its family do the same? Then it is about the family
            whole = labels[wide] == labels[wide][mine][0]
            rest = far(whole & ~mine, first) if (whole & ~mine).any() else 0
            if rest * size > 0 and abs(np.log1p(rest)) > abs(np.log1p(size)) / 2:
                way, thing, mine, size = wide, labels[wide][mine][0], whole, far(whole, first)
        if abs(size) >= FAR and sudden(mine, first, size) and not any(o[:2] == (way, thing) for o in out):
            tell(way, thing, first, size)
    return out


def without_the_end(y):
    """The last weeks may not help to work out the shape of the year, as they are what is judged. They are filled in with what was usual, again and again."""
    if len(y) < 3 * LAST:
        return y
    x = y.copy()
    for _ in range(5):
        now = np.clip(pattern(x, x.index[-1:])[0], .05, None)
        x.iloc[-LAST:] = now[-LAST:] * (y.iloc[-2 * LAST:-LAST] / now[-2 * LAST:-LAST]).median().to_numpy()
    return x
