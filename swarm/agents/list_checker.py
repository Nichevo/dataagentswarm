"""List checker: finds mistakes in lists, such as a case size that is ten times too large, before anything else leans on them.

Reads   the rows of every file, their text, and the answers of a person
Writes  mistakes, and the lists again with the best guess in place of each mistake
Cares   that one wrong line does not spoil the rest

A list says what an item, a place or a supplier is like: its family, the size of a case, how long a trip takes. People fill these in by hand. Nobody told the
swarm what a column should hold, so it looks for what is true of nearly every line, and then at the few lines where it is not. A number is also held against
real life: nearly everything arrives in multiples of its case, so where it does not, the case is probably wrong. Your files are never changed.
"""
from collections import Counter

import numpy as np
import pandas as pd

from ..tools.cells import SIGNS, names_in, to_numbers
from ..tools.folder import load

NEARLY = .8                                     # what is true of this share of the lines should be true of all of them
FEW = .05                                       # unless there are too many exceptions for all of them to be mistakes
GUESS = .55                                     # a better value is only used if it is at least this sure
SLIPS = {10: .4, 100: .15, 1000: .1, 7: .15, 12: .08, 24: .06, 60: .06}        # a decimal point, days for weeks, dozens for pieces: what goes wrong, and how often
OFF = .1                                        # as a logarithm: two numbers are the same if they are within 10%
LINES = 300_000                                 # of real life that are looked at. The newest ones
ALIKE = .03                                     # share of the names that nearly look like another one. With more, that is no sign of a mistake
LOOKS_LIKE = str.maketrans("oOlI|", "00111")
ASK = 3                                         # questions, at most


def work(run):
    tables, found = [run.table(name) for name in run.names()], []
    for t in [t for t in tables if not t.columns("when", "ahead") and len(t.rows) > 2]:
        found += Checker(run, t, [o for o in tables if o.shape in ("series", "events")]).check()
        run.put(t)
    run.describe(tables)
    found.sort(key=lambda m: -m.pop("part"))
    for m in found:
        m["question"] = f"In {m['file']}, “{m['column']}” of {m['thing']} is {m['value'] or 'empty'}. It should probably be {m['probably']}, because {m['why']}. Is that right?" if m["probably"] else ""
    for m in [m for m in found if m["question"] and m["sure"] < .95][:ASK]:
        run.ask("List checker", m["file"], m["question"])
    run.write("mistakes", pd.DataFrame(found, columns=["file", "thing", "thing_column", "column", "value", "probably", "sure", "why", "used"]))


def nearly(a, b):
    """Is this one slip of the finger away? One letter more, less or different, or two that changed places."""
    if a == b or abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 3:
        return False
    if len(a) != len(b):
        a, b = sorted((a, b), key=len)
        return any(b[:k] + b[k + 1:] == a for k in range(len(b)))
    off = [k for k in range(len(a)) if a[k] != b[k]]
    return len(off) == 1 or len(off) == 2 and off[1] == off[0] + 1 and a[off[0]] == b[off[1]] and a[off[1]] == b[off[0]]


def close_names(names):
    """For each name, the other ones that are one slip of the finger away. Two such names are the same once one letter is taken out of each, so not every pair has to be looked at."""
    short, out = {}, {}
    for n in names:
        plain = str(n).casefold()
        for key in {plain} | {plain[:k] + plain[k + 1:] for k in range(len(plain))}:
            short.setdefault(key, []).append(n)
    for group in short.values():
        for a in group if len(group) > 1 else ():
            out.setdefault(a, {}).update({b: 1 for b in group if nearly(str(a).casefold(), str(b).casefold())})
    return {n: list(out.get(n, ())) for n in names}


def as_number(text):
    """The number that was meant by something like "24 pcs", "1O" or "1,5"."""
    text = str(text).strip()
    for trial in (text.translate(LOOKS_LIKE), text.replace(",", "."), "".join(c for c in text if c.isdigit() or c == ".")):
        try:
            return float(trial)
        except ValueError:
            pass
    return np.nan


