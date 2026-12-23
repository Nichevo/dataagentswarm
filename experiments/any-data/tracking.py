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

from connecting import LUCK
from noticing import expected, surprises
from slicing import nests

WORTH = .1                                              # a finding that changed by less than this is the same as before
FAR, CLEAR = .2, LUCK + 1                               # a number has to be 20% off, and further than anything that happens in a quiet week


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
    was, seen = {tuple(r[k] for k in key): r for r in before.findings.to_dict("records")}, set()
    size = lambda r: abs(r["value"] - r["usual"])
    for r in now.findings.to_dict("records"):
        k = tuple(r[c] for c in key)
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


def moved(y, labels, last=8, most=5):
    """What sells more or less than expected lately? `y` has a column for each row of the labels. Each thing is told once, where it belongs."""
    y, out, use = y.copy(), [], {n: labels[n] for n in nests(labels)}
    step, end = (y.index[-1] - y.index[-2]), y.index[-1]
    while len(out) < most:
        found = []
        for name, group in use.items():
            totals = y.T.groupby(group).sum().T
            for s in surprises(totals):
                if s.score > CLEAR and abs(s.size) >= FAR and s.last >= end - 1.5 * step and s.first > end - last * step and len(y[s.first:]) > 1:
                    found.append((s.score, name, s))
        if not found:
            break
        score, name, s = max(found, key=lambda f: f[0])
        mine = use[name] == s.thing
        stretch = (y.index >= s.first) & (y.index <= s.last)
        out.append(Moved(name, s.thing, s.first, float(s.size), float(score), np.flatnonzero(mine)))
        cells = np.ix_(stretch, mine)
        values = y.to_numpy(float).copy()
        values[cells] = values[cells] / (1 + s.size)
        y = pd.DataFrame(values, y.index, y.columns)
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
