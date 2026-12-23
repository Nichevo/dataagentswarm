"""Guards the swarm: what comes in, what it may do by itself, and a record of everything that it did.

Files arrive every week, and one bad file can spoil everything that leans on it. So each new file is compared with the last good
one before anything else looks at it. The guard does not know what the files are about. It asks what can be asked of any file:

    is it there?                a file, a column, or some of the things are missing
    is it new?                  or the one of last week again
    is it complete?             fewer lines for the newest date than usual, or lines that are in there twice
    is the past the same?       small corrections are normal. A past that is really different is not
    is it in the same units?    everything, or everything of one place, is suddenly many times as much
    is a list still the list?   too many lines are gone, or too many of them say something else

What can be put right for certain is put right in the copy that the brains work with. A file that cannot be trusted is held. Then
the last good files are used, and a person is told. If the person says that it is fine, it goes through.
"""
import csv
import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from reading import read

# What a person can change. The first column is the name, then the value, and what it means.
LIMITS = {"missing": (.1, "a file waits if this share of the lines of the newest date is not there"),
          "past": (.02, "a file waits if this share of the past is different from last time"),
          "jump": (3, "a file waits if everything in it, or in one place, is this many times as much or as little as usual"),
          "list": (.1, "a list waits if this share of its lines is gone, or says something else in one column"),
          "small": (.01, "something is small if it is about less than this share of all that is sold, sent or made"),
          "sure": (.9, "the brains do something by themselves only if they are at least this sure"),
          "expect": (.25, "what is expected waits if it moved by more than this since last time, and nothing happened that explains it")}
RECENT = 4                                              # corrections in the last few weeks are normal
USUAL = 8                                               # dates that say what is usual


@dataclass(frozen=True)
class Check:
    file: str
    fine: bool
    does: str                                           # used, put right, held
    what: str                                           # one or two words for what is wrong
    why: str


def limits_in(folder):
    """The limits of a person, from a small file that they can open and change. It is made if it is not there."""
    file = Path(folder) / "limits.csv"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame([(k, v, words) for k, (v, words) in LIMITS.items()], columns=["limit", "value", "what it means"]).to_csv(file, index=False)
    mine = pd.read_csv(file).set_index("limit")["value"].to_dict()
    return {k: float(mine.get(k, v)) for k, (v, _) in LIMITS.items()}


def fingerprint(raw):
    """The same for the same content, and different as soon as one letter changes."""
    return hashlib.sha256(raw.to_csv(index=False).encode()).hexdigest()[:16]


def some(names, most=3):
    names = sorted(map(str, names))
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


# The first gate: what comes in