def multiple_of(amounts):
    """What are these amounts whole multiples of? The largest number that fits nearly all of them. Nothing if there are too few to say, or if a larger one fits most of them."""
    values, times = np.unique(amounts[amounts > 0], return_counts=True)
    if times.sum() < 6 or len(values) < 3 or (values % 1).any():
        return np.nan
    for c in sorted({d for v in values[np.argsort(-times)][:3].astype(int) for d in range(1, int(v) + 1) if v % d == 0}, reverse=True):
        fits = values % c == 0
        if times[fits].sum() >= .7 * times.sum():
            return float(c) if times[fits].sum() >= .95 * times.sum() and fits.sum() >= 3 else np.nan
    return np.nan


class Checker:
    def __init__(self, run, t, life):
        self.run, self.t, self.life, self.found = run, t, life, []
        things = t.columns("thing")
        known = [c for c in things if any(self.where(o, c) for o in life)]
        alone = [c for c in known if t.rows[c].nunique() >= .9 * len(t.rows)]
        both = [known[:2]] if len(known) > 1 and (~t.rows.duplicated(known[:2])).mean() >= .9 else []
        self.keys = next(iter([[c] for c in alone] + both + [[c] for c in things if t.rows[c].nunique() >= NEARLY * len(t.rows)]), [])

    def where(self, other, column):
        """The column of another file with the same things in it."""
        return next((c for c in other.columns("thing") if self.run.family(other.name, c) == self.run.family(self.t.name, column)), None)

    def check(self):
        for k in self.keys:
            self.names(k)
        self.twice()
        self.words()
        self.labels()
        self.life_of = self.measured()
        for c in [c for c in self.t.columns("fixed") if pd.api.types.is_numeric_dtype(self.t.rows[c])]:
            self.numbers(c)
        self.blanks()
        return self.found

    def say(self, line, column, better, sure, why):
        """Writes a mistake down, and puts the better value in the copy that the swarm works with, unless a person knows better."""
        t, was = self.t, self.t.rows.at[line, column]
        show = lambda v: "" if v is None or v != v else f"{v:g}" if isinstance(v, float) else str(v)
        thing = ", ".join(str(t.rows.at[line, k]) for k in self.keys) or f"line {line + 2}"
        m = dict(file=t.name, thing=thing, thing_column=", ".join(self.keys), column=column, value=show(was), probably=show(better), sure=sure, why=why, used="no", part=self.part(line))
        question = f"In {t.name}, “{column}” of {thing} is {m['value'] or 'empty'}. It should probably be {m['probably']}, because {why}. Is that right?"
        answer = self.run.answer(question)
        if answer in ("no", "n"):
            return
        if answer and answer not in ("yes", "y"):               # the right value
            better, m["probably"], sure = as_number(answer) if isinstance(was, float) else answer, answer, 1.
        m["sure"] = 1. if answer else sure
        if sure >= GUESS or better is None:
            if isinstance(t.rows[column].dtype, pd.CategoricalDtype) and better is not None and better not in t.rows[column].cat.categories:
                t.rows[column] = t.rows[column].cat.add_categories([better])
            t.rows.loc[line, column] = np.nan if better is None else better
            m["used"] = "yes"
        self.found.append(m)

    def part(self, line):
        """The share of everything that happens that is about this thing. The mistakes that matter most come first."""
        if not self.keys:
            return 0.
        out = [0.]
        for o in [o for o in self.life if self.where(o, self.keys[0]) and o.columns("amount")]:
            mine = o.rows[self.where(o, self.keys[0])] == self.t.rows.at[line, self.keys[0]]
            out.append(o.rows.loc[mine, o.columns("amount")[0]].sum() / max(o.rows[o.columns("amount")[0]].sum(), 1e-9))
        return max(out)

    def names(self, k):
        """A name that no other file knows, one slip of the finger away from one that is missing here."""
        there = set().union(*(names_in(o.rows[c]) for o in self.life if (c := self.where(o, k))))
        mine = self.t.rows[k].astype(object)
        lost, strange = there - set(mine), [n for n in mine.dropna().unique() if n not in there]
        for odd in strange if there and len(strange) <= max(FEW * len(mine), 2) else []:
            plain = str(odd).translate(LOOKS_LIKE).lstrip("0")
            close = [n for n in lost if nearly(str(odd), n) or plain == n.translate(LOOKS_LIKE).lstrip("0")]
            for line in mine.index[mine == odd] if len(close) == 1 else []:
                self.say(line, k, close[0], .9, f"no other file knows {odd}, and {close[0]} is not in this list")

    def twice(self):
        """The same thing twice. Only the first line counts, unless another file agrees with a later one."""
        t = self.t
        double = t.rows.duplicated(self.keys) if self.keys else pd.Series(False, t.rows.index)
        if not 0 < double.mean() <= .1:
            return
        for line in double.index[double]:
            first = t.rows.index[(t.rows[self.keys] == t.rows.loc[line, self.keys]).all(axis=1)][0]
            other = [c for c in t.rows if c not in self.keys and str(t.rows.at[line, c]) != str(t.rows.at[first, c])]
            self.found.append(dict(file=t.name, thing=", ".join(str(t.rows.at[line, k]) for k in self.keys), thing_column=", ".join(self.keys), column=other[0] if other else self.keys[0], used="yes", sure=.99,
                                   value=str(t.rows.at[line, other[0]]) if other else "", probably="", part=self.part(line), why="it is in the list twice" + (f", with another “{other[0]}”. The first line is used" if other else "")))
        t.rows = t.rows[~double].reset_index(drop=True)
        if len(self.keys) == 1:
            t.shape = "facts"

    def words(self):
        """Text where all other lines have a number."""
        numbers = [c for c in self.t.columns("fixed") if self.t.rows[c].isna().any()]
        text = load(self.run.folder / "text", self.t.name)[0] if numbers else None
        for c in numbers:
            if c not in text or len(text) != len(self.t.rows):
                continue
            for line in self.t.rows.index[self.t.rows[c].isna()]:
                if (word := str(text[c].astype(object)[line]).strip()) and pd.isna(to_numbers(pd.Series([word]).str.replace(SIGNS, "", regex=True))[0]):
                    meant = as_number(word)
                    self.say(line, c, meant if np.isfinite(meant) else None, .95, f"it says “{word}”, and all other lines have a number")

    def labels(self):
        """Labels that are one slip of the finger away from another one, or that go with something else on all other lines."""
        rows = self.t.rows
        for c in [c for c in self.t.columns("thing") if c not in self.keys and rows[c].nunique() <= len(rows) / 3]:
            count = rows[c].value_counts()
            near, real = close_names([n for n in count.index if count[n]]), [n for n in count.index if count[n] > 2]
            if sum(any(count[o] > 2 for o in near[n]) for n in real) > max(ALIKE * len(real), 2):
                continue                                        # in a list of towns, real names are often nearly the same, so that says nothing
            for odd in [n for n in count.index if 0 < count[n] <= 2]:
                close = [n for n in near[odd] if count[n] >= 3 * count[odd]]
                for line in rows.index[rows[c] == odd] if len(close) == 1 and not any(x.isdigit() for x in str(odd)) else []:
                    if self.elsewhere(line, c, close[0]):
                        continue
                    self.say(line, c, close[0], .9, f"{'no other line says' if count[odd] == 1 else 'only two lines say'} “{odd}”, and {count[close[0]]} lines say “{close[0]}”")
        few = [c for c in self.t.columns("thing") if c not in self.keys and 1 < rows[c].nunique() <= len(rows) / 4]
        for a, c in ((a, c) for a in few for c in few if a != c and rows[a].nunique() >= rows[c].nunique()):
            most = rows.groupby(a, observed=True)[c].agg(lambda x: x.mode().iloc[0] if x.notna().any() else None)
            usual = rows[a].astype(object).map(most)
            wrong = rows[c].notna() & usual.notna() & (rows[c].astype(object) != usual)
            if 0 < wrong.sum() <= max(FEW * len(rows), 2) and wrong.sum() <= .2 * rows[a].nunique():
                again = rows.groupby([a, c], observed=True)[a].transform("size")[wrong] > 2                 # the same slip three times is hardly a slip: there is a town of that name in two states
                for line in again.index[~again] if again.mean() <= 1 / 3 else []:
                    self.say(line, c, usual[line], .85, f"it is that on the other lines with {a} {rows.at[line, a]}")

    def elsewhere(self, line, column, name):
        """Is this line about something else than the lines with that name? Two towns can have nearly the same name, but then they are in different states."""
        like = self.t.rows[self.t.rows[column] == name]
        says = {c: like[c].value_counts(normalize=True) for c in self.t.columns("thing") if c not in (column, *self.keys) and like[c].notna().any()}
        return any(s.iloc[0] >= NEARLY and pd.notna(here := self.t.rows.at[line, c]) and here != s.index[0] for c, s in says.items())

    def blanks(self):
        """A blank in a column that is nearly always filled in. If nothing says what it should be, it stays empty."""
        known = {(m["thing"], m["column"]) for m in self.found}
        for c in [c for c in self.t.rows if c not in self.keys and 0 < self.t.rows[c].isna().mean() <= .1]:
            for line in self.t.rows.index[self.t.rows[c].isna()]:
                if (", ".join(str(self.t.rows.at[line, k]) for k in self.keys), c) not in known:
                    self.say(line, c, None, .9, "on nearly all other lines it is filled in")

    # Numbers against what really happens

    def measured(self):
        """One row for each line of the list, and one column for everything that can be measured of its thing: how much, how low, in which steps, and how long it takes."""
        out = {}
        for o in self.life if self.keys else []:
            mine = [self.where(o, k) for k in self.keys]
            if None in mine or len(set(mine)) < len(mine):
                continue
            rows, when = o.rows.tail(LINES), o.stages() if o.shape == "events" else []
            for a, b in zip(when, when[1:]):
                out[f"the days from “{a}” to “{b}” in {o.name}"] = (rows[b] - rows[a]).dt.days.groupby([rows[c] for c in mine], observed=True).median()
            for c in [c for c in o.columns("amount", "level", "fixed", "ahead") if pd.api.types.is_numeric_dtype(rows[c])]:
                by = rows.groupby(mine, observed=True)[c]
                whole = (rows[c].dropna() % 1 == 0).mean() > .98
                if whole and by.ngroups <= 3000:
                    out[f"what “{c}” in {o.name} is a multiple of"] = by.apply(lambda x: multiple_of(x.dropna().to_numpy()))
                out[f"the usual “{c}” in {o.name}"] = by.mean()
                out[f"the lowest “{c}” in {o.name}"] = rows.groupby(o.columns("thing"), observed=True)[c].min().groupby(level=mine, observed=True).median()
        lines = pd.MultiIndex.from_frame(self.t.rows[self.keys]) if len(self.keys) > 1 else pd.Index(self.t.rows[self.keys[0]].astype(object)) if self.keys else None
        return pd.DataFrame({k: v.reindex(lines).to_numpy(float) for k, v in out.items() if v.notna().sum() >= 5}, self.t.rows.index)

    @staticmethod
    def enough(off):
        """Is this true of nearly all lines? In a short list two mistakes are a large share of it, but then each has to look like a slip of the pen."""
        wrong = off[off.abs() > OFF].abs()
        return len(off) > 0 and (len(wrong) <= (1 - NEARLY) * len(off) or len(wrong) <= 2 and len(off) >= 8 and all(min(abs(w - np.log(s)) for s in SLIPS) < .1 for w in wrong))

    def numbers(self, c):
        value, exact, best = self.t.rows[c].astype(float), [], None
        held = value[value > 0]
        if len(held) < 5:
            return
        most = held.round(9).mode().iloc[0]
        alone = np.log(held / most)                             # how well one number for all lines would do. A rule has to know more than that
        if self.enough(alone):
            exact.append(("what nearly all other lines have", pd.Series(most, value.index), (alone.abs() < OFF).mean()))
        spread = min(np.log(held / one).abs().clip(upper=np.log(2)).mean() for one in (most, held.median()))
        for says, seen in self.life_of.items():
            both = (value > 0) & (seen > 0)
            if both.sum() < max(5, .5 * value.notna().sum()):
                continue
            for fit in (seen, seen * (value / seen)[both].median(), seen + (value - seen)[both].median()):          # the same, so many times as much, or so much more
                off = np.log(value / fit.where(fit > 0))[both].dropna()
                if says.startswith("what"):                     # if all that arrived is a multiple of 36, it is a multiple of 12 as well
                    times = (fit / value)[off.index]
                    off = off.where(~(times.between(1.5, 5.5) & ((times - times.round()).abs() < 1e-6)), 0.)
                if self.enough(off) and (off.abs() > OFF).sum() <= max(FEW * len(off), 2):
                    exact.append((says, fit, (off.abs() < OFF).mean()))
                    break
                near = off.abs().clip(upper=np.log(2)).mean()
                if near < min(NEARLY * spread, .3) and (best is None or near < best[2]):
                    best = says, fit, near
        for line in value.index:
            said = [(round(float(fit[line]), 6), says, right) for says, fit, right in exact if fit[line] > 0]
            if not said or value[line] <= 0:
                continue
            better, votes = Counter(v for v, *_ in said).most_common(1)[0]
            says, right = next((s, r) for v, s, r in said if v == better)
            better = float(round(better)) if (held % 1 == 0).all() else float(f"{better:.3g}")
            if np.isnan(value[line]):
                self.say(line, c, better, .8, f"for {right:.0%} of the lines this is {says}, and here that is {better:g}")
                continue
            times = better / value[line]
            if votes > len(said) / 2 and better > 0 and abs(np.log(times)) > OFF and not (says.startswith("what “") and 1.5 < times < 5.5 and abs(times - round(times)) < 1e-6):
                self.say(line, c, better, .95 if right > .9 else .8, f"for {right:.0%} of the lines this is {says}, and here that is {better:g}")
        if best and not exact:                                  # it only goes along with something, so only a large slip can be seen
            self.slips(c, value, *best[:2])

    def slips(self, c, value, says, fit):
        far = np.log(value.where(value > 0) / fit.where(fit > 0)).dropna()
        far = far - far.median()
        wide = max(1.48 * far.abs().median(), .15)
        usual = far.abs().sort_values().iloc[:max(len(far) - max(2, round(.02 * len(far))), 1)].max()                # nearly all lines are within this
        count = value.value_counts()
        few = set(count.index[count >= 2]) if len(count) <= max(5, len(value) / 5) else set()                        # if there are few to choose from, such as sizes, it is one of those
        for line in far.index[far.abs() > max(5 * wide, np.log(3), 2 * usual)]:
            likely = {}
            for f, often in [(f ** way, often) for f, often in SLIPS.items() for way in (1, -1)]:
                better, off = value[line] / f, abs(far[line] - np.log(f)) / wide
                if off < 6 and not ((value.dropna() % 1 == 0).all() and abs(better - round(better)) > 1e-9):
                    likely[better] = often * np.exp(-min(off ** 2 / 2, 3) + (5 if better in few else 0))
            better = max(likely, key=likely.get, default=None)
            sure = .95 * likely[better] / sum(likely.values()) if likely else 0
            if sure > .5 or abs(far[line]) >= np.log(10):       # no slip of the pen would do this, so it may well be true
                self.say(line, c, better if sure > .5 else None, round(sure, 2) if sure > .5 else .6, f"it is {np.exp(abs(far[line])):.0f} times too {'high' if far[line] > 0 else 'low'} next to {says}")
