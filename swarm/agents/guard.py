"""Guard: puts each new file next to the last good one, before the others use it.

Reads   tables, columns, the rows of every file, and the last good ones in the private folder
Writes  guarded, and the last good files. A file that cannot be trusted is replaced by the last good one
Cares   that no bad file gets in

It does not know what the files are about. It asks what can be asked of any file: is it there, is it new, is it complete, is the past the same, is it in
the same units, and is a list still the list? One bad file can spoil everything that leans on it, so it waits until a person has said that it is fine.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from ..tools.cells import labels, tidy
from ..tools.dates import DAY
from ..tools.tables import Run

MISSING = .1                                    # a file waits if this share of its newest lines or its names is not there
PAST = .02                                      # or if this share of the past is different from last time
JUMP = 3                                        # or if everything in it, or in one place, is this many times as much or as little as usual
LIST = .1                                       # a list waits if this share of its lines is gone, or says something else in one column
LEFT = 4                                        # times the usual time without anything new, before nobody expects something new
RECENT = 4                                      # corrections in the last few weeks are normal
USUAL, YEAR = 8, 56                             # weeks that say what is usual, and weeks in which everything that comes back every year has happened once
NOTHING = -10                                   # so much less than usual, as a logarithm, that there is nothing left


def work(run):
    keep = Path(run.about("keep")) / "last-good"
    new, old, said, held = {n: run.table(n) for n in run.names()}, {}, [], {}
    try:
        if (keep / "tables.csv").exists():
            good = Run(keep)
            old, then = {n: good.table(n) for n in good.names()}, good.today
    except Exception:                           # for instance after a new version of a library
        old = {}
        run.write("notes", [("The files of the last run could not be read again, so the new ones were not put next to them this time.",)], "Guard")
    if old and new and not set(old) & set(new):
        old = {}                                # another folder, or other files altogether. Waiting for the old ones would show a page about files that are gone
        run.write("notes", [("None of the files of the last run are in the folder, so these were taken for a new start.",)], "Guard")
    for name in old:
        try:
            for what in [same_headings(new[name], old[name]), *same_names(new[name], old[name])] if name in new else []:
                said += [(name, what, "put right")] if what else []
            why = compare(new.get(name), old[name], run.today, then) if name in new else "it is not there, and last time it was"
        except Exception:                       # one strange file is no reason not to look at the others
            why = ""
            said.append((name, "it could not be put next to the one of last time", "used all the same"))
        question = f"Something is odd about {name}: {why}. Is that right? Until you say so, the swarm uses the one of last time."
        if why and run.answer(question) not in ("yes", "y", "fine", "ok"):
            held[name] = question
        elif why and name not in new:           # a person says that it is gone for good
            continue
    if any(old[n].columns("when") for n in held if n in new):                   # files with dates belong together, so if one of them looks wrong, they all wait. One that is gone holds nobody up
        held |= {n: "" for n in old if old[n].columns("when") and n not in held}
        run.note("today", f"{then:%Y-%m-%d}")
        new = {n: t for n, t in new.items() if n in old or not t.columns("when")}
    for name, question in held.items():
        new[name] = old[name]
        said.append((name, question or "the new one waits, because it belongs with a file that has to wait", "the last good one is used"))
        if question:
            run.ask("Guard", name, question)
    said += [(name, "", "used") for name in new if name not in held]
    for t in new.values():
        run.put(t)
    run.describe(new.values())
    run.write("guarded", said)
    good = Run(keep)
    keep.mkdir(exist_ok=True)
    for file in (keep / "rows").glob("*"):
        file.unlink()
    for t in new.values():
        good.put(t)
    good.describe(new.values())
    good.note("today", run.about("today"))


def some(names, most=3):
    names = sorted(map(str, names))
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def same_headings(t, old):
    """A column that got another heading is known by what is in it. It gets the old heading back."""
    def alike(a, b):
        a, b = (x.dropna().astype(str).value_counts() for x in (a, b))
        return np.minimum(a, b.reindex(a.index).fillna(0)).sum() / max(a.sum(), b.sum(), 1)
    became = {}
    for c in [c for c in old.rows if c not in t.rows]:
        close = sorted(((alike(old.rows[c], t.rows[x]), x) for x in t.rows if x not in old.rows and x not in became), reverse=True)
        if close and close[0][0] > .8 and (len(close) == 1 or close[0][0] > close[1][0] + .1):
            became[close[0][1]] = c
    t.rows, t.kind = t.rows.rename(columns=became), {became.get(c, c): old.kind[became[c]] if c in became else k for c, k in t.kind.items()}
    return " and ".join(f"what was called “{c}” is now called “{x}”" for x, c in became.items())


def same_names(t, old):
    """The names of stores, items and so on as they were written last time, if only the capitals, the spaces or the zeros in front are others now. What was learned about them holds on."""
    said = []
    for c in [c for c in t.columns("thing") if c in old.columns("thing")]:
        now, was = t.rows[c].cat.categories, {tidy(v): v for v in old.rows[c].cat.categories}
        again = {v: was[tidy(v)] for v in now.difference(old.rows[c].cat.categories) if tidy(v) in was}
        again = {v: name for v, name in again.items() if name not in now}
        if again and len(set(again.values())) == len(again):
            t.rows[c] = labels(t.rows[c].cat.rename_categories(again))
            v = min(again)
            said.append(f"“{v}” in “{c}” is written as “{again[v]}”, as it was last time" + (f", and so are {len(again) - 1} more" if len(again) > 1 else ""))
    return said


def compare(t, old, today, then):
    """What is wrong with the new file, or nothing."""
    lost = [c for c in old.rows if c not in t.rows]
    if lost:
        return f"the column “{lost[0]}” is not there any more"
    numbers = [c for c in old.columns("amount", "level", "fixed", "ahead") if pd.api.types.is_numeric_dtype(old.rows[c])]
    text = [c for c in numbers if not pd.api.types.is_numeric_dtype(t.rows[c])]
    if text:
        return f"“{text[0]}” held numbers, and now it is something else"
    if not old.columns("when") or not t.columns("when"):
        return a_list(t, old)
    if t.shape != old.shape and old.shape == "series":          # lines that are in there twice make it look like another kind of file
        once = t.rows.drop_duplicates(ignore_index=True)
        key = old.columns("when", "thing")
        if once.duplicated(key).any():
            return f"{once.duplicated(key).sum():,} lines are in there twice, with different numbers"
        t.rows, t.shape, t.step, t.kind, t.unsure = once[list(old.rows)], old.shape, old.step, dict(old.kind), set(old.unsure)
    file = Dated(t, old, today, then, [c for c in numbers if c in t.rows])
    checks = [file.too_old] + ([file.who_is_gone] if file.looks_ahead else ([file.complete, file.units, file.copied] if file.new else []) + [file.past])
    return next(filter(None, (check() for check in checks)), "")


def a_list(t, old):
    if not len(old.rows.columns) or not len(old.rows):
        return ""                               # a text with notes
    once = old.rows.drop_duplicates()
    key = next((k for n in (1, 2) for k in [list(once)[:n]] if not once.duplicated(k).any()), list(once))
    text = lambda x: x.rows[list(old.rows)].astype(object).where(x.rows[list(old.rows)].notna(), "").astype(str).drop_duplicates(key).set_index(key)
    was, now = text(old), text(t)
    gone, both = was.index.difference(now.index), was.index.intersection(now.index)
    if len(gone) > max(LIST * len(was), 1):
        return f"{len(gone)} of {len(was)} lines are gone, such as {some([' '.join(i) if isinstance(i, tuple) else i for i in gone[:3]])}"
    for c in was:
        other = (was.loc[both, c] != now.loc[both, c]).sum()
        if other > max(LIST * len(both), 2):
            return f"“{c}” is different on {other} of {len(both)} lines"
    return ""


class Dated:
    """A file with dates, next to the one of last time. Every check returns what is wrong, or nothing."""

    def __init__(self, t, old, today, then, numbers):
        self.t, self.old, self.today, self.then, self.numbers = t, old, today, then, numbers
        self.when, self.regular = old.columns("when")[0], old.shape == "series"
        self.dates, self.were = t.rows[self.when], old.rows[self.when]
        self.newest, self.last = self.dates.max(), self.were.max()
        self.days = max(int(np.clip((today - then).days, 1, 7)), old.step or 0)                        # what is new is looked at in pieces of this many days
        self.looks_ahead = bool(old.columns("ahead")) and self.last > then or self.newest > today + 7 * DAY
        moved = self.newest - self.last if self.regular else today - then
        self.new = int(np.clip(np.ceil(moved.days / self.days), 0, 4)) if moved.days > 0 else 0
        end = self.newest if self.regular else max(self.newest, today)                                 # how many pieces ago each line is. The newest is 0
        month = lambda d: 12 * d.dt.year + d.dt.month
        self.back = (month(self.dates).max() - month(self.dates) if self.regular and old.step >= 25 else (end - self.dates).dt.days // self.days).fillna(-1).astype(int)

    def too_old(self):
        """Is it the file of last time, while the others moved on? Each file has its own rhythm: a plan for the year stays the same for months."""
        gaps = np.diff(np.sort(self.were.dropna().unique())) / np.timedelta64(1, "D")
        usual = max(self.old.step or 0, gaps.max() if len(gaps) else 0)
        if self.newest < self.last - DAY * (0 if self.regular else usual):
            return f"it ends on {self.newest:%d %b %Y}, and the last one went on until {self.last:%d %b %Y}"
        if self.looks_ahead:                                    # a plan that began where the past ended has to begin later now
            late = self.were.min() >= self.then - DAY * (self.old.step or 7) and self.dates.min() == self.were.min() and (self.today - self.then).days >= (self.old.step or 7)
        else:                                                   # how much longer than last time nothing new came, against the longest time that nothing came before
            longer = ((self.today - self.newest) - (self.then - self.last)).days
            late = longer >= .9 * usual if len(gaps) and gaps.min() > .85 * usual else longer > usual
        forgotten = (self.then - self.last).days > LEFT * max(usual, 7)                         # nobody has added anything for a long time, so it is an old copy or something that ended
        return "the other files are new, and this one is still the one of last time" if late and (self.looks_ahead or not forgotten) else ""

    def who_is_gone(self):
        """Names that were always there, and now are not."""
        for c in self.old.columns("thing"):
            was, now = (set(x.rows[c].dropna().astype(str)) for x in (self.old, self.t))
            if len(was - now) > MISSING * len(was):
                return f"{len(was - now)} of {len(was)} names in “{c}” are not there: {some(was - now)}"

    def complete(self):
        """Fewer lines than there ever were, or names that were always there and are gone together."""
        back = self.back
        count = back[back >= 0].value_counts().reindex(range(max(back.max(), 1))).fillna(0)              # without the oldest piece, which may have begun halfway
        before = count[self.new:self.new + YEAR]
        if len(before) < USUAL:
            return ""
        usual = before[:USUAL].median()
        for d in range(self.new):
            few = count[d] < (1 - MISSING) * usual and count[d] < .97 * before.min()
            for c in sorted([c for c in self.t.columns("thing") if self.t.rows[c].nunique() > 1], key=lambda c: self.t.rows[c].nunique()):
                seen = pd.crosstab(self.t.rows[c], back).reindex(columns=before.index, fill_value=0) > 0
                always = seen.index[(~seen).mean(axis=1) < .2]
                gone = always.difference(self.t.rows.loc[back == d, c].dropna().unique())
                chance = np.log(((~seen).sum(axis=1)[gone] + .5) / (len(before) + 1)).sum()             # how likely is it that all of them just had nothing?
                most = (~seen.loc[always]).sum().max()                                                  # and how many of them had nothing in the worst week so far?
                if len(gone) >= max(MISSING * len(always), 1 if few else 2) and len(gone) < len(always) and (few or chance < np.log(.001) and len(gone) > 1.3 * most):
                    return f"{len(gone)} of {len(always)} in “{c}” are not there: {some(gone)}"
            if few:
                return f"there are {int(count[d]):,} new lines, and usually about {int(usual):,}"

    def units(self):
        """Everything at once, or everything of one place, is many times what it always was."""
        pieces, t = range(self.new, self.back.max()), self.t
        for n in self.numbers if len(pieces) >= USUAL else []:
            for side in [None] + [c for c in t.columns("thing") if 2 <= t.rows[c].nunique() <= 60]:
                group = pd.Series("everything", t.rows.index) if side is None else t.rows[side].astype(str)
                mean = t.rows[n].abs().groupby([group, self.back]).mean().unstack().reindex(columns=range(self.new + len(pieces)))
                mean = np.log(mean.clip(lower=1e-9))            # nothing at all is very far away, and if that happened before, it can happen again
                usual = mean.iloc[:, ::-1].T.rolling(USUAL, min_periods=USUAL // 2).median().shift(1).T.iloc[:, ::-1]      # of the pieces before each one
                was = (mean - usual)[pieces]
                known = was.notna().sum(axis=1) >= USUAL
                up, down = (np.maximum(np.log(JUMP), 1.5 * (sign * was).max(axis=1)).where(known) for sign in (1, -1))
                for d in range(self.new):
                    now = mean[d] - mean[pieces[:USUAL]].median(axis=1)
                    for who in now.index[(now > up) | (-now > down)]:
                        lines, far = ((group == who) & (self.back == d)).sum(), up[who] if now[who] > 0 else down[who]
                        if side is not None and (lines < 5 or lines < 10 and abs(now[who]) < far + np.log(2) or lines < 20 and now[who] < NOTHING):
                            continue                            # one thing that sells more, or stops, is news, and not a mistake in the file
                        much = "nothing" if now[who] < NOTHING else f"{np.exp(abs(now[who])):.0f} times {'' if now[who] > 0 else 'less than '}what it usually is"
                        return f"“{n}” is {much}" + ("" if side is None else f", for everything of {who}")

    def copied(self):
        """The newest numbers are the ones of the time before, one by one. How likely is that, going by how often a number stays the same?"""
        if not self.regular:
            return ""
        things, at = [self.t.rows[c].astype(str) for c in self.t.columns("thing")], pd.factorize(self.dates, sort=True)[0]
        for n in self.t.columns("amount", "level"):
            x = pd.Series(self.t.rows[n].to_numpy(float), pd.MultiIndex.from_arrays([at, *things]))
            for d in range(self.new):
                step = len(np.unique(at[self.back == d]))
                earlier = x[~x.index.duplicated()].reindex(pd.MultiIndex.from_arrays([at - step, *things])).to_numpy()
                both, same = (x.to_numpy() != 0) & (earlier != 0) & np.isfinite(x.to_numpy() + earlier), x.to_numpy() == earlier
                here, there = both & (self.back == d).to_numpy(), both & (self.back >= self.new).to_numpy()
                often = ((same & there).sum() + 1) / (there.sum() + 2)
                if here.sum() >= 3 and (same & here).sum() > .9 * here.sum() and here.sum() * np.log(often) < np.log(1e-4):
                    return f"“{n}” is the same as the time before on {100 * (same & here).sum() / here.sum():.0f}% of the new lines"

    def past(self):
        """The numbers of dates that were over long ago."""
        week = lambda d: d if self.regular else d - pd.to_timedelta(d.dt.dayofweek, "D")                # what can start on any day is put together by week
        now_, was_ = week(self.dates), week(self.were)
        first, last = max(now_.min(), was_.min()), was_.max() - RECENT * max(self.old.step or 0, 7) * DAY
        keys = [c for c in self.old.columns("thing") if c in self.t.rows]
        for n in [None] + self.numbers if first < last else []:
            sums = []
            for x, dates in ((self.old, was_), (self.t, now_)):
                on = (dates >= first) & (dates <= last)
                values = x.rows.loc[on, n] if n else pd.Series(1., x.rows.index[on])
                sums.append(values.groupby([dates[on].rename("date"), *[x.rows.loc[on, k].astype(str) for k in keys]]).sum())
            was, now = sums[0].align(sums[1], fill_value=0)
            size, moved = was.abs().sum(), (now - was).abs()
            if size and moved.sum() / size > PAST:
                return "the past is not the same as last time: " + (f"“{n}” moved by {100 * moved.sum() / size:.0f}%" if n else f"{100 * moved.sum() / size:.0f}% of the lines are other ones")
            for k in [k for k in keys if n and self.t.rows[k].nunique() <= 60]:                         # or only that of one thing or place, all of the time. A new name on a few lines is no reason to wait
                part = (moved.groupby(level=k).sum() / was.abs().groupby(level=k).sum().replace(0, np.nan)).dropna()
                for who in part.index[part > 5 * PAST]:
                    if (moved.xs(who, level=k).groupby(level=0).sum() > 1e-9 * size).mean() > .5:
                        return f"the past of {who} is not the same as last time: “{n}” moved by {100 * part[who]:.0f}%"
