"""Reads files without being told anything about them, not even what a column means.

Only the values are used. A column is one of
    when      dates
    thing     who, what or where: a label or a code that keeps coming back
    amount    a number that adds up over time. Each day starts again from nothing
    level     a reading at one moment. If yesterday was high, today is high too
    ahead     a number or a date known in advance, such as a plan or a promise
    ignore    empty, always the same, or different on every row
and a table is one of
    series    numbers for each date, and for each thing if there are any
    events    rows with a start date, and often later dates
    links     which things go with which
    facts     one row per thing, such as the family it belongs to
"""
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
import pandas as pd

FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y", "%b %Y", "%Y-%m")
CLOCK = r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$"      # the time of day, after a date
SIGNS = r"[,%$€£¥]"                             # found in and around numbers
MOST = .98                                      # share of a column that must fit before it is believed
CLOSED = 3                                      # days in a row that a business may be shut
AHEAD = 84                                      # days to look ahead


@dataclass
class Table:
    name: str
    rows: pd.DataFrame
    kind: dict                                  # column -> kind
    shape: str = ""
    step: float = 0.                            # days between dates, in a series
    unsure: set = field(default_factory=set)    # columns a person should confirm

    def columns(self, *kinds):
        return [c for c in self.rows if self.kind[c] in kinds]


def stages(t):
    """The real dates of an event table, from first to last."""
    when = t.columns("when")
    return sorted(when, key=lambda c: (t.rows[c] - t.rows[when[0]]).mean())


def read_dates(text, share=MOST):
    """The way of writing dates that fits the column.

    If 01/08 can be read two ways, always the first of the month wins, and then the reading with the steadier gaps.
    """
    best, steadiest = None, np.inf
    for form in FORMATS:
        found = pd.to_datetime(text, format=form, errors="coerce")
        if len(text) and found.notna().mean() >= share:
            gaps = np.diff(np.sort(found.dropna().unique())) / np.timedelta64(1, "D")
            uneven = -1 if (found.dropna().dt.day == 1).all() else gaps.std() / gaps.mean() if len(gaps) else 0
            if uneven < steadiest - 1e-9:
                best, steadiest = found, uneven
    return best


def read_column(raw):
    text = raw.dropna().astype(str).str.strip()
    text = text[text != ""]
    if text.nunique() < 2:
        return "ignore", raw
    dates = read_dates(text.str.replace(CLOCK, "", regex=True))
    if dates is not None:
        return "when", dates.reindex(raw.index)
    numbers = pd.to_numeric(text.str.replace(SIGNS, "", regex=True), errors="coerce")
    if numbers.notna().mean() >= MOST:
        return "number", numbers.reindex(raw.index)
    mostly_new = text.nunique() > len(text) / 2             # order numbers, or notes
    return ("ignore" if mostly_new and (len(text) > 50 or text.str.len().mean() > 20) else "thing"), text.reindex(raw.index)


def same_things(a, b):
    """Do two columns hold the same things? Most of the shorter list must be in the longer one."""
    return len(a) > 1 and len(b) > 1 and len(a & b) >= .8 * min(len(a), len(b))


def labels(column):
    """Codes such as 1001 and labels such as "Red" are compared as text."""
    if pd.api.types.is_numeric_dtype(column):
        column = column.dropna().astype("int64")
    return column.dropna().astype(str)


def unfold(raw, known):
    """A wide table, with dates or things as headings, becomes one row per date and thing."""
    heads = pd.Series(raw.columns, index=raw.columns).astype(str)
    dated = read_dates(heads, share=4 / max(len(heads), 4))
    if dated is not None:
        return raw.melt([c for c in raw if pd.isna(dated[c])], [c for c in raw if pd.notna(dated[c])], "(heading)", "(value)").replace(
            {"(heading)": {c: d.strftime(FORMATS[0]) for c, d in dated.dropna().items()}})
    for things in known:
        named = heads.isin(things)
        if named.sum() >= 3:
            return raw.melt([c for c in raw if not named[c]], [c for c in raw if named[c]], "(heading)", "(value)")
    return raw


