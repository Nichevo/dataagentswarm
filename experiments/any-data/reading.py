"""Reads files without being told anything about them, not even what a column means.

Only the values are used. A column is one of
    when      dates
    thing     who, what or where: a label or a code that keeps coming back
    amount    a number that adds up over time. Each day starts again from nothing
    level     a reading at one moment. If yesterday was high, today is high too
    ahead     a number or a date known in advance, such as a plan or a promise
    named     a label for some dates, such as the name of a holiday
    ignore    empty, always the same, different on every row, or only another way to write the date
and a table is one of
    series    numbers for each date, and for each thing if there are any
    events    rows with a start date, and often later dates
    links     which things go with which
    facts     one row per thing, such as the family it belongs to
"""
import re
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
import pandas as pd

pd.set_option("future.no_silent_downcasting", True)     # otherwise pandas looks at every column of a table apart, to see if it could hold whole numbers, and that is slow

FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y", "%b %Y", "%Y-%m", "%Y%m%d")
CLOCK = r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$"      # the time of day, after a date
SIGNS = r"[,%$€£¥]"                             # found in and around numbers
MOST = .98                                      # share of a column that must fit before it is believed
CLOSED = 3                                      # days in a row that a business may be shut
AHEAD = 84                                      # days to look ahead
ENOUGH = 1_000_000                              # rows. Of a longer table, some checks only look at a part
RARE = 12                                       # different labels for special days, at most
YEAR = r"(?:19|20)\d\d"                         # how a year is written
TASTE = 500                                     # values that are tried first, to see if a column could hold dates


@dataclass
class Table:
    name: str
    rows: pd.DataFrame
    kind: dict                                  # column -> kind
    shape: str = ""
    step: float = 0.                            # days between dates, in a series
    unsure: set = field(default_factory=set)    # columns a person should confirm
    spelled: set = field(default_factory=set)   # yes or no, made out of a label. See `spell_out`

    @property
    def heads(self):
        return list(self.rows)

    @property
    def size(self):
        """The number of rows."""
        return len(self.rows)

    def columns(self, *kinds):
        return [c for c in self.heads if self.kind[c] in kinds]


class Grid(Table):
    """A series, held as dates x things: one table of numbers for each column, instead of a row for each date and thing.

    That takes a quarter of the memory, all brains can look at the same one, and what it looked like on an earlier day takes nothing at all.
    The rows are only made again if somebody asks for them.
    """
    heads = ()

    def __init__(self, name, rows, kind, shape="series", step=0., unsure=None, spelled=()):
        self.name, self.kind, self.shape, self.step, self.unsure, self.spelled, self.made = name, kind, shape, step, unsure if unsure is not None else set(), set(spelled), None
        self.heads = list(rows)
        (self.when,), things = self.columns("when"), self.columns("thing")
        known = rows[[self.when, *things]].notna().all(axis=1)
        rows = rows if known.all() else rows[known]
        day, dates = pd.factorize(rows[self.when], sort=True)
        self.dates, codes = pd.DatetimeIndex(dates), [self.sorted(*different(rows[c])) for c in things]
        place = np.zeros(len(rows), dtype=np.int64)
        for code, names in codes:
            place = place * len(names) + code
        place, there = pd.factorize(place, sort=True)
        levels = []
        for code, names in reversed(codes):
            levels.insert(0, (there % len(names), names))
            there = there // len(names)
        if len(things) == 1:
            self.things = pd.Index(levels[0][1][levels[0][0]])
        elif things:
            self.things = pd.MultiIndex([names for _, names in levels], [code for code, _ in levels])
        else:
            self.things = pd.Index(["all"])
        self.began = np.full(len(self.things), len(self.dates))
        np.minimum.at(self.began, place, day)
        self.on = np.zeros((len(self.dates), len(self.things)), bool)
        self.on[day, place] = True
        self.numbers = {c: self.spread(rows[c], day, place) for c in self.heads if c != self.when and c not in things and pd.api.types.is_numeric_dtype(rows[c])}
        self.said = {c: rows[c].astype(object).to_numpy()[np.argsort(day)] for c in self.columns("named")}         # in a file with one row for each date

    @staticmethod
    def sorted(place, names):
        order = np.argsort(names)
        rank = np.empty(len(order), int)
        rank[order] = np.arange(len(order))
        return rank[place], names[order]

    def spread(self, column, day, place):
        x, values = np.full(self.on.shape, np.nan), column.to_numpy(float)
        x[day, place] = values
        if len(values) > self.on.sum():                         # some dates have more than one row for a thing, so add them up
            known, x = ~np.isnan(values), np.zeros(self.on.shape)
            many = np.zeros(self.on.shape, int)
            np.add.at(x, (day[known], place[known]), values[known])
            np.add.at(many, (day[known], place[known]), 1)
            x[many == 0] = np.nan
        return x

    @property
    def size(self):
        return int(self.on.sum())

    @property
    def rows(self):
        if self.made is None:
            day, place = np.nonzero(self.on)
            out = {self.when: self.dates.to_numpy()[day]} | {c: self.names(c).to_numpy(object)[place] for c in self.columns("thing")}
            out |= {c: x[day, place] for c, x in self.numbers.items()} | {c: x[day] for c, x in self.said.items()}
            self.made = pd.DataFrame({c: out[c] for c in self.heads if c in out})
        return self.made

    def names(self, column):
        """What it is about, for each of the things: the store, say."""
        return self.things.get_level_values(self.columns("thing").index(column))

    def table(self, column):
        """One column, as dates x things. Nobody may write in it, because everybody looks at the same one."""
        x = self.numbers[column].view()
        x.flags.writeable = False
        return pd.DataFrame(x, self.dates, self.things, copy=False)

    def until(self, day, last=None):
        """The same, as it was at the end of an earlier day. What is known in advance goes on until `last`."""
        done = int((ends(self.dates, self.step) <= day).sum())
        ahead = self.columns("ahead")
        end = int((self.dates <= last).sum()) if ahead or self.said else done
        out = object.__new__(Grid)
        out.__dict__ |= self.__dict__ | dict(made=None, dates=self.dates[:end], began=self.began, on=self.on[:end])
        out.said = {c: x[:end] for c, x in self.said.items()}
        out.numbers = {c: x[:end] if c in ahead or end == done else np.where(np.arange(end)[:, None] < done, x[:end], np.nan) for c, x in self.numbers.items()}
        return out if (known := self.began < end).all() else out.only(known)

    def only(self, some):
        """The same, with only some of the things."""
        out, things = object.__new__(Grid), self.things[some]
        things = things.remove_unused_levels() if isinstance(things, pd.MultiIndex) else things
        out.__dict__ |= self.__dict__ | dict(made=None, things=things, began=self.began[some], on=self.on[:, some], numbers={c: x[:, some] for c, x in self.numbers.items()})
        return out


