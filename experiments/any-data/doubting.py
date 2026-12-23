"""Looks for mistakes in the lists that everything else leans on, before anything else uses them.

A list says what an item, a place or a supplier is like: its family, the size of a case, how long a trip takes. People fill
these in by hand, and one wrong line can spoil a whole analysis. The brains do not know what a column should hold. So they
look for what is true of nearly every line, and then at the few lines where it is not:

    names         a name that is spelled in another way, something that is in the list twice, or not at all
    the list      text where a number should be, a blank, or a label that goes with another one on all other lines
    real life     a number that says the same as the other files for nearly everything, such as what shipments are multiples
                  of, but not for this one. Or something that does not move like its own group, but just like another

Your files are never changed. The brains work with a copy. A mistake is put right in it if what really happened says what the
value should be. If nothing says so, the value is left out, so that nothing leans on it. All of them go in one table, with the reason.
"""
from collections import Counter
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

from reading import SIGNS, dated_headings, read, read_dates, stages

NEARLY = .8                                             # what is true of this share of the lines should be true of all of them
SLIPS = (10, 100, 1000, 7, 12, 24, 60)                  # a decimal point, days for weeks, dozens for pieces, and so on
WHOLE_COLUMN = .3                                       # if more of a column is wrong than this, it is not a few mistakes but the wrong column
LOOKS_LIKE = str.maketrans("oOlI|", "00111")


def plain(name):
    """A name without what people do not see: capitals, spaces, dots, zeros in front, and an O for a 0."""
    text = "".join(c for c in str(name).casefold() if c.isalnum())
    return text.translate(LOOKS_LIKE).lstrip("0") if any(c.isdigit() for c in text) else text


def nearly(a, b):
    """Is this one slip of the finger away? One letter more, less or different, or two that changed places."""
    if a == b or abs(len(a) - len(b)) > 1 or min(len(a), len(b)) < 3:
        return False
    if len(a) == len(b):
        off = [k for k in range(len(a)) if a[k] != b[k]]
        return len(off) == 1 or len(off) == 2 and off[1] == off[0] + 1 and a[off[0]] == b[off[1]] and a[off[1]] == b[off[0]]
    return sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) == min(len(a), len(b))


def as_number(text):
    """The number that was meant by something like "24 pcs", "1O" or "1,5"."""
    text = str(text).strip()
    for trial in (text.translate(LOOKS_LIKE), text.replace(",", "."), "".join(c for c in text if c.isdigit() or c == ".")):
        try:
            return float(trial)
        except ValueError:
            pass
    return np.nan


def typed(column):
    """What a column of a list holds, even if a few cells do not fit: "number" or "label", and its values."""
    text = column.astype(object).where(column.notna()).map(lambda v: str(v).strip() if v is not None and v == v else None)
    text = text.where(text != "")
    numbers = pd.to_numeric(text.str.replace(SIGNS, "", regex=True), errors="coerce")
    return ("number", numbers, text) if numbers.notna().sum() >= NEARLY * max(text.notna().sum(), 1) else ("label", text, text)


def step_of(amounts, share=.95):
    """What are these amounts whole multiples of? The largest number that fits nearly all of them, or nothing if there are too few to say."""
    values, times = np.unique(amounts[amounts > 0], return_counts=True)
    if times.sum() < 6 or len(values) < 3 or (values % 1).any():
        return np.nan
    for c in sorted({d for v in values[np.argsort(-times)][:3].astype(int) for d in range(1, int(v) + 1) if v % d == 0}, reverse=True):
        fits = values % c == 0
        if times[fits].sum() >= share * times.sum() and fits.sum() >= 3:
            return float(c)
    return np.nan


# What really happens