def whole(column):
    return pd.api.types.is_numeric_dtype(column) and (column.dropna() % 1 == 0).all()


def find_codes(table, known):
    """Which whole numbers are codes for things? Those another file uses as things, or those that name the rows of each date."""
    rows, kind = table.rows, table.kind
    numbers = sorted((c for c in table.columns("number") if whole(rows[c])), key=lambda c: rows[c].nunique())
    for c in numbers:
        values = set(labels(rows[c]))
        if len(values) >= 5 and any(len(values & things) >= .8 * len(values) for things in known):
            kind[c] = "thing"
    when = table.columns("when")
    for c in table.columns("thing") if when else []:
        if rows[c].is_unique:
            kind[c] = "ignore"                  # next to a date, a label that never comes back is a reference
    if len(when) == 1:
        for c in numbers:
            key = when + table.columns("thing")
            if rows.duplicated(key).any() and not rows.duplicated(key + [c]).any() and rows[c].nunique() <= len(rows) / 5:
                kind[c] = "thing"
    events = len(when) > 1 or len(when) == 1 and rows.duplicated(when + table.columns("thing")).any()
    for c in table.columns("number"):
        if whole(rows[c]) and rows[c].nunique() == len(rows) and (events or rows[c].max() - rows[c].min() < 2 * len(rows)):
            kind[c] = "ignore" if when or rows[c].min() <= 1 else "thing"      # row and order numbers never repeat. In a list of things, a code may not either


def drop_totals(table):
    """A row that equals the sum of the others is a total, not a thing."""
    when, things, numbers = table.columns("when"), table.columns("thing"), table.columns("number")
    for c in things if len(when) == 1 and numbers else []:
        wide = table.rows.pivot_table(numbers[0], when + [t for t in things if t != c], c, "sum")
        wide = wide[wide.sum(axis=1) > 0]
        twice = wide.mul(2).sub(wide.sum(axis=1), axis=0).abs() <= .01 * wide.sum(axis=1).abs().to_numpy()[:, None]
        total = twice.mean()[lambda share: share > .95].index if wide.shape[1] > 2 else []
        table.rows = table.rows[~table.rows[c].isin(total)]


def yearly(dates, values):
    """The shape of the year in each column: one smooth wave. Flat if there is less than a year and a half to see it in."""
    if (dates[-1] - dates[0]).days < 540:
        return np.zeros(values.shape)
    angle = 2 * np.pi * dates.dayofyear.to_numpy() / 365.25
    wave = np.stack([np.ones(len(dates)), np.sin(angle), np.cos(angle)], axis=1)
    fit = np.linalg.lstsq(wave, values.fillna(values.mean()).fillna(0).to_numpy(), rcond=None)[0]
    return wave[:, 1:] @ fit[1:]


def level_or_amount(table, column):
    """How much a number behaves like a level, from 0 to 1, once the shape of the week and the year is taken out.

    It looks for three signs, because any one of them can mislead:
        memory      in an amount, one step up is followed by a step down. A level stays where it went
        distance    in an amount, next week is no closer to today than next month is. A level drifts away slowly
        lopsided    what is used up and filled again goes down in many small steps and up in a few big ones
    """
    rows = table.rows.dropna(subset=column)     # a plan in the same file may go on after today
    wide = rows.pivot_table(column, table.columns("when"), table.columns("thing") or (lambda _: 0), "sum").sort_index()
    if wide.isna().mean().mean() > .5:
        return 0.                               # rows that only appear when something happens are amounts
    if table.step < 2:
        wide = wide - wide.groupby(wide.index.dayofweek).transform("mean")
    wide = wide - yearly(wide.index, wide)
    steps = wide.diff().iloc[1:]
    alike = (steps / steps.std().replace(0, np.nan)).to_numpy().ravel()
    if abs(pd.Series(alike).skew()) > .6:
        return 1.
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
            out.append(Table(name, on.set_axis(["day", *things, "on"], axis=1), {"day": "when", "on": "ahead"} | {c: "thing" for c in things}, "series", 1.))
    return out