def next_date(date, step):
    if step < 28:
        return date + pd.Timedelta(days=max(round(step), 1))
    after = date + pd.DateOffset(months=round(step / 30.44))            # a month, a quarter or a year
    return after + pd.offsets.MonthEnd(0) if date.is_month_end else after


def ends(dates, step):
    """The day each step is complete."""
    dates = pd.DatetimeIndex(np.sort(dates.unique()))
    after = dates[1:].append(pd.DatetimeIndex([next_date(dates[-1], step)]))
    return pd.Series(after - pd.Timedelta(days=1), dates)


def stages(t):
    """The real dates of an event table, from first to last."""
    when = tuple(t.columns("when"))
    known = t.__dict__.setdefault("order", {})                  # asked for again and again
    if when not in known:
        known[when] = sorted(when, key=lambda c: (t.rows[c] - t.rows[when[0]]).mean())
    return list(known[when])


def read_dates(text, share=MOST, times=1):
    """The way of writing dates that fits the column. `times` says how often each value is in it.

    If 01/08 can be read two ways, always the first of the month wins, and then the reading with the steadier gaps.
    """
    best, steadiest, few = None, np.inf, text
    if len(text) > 4 * TASTE:                                   # if hardly any of the most frequent values and of the others fits, the rest is not worth trying
        often = np.argsort(-np.broadcast_to(times, len(text)), kind="stable")[:TASTE]
        few = [text.iloc[often], text.iloc[np.linspace(0, len(text) - 1, TASTE).astype(int)]]
    for form in FORMATS:
        if few is not text and all(pd.to_datetime(some, format=form, errors="coerce").notna().mean() < .5 for some in few):
            continue
        found = pd.to_datetime(text, format=form, errors="coerce")
        if len(text) and np.average(found.notna(), weights=np.broadcast_to(times, len(text))) >= share:
            gaps = np.diff(np.sort(found.dropna().unique())) / np.timedelta64(1, "D")
            uneven = -1 if (found.dropna().dt.day == 1).all() else gaps.std() / gaps.mean() if len(gaps) else 0
            if uneven < steadiest - 1e-9:
                best, steadiest = found, uneven
    return best


def read_column(raw):
    if pd.api.types.is_numeric_dtype(raw) and not raw.dropna().between(19000101, 21001231).all():
        return ("number" if raw.nunique() > 1 else "ignore"), raw
    if pd.api.types.is_numeric_dtype(raw):                  # such as 20261224
        raw = raw.astype("Int64")
    place, values = pd.factorize(raw)                       # look at each different value only once
    text = pd.Series(values, dtype=object).astype(str).str.strip()
    back = lambda read: pd.Series(read.where(text != "").to_numpy(), dtype=read.dtype).reindex(place).set_axis(raw.index)

    def in_codes():
        """Text as numbers, with a list of what each number stands for."""
        code, names = pd.factorize(text.where(text != ""))
        return pd.Series(pd.Categorical.from_codes(np.append(code, -1)[place], names), raw.index)
    times = np.bincount(place[place >= 0], minlength=len(text))
    filled, times = text[text != ""], times[(text != "").to_numpy()]
    if filled.nunique() < 2:
        return "ignore", raw
    dates = read_dates(filled.str.replace(CLOCK, "", regex=True), times=times)
    if dates is not None:
        return "when", back(dates.reindex(text.index))
    numbers = pd.to_numeric(filled.str.replace(SIGNS, "", regex=True), errors="coerce")
    if np.average(numbers.notna(), weights=times) >= MOST:
        return "number", back(numbers.reindex(text.index))
    mostly_new = filled.nunique() > times.sum() / 2         # order numbers and notes, or a list with one row for each thing
    return ("name" if mostly_new and (times.sum() > 50 or np.average(filled.str.len(), weights=times) > 20) else "thing"), in_codes()