class Gate:
    """Compares new files with the last good ones. `use` holds the files to work with, and `checks` what was found."""

    def __init__(self, files, good=None, limits=None, accepted=()):
        self.limits = {k: v for k, (v, _) in LIMITS.items()} | (limits or {})
        self.files, self.good, self.checks = dict(files), dict(good or {}), []
        self.tables = {t.name: t for t in read(self.files)[0]}
        self.before = {t.name: t for t in read(self.good)[0]} if self.good else {}
        self.known = {name for name, raw in self.files.items() if fingerprint(raw) in accepted}
        self.names_of_columns()
        moved = [self.newest(t) > self.newest(self.before[n]) for n, t in self.tables.items() if n in self.before and self.when(t) and self.when(self.before[n])]
        self.time_moved = any(moved)
        for name in self.before:
            if name not in self.tables:
                self.say(name, "held", "missing", "it is not there, and last time it was")
        for name, t in self.tables.items():
            (self.dated if self.when(t) else self.list)(name, t)
        self.use, self.fresh = self.choose()

    def say(self, file, does, what, why):
        self.checks.append(Check(file, False, does, what, why))

    def held(self, file):
        return any(c.file == file and c.does == "held" for c in self.checks)

    def choose(self):
        """The new files, or the last good ones for those that are held. Files with dates belong together, so if one waits, they all do."""
        use, held = dict(self.files), {c.file for c in self.checks if c.does == "held"} - self.known
        dated = {n for tables in (self.tables, self.before) for n, t in tables.items() if self.when(t)}
        if not self.good:
            return use, True
        if held & dated:
            held |= dated
        for name in held:
            if name in self.good:
                use[name] = self.good[name]
            else:
                use.pop(name, None)
        return use, not held & dated

    # What a table looks like

    @staticmethod
    def when(t):
        return next(iter(t.columns("when")), None)

    def newest(self, t):
        return t.rows[self.when(t)].max()

    @staticmethod
    def numbers(t):
        return [c for c in t.columns("amount", "level", "fixed", "ahead") if pd.api.types.is_numeric_dtype(t.rows[c])]

    @staticmethod
    def looking_ahead(t):
        return bool(t.columns("ahead"))

    def periods(self, t):
        """The date of each line. Things that start on any day are put together by week."""
        dates = t.rows[self.when(t)]
        return dates - pd.to_timedelta(dates.dt.dayofweek, "D") if t.shape == "events" or not t.step else dates

    # Are all columns there?

    @staticmethod
    def alike(a, b):
        """How much of what is in one column is in another one too, wherever it is."""
        a, b = (x.dropna().astype(str).value_counts() for x in (a, b))
        return np.minimum(a, b.reindex(a.index).fillna(0)).sum() / max(a.sum(), b.sum(), 1)

    def names_of_columns(self):
        """A column that has another heading, or two that changed places, are known by what is in them."""
        again = False
        for name in [n for n in self.tables if n in self.before]:
            new, old = self.tables[name].rows, self.before[name].rows
            lost = [c for c in old if self.before[name].kind[c] != "ignore" and (c not in new or old[c].nunique() > 5 and self.alike(old[c], new[c]) < .5)]
            free = [c for c in new if c in lost or c not in old]
            became = {}
            for c in lost:
                close = sorted(((self.alike(old[c], new[x]), x) for x in free), reverse=True)
                if close and close[0][0] > .8 and (len(close) == 1 or close[0][0] > close[1][0] + .1) and close[0][1] != c:
                    became[close[0][1]] = c
            if became and set(became) <= set(self.files[name]):
                self.files[name] = self.files[name].rename(columns=became)
                self.say(name, "put right", "headings", " and ".join(f"what was called “{c}” is now called “{x}”" for x, c in became.items()))
                again = True
            for c in lost:
                if c not in became.values() and c not in new:
                    self.say(name, "held", "column", f"the column “{c}” is not there any more")
        if again:
            self.tables = {t.name: t for t in read(self.files)[0]}

    # Files with dates

    def dated(self, name, t):
        old, when = self.before.get(name), self.when(t)
        if old is not None and not self.when(old):
            return
        for c in self.numbers(old) if old is not None else []:
            if c in t.rows and c not in self.numbers(t):
                self.say(name, "held", "text", f"“{c}” held numbers, and now it is text")
                return
        if old is not None and self.newest(t) < self.newest(old):
            self.say(name, "held", "old", f"it ends on {self.newest(t):%d %b %Y}, and the last one went on until {self.newest(old):%d %b %Y}")
            return
        if old is not None and self.time_moved and self.newest(t) == self.newest(old):
            self.say(name, "held", "old", "the other files are new, and this one is the same as last time")
            return
        t = self.twice(name, t, old)
        if t is None:
            return
        if self.looking_ahead(t):
            if old is not None:
                self.who_is_gone(name, t, old)
            return
        period = self.periods(t)
        dates = pd.DatetimeIndex(np.sort(period.dropna().unique()))
        new = [d for d in dates if old is not None and d > self.periods(old).max()] or [dates[-1]]
        if t.shape == "events" or not t.step:                   # the week that is not over yet says nothing
            new = [d for d in new if d + pd.Timedelta(days=7) <= dates[-1] + pd.Timedelta(days=7) and d < dates[-1]] or []
        for d in new[-3:]:
            if self.held(name):
                return
            self.complete(name, t, period, dates, d)
            self.units(name, t, period, dates, d)
            self.copied(name, t, period, dates, d)
        if old is not None and not self.held(name):
            self.past(name, t, old)

    def twice(self, name, t, old):
        keys = t.columns("thing", "when")
        if t.shape == "events" or not t.step:
            keys = list(t.rows)
        double = t.rows.duplicated(keys)
        usual = old.rows.duplicated(keys).mean() if old is not None and set(keys) <= set(old.rows) else 0
        if double.mean() <= usual + .002:
            return t
        exact = self.files[name].duplicated()
        if exact.sum() >= .95 * double.sum():
            self.say(name, "put right", "twice", f"{exact.sum():,} lines were in there twice")
            self.files[name] = self.files[name][~exact].reset_index(drop=True)
            again = {x.name: x for x in read(self.files)[0]}.get(name)
            self.tables[name] = again
            return again
        self.say(name, "held", "twice", f"{double.sum():,} lines are in there twice, with different numbers")
        return None

    def who_is_gone(self, name, t, old, on=None):
        """Names that were always there, and now are not."""
        for c in old.columns("thing"):
            if c not in t.rows:
                continue
            was = old.rows[c].dropna().astype(str)
            gone = set(was.unique()) - set(t.rows[c].dropna().astype(str).unique())
            if len(gone) > self.limits["missing"] * was.nunique():
                self.say(name, "held", "not complete", f"{len(gone)} of {was.nunique()} names in “{c}” are not there: {some(gone)}")
                return

    def complete(self, name, t, period, dates, d):
        count = period.value_counts().reindex(dates[dates <= d]).fillna(0).sort_index()
        before = count.iloc[:-1]
        if len(before) < USUAL or count.iloc[-1] >= (1 - self.limits["missing"]) * before.iloc[-USUAL:].median() or count.iloc[-1] >= .97 * before.iloc[-26:].min():
            return
        lines, words = t.rows[period == d], ""
        for c in t.columns("thing"):
            seen = pd.crosstab(t.rows[c], period).reindex(columns=before.index[-USUAL:]).fillna(0)
            always = set(seen.index[(seen > 0).sum(axis=1) >= USUAL - 1])
            gone = always - set(lines[c])
            if always and len(gone) and len(gone) < len(always) and (not words or len(always) < fewest):
                fewest = len(always)
                here = set(seen.index[(seen > 0).any(axis=1)]) - gone
                if lines[c].isin(here).all() and len(gone) >= .5 * (1 - count.iloc[-1] / before.iloc[-USUAL:].median()) * len(always):
                    words = f". {len(gone)} of {len(always)} in “{c}” are not there: {some(gone)}"
        self.say(name, "held", "not complete", f"there are {int(count.iloc[-1]):,} lines for {d:%d %b %Y}, and usually about {int(before.iloc[-USUAL:].median()):,}{words}")

    def units(self, name, t, period, dates, d):
        """Everything at once, or everything of one place, is many times what it always was."""
        before = dates[dates < d][-26:]
        if len(before) < USUAL:
            return
        sides = [None] + [c for c in t.columns("thing") if 2 <= t.rows[c].nunique() <= 60]
        for n in self.numbers(t):
            for side in sides:
                group = pd.Series("everything", t.rows.index) if side is None else t.rows[side].astype(str)
                total = t.rows[n].groupby([group, period]).sum().unstack().reindex(columns=before.append(pd.DatetimeIndex([d])))
                usual = total[before].T.rolling(USUAL, min_periods=USUAL // 2).median().shift(1).T
                was = np.log(total[before].where(total[before] > 0) / usual.where(usual > 0))
                now = np.log(total[d].where(total[d] > 0) / total[before[-USUAL:]].median(axis=1).where(lambda x: x > 0))
                far = np.maximum(np.log(self.limits["jump"]), 1.5 * was.abs().max(axis=1))
                for who in now.index[now.abs() > far]:
                    lines = ((group == who) & (period == d)).sum()
                    if side is not None and (lines < 5 or lines < 10 and abs(now[who]) < far[who] + np.log(2)):             # one thing that sells more is news, and not a mistake in the file
                        continue
                    self.say(name, "held", "units", f"“{n}” is {self.times(now[who])} what it usually is" + ("" if side is None else f", for everything of {who}") + f", on {d:%d %b %Y}")
                    return

    @staticmethod
    def times(log):
        return f"{np.exp(log):.0f} times" if log > 0 else f"{np.exp(-log):.0f} times less than"

    def copied(self, name, t, period, dates, d):
        """The newest numbers are the ones of the date before, for nearly everything."""
        things = t.columns("thing")
        if t.shape == "events" or not t.step or not things or len(dates[dates < d]) < USUAL:
            return
        for n in t.columns("amount", "level"):
            wide = t.rows.assign(period=period).pivot_table(n, "period", things, "sum").sort_index()
            wide = wide[wide.index <= d].iloc[-USUAL - 1:]
            some_ = (wide > 0) & (wide.shift(1) > 0)
            same = ((wide == wide.shift(1)) & some_).sum(axis=1) / some_.sum(axis=1).clip(lower=1)
            if some_.iloc[-1].sum() >= 10 and same.iloc[-1] > .9 and same.iloc[1:-1].median() < .5:
                self.say(name, "held", "copied", f"“{n}” is the same as on the date before for {100 * same.iloc[-1]:.0f}% of the lines")
                return

    def past(self, name, t, old):
        """The numbers of dates that were over long ago."""
        a, b = old, t
        closed = np.sort(self.periods(a).dropna().unique())[:-RECENT]
        if len(closed) < 3:
            return
        first = max(self.periods(a).min(), self.periods(b).min())
        keys = [c for c in a.columns("thing") if c in b.rows]
        for n in [c for c in self.numbers(a) if c in b.rows and c in self.numbers(b)] or [None]:
            sums = []
            for x in (a, b):
                p = self.periods(x)
                on = (p >= first) & (p <= closed[-1])
                values = x.rows.loc[on, n] if n else pd.Series(1., x.rows.index[on])
                sums.append(values.groupby([p[on], *[x.rows.loc[on, k].astype(str) for k in keys]]).sum())
            was, now = sums[0].align(sums[1], fill_value=0)
            size, moved = was.abs().sum(), (now - was).abs()
            if size and moved.sum() / size > self.limits["past"]:
                share = 1 - (moved.groupby(level=0).sum() <= 1e-9 * size).mean()
                self.say(name, "held", "the past", f"the past is not the same as last time: “{n or 'lines'}” moved by {100 * moved.sum() / size:.0f}%, on {100 * share:.0f}% of the dates")
                return

    # Lists

    def list(self, name, t):
        if name not in self.before:
            return
        old, new = (x[name].astype(object).where(x[name].notna(), "").astype(str) for x in (self.good, self.files))
        columns = [c for c in old if c in new]
        key = next((k for n in (1, 2) for k in [columns[:n]] if old.duplicated(k).mean() < .05), None)
        if key is None:
            return
        old, new = old.drop_duplicates(key).set_index(key), new.drop_duplicates(key).set_index(key)
        gone, both = old.index.difference(new.index), old.index.intersection(new.index)
        if len(gone) > max(self.limits["list"] * len(old), 1):
            self.say(name, "held", "lines", f"{len(gone)} of {len(old)} lines are gone, such as {some([' '.join(i) if isinstance(i, tuple) else i for i in gone[:3]])}")
            return
        for c in [c for c in columns if c not in key]:
            other = (old.loc[both, c] != new.loc[both, c]).sum()
            if other > max(self.limits["list"] * len(both), 2):
                self.say(name, "held", "values", f"“{c}” is different on {other} of {len(both)} lines")
                return


# The second gate: what is worked out

def too_far(then, now, labels, explained, limits=None):
    """Groups of which the brains expect far more or less than last time, for the same weeks, while nothing happened that explains it.

    `then` and `now` have one number for each row, and `explained` says for which rows there is news. That is more often a mistake
    than an insight, so it waits. The groups come with how much it moved and their rows, the largest first.
    """
    limits, out = {k: v for k, (v, _) in LIMITS.items()} | (limits or {}), []
    then, now, left = np.asarray(then, float), np.asarray(now, float).copy(), np.asarray(explained, bool).copy()
    ways = {"everything": np.full(len(then), "everything")} | dict(sorted(labels.items(), key=lambda x: len(np.unique(x[1]))))
    for name, group in ways.items():
        for who in np.unique(group):
            mine = group == who
            a, b = then[mine].sum(), now[mine].sum()
            if a < limits["small"] * then.sum() or then[mine & left].sum() > a / 2:
                continue
            if abs(b / max(a, 1e-9) - 1) > limits["expect"]:
                out.append((name, who, b / a - 1, np.flatnonzero(mine)))
                left |= mine                                                                # told once, at the widest group
    return sorted(out, key=lambda x: -then[x[3]].sum())


# The last gate: what the brains may do by themselves

def may(share, sure, undo=True, outside=False, limits=None):
    """Who decides? It depends on how much it is about, how sure the brains are, and whether it can be taken back."""
    limits = {k: v for k, (v, _) in LIMITS.items()} | (limits or {})
    if outside or not undo:
        return "you do it"
    if sure < limits["sure"]:
        return "asks you first"
    return "does it" if share < limits["small"] else "does it and tells you"


# The record

class Log:
    """Every decision on one line: when, who, what, before, after, why, and who has the last word. Each line carries a seal that is made from it and the line above, so a line that is changed or taken out later is noticed."""

    COLUMNS = ["when", "who", "did", "about", "before", "after", "why", "decides", "seal"]

    def __init__(self, file):
        self.file = Path(file)
        self.lines = list(csv.DictReader(self.file.open(encoding="utf-8", newline=""))) if self.file.exists() else []

    @staticmethod
    def seal(line, above):
        return hashlib.sha256("\x1f".join([above, *[str(line[c]) for c in Log.COLUMNS[:-1]]]).encode()).hexdigest()[:16]

    def add(self, who, did, about, before="", after="", why="", decides="does it", when=None):
        line = dict(when=when or f"{datetime.now():%Y-%m-%d %H:%M}", who=who, did=did, about=about, before=before, after=after, why=why, decides=decides)
        line = {k: str(v) for k, v in line.items()}
        line["seal"] = self.seal(line, self.lines[-1]["seal"] if self.lines else "")
        new = not self.file.exists()
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.file.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, self.COLUMNS)
            if new:
                writer.writeheader()
            writer.writerow(line)
        self.lines.append(line)

    def broken(self):
        """The first line that is not what was written at the time, or None if all of them are."""
        above = ""
        for i, line in enumerate(self.lines):
            if line["seal"] != self.seal(line, above):
                return i
            above = line["seal"]
        return None