class Life:
    """Everything that the files with dates say about each thing: how much, how low, in which steps, and how long it takes."""

    def __init__(self, files):
        self.tables, self.today = read(files)
        self.names, self.found = Counter(), {}
        for t in self.tables:
            for c in t.columns("thing"):
                self.names.update(t.rows[c].value_counts().to_dict())

    def matches(self, names):
        """The columns in the other files that hold these things."""
        names = {plain(n) for n in names}
        return {t.name: next((c for c in t.columns("thing") if len(names & {plain(x) for x in t.rows[c].unique()}) >= .6 * min(len(names), t.rows[c].nunique())), None) for t in self.tables}

    def measures(self, keys):
        """One row for each thing or pair of things in the list, and one column for everything that can be measured of it. `keys` says which column of each table holds which key."""
        out = {}
        for t in self.tables:
            mine = [k[t.name] for k in keys]
            if None in mine or len(set(mine)) < len(mine):
                continue
            others = [c for c in t.columns("thing") if c not in mine]
            when, rows = stages(t), t.rows
            numbers = t.columns("amount", "level", "fixed", "ahead")
            numbers = [c for c in numbers if pd.api.types.is_numeric_dtype(rows[c])]
            finest = rows.groupby(mine + others, sort=False)
            for a, b in zip(when, when[1:]):
                days = ((rows[b] - rows[a]).dt.days).groupby([rows[c] for c in mine]).median()
                out[f"the days from “{a}” to “{b}” in {t.name}"] = days
            for c in numbers:
                name = f"“{c}” in {t.name}"
                per = finest[c]
                split = per.agg(["mean", "min"])
                split["step"] = per.apply(lambda x: step_of(x.dropna().to_numpy())) if (rows[c].dropna() % 1 == 0).mean() > .98 else np.nan
                by = list(range(len(mine)))
                pick = lambda x: x.mode().iloc[0] if x.notna().any() else np.nan
                out[f"what {name} is a multiple of"] = split["step"].groupby(level=by).agg(pick) if others else split["step"]
                out[f"the usual {name}"] = split["mean"].groupby(level=by).sum() if others else split["mean"]
                out[f"the lowest {name}"] = split["min"].groupby(level=by).median() if others else split["min"]
                if others and len(mine) == 1:                   # one place may do things in its own way
                    for place, part in split["step"].groupby(level=by[-1] + 1) if len(others) == 1 and rows[others[0]].nunique() <= 30 else []:
                        out[f"what {name} is a multiple of at {place}"] = part.droplevel(by[-1] + 1)
        table = pd.DataFrame({k: v for k, v in out.items() if v.notna().sum() >= 3})
        table.index = table.index.map(lambda i: tuple(map(str, i)) if isinstance(i, tuple) else (str(i),))
        return table

    def patterns(self, key):
        """How each thing moves over time, compared with its own average, for every number that is written down again and again."""
        out = {}
        for t in self.tables:
            c = key[t.name]
            if c is None or t.shape != "series":
                continue
            when = t.columns("when")[0]
            for n in t.columns("amount", "level"):
                wide = t.rows.pivot_table(n, when, c, "sum").sort_index()
                block = max(len(wide) // 26, 1)                 # single weeks are too noisy to tell groups apart
                wide = wide.groupby(np.arange(len(wide)) // block).mean()
                level = wide.mean()
                out[f"“{n}” in {t.name}"] = (wide / level.where(level > 0)).dropna(axis=1).T
        return out


# The checks

class Doubter:
    def __init__(self, files):
        self.files = {name: raw.reset_index(drop=True).copy() for name, raw in files.items()}
        dated = lambda raw: dated_headings(raw) is not None or any(read_dates(typed(raw[c])[2].dropna().drop_duplicates().head(200), share=.9) is not None for c in raw)
        self.lists = [name for name, raw in self.files.items() if len(raw) > 2 and not dated(raw)]
        self.life = Life({name: raw for name, raw in self.files.items() if name not in self.lists})
        self.doubts = []
        self.kind, self.values, self.text = {}, {}, {}
        for name in self.lists:
            self.look_again(name)
        for name in self.lists:
            self.check(name)

    def look_again(self, name):
        for c in self.files[name]:
            self.kind[name, c], self.values[name, c], self.text[name, c] = typed(self.files[name][c])

    def say(self, file, line, column, value, better, sure, kind, why):
        about = ", ".join(str(self.files[file].loc[line, c]) for c in self.keys) if line is not None and self.keys else ""
        self.doubts.append(dict(file=file, line=line, about=about, column=column, value=value, better=better, sure=sure, kind=kind, why=why))

    def put(self, file, line, column, value):
        """Changes the working copy. The file itself stays as it is."""
        if self.files[file][column].dtype != object:
            self.files[file][column] = self.files[file][column].astype(object)
        self.files[file].loc[line, column] = value

    def check(self, name):
        raw = self.files[name]
        texts = {c: self.text[name, c] for c in raw}
        matches = {c: self.life.matches(texts[c].dropna().unique()) for c in raw if texts[c].nunique() >= 3}
        self.keys = [c for c, m in matches.items() if any(m.values()) and texts[c].map(plain).nunique() >= 3 and self.is_name(name, c)]
        if not self.keys:                                       # nothing else knows these things, so the lines are named by the column that is new on each
            new = [c for c in raw if self.kind[name, c] == "label" and texts[c].nunique() >= NEARLY * len(raw)]
            self.keys = new[:1]
        elif len(self.keys) > 1 and texts[self.keys[0]].map(plain).nunique() >= .9 * len(raw):
            self.keys = self.keys[:1]
        self.matches = {k: matches.get(k, {}) for k in self.keys}
        self.names(name)
        self.numbers_with_text(name)
        self.doubles(name)
        self.missing(name)
        self.look_again(name)
        self.against_life(name)
        self.look_again(name)
        self.against_each_other(name)
        self.look_again(name)
        self.against_group(name)
        self.look_again(name)
        self.blanks(name)

    def is_name(self, name, c):
        """Codes and labels are names. A number with a few different values, such as a size, may only look like one."""
        if self.kind[name, c] == "label":
            return True
        values = self.values[name, c].dropna()
        return (values % 1 == 0).all() and values.nunique() >= min(NEARLY * len(values), 30) or (values % 1 == 0).all() and values.nunique() >= 20

    def names(self, name):
        """Names that are nearly the same as one that is known."""
        raw = self.files[name]
        for c in [c for c in raw if self.kind[name, c] == "label" or c in self.keys]:
            text, key = self.text[name, c], c in self.keys
            count = text.value_counts()
            if key and any(self.matches[c].values()):
                known = {n: self.life.names[n] for t, m in self.matches[c].items() if m for n in next(x for x in self.life.tables if x.name == t).rows[m].dropna().astype(str).unique()}
            elif key or count.size > len(raw) / 3:
                continue
            else:
                known = {n: k for n, k in count.items() if k >= 3}
            same = {plain(n): n for n in known}
            unseen = [n for n in known if n not in count.index]
            for odd in [n for n in count.index if n not in known]:
                lines, better, sure, why = text.index[text == odd], None, 0, None
                close = [n for n in (unseen if key else known) if nearly(plain(odd), plain(n))]
                if plain(odd) in same and plain(odd):
                    better, sure, why = same[plain(odd)], .99, f"“{odd}” is “{same[plain(odd)]}”, written in another way"
                elif len(close) == 1 and (key or not any(x.isdigit() for x in odd)):
                    better, sure = close[0], .9
                    why = f"no other file knows {odd}, and {better} is not in this list" if key else f"no other line says “{odd}”, and {count[better]} lines say “{better}”"
                elif not key and count[odd] == 1 and len(known) >= 2:
                    sure, why = .6, f"no other line says “{odd}”"
                if why:
                    for line in lines:
                        self.say(name, line, c, odd, better, sure, "name", why)
                        self.put(name, line, c, better)
        self.look_again(name)

    def numbers_with_text(self, name):
        for c in [c for c in self.files[name] if self.kind[name, c] == "number" and c not in self.keys]:
            odd = self.text[name, c].notna() & self.values[name, c].isna()
            for line in odd.index[odd]:
                meant = as_number(self.text[name, c][line])
                known = np.isfinite(meant)
                self.say(name, line, c, self.text[name, c][line], meant if known else None, .8 if known else .9, "text", "there is text where all other lines have a number")
                self.put(name, line, c, meant if known else None)
        self.look_again(name)

    def doubles(self, name):
        """The same thing twice. Only the line that agrees best with real life stays."""
        raw = self.files[name]
        if not self.keys:
            return
        same = raw[self.keys].map(str)
        twice = same.duplicated(keep=False) & raw[self.keys].notna().all(axis=1)
        if twice.mean() > .5:                                   # then these columns do not name the lines
            return
        for _, lines in raw[twice].groupby([same[k][twice] for k in self.keys], sort=False).groups.items():
            rest = [c for c in raw if c not in self.keys]
            off = pd.Series(0., lines)
            for c in rest:
                if raw.loc[lines, c].map(str).nunique() > 1:
                    expected, _ = self.expected(name, c, lines[0], leave=lines)
                    off += np.array([0 if expected is None else float(not self.agrees(v, expected)) for v in raw.loc[lines, c]])
            keep = off.idxmin()
            for line in lines.drop(keep):
                other = [c for c in rest if str(raw.loc[line, c]) != str(raw.loc[keep, c])]
                self.say(name, line, self.keys[0], raw.loc[line, self.keys[0]], None, .99, "twice", "it is in the list twice" + (f", with another “{other[0]}”" if other else ""))
            self.files[name] = raw = self.files[name].drop(index=lines.drop(keep))
        self.look_again(name)

    def missing(self, name):
        """Things that the other files know, but the list does not."""
        if len(self.keys) != 1 or not any(self.matches[self.keys[0]].values()):
            return
        key = self.keys[0]
        known = Counter()
        for t in self.life.tables:
            c = self.matches[key][t.name]
            if c:
                known.update(set(t.rows[c].dropna().astype(str)))
        some = [n for n, k in known.items() if k >= max(known.values()) / 2]
        gone = [n for n in some if n not in set(self.text[name, key].dropna())]
        if len(gone) > len(some) / 5:                           # this list is only about some of them
            return
        for n in gone:
            line = int(max(self.files[name].index)) + 1
            self.files[name].loc[line] = {c: n if c == key else None for c in self.files[name]}
            self.say(name, line, key, None, n, .95, "missing", "the other files know it, but it is not in the list")
        self.look_again(name)

    # Numbers against what really happens

    def life_of(self, name):
        """What can be measured for each line of a list."""
        if not self.keys or not all(any(self.matches[k].values()) for k in self.keys):
            return pd.DataFrame(index=self.files[name].index)
        if (tag := (name, *self.keys)) not in self.life.found:
            self.life.found[tag] = self.life.measures([self.matches[k] for k in self.keys])
        found = self.life.found[tag]
        lines = [tuple(self.text[name, k].reindex(self.files[name].index).fillna("").astype(str)[i] for k in self.keys) for i in self.files[name].index]
        return found.reindex(lines).set_axis(self.files[name].index)

    def fits(self, value, measured):
        """The value that would fit what was measured, for each line, and how far off that is for most of them. It may be the same number, a fixed ratio to it, or a fixed difference."""
        both = (value > 0) & (measured > 0)
        if both.sum() < max(5, .5 * value.notna().sum()):
            return None
        best = None
        for fit in (measured, measured * (value / measured)[both].median(), measured + (value - measured)[both].median()):
            off = (np.log(value / fit.where(fit > 0)))[both].abs()
            exact = (off < .1).mean()
            if best is None or exact > best[1] + .02:
                best = fit, exact, 1.48 * off.median()
        return best

    def best_fit(self, name, c, skip=()):
        """What says the same as this column for nearly every line? Returns its name, what it would make of each line, and how close it is."""
        value = self.values[name, c].drop(index=list(skip), errors="ignore").astype(float)
        exact, loose = None, None
        for says, measured in self.life_of(name).items():
            found = self.fits(value.reindex(self.files[name].index), measured.astype(float))
            if found and found[1] >= NEARLY and (exact is None or found[1] > exact[2]):
                exact = says, found[0], found[1], 0
            if found and (loose is None or found[2] < loose[3]):
                loose = says, found[0], found[1], found[2]
        return exact or loose

    def expected(self, name, c, line, leave=()):
        """What this cell should hold, going by real life. None if nothing says so clearly."""
        if self.kind[name, c] == "number":
            fit = self.best_fit(name, c, skip=leave)
            if fit and fit[2] >= NEARLY and np.isfinite(fit[1].get(line, np.nan)):
                return self.tidy(name, c, fit[1][line]), fit[0]
        elif len(self.keys) == 1 and c not in self.keys:
            group = self.moves_like(name, c, skip=leave)
            if group is not None and line in group.index:
                order = group.loc[line].sort_values(ascending=False)
                if len(order) > 1 and order.iloc[0] - order.iloc[1] > 6:
                    return order.index[0], "how it moves"
        return None, None

    @staticmethod
    def agrees(value, expected):
        try:
            return abs(np.log(float(value) / float(expected))) < .1
        except (TypeError, ValueError, ZeroDivisionError):
            return str(value) == str(expected)

    def tidy(self, name, c, x):
        """The nearest number that this column could hold: one that is already in it, or else a round one."""
        values = self.values[name, c].dropna()
        there = values.unique()
        near = there[np.abs(np.log(there[there > 0] / x)).argmin()] if (there > 0).any() and x > 0 else x
        if values.nunique() < len(values) / 2 and abs(np.log(near / x)) < .1:
            return near
        return float(np.round(x)) if (values % 1 == 0).mean() > .95 else float(f"{x:.3g}")

    def against_life(self, name):
        for c in [c for c in self.files[name] if self.kind[name, c] == "number" and c not in self.keys]:
            fit, value = self.best_fit(name, c), self.values[name, c]
            if fit is None:
                continue
            says, should, exact, spread = fit
            off = np.log(value.where(value > 0) / should.where(should > 0))
            if exact >= NEARLY:
                wrong = off.abs() > .1
                if wrong.mean() > WHOLE_COLUMN:
                    self.say(name, None, c, None, None, .9, "column", f"{wrong.sum()} of {len(wrong)} lines do not match {says}")
                    continue
                for line in wrong.index[wrong]:
                    better = self.tidy(name, c, should[line])
                    self.say(name, line, c, value[line], better, .95, "number", f"for {round(100 * exact)}% of the lines this is {says}. Here that is {better:g}")
                    self.put(name, line, c, better)
            else:                                               # it only goes along with something, so only a large slip can be seen
                far = off - off.median()
                wide = max(1.48 * far.abs().median(), .15)
                for line in far.index[(far.abs() > max(5 * wide, np.log(3)))]:
                    slips = [s for f in SLIPS for s in (f, 1 / f) if abs(far[line] - np.log(s)) < 2.5 * wide]
                    better = value[line] / min(slips, key=lambda s: abs(far[line] - np.log(s))) if slips else None
                    self.say(name, line, c, value[line], better, .8 if slips else .6, "number", f"it is {np.exp(abs(far[line])):.0f} times too {'high' if far[line] > 0 else 'low'} next to {says}")
                    self.put(name, line, c, better)
            zero = value.notna() & (value <= 0)
            if zero.any() and zero.mean() < .1:
                for line in zero.index[zero]:
                    better = self.tidy(name, c, should[line]) if exact >= NEARLY and np.isfinite(should[line]) else None
                    self.say(name, line, c, value[line], better, .9, "number", "all other lines have more than 0")
                    self.put(name, line, c, better)

    # The columns of a list against each other

    def against_each_other(self, name):
        """A label that goes with another one, and a number that is always a multiple of another one."""
        raw = self.files[name]
        labels = [c for c in raw if self.kind[name, c] == "label" and c not in self.keys and self.text[name, c].nunique() > 1]
        for a in labels:
            for b in [b for b in labels if b != a and self.text[name, b].nunique() <= self.text[name, a].nunique()]:
                x, y = self.text[name, a], self.text[name, b]
                groups = {g: v for g, v in y.groupby(x) if v.notna().sum() >= 3}
                usual = {g: v.value_counts().index[0] for g, v in groups.items()}
                lines = x.index[x.isin(groups) & y.notna()]
                right = y[lines] == x[lines].map(usual)
                if len(groups) < 2 or len(set(usual.values())) < 2 or right.mean() < max(.9, 1 - .5 / 3) or right.all():
                    continue
                for line in right.index[~right]:
                    self.say(name, line, b, y[line], usual[x[line]], .7, "label", f"on the other {len(groups[x[line]]) - 1} lines with {a} {x[line]} this is {usual[x[line]]}")
                    self.put(name, line, b, usual[x[line]])

    def moves_like(self, name, c, skip=()):
        """How well each thing fits in each group, going by how it moves. Higher is better, and 6 more is very much better. None if this column says nothing about how things move."""
        key, group = self.text[name, self.keys[0]], self.text[name, c].drop(index=list(skip), errors="ignore")
        sizes = group.value_counts()
        groups = sizes.index[sizes >= 3]
        if len(groups) < 2 or len(groups) > len(group) / 3 or not any(self.matches[self.keys[0]].values()):
            return None
        total, inside = 0, group[group.isin(groups)]
        for says, moves in self.life.patterns(self.matches[self.keys[0]]).items():
            moves = moves[~moves.index.duplicated()]
            moves.index = moves.index.astype(str)
            mine = moves.reindex(key.fillna("")).set_axis(key.index)
            there = mine.notna().all(axis=1)
            off = {}
            for g in groups:
                members = inside.index[(inside == g) & there.reindex(inside.index)]
                if len(members) < 3:
                    return None
                added = mine.loc[members].sum()
                others = pd.DataFrame(np.where(np.isin(mine.index, members)[:, None], (added.to_numpy() - mine.to_numpy()) / (len(members) - 1), added.to_numpy() / len(members)), mine.index)
                off[g] = ((mine.to_numpy() - others) ** 2).mean(axis=1)
            fit = -.5 * mine.shape[1] / 2 * np.log(pd.DataFrame(off).clip(lower=1e-6))          # neighbouring weeks are alike, so they count for half
            own = fit.reindex(inside.index).to_numpy()[np.arange(len(inside)), [list(groups).index(g) for g in inside]]
            if np.nanmean(own >= np.nanmax(fit.reindex(inside.index).to_numpy(), axis=1) - 1e-9) >= .7:                # does this number tell the groups apart at all?
                total = total + fit.where(there)
        return total if isinstance(total, pd.DataFrame) else None

    def against_group(self, name):
        """Something that moves like another group than the one it is in."""
        if len(self.keys) != 1:
            return
        for c in [c for c in self.files[name] if self.kind[name, c] == "label" and c not in self.keys]:
            fit, group = self.moves_like(name, c), self.text[name, c]
            if fit is None:
                continue
            best = fit.idxmax(axis=1, skipna=True).where(fit.notna().any(axis=1))
            for line in fit.index[fit.notna().any(axis=1)]:
                own = group[line]
                if own == best[line]:
                    continue
                margin = fit.loc[line].max() - (fit.loc[line, own] if own in fit else fit.loc[line].nlargest(2).iloc[-1])
                if margin > 6:
                    if own is None or own != own:
                        self.fill(name, line, c, best[line], f"it moves like {best[line]}")
                    else:
                        self.say(name, line, c, own, best[line], .85, "group", f"it does not move like the rest of {own}. It moves like {best[line]}")
                        self.put(name, line, c, best[line])

    def fill(self, name, line, c, better, why):
        """A value for a cell that is empty, or that was emptied because of a mistake."""
        earlier = next((d for d in self.doubts if (d["file"], d["line"], d["column"]) == (name, line, c) and d["better"] is None), None)
        if earlier:
            earlier.update(better=better, why=f"{earlier['why']}, and {why}")
        else:
            self.say(name, line, c, None, better, .8, "blank", f"it is empty, and {why}")
        self.put(name, line, c, better)

    def blanks(self, name):
        """A blank in a column that is nearly always filled in."""
        added = {d["line"] for d in self.doubts if d["file"] == name and d["kind"] == "missing"}
        for c in [c for c in self.files[name] if c not in self.keys]:
            empty = self.text[name, c].isna()
            if not 0 < empty.mean() <= .1:
                continue
            for line in empty.index[empty]:
                better, says = self.expected(name, c, line)
                if better is not None:
                    self.fill(name, line, c, better, f"{says} says {better:g}" if self.kind[name, c] == "number" else f"it moves like {better}")
                elif line not in added and not any((d["file"], d["line"], d["column"]) == (name, line, c) for d in self.doubts):
                    self.say(name, line, c, None, None, .9, "blank", "it is empty, and on nearly all other lines it is not")

    def table(self):
        """Every doubt, with the share of everything that it is about, so the ones that matter most come first."""
        out = pd.DataFrame(self.doubts, columns=["file", "line", "about", "column", "value", "better", "sure", "kind", "why"])
        out["part"] = [self.part(d) for d in self.doubts]
        return out.sort_values("part", ascending=False, ignore_index=True, kind="stable")

    def part(self, d):
        """The share of the largest flow in the files that belongs to this thing."""
        if d["line"] is None:
            return 1.
        best = 0.
        for t in self.life.tables:
            for n in t.columns("amount") if t.shape == "series" else []:
                for c in t.columns("thing"):
                    mine = t.rows.loc[t.rows[c].astype(str).isin(str(d["about"]).split(", ")), n].sum()
                    best = max(best, mine / max(t.rows[n].sum(), 1e-9))
        return best


def doubt(files):
    """Returns the files to work with, in which mistakes are put right or left out, and a table of the mistakes."""
    found = Doubter(files)
    return found.files, found.table()