def same_things(a, b):
    """Do two columns hold the same things? Most of the shorter list must be in the longer one."""
    return len(a) > 1 and len(b) > 1 and len(a & b) >= .8 * min(len(a), len(b))


def different(column):
    """Which thing is on each row, as a number, or -1 for none, and the names of the things. Codes such as 1001 and labels such as "Red" are both compared as text."""
    place, names = pd.factorize(column)
    return place, np.asarray(names if not pd.api.types.is_numeric_dtype(column) else np.asarray(names).astype("int64")).astype(str).astype(object)


def names_in(column):
    """The different things in a column."""
    if isinstance(column.dtype, pd.CategoricalDtype):           # the list is there already, and only has to be cut down to what is used
        code = column.cat.codes.to_numpy()
        used = np.bincount(code[code >= 0], minlength=len(column.cat.categories)) > 0
        column = pd.Series(column.cat.categories[used])
    return set(different(column)[1])


def labels(column):
    """The same column with every thing as text, held as codes."""
    return pd.Series(pd.Categorical.from_codes(*different(column)), column.index)


def one_below_the_other(parts):
    """Parts of one table as one table. What is held as codes stays that way."""
    if len(parts) == 1:
        return parts[0]
    coded = lambda columns: all(isinstance(c.dtype, pd.CategoricalDtype) for c in columns)
    return pd.DataFrame({c: pd.api.types.union_categoricals(columns) if coded(columns) else pd.concat(columns, ignore_index=True) for c in parts[0] for columns in [[p[c] for p in parts]]})


def parts_of_one(a, b):
    """Are two files with the same headings parts of one table, such as one file for each year?

    Not if both say something about the same thing on the same day, such as what was ordered and what was sold.
    Nor if they are about different things, such as a list of items and a list of stores.
    """
    first, second = ({c: read_column(x[c]) for c in a} for x in (a, b))
    both = lambda *kinds: [c for c in a if first[c][0] in kinds and second[c][0] in kinds]
    when, named = both("when"), both("thing", "name")
    if any(first[c][1].max() < second[c][1].min() or second[c][1].max() < first[c][1].min() for c in when):
        return True
    if when:
        x, y = (pd.DataFrame({c: v for c, (_, v) in columns.items()}) for columns in (first, second))
        key, codes = when + both("thing"), sorted((c for c in both("number") if whole(x[c])), key=lambda c: x[c].nunique())
        while x.duplicated(key).any() and codes:                # codes that are numbers are not known as such yet
            key.append(codes.pop(0))
        named = both("thing")                                   # next to a date, a label that never comes back is a note
        if not x.duplicated(key).any() and not y.duplicated(key).any():
            named = key[len(when):]
            if pd.concat([x[key], y[key]]).duplicated().any():
                return False
    return not named or any(names_in(a[c]) & names_in(b[c]) for c in named)


def dated_headings(raw):
    """The headings that are dates, with their dates. None if there are fewer than four."""
    heads = pd.Series(raw.columns, index=raw.columns).astype(str)
    dated = read_dates(heads, share=4 / max(len(heads), 4))
    return None if dated is None else dated.dropna()


def numbers_in(column):
    """The numbers in a column of text. None if it holds anything else."""
    if pd.api.types.is_numeric_dtype(column):
        return column.to_numpy(float)
    place, values = pd.factorize(column)
    text = pd.Series(values, dtype=object).astype(str).str.strip()
    filled, times = (text != "").to_numpy(), np.bincount(place[place >= 0], minlength=len(text))
    found = pd.to_numeric(text[filled].str.replace(SIGNS, "", regex=True), errors="coerce").reindex(text.index).to_numpy(float)
    if times[filled].sum() and times[~np.isnan(found)].sum() < MOST * times[filled].sum():
        return None
    return np.append(found, np.nan)[place]


def unfold_dates(raw, dated, side):
    """A wide table with dates as headings becomes one row per date and row. `side` is the table without those columns. None if they do not hold numbers."""
    columns = [numbers_in(raw[c]) for c in dated.index]
    if any(c is None for c in columns):
        return None
    keep = side.columns("when", "thing", "number")
    again = lambda x: pd.Categorical.from_codes(np.tile(x.cat.codes, len(dated)), x.cat.categories) if isinstance(x.dtype, pd.CategoricalDtype) else np.tile(x.to_numpy(), len(dated))
    rows = pd.DataFrame({c: again(side.rows[c]) for c in keep})
    rows["(heading)"], rows["(value)"] = np.repeat(dated.to_numpy(), len(raw)), np.concatenate(columns)
    return Table("", rows, {c: side.kind[c] for c in keep} | {"(heading)": "when", "(value)": "number"})


