"""Says what changed since last time, and what got better or worse.

The numbers of earlier weeks are still in the files. What no file keeps is what the brains thought at the time: who was
different, what they expected, what the plan said, how the lists looked and what they advised. So every run leaves a small
folder behind, and the next run compares itself with the one of last week and the one of last month.

Things move every week, and nobody wants to read that. So a change is only told if it is further than such things usually
move, and it is told once, at the place where it belongs. If one item sells twice as much, its family and its region go up
too, but there is only one thing to tell. When something is told, it is taken out, and what is left is looked at again.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from answering import shape_so_far
from slicing import nests

WORTH = .1                                              # a finding that changed by less than this is the same as before
FAR, CLEAR = .2, 5                                      # a number has to be 20% off, and this many times further than it usually is by chance
WAYS = ((4, False), (8, False), (12, False), (6, True), (12, True))                         # how many dates say where something was heading, and whether it can have a direction
LONGEST = 12                                            # only what is sudden is news. A slow drift is for the forecast


@dataclass
class Run:
    """What the brains thought at one moment."""
    date: pd.Timestamp
    findings: pd.DataFrame                              # what, label, who, first, last, value, usual, open
    ahead: pd.DataFrame                                 # about, date, and one column with a value for each name in `names`
    names: list
    lists: dict                                         # the files without dates: items, places, settings
    advice: pd.DataFrame = field(default_factory=pd.DataFrame)
    used: str = ""                                      # which forecast was used

    def save(self, folder):
        folder = Path(folder) / f"{self.date:%Y-%m-%d}"
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("findings", "ahead", "advice"):
            getattr(self, name).to_csv(folder / f"{name}.csv", index=False)
        for name, t in self.lists.items():
            t.to_csv(folder / f"list {name}.csv", index=False)
        (folder / "run.json").write_text(json.dumps(dict(names=self.names, used=self.used)))

    @classmethod
    def load(cls, folder):
        folder, dates = Path(folder), {"findings": ["first", "last"], "ahead": ["date"], "advice": []}
        read = lambda name: pd.read_csv(folder / f"{name}.csv", parse_dates=dates[name]) if (folder / f"{name}.csv").stat().st_size > 2 else pd.DataFrame()
        about = json.loads((folder / "run.json").read_text())
        ahead = read("ahead").astype({n: str for n in about["names"]})
        return cls(pd.Timestamp(folder.name), read("findings"), ahead, about["names"], {f.stem[5:]: pd.read_csv(f, dtype=str) for f in sorted(folder.glob("list *.csv"))}, read("advice"), about["used"])


def earlier(runs, date, days):
    """The run that lies closest to so many days before a date, if there is one that is near enough."""
    found = [r for r in runs if .6 * days <= (date - r.date).days <= 1.5 * days]
    return min(found, key=lambda r: abs((date - r.date).days - days), default=None)


# What the brains found

def findings_since(now, before):
    """Which findings are new, which are over, and which became stronger or weaker? Returns them with that word, the most important first."""
    key, out = ["what", "label", "who"], []
    last = lambda run: {tuple(r[k] for k in key): r for r in sorted(run.findings.to_dict("records"), key=lambda r: (r["open"], r["last"]))}      # one thing can have been different twice
    was, seen = last(before), set()
    size = lambda r: abs(r["value"] - r["usual"])
    for k, r in last(now).items():
        old = was.get(k)
        seen.add(k)
        if r["open"] and (old is None or not old["open"]):
            out.append((r | dict(state="new"), size(r)))
        elif not r["open"] and (old["open"] if old else r["last"] >= before.date):
            out.append((r | dict(state="over"), size(r)))
        elif r["open"] and abs(size(r) - size(old)) > max(.25 * size(old), WORTH):
            out.append((r | dict(state="stronger" if size(r) > size(old) else "weaker", was=old["value"]), abs(size(r) - size(old))))
        elif r["open"]:
            out.append((r | dict(state="same"), 0))
    out += [(r | dict(state="over"), size(r)) for k, r in was.items() if r["open"] and k not in seen]
    return [r for r, _ in sorted(out, key=lambda x: -x[1])]


# The numbers

@dataclass
class Moved:
    """Something that went up or down further than it usually does."""
    label: str
    who: str
    first: pd.Timestamp
    size: float                                         # .5 is half as much again as expected
    score: float
    rows: np.ndarray
    open: bool = True                                   # False if it is so long ago that it is what is usual now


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


def best_ways(x, last):
    """What is steady is best compared with the last few dates, and what jumps up and down with more of them. The past says which."""
    return np.argmin([usual(x, 2, way, last) for way in WAYS], axis=0)


def jumps(y, last):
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


def moved(y, labels, last=8, most=5, told=()):
    """What sells more or less than expected lately? `y` has a column for each row of the labels. Each thing is told once, where it belongs.

    `told` is what earlier runs said about this: label, who, first and size. Those come first, so that one change does not turn into
    other news every week. After some time a change is what is usual, and then it is only remembered.
    """
    if len(y) < LONGEST + 2 * last:
        return []
    y, out, quiet, up = y.astype(float).copy(), [], set(), nests(labels)
    y = y.div(shape_so_far(y.sum(axis=1).to_frame(), last)[:, 0], axis=0)                      # what the whole year does to everything is no news

    def far(mine, first):
        """How much more or less these rows sold than where they were heading."""
        x, s = y.loc[:, mine].sum(axis=1).to_numpy()[:, None], y.index.searchsorted(first)
        want = np.maximum(heading(even(x), s, len(y) - s, WAYS[best_ways(even(x), last)[0]]), 0) ** 2 / 4 - 3 / 8
        return x[s:].sum() / max(want.sum(), 1e-9) - 1

    def sudden(mine, first, size):
        """Did it happen at once? Something that slips a little every week is for the forecast."""
        x, s = y.loc[:, mine].sum(axis=1).to_numpy(), y.index.searchsorted(first)
        return np.log(max(x[s:s + 2].mean(), 1e-9) / max(x[s - 2:s].mean(), 1e-9)) * np.sign(size) >= abs(np.log1p(size)) / 2

    def tell(name, thing, first, size, score, still=True):
        nonlocal y
        mine = labels[name] == thing
        out.append(Moved(name, thing, first, float(size), float(score), np.flatnonzero(mine), still))
        values = y.to_numpy().copy()
        values[np.ix_(y.index >= first, mine)] /= 1 + size
        y = pd.DataFrame(values, y.index, y.columns)

    for name, thing, first, size in sorted(told, key=lambda t: t[2]):
        if name not in up or first <= y.index[-last - 2 * LONGEST] or not (mine := labels[name].astype(str) == str(thing)).any():
            continue
        if first < y.index[-last]:
            tell(name, labels[name][mine][0], first, size, CLEAR, False)
        elif first < y.index[-1] and (now := far(mine, first)) * size > 0 and abs(now) > FAR / 2:
            tell(name, labels[name][mine][0], first, now, CLEAR)
    while sum(m.open for m in out) < most:
        found = []
        for name in up:
            totals = y.T.groupby(labels[name]).sum().T
            found += [(score, name, thing, y.index[s], size) for thing, (score, s, size) in zip(totals, jumps(totals, last)) if score > CLEAR and abs(size) >= FAR and (name, thing) not in quiet]
        if not found:
            break
        score, name, thing, first, size = max(found, key=lambda f: f[0])
        quiet.add((name, thing))
        mine = labels[name] == thing
        for wide in sorted(up[name], key=lambda n: -len(np.unique(labels[n]))):                             # did the rest of its family do the same? Then it is about the family
            whole = labels[wide] == labels[wide][mine][0]
            rest = far(whole & ~mine, first) if (whole & ~mine).any() else 0
            if rest * size > 0 and abs(np.log1p(rest)) > abs(np.log1p(size)) / 2:
                name, thing, mine, size = wide, labels[wide][mine][0], whole, far(whole, first)
        if abs(size) >= FAR and sudden(mine, first, size) and not any((m.label, m.who, m.open) == (name, thing, True) for m in out):
            tell(name, thing, first, size, score)
    return out


def usual_move(series, gap):
    """How far something usually moves in so many steps: the middle one of all moves in the past, made comparable to a spread."""
    x = pd.Series(series, dtype=float)
    moves = (x - x.shift(gap)).iloc[:-1].dropna()
    return 1.4826 * (moves - moves.median()).abs().median()


# What is expected

def ahead_since(now, before, about):
    """What was expected for the same weeks then and now, for each name. Only weeks that both runs know."""
    a, b = (r.ahead[r.ahead.about == about] for r in (before, now))
    weeks = sorted(set(a.date) & set(b.date))
    a, b = (x[x.date.isin(weeks)].groupby(now.names).value.sum() for x in (a, b))
    both = pd.concat([a, b], axis=1, keys=["then", "now"]).fillna(0)
    return both, weeks


# The lists

def lists_since(now, before):
    """Every cell of a list that is different, and every line that is new or gone."""
    out = []
    for name in now.lists.keys() & before.lists.keys():
        a, b = before.lists[name].astype(str), now.lists[name].astype(str)
        key = next((k for n in range(1, 3) for k in ([list(a.columns[:n])]) if not a.duplicated(k).any() and not b.duplicated(k).any()), None)
        if key is None:
            continue
        a, b = a.set_index(key), b.set_index(key)
        words = lambda i: ", ".join(i) if isinstance(i, tuple) else i
        out += [dict(file=name, line=words(i), column="", was="", now="new line") for i in b.index.difference(a.index)] + [dict(file=name, line=words(i), column="", was="", now="line is gone") for i in a.index.difference(b.index)]
        both, columns = a.index.intersection(b.index), a.columns.intersection(b.columns)
        x, y = a.loc[both, columns], b.loc[both, columns]
        for i, c in zip(*np.nonzero((x != y).to_numpy())):
            out.append(dict(file=name, line=words(both[i]), column=columns[c], was=x.iat[i, c], now=y.iat[i, c]))
    return pd.DataFrame(out, columns=["file", "line", "column", "was", "now"])