def last_day(t, column):
    """The last day a column covers."""
    if t.shape == "events":
        return t.rows[column].max()
    return t.rows.loc[t.rows[column].notna(), t.columns("when")[0]].max() + pd.Timedelta(days=round(t.step) - 1)


def filled_later(t, column):
    """Is a date missing from the newest rows only? Then it is written down when it happens, so it is not a promise."""
    start, blank = t.rows[stages(t)[0]], t.rows[column].isna()
    return blank.any() and start[blank].median() > start.quantile(.9)


def find_today(tables, clock):
    """The day that fits the most files. Each file says: this is my last day, and my next row is not due yet."""
    fits = {}
    for t in tables:
        if t.shape == "series":
            start, days = t.rows[t.columns("when")[0]].min(), [last_day(t, c) for c in t.columns("number")]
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


def read(files, clock=None):
    """All files, as tables, and the day they were made. `files` maps a name to a DataFrame of raw values.

    `clock` is the date on the computer, if it is known. Nothing that really happened can be later.
    """
    raws = {}
    for name, raw in files.items():             # files with the same headings are one table in several parts
        raws.setdefault(tuple(sorted(map(str, raw.columns))), []).append((name, raw))
    raws = {parts[0][0]: pd.concat([raw for _, raw in parts], ignore_index=True) for parts in raws.values()}

    def first_look(raw):
        columns = {c: read_column(raw[c]) for c in raw}
        return Table("", pd.DataFrame({c: v for c, (_, v) in columns.items()}), {c: k for c, (k, _) in columns.items()})

    known = lambda tables: [set(labels(t.rows[c])) for t in tables for c in t.columns("thing")]
    looked = {name: first_look(raw) for name, raw in raws.items()}
    for t in looked.values():
        find_codes(t, known(looked.values()))
    everything = known(looked.values())
    tables = []
    for name, raw in raws.items():
        long = unfold(raw.drop(columns=looked[name].columns("ignore")), everything)
        table = first_look(long) if "(heading)" in long else looked[name]
        table.name = name
        tables.append(table)
    for _ in range(2):                          # twice, as codes found in one file help to find them in another
        everything = known(tables)
        for t in tables:
            find_codes(t, everything)

    for t in tables:
        for c in t.columns("thing"):
            t.rows[c] = labels(t.rows[c])
        drop_totals(t)
        when, things = t.columns("when"), t.columns("thing")
        if not when:
            t.shape = "facts" if any(t.rows[c].is_unique for c in things) else "links"
        elif len(when) == 1 and t.columns("number") and not t.rows.duplicated(when + things).any():
            t.shape = "series"
            days = np.sort(t.rows[when[0]].unique())
            t.step = float(np.median(np.diff(days)) / np.timedelta64(1, "D"))
        else:
            t.shape = "events"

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
                else:
                    like = level_or_amount(t, c)
                    t.kind[c] = "level" if like > .5 else "amount"
                    if .35 < like < .6 or t.rows[t.rows[c].notna()][t.columns("when")[0]].nunique() < 12:
                        t.unsure.add(c)
        for c in t.columns("number"):
            t.kind[c] = "fixed"
            if len(tables) == 1 and whole(t.rows[c]) and t.rows[c].nunique() < len(t.rows) / 10:
                t.unsure.add(c)                 # with no other file to compare with, a whole number could be a code
    if lists and fits:
        others, dates = known(tables), [t.rows[c] for t in tables + lists for c in t.columns("when")]
        days = pd.date_range(min(d.min() for d in dates), max(today + pd.Timedelta(days=AHEAD), *(t.rows[stages(t)[1]].max() for t in lists)))
        tables += [table for t in lists for table in periods(t, others, days)]
    return tables, today