def unfold(raw, known):
    """A wide table with things as headings becomes one row per date and thing."""
    heads = pd.Series(raw.columns, index=raw.columns).astype(str)
    for things in known:
        named = heads.isin(things)
        if named.sum() >= 3:
            return raw.melt([c for c in raw if not named[c]], [c for c in raw if named[c]], "(heading)", "(value)")
    return raw


def names_of_dates(t):
    """Columns with codes that stand for dates, as {column: {code: first day}}. A file with one row for each day may give each day, week or period a code.

    A number that counts from 0 or 1 is only a row number.
    """
    out, when = {}, t.columns("when")
    if len(when) == 1 and len(t.rows) >= 30 and t.rows[when[0]].is_unique:
        rows = t.rows.sort_values(when[0])
        for c in [c for c in rows if c != when[0] and (t.kind[c] in ("thing", "name") or whole(rows[c]) and rows[c].min() > 1) and rows[c].notna().all()]:
            place, names = different(rows[c])
            code = pd.Series(names[place])
            starts = code != code.shift()
            if starts.sum() == code.nunique() >= 10:                    # each code covers one unbroken run of days
                out[c] = dict(zip(code[starts], rows[when[0]].to_numpy()[starts]))
    return out


def with_dates(raw, codes):
    """The same table, with real dates where it only has codes for them, as headings or in a column. Also returns which codes those were.

    Numbers could just as well be codes for something else, such as items, so they must cover at least half of the dates.
    """
    heads, enough = [str(c) for c in raw], lambda days: len(days) / 2 if next(iter(days)).isdigit() else 4
    for days in codes:
        if sum(h in days for h in heads) >= enough(days):
            return raw.set_axis([f"{pd.Timestamp(days[h]):{FORMATS[0]}}" if h in days else c for h, c in zip(heads, raw)], axis=1), days
    text = [c for c in raw if not pd.api.types.is_numeric_dtype(raw[c])] if raw.shape[1] < 100 else []
    for c in [c for c in raw if c in text or whole(raw[c])] if raw.shape[1] < 100 else []:
        place, names = different(raw[c])
        for days in codes:
            if len(names) > enough(days) and np.mean([x in days for x in names]) >= MOST and not raw.duplicated([c] + [o for o in text if o != c]).any():
                dates = pd.Series([f"{pd.Timestamp(days[x]):{FORMATS[0]}}" if x in days else np.nan for x in names], dtype=object)
                return raw.assign(**{c: dates.reindex(place).to_numpy()}), days
    return raw, None


def says_the_date(dates, values):
    """Is this only another way to write the day, the month or the year?"""
    values, seen = pd.Series(values.to_numpy()), dates.dt
    parts = seen.dayofweek, seen.month, seen.year, seen.day, seen.quarter, seen.isocalendar().week.astype(int), seen.dayofyear
    return any(values.nunique() == part.nunique() == len(set(zip(values, part))) for part in map(lambda p: p.reset_index(drop=True), parts))


def whole(column):
    return pd.api.types.is_numeric_dtype(column) and (column.dropna() % 1 == 0).all()


def part(table):
    """The rows of a very long table that are on its last dates."""
    when = table.columns("when")
    if len(table.rows) <= ENOUGH or len(when) != 1:
        return table.rows
    return table.rows[table.rows[when[0]] >= np.sort(table.rows[when[0]].unique())[-30:][0]]


def find_codes(table, known):
    """Which whole numbers are codes for things? Those another file uses as things, or those that name the rows of each date."""
    rows, kind = part(table), table.kind
    numbers = sorted((c for c in table.columns("number") if whole(rows[c])), key=lambda c: rows[c].nunique())
    for c in numbers:
        values = names_in(rows[c])
        if len(values) >= 5 and any(len(values & things) >= .8 * len(values) for things in known):
            kind[c] = "thing"
    when = table.columns("when")
    for c in table.columns("thing") if when else []:
        if rows[c].is_unique:
            kind[c] = "ignore"                  # next to a date, a label that never comes back is a reference
    if len(when) == 1:
        key, few = when + table.columns("thing"), [c for c in numbers if kind[c] == "number" and rows[c].nunique() <= len(rows) / 5]
        for many in range(1, 4) if few and rows.duplicated(key).any() else []:
            fits = [list(cs) for cs in combinations(few[:8], many) if not rows.duplicated(key + list(cs)).any()]
            back = {tuple(cs): len(rows[key[1:] + cs].drop_duplicates()) for cs in fits}      # codes come back on every date. With an amount among them, they do not
            if fits and min(back.values()) <= len(rows) / 5:
                kind.update({c: "thing" for c in min(back, key=back.get)})
                break
    events = len(when) > 1 or len(when) == 1 and rows.duplicated(when + table.columns("thing")).any()
    for c in table.columns("number"):
        if whole(rows[c]) and rows[c].nunique() == len(rows) and (events or rows[c].max() - rows[c].min() < 2 * len(rows)):
            kind[c] = "ignore" if when or rows[c].min() <= 1 else "thing"      # row and order numbers never repeat. In a list of things, a code may not either


