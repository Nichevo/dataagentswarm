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
USUAL, YEAR = 8, 56                                     # weeks that say what is usual, and weeks in which everything that comes back every year has happened once


NOTHING = -10                                           # so much less than usual, as a logarithm, that there is nothing left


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
        (tables, self.today), (before, self.then) = read(self.files), read(self.good) if self.good else ([], None)
        self.tables, self.before = {t.name: t for t in tables}, {t.name: t for t in before}
        self.known = {name for name, raw in self.files.items() if fingerprint(raw) in accepted}
        self.days = int(np.clip((self.today - self.then).days, 1, 7)) if self.good else 7                  # what is new is looked at in pieces of this many days
        self.names_of_columns()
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

    def looking_ahead(self, t):
        return bool(t.columns("ahead")) or self.newest(t) > self.today + pd.Timedelta(days=max(t.step or 0, 7))

    @staticmethod
    def regular(t):
        return t.shape != "events" and bool(t.step)

    def back(self, t):
        """How many pieces of time ago each line is: 0 for the newest week, 1 for the week before that. A piece is a month if the file goes by month."""
        dates = t.rows[self.when(t)]
        if self.regular(t) and t.step >= 25:
            months = 12 * dates.dt.year + dates.dt.month
            return (months.max() - months).fillna(-1).astype(int)
        last = dates.max() if self.regular(t) else max(dates.max(), self.today)
        return ((last - dates).dt.days // max(self.days, t.step or 0)).fillna(-1).astype(int)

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
        old = self.before.get(name)
        if old is not None and not self.when(old):
            return
        for c in self.numbers(old) if old is not None else []:
            if c in t.rows and c not in self.numbers(t):
                self.say(name, "held", "text", f"“{c}” held numbers, and now it is text")
                return
        if old is not None and self.too_old(name, t, old):
            return
        t = self.twice(name, t, old)
        if t is None:
            return
        if self.looking_ahead(t):
            if old is not None:
                self.who_is_gone(name, t, old)
            return
        back = self.back(t)
        new = 1
        if old is not None:
            moved = self.newest(t) - self.newest(old) if self.regular(t) else self.today - self.then
            new = int(np.clip(np.ceil(moved.days / max(self.days, t.step or 0)), 0, 4))
        for check in (self.complete, self.units, self.copied) if new else ():
            if not self.held(name):
                check(name, t, back, new)
        if old is not None and not self.held(name):
            self.past(name, t, old)

    def too_old(self, name, t, old):
        """Is it the file of last time, while the others moved on? Each file has its own rhythm: a plan for the year stays the same for months."""
        dates = np.sort(old.rows[self.when(old)].dropna().unique())
        gaps = np.diff(dates) / np.timedelta64(1, "D")
        usual = max(t.step or 0, gaps.max() if len(gaps) else 0)
        if self.newest(t) < self.newest(old) - pd.Timedelta(days=0 if self.regular(t) else usual):
            self.say(name, "held", "old", f"it ends on {self.newest(t):%d %b %Y}, and the last one went on until {self.newest(old):%d %b %Y}")
            return True
        if self.looking_ahead(old):                             # a plan that began where the past ended has to begin later now
            begins, began = (x.rows[self.when(x)].min() for x in (t, old))
            late = began >= self.then - pd.Timedelta(days=old.step or 7) and begins == began and (self.today - self.then).days >= (old.step or 7)
        else:                                                   # how much longer than last time nothing new came, against the longest time that nothing came before
            longer = ((self.today - self.newest(t)) - (self.then - self.newest(old))).days
            late = longer >= .9 * usual if len(gaps) and gaps.min() > .85 * usual else longer > usual
        if late:
            self.say(name, "held", "old", "the other files are new, and this one is still the one of last time")
        return late

    def twice(self, name, t, old):
        """Lines that are in there twice. If the same thing really can happen twice on one day, only a day that is there twice as a whole is a mistake."""
        raw = self.files[name]
        keys = t.columns("thing", "when") if self.regular(t) else list(t.rows)
        usual = old.rows.duplicated(keys).mean() if old is not None and set(keys) <= set(old.rows) else 0
        double = t.rows.duplicated(keys)
        if double.mean() <= usual + .002 and not (double & (self.back(t) == 0)).sum() > max(.1 * (self.back(t) == 0).sum(), 2):
            return t
        line = pd.Series(pd.factorize(pd.MultiIndex.from_frame(raw.astype(str)))[0], raw.index)
        times, nth = line.map(line.value_counts()), line.groupby(line).cumcount()
        if self.regular(t):
            extra = nth > 0
        elif len(raw) == len(t.rows):
            whole = (times % 2 == 0).groupby(t.rows[self.when(t)].dt.normalize().to_numpy()).transform("all")
            extra = whole & (nth >= times / 2)
        else:
            extra = nth < 0
        if extra.sum() >= max(.9 * (double.sum() - usual * len(t.rows)), 1 if self.regular(t) else 3):
            self.say(name, "put right", "twice", f"{extra.sum():,} lines were in there twice" if extra.sum() > 1 else "one line was in there twice")
            self.files[name] = raw[~extra].reset_index(drop=True)
            self.tables[name] = {x.name: x for x in read(self.files)[0]}.get(name)
            return self.tables[name]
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

    def complete(self, name, t, back, new):
        """Fewer lines than there ever were, or names that were always there and are gone together."""
        count = back[back >= 0].value_counts().reindex(range(max(back.max(), 1))).fillna(0)                  # without the oldest piece, which may have begun halfway
        before = count[new:new + YEAR]
        if len(before) < USUAL:
            return
        usual, side = before[:USUAL].median(), [c for c in t.columns("thing") if t.rows[c].nunique() >= 2]
        for d in range(new):
            few, words = count[d] < (1 - self.limits["missing"]) * usual and count[d] < .97 * before.min(), ""
            for c in sorted(side, key=lambda c: t.rows[c].nunique()):
                seen = pd.crosstab(t.rows[c], back).reindex(columns=before.index, fill_value=0) > 0
                absent = (~seen).mean(axis=1)
                always = seen.index[absent < .2]
                gone = always.difference(t.rows.loc[back == d, c].dropna().unique())
                chance = np.log(((~seen).sum(axis=1)[gone] + .5) / (len(before) + 1)).sum()                 # how likely is it that all of them just had nothing?
                most = (~seen.loc[always]).sum().max()                                                      # and how many of them had nothing in the worst week so far?
                if len(gone) >= max(self.limits["missing"] * len(always), 1 if few else 2) and len(gone) < len(always) and (few or chance < np.log(.001) and len(gone) > 1.3 * most):
                    words = f"{len(gone)} of {len(always)} in “{c}” are not there: {some(gone)}"
                    break
            if few or words:
                date = t.rows.loc[back == d, self.when(t)].max()
                lines = f"there are {int(count[d]):,} lines for the {'month' if self.regular(t) and t.step >= 25 else 'days'} up to {date:%d %b %Y}, and usually about {int(usual):,}" if few and pd.notna(date) else "there is nothing new" if few else ""
                self.say(name, "held", "not complete", ". ".join(x for x in (lines, words) if x))
                return

    def units(self, name, t, back, new):
        """Everything at once, or everything of one place, is many times what it always was."""
        pieces = range(new, back.max())
        if len(pieces) < USUAL:
            return
        for n in self.numbers(t):
            for side in [None] + [c for c in t.columns("thing") if 2 <= t.rows[c].nunique() <= 60]:
                group = pd.Series("everything", t.rows.index) if side is None else t.rows[side].astype(str)
                mean = t.rows[n].abs().groupby([group, back]).mean().unstack().reindex(columns=range(new + len(pieces)))
                mean = np.log(mean.clip(lower=1e-9))                                                    # nothing at all is very far away, and if that happened before, it can happen again
                usual = mean.iloc[:, ::-1].T.rolling(USUAL, min_periods=USUAL // 2).median().shift(1).T.iloc[:, ::-1]                      # of the pieces before each one
                was = (mean - usual)[pieces]
                known = was.notna().sum(axis=1) >= USUAL
                up, down = (np.maximum(np.log(self.limits["jump"]), 1.5 * (sign * was).max(axis=1)).where(known) for sign in (1, -1))
                for d in range(new):
                    now = mean[d] - mean[pieces[:USUAL]].median(axis=1)
                    for who in now.index[(now > up) | (-now > down)]:
                        lines, far = ((group == who) & (back == d)).sum(), up[who] if now[who] > 0 else down[who]
                        if side is not None and (lines < 5 or lines < 10 and abs(now[who]) < far + np.log(2) or lines < 20 and now[who] < NOTHING):             # one thing that sells more, or stops, is news, and not a mistake in the file
                            continue
                        self.say(name, "held", "units", f"“{n}” is {'nothing' if now[who] < NOTHING else self.times(now[who]) + ' what it usually is'}" + ("" if side is None else f", for everything of {who}") + f", in the days up to {t.rows.loc[back == d, self.when(t)].max():%d %b %Y}")
                        return

    @staticmethod
    def times(log):
        return f"{np.exp(log):.0f} times" if log > 0 else f"{np.exp(-log):.0f} times less than"

    def copied(self, name, t, back, new):
        """The newest numbers are the ones of the time before, one by one. How likely is that, going by how often a number stays the same?"""
        if not self.regular(t):
            return
        things, at = t.columns("thing"), pd.factorize(t.rows[self.when(t)], sort=True)[0]
        for n in t.columns("amount", "level"):
            x = pd.Series(t.rows[n].to_numpy(float), pd.MultiIndex.from_arrays([at, *[t.rows[c].astype(str) for c in things]]))
            for d in range(new):
                step = len(np.unique(at[back == d]))
                earlier = x[~x.index.duplicated()].reindex(pd.MultiIndex.from_arrays([at - step, *[t.rows[c].astype(str) for c in things]])).to_numpy()
                both, same = (x.to_numpy() != 0) & (earlier != 0) & np.isfinite(x.to_numpy() + earlier), x.to_numpy() == earlier
                here, there = both & (back == d).to_numpy(), both & (back >= new).to_numpy()
                often = ((same & there).sum() + 1) / (there.sum() + 2)
                if here.sum() >= 3 and (same & here).sum() > .9 * here.sum() and here.sum() * np.log(often) < np.log(1e-4):
                    self.say(name, "held", "copied", f"“{n}” is the same as the time before on {100 * (same & here).sum() / here.sum():.0f}% of the new lines")
                    return

    def past(self, name, t, old):
        """The numbers of dates that were over long ago."""
        def periods(x):                                         # what can start on any day is put together by week
            dates = x.rows[self.when(x)].dt.normalize()
            return dates if self.regular(old) else dates - pd.to_timedelta(dates.dt.dayofweek, "D")
        first, last = max(periods(old).min(), periods(t).min()), periods(old).max() - pd.Timedelta(days=RECENT * max(old.step or 0, 7))
        if not first < last:
            return
        keys = [c for c in old.columns("thing") if c in t.rows]
        for n in [None] + [c for c in self.numbers(old) if c in t.rows and c in self.numbers(t)]:
            sums = []
            for x in (old, t):
                p = periods(x)
                on = (p >= first) & (p <= last)
                values = x.rows.loc[on, n] if n else pd.Series(1., x.rows.index[on])
                sums.append(values.groupby([p[on], *[x.rows.loc[on, k].astype(str) for k in keys]]).sum())
            was, now = sums[0].align(sums[1], fill_value=0)
            size, moved = was.abs().sum(), (now - was).abs()
            dates = lambda x: 100 * (x.groupby(level=0).sum() > 1e-9 * size).mean()
            if size and moved.sum() / size > self.limits["past"]:
                what = f"“{n}” moved by {100 * moved.sum() / size:.0f}%" if n else f"{100 * moved.sum() / size:.0f}% of the lines are other ones"
                self.say(name, "held", "the past", f"the past is not the same as last time: {what}, on {dates(moved):.0f}% of the dates")
                return
            for k in [k for k in keys if n and t.rows[k].nunique() <= 60]:              # or only that of one thing or place, all of the time
                part = moved.groupby(level=k).sum() / was.abs().groupby(level=k).sum().clip(lower=1e-9)
                for who in part.index[part > 5 * self.limits["past"]]:
                    if dates(moved.xs(who, level=k)) > 50:
                        self.say(name, "held", "the past", f"the past of {who} is not the same as last time: “{n}” moved by {100 * part[who]:.0f}%")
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