def spell_out(table, known):
    """A label that is nearly always the same, and now and then something else for a day, such as the kind of holiday, says something about that day.

    It is no thing with numbers of its own. Each of the rare labels becomes a number: 1 on the days that have it, and 0 on all others.
    """
    when, rows = table.columns("when"), table.rows
    for c in table.columns("thing") if len(when) == 1 else []:
        others, label = [o for o in table.columns("thing") if o != c], rows[c].astype(object).fillna("").astype(str)
        often = label.value_counts(normalize=True)
        if len(often) < 2 or len(often) > RARE or often.iloc[0] < .8 or not others or any(same_things(names_in(rows[c]), other) for other in known) or rows.duplicated(when + others).any():
            continue
        if (rows[others].assign(label=label).groupby(others, observed=True).label.nunique() > 1).mean() < .5:
            continue                                                        # it belongs to the thing, not to the day
        rows = rows.drop(columns=c).assign(**{f"{c}: {name}": (label == name).astype(float) for name in often.index[1:]})
        table.kind = {k: v for k, v in table.kind.items() if k != c} | {f"{c}: {name}": "number" for name in often.index[1:]}
        table.spelled |= {f"{c}: {name}" for name in often.index[1:]}
    table.rows = rows


def drop_totals(table):
    """A row that equals the sum of the others is a total, not a thing."""
    when, things, numbers = table.columns("when"), table.columns("thing"), table.columns("number")
    for c in things if len(when) == 1 and numbers else []:
        others = when + [t for t in things if t != c]
        one = part(table).groupby(others + [c], observed=True, sort=False)[numbers[0]].sum().reset_index(name="(value)")
        everything = one.groupby(others, observed=True, sort=False)["(value)"].transform("sum")
        one, everything = one[everything > 0], everything[everything > 0]
        twice = one[c][(2 * one["(value)"] - everything).abs() <= .01 * everything].value_counts() / max(len(one[others].drop_duplicates()), 1)
        total = twice[twice > .95].index if one[c].nunique() > 2 else []
        if len(total):
            table.rows = table.rows[~table.rows[c].isin(total)]


def yearly(dates, values):
    """The shape of the year in each column: one smooth wave. Flat if there is less than a year and a half to see it in."""
    if (dates[-1] - dates[0]).days < 540:
        return np.zeros(values.shape)
    angle = 2 * np.pi * dates.dayofyear.to_numpy() / 365.25
    wave = np.stack([np.ones(len(dates)), np.sin(angle), np.cos(angle)], axis=1)
    y = values.to_numpy(float)
    fit = np.linalg.lstsq(wave, np.where(np.isnan(y), np.nan_to_num(np.nansum(y, 0) / np.maximum((~np.isnan(y)).sum(0), 1)), y), rcond=None)[0]
    return wave[:, 1:] @ fit[1:]


def level_or_amount(table, column):
    """How much a number behaves like a level, from 0 to 1, once the shape of the week and the year is taken out.

    It looks for three signs, because any one of them can mislead:
        memory      in an amount, one step up is followed by a step down. A level stays where it went
        distance    in an amount, next week is no closer to today than next month is. A level drifts away slowly
        lopsided    what is used up and filled again goes down in many small steps and up in a few big ones
    """
    wide = table.table(column)
    if (many := int(wide.notna().to_numpy().sum())) > ENOUGH and table.columns("thing"):
        key = pd.util.hash_pandas_object(max(map(table.names, table.columns("thing")), key=lambda names: names.nunique()), index=False).to_numpy()
        wide = wide.loc[:, key % (many // ENOUGH + 1) == 0]
    wide = wide.dropna(how="all").dropna(how="all", axis=1)     # a plan in the same file may go on after today
    there = wide.notna().to_numpy()
    between = np.logical_or.accumulate(there) & np.logical_or.accumulate(there[::-1])[::-1]     # things come and go. Only the holes in between count
    if there.sum() < between.sum() / 2:
        return 0.                               # rows that only appear when something happens are amounts
    if table.step < 2:
        wide = wide - wide.groupby(wide.index.dayofweek).transform("mean")
    wide = wide - yearly(wide.index, wide)
    steps = wide.diff().iloc[1:]
    alike = (steps / steps.std().replace(0, np.nan)).to_numpy().ravel()
    alike = pd.Series(alike[np.abs(np.nan_to_num(alike)) > 1e-9])
    if abs(skew := alike.skew()) > .6 and np.sign(skew) * (.5 - (alike > 0).mean()) > .1:
        return 1.                               # a few giant steps are not enough. In sales they go up as often as down
    memory = np.clip(1 + 2 * (steps * steps.shift()).sum().sum() / max((steps ** 2).sum().sum(), 1e-9), 0, 1)
    apart = np.array([(wide.diff(k) ** 2).mean().to_numpy() for k in (1, 2, 3, 4)])
    start = np.clip(np.polyfit((1, 2, 3, 4), np.nan_to_num(apart), 1)[1] / np.maximum(np.nan_to_num(apart[0]), 1e-9), 0, 1)
    return float(memory + 1 - np.average(start, weights=np.nan_to_num(wide.var().to_numpy()) + 1e-9)) / 2


def periods(t, known, days):
    """A list of when something held, from one date until another, as a number for every day. It is 0 on all other days.

    Such a list is known in advance: school holidays, a promotion, a closed road. Anything already used as a thing
    in other files stays a thing. Any other label becomes a table of its own.
    """
    first, last = stages(t)
    things = [c for c in t.columns("thing") if any(same_things(set(t.rows[c]), other) for other in known)]
    labels_ = [c for c in t.columns("thing") if c not in things]
    out = []
    for label, rows in t.rows.groupby(labels_) if labels_ else [((), t.rows)]:
        spells = pd.DataFrame({"day": [pd.date_range(a, b) for a, b in zip(rows[first], rows[last])]}, rows.index).explode("day")
        for c in t.columns("number") or [None]:
            on = rows[things].join(spells).assign(on=rows[c] if c else 1.)
            on = on.pivot_table("on", "day", things or (lambda _: 0), "sum").reindex(days).fillna(0)
            on = on.stack(list(range(on.columns.nlevels))).rename("on").reset_index() if things else on.iloc[:, 0].rename("on").rename_axis("day").reset_index()
            name = ": ".join([t.name, *map(str, label), *([str(c)] if c else [])])
            out.append(Grid(name, on.set_axis(["day", *things, "on"], axis=1), {"day": "when", "on": "ahead"} | {c: "thing" for c in things}, "series", 1.))
    return out


def named_days(t, known, today):
    """A list of days with a name, such as the holidays, with a row for every day. None if it is a list of something else.

    It must go on after today, or have names that come back once a year. A day that is not in the list has no name, and that is known for as far as we look ahead.
    """
    when, says = t.columns("when"), [c for c in t.columns("thing", "ignore") if t.rows[c].nunique() > 1 and not pd.api.types.is_numeric_dtype(t.rows[c])]
    if len(when) != 1 or not says or t.columns("number") or not t.rows[when[0]].is_unique:
        return None
    again = [t.rows.sort_values(when[0]).groupby(c, observed=True)[when[0]].diff().dropna().dt.days for c in says]
    if t.rows[when[0]].max() <= today and not any(len(gaps) >= 3 and gaps.between(300, 430).mean() >= .8 for gaps in again):
        return None
    if any(same_things(names_in(t.rows[c]), other) for c in says for other in known):
        return None
    rows = t.rows[t.rows[when[0]].notna()].set_index(when[0])[says]
    days = pd.date_range(rows.index.min(), max(rows.index.max(), today + pd.Timedelta(days=AHEAD)), name=when[0])
    return Grid(t.name, rows.astype(object).reindex(days).reset_index(), {when[0]: "when"} | dict.fromkeys(says, "named"), "series", 1.)


def with_years(t, known):
    """The same table, with a date for each year, if it holds numbers for whole years: in a column such as 2027, or under a heading such as "2027" or "Plan 2027".

    That is how a target often comes. The year that a store opened is something else: there each store has only one, and not all the same.
    """
    things, numbers = t.columns("thing"), t.columns("number")
    if t.columns("when") or any(not t.rows.duplicated([o for o in things if o != c]).any() for c in things if len(things) > 1):
        return t                                                # with more than one thing on a line, all of them are needed to tell the lines apart. Otherwise it is a list
    is_year = lambda values: len(values) > 0 and all(re.fullmatch(YEAR, str(v)) for v in values) and np.ptp([int(v) for v in values]) < 15
    for c in [c for c in t.rows if t.kind[c] in ("number", "ignore")]:
        values, others = pd.to_numeric(t.rows[c], errors="coerce"), [o for o in t.rows if o != c and o not in things and pd.api.types.is_numeric_dtype(numbers_or_none(t.rows[o]))]
        if not whole(values) or values.isna().any() or not others or not is_year(names := different(values)[1]) or any(same_things(set(names), other) for other in known):
            continue
        groups = max(len(t.rows[things].drop_duplicates()), 1) if things else 1
        if not t.rows.duplicated(things + [c]).any() and len(t.rows) >= .8 * groups * len(names):
            rows = t.rows.assign(**{c: pd.to_datetime(values.astype(int).astype(str) + "-01-01")} | {o: numbers_or_none(t.rows[o]) for o in others})
            return Table(t.name, rows, t.kind | {c: "when"} | {o: "number" for o in others}, step=365.)
    headed = {c: found[0] for c in t.rows if c not in things and len(found := re.findall(rf"(?<!\d){YEAR}(?!\d)", str(c))) == 1 and pd.api.types.is_numeric_dtype(numbers_or_none(t.rows[c]))}
    if headed and len(set(headed.values())) == len(headed) and is_year(headed.values()) and not (t.rows.duplicated(things).any() if things else len(t.rows) > 1):
        rows = pd.concat([t.rows[things].assign(**{"(heading)": pd.Timestamp(int(year), 1, 1), "(value)": numbers_or_none(t.rows[c])}) for c, year in headed.items()], ignore_index=True)
        return Table(t.name, rows, {c: "thing" for c in things} | {"(heading)": "when", "(value)": "number"}, step=365.)
    return t


def numbers_or_none(column):
    """The numbers in a column, or the column itself if it holds something else."""
    found = numbers_in(column) if len(column) else None
    return column if found is None or np.isnan(found).all() else pd.Series(found, column.index)


def last_day(t, column):
    """The last day a column covers."""
    if t.shape == "events":
        return t.rows[column].max()
    return t.dates[t.table(column).notna().any(axis=1)].max() + pd.Timedelta(days=round(t.step) - 1)


def filled_later(t, column):
    """Is a date missing from the newest rows only? Then it is written down when it happens, so it is not a promise."""
    start, blank = t.rows[stages(t)[0]], t.rows[column].isna()
    return blank.any() and start[blank].median() > start.quantile(.9)


def find_today(tables, clock):
    """The day that fits the most files. Each file says: this is my last day, and my next row is not due yet."""
    fits = {}
    for t in tables:
        if t.shape == "series":
            start, days = t.dates[0], [last_day(t, c) for c in t.columns("number")]
            last, step = min(d for d in days if d >= start + (max(days) - start) / 2), t.step     # columns that go on for longer may be plans
        elif t.shape == "events":
            first, *later = stages(t)
            last = max(last_day(t, c) for c in [first] + [c for c in later if filled_later(t, c)])
            step = pd.Series(np.sort(t.rows[first].dropna().unique())).diff().quantile(.95) / pd.Timedelta(days=1)
        else:
            continue
        fits[t.name] = last, last + pd.Timedelta(days=step + CLOSED)
    votes = {day: sum(a <= day <= b for a, b in fits.values()) for day, _ in fits.values() if clock is None or day <= clock}
    return min(votes, key=lambda day: (-votes[day], day), default=clock), fits


def first_look(raw):
    """What each column of a file seems to be, by itself."""
    columns = {c: read_column(raw[c]) for c in raw}
    return Table("", pd.DataFrame({c: v for c, (_, v) in columns.items()}), {c: k for c, (k, _) in columns.items()})


def read(files, clock=None, looks=None):
    """All files, as tables, and the day they were made. `files` maps a name to a DataFrame of raw values.

    `clock` is the date on the computer, if it is known. Nothing that really happened can be later.
    `looks` holds what `first_look` says about each file, if that has been worked out already. For large files that is most of the work.
    """
    raws, seen = [], {id(files[name]): look for name, look in (looks or {}).items()}
    look_at = lambda raw: seen.pop(id(raw), None) or first_look(raw)
    for name, raw in files.items():             # files with the same headings are one table in several parts
        parts = next((parts for parts in raws if set(parts[0][1]) == set(raw) and parts_of_one(parts[0][1], raw)), None)
        raws.append([(name, raw)]) if parts is None else parts.append((name, raw))
    raws = {parts[0][0]: one_below_the_other([raw for _, raw in parts]) for parts in raws}

    dated = {name: dated_headings(raw) for name, raw in raws.items()}
    sides = lambda name: raws[name] if dated[name] is None else raws[name].drop(columns=dated[name].index)
    looked = {name: look_at(sides(name)) for name in raws if raws[name].shape[1] < 100 or dated[name] is not None}
    codes = {id(days): (t, c, days) for t in looked.values() for c, days in names_of_dates(t).items()}      # one file may say which date each code in the others stands for
    for name in raws:
        if dated[name] is None and codes and not (name in looked and looked[name].columns("when")):
            raws[name], used = with_dates(raws[name], [days for *_, days in codes.values()])
            if used is not None:
                (calendar, column, _), dated[name] = codes[id(used)], dated_headings(raws[name])
                calendar.kind[column] = "ignore"
                looked.pop(name, None)
        if name not in looked:
            looked[name] = look_at(sides(name))

    known = lambda tables, *more: [names_in(t.rows[c]) for t in tables for c in t.columns("thing", *more)]
    for name, t in looked.items():              # a name on every row is a thing if another file uses it too
        for c in t.columns("name"):
            others = known([o for o in looked.values() if o is not t], "name")
            t.kind[c] = "thing" if any(same_things(names_in(t.rows[c]), other) for other in others) else "note"
    for t in looked.values():
        t.kind = {c: "ignore" if k == "note" else k for c, k in t.kind.items()}
        find_codes(t, known(looked.values()))
    everything = known(looked.values())
    tables = []
    for name, raw in raws.items():
        table = None if dated[name] is None else unfold_dates(raw, dated[name], looked[name])
        if table is None:
            long = unfold(raw.drop(columns=looked[name].columns("ignore")), everything)
            table = first_look(long) if "(heading)" in long else looked[name]
        table.name = name
        tables.append(table)
    for _ in range(2):                          # twice, as codes found in one file help to find them in another
        everything = known(tables)
        for t in tables:
            find_codes(t, everything)
    for i, t in enumerate(tables):
        t = tables[i] = with_years(t, known([o for o in tables if o is not t]))
        for c in [c for c in t.rows if t.kind[c] == "ignore"] if len(t.columns("when")) == 1 and not t.columns("number", "thing") and t.rows[t.columns("when")[0]].is_unique and len(t.rows) > 1 else []:
            if pd.api.types.is_numeric_dtype(found := numbers_or_none(t.rows[c])) and not (found.is_unique and np.ptp(found) < 2 * len(t.rows)):
                t.rows, t.kind = t.rows.assign(**{c: found}), t.kind | {c: "number"}        # one total for each date, which may well be the same every month. It is not a row number
    for t in tables:                            # in a file with one row for each date, a label can only be about the date
        if len(when := t.columns("when")) == 1 and t.rows[when[0]].is_unique and len(t.rows) >= 30:
            for c in t.columns("thing", "number"):
                filled = t.rows[t.rows[c].notna()]
                if says_the_date(filled[when[0]], filled[c]):
                    t.kind[c] = "ignore"
                elif t.kind[c] == "thing" and len(filled) < len(t.rows) / 2:
                    t.kind[c] = "named"

    for i, t in enumerate(tables):
        for c in t.columns("thing"):
            t.rows[c] = labels(t.rows[c])
        spell_out(t, [names_in(o.rows[c]) for o in tables if o is not t for c in o.columns("thing") if o.columns("when") or o.rows[c].is_unique])
        drop_totals(t)
        when, things = t.columns("when"), t.columns("thing")
        if not when:
            t.shape = "facts" if any(t.rows[c].is_unique for c in things) else "links"
        elif len(when) == 1 and t.columns("number") and not part(t).duplicated(when + things).any():
            t.shape = "series"
            days = np.sort(t.rows[when[0]].unique())
            t.step = t.step or float(np.median(np.diff(days)) / np.timedelta64(1, "D"))
            tables[i] = Grid(t.name, t.rows, t.kind, t.shape, t.step, t.unsure, t.spelled)
            continue
        else:
            t.shape = "events"
        t.rows = t.rows.astype(dict.fromkeys(things, object))

    # A list of dates from and until: both filled in on every row, and never two at once for the same thing.
    lists = []
    for t in [t for t in tables if t.shape == "events" and len(t.columns("when")) == 2]:
        first, last = stages(t)
        rows, things = t.rows.sort_values(first), t.columns("thing")
        before = rows.groupby(things)[last].shift() if things else rows[last].shift()
        if rows[[first, last]].notna().all().all() and (rows[first] <= rows[last]).all() and not (rows[first] <= before).any():
            lists.append(t)
    tables = [t for t in tables if t not in lists]

    # Whatever goes further than today is a plan or a promise.
    today, fits = find_today(tables, clock)
    if fits:
        others = [known([o for o in tables if o is not t]) if t.shape == "events" else [] for t in tables]
        tables = [t.shape == "events" and named_days(t, other, today) or t for t, other in zip(tables, others)]
    for t in tables:
        if t.shape == "events":
            first, *later = stages(t)
            sure = any(a <= today <= b for name, (a, b) in fits.items() if name != t.name) or any(filled_later(t, c) for c in later)
            for c in t.columns("when"):
                if last_day(t, c) > today:
                    t.kind[c] = "ahead"
                    if not sure:
                        t.unsure.add(c)         # or was the file made long after its last row started?
                elif c != first and t.rows[c].notna().all():
                    t.unsure.add(c)             # nothing still to come, and nothing after today: did it happen, or is it a promise?
        elif t.shape == "series":
            for c in t.columns("number"):
                if last_day(t, c) > today + pd.Timedelta(days=round(t.step) - 1):
                    t.kind[c] = "ahead"
                elif c in t.spelled:
                    t.kind[c] = "ignore"        # nobody asks how often a day is special
                else:
                    like = level_or_amount(t, c)
                    t.kind[c] = "level" if like > .5 else "amount"
                    if .35 < like < .6 or t.table(c).notna().any(axis=1).sum() < 12:
                        t.unsure.add(c)
        for c in t.columns("number"):
            t.kind[c] = "fixed"
            if len(tables) == 1 and whole(t.rows[c]) and t.rows[c].nunique() < t.size / 10:
                t.unsure.add(c)                 # with no other file to compare with, a whole number could be a code
    if lists and fits:
        others, dates = known(tables), [t.rows[c] for t in tables + lists for c in t.columns("when")]
        days = pd.date_range(min(d.min() for d in dates), max(today + pd.Timedelta(days=AHEAD), *(t.rows[stages(t)[1]].max() for t in lists)))
        tables += [table for t in lists for table in periods(t, others, days)]
    return tables, today
