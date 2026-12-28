"""Tables: your files as the agents see them, and how rows become a table of dates x things.

    run = Run(folder)
    run.table("sales")                      one of your files, with the kind of every column
    run.wide(number)                        dates x things
    run.at(day)                             the same run, but as it would have looked at the end of an earlier day
"""
import copy
from dataclasses import dataclass, field, replace
from itertools import product

import numpy as np
import pandas as pd

from .cells import labels, to_numbers
from .dates import DAY, ends, place_in
from .folder import Folder, load, save, slug

GONE = 4                                        # steps without a reading, before a level is taken to be nothing
ROOM = 16_000_000                               # numbers in the large tables that an agent keeps: 128 MB
DAYS = 5                                        # earlier days that it keeps the tables of
WEEKLY = 7                                      # days in a step, for rows with a date each, such as orders


@dataclass
class Table:
    """One of your files."""
    name: str
    rows: pd.DataFrame
    kind: dict                                  # column -> when, thing, amount, level, ahead, named, fixed or ignore
    shape: str = ""                             # series, events, links or facts
    step: float = 0.                            # days between dates, in a series
    unsure: set = field(default_factory=set)    # columns that a person should confirm
    left_out: dict = field(default_factory=dict)        # column -> why it is not looked at
    asks: list = field(default_factory=list)    # questions about lines that look odd

    def columns(self, *kinds):
        return [c for c in self.rows if self.kind.get(c) in kinds]

    def codes(self, column):
        """Which thing is on each row, as a number, and the names. -1 is none."""
        c = self.rows[column].cat
        return c.codes.to_numpy().astype(np.int64), np.asarray(c.categories, dtype=object)

    def stages(self):
        """The real dates of rows that start and end, from first to last."""
        when = self.columns("when")
        return when if len(when) < 2 else sorted(when, key=lambda c: (self.rows[c] - self.rows[when[0]]).mean())

    def promised(self, column):
        """The real date that a planned or promised one is about: the one that comes closest to it, and never the first."""
        return min(self.stages()[1:], key=lambda c: (self.rows[c] - self.rows[column]).abs().median())


@dataclass(frozen=True)
class Number:
    """A number for each date and thing: a column of a series, or rows with a date that are counted or added up."""
    table: str
    column: str
    when: str
    things: tuple = ()
    events: bool = False

    def __str__(self):
        return f"{self.table}.{self.column or 'count'}" + (f" by {self.when}" if self.events else "")


class Run(Folder):                              # `whole` is the run that this is an earlier day of
    def keep(self, key, work):
        """A large table that is made once, for as long as there is room for it. The one that nobody asked for the longest time goes first. All earlier days share that room."""
        kept, key = (self.whole or self).__dict__.setdefault("large", {}), (self.whole and self.today, *key)
        out = kept.pop(key) if key in kept else work()
        kept[key] = out                                         # now it is the newest
        while len(kept) > 1 and sum(t.size for t in kept.values()) > ROOM:
            del kept[next(iter(kept))]
        return out

    def at(self, day):
        """The same run as it would have looked at the end of an earlier day. Nothing after that day is there, except what was known in advance, and that no further ahead than it is today."""
        day = min(pd.Timestamp(day), self.today)
        if ("day", day) not in self.kept:
            self.family("", "")                                 # now it knows which columns are about the same things
            past = copy.copy(self)
            past.kept, past.whole, past.day = {"families": self.kept["families"]}, self, day
            for old in [key for key in self.kept if key[0] == "day"][:1 - DAYS]:
                del self.kept[old]
            self.kept["day", day] = past
        return self.kept["day", day]

    @property
    def today(self):
        """The last day that the files know about."""
        if self.whole is not None:
            return self.day
        if "today" not in self.kept:
            self.kept["today"] = pd.Timestamp(self.about("today"))
        return self.kept["today"]

    def names(self):
        return list(self.read("tables").file)

    def before(self):
        """The newest run that knew fewer days than this one, with everything that it wrote down. None if there is none, or if its tables are gone."""
        if "before" not in self.kept:
            earlier = [r for r in self.earlier_runs() if r.about("today") and pd.Timestamp(r.about("today")) < self.today and (r.folder / "tried").exists()]
            ended = [r for r in earlier if (r.folder / "page.html").exists()]                   # a run that was stopped halfway has little to compare with
            self.kept["before"] = (ended or earlier or [None])[0]
        return self.kept["before"]

    def table(self, name):
        if name not in self.kept and self.whole is not None:
            self.kept[name] = until(self.whole.table(name), self.today, self.whole.today)
        if name not in self.kept:
            what, about = self.read("columns"), self.read("tables").set_index("file").loc[name]
            mine = what[what.file == name]
            kind = dict(zip(mine.column, mine.kind))
            self.kept[name] = Table(name, self.rows(name, kind), kind, about["shape"], about.step, set(mine.column[mine.sure == "no"]))
        return self.kept[name]

    def rows(self, name, kind):
        """The rows of a file. The quick copy is used if it can be read, and otherwise the plain one."""
        rows, quick = load(self.folder / "rows", name)
        if quick:
            return rows
        dates = [c for c in rows if kind[c] == "when" or kind[c] == "ahead" and rows[c].str.match(r"\d{4}-\d\d-\d\d").any()]
        return pd.DataFrame({c: pd.to_datetime(rows[c], errors="coerce") if c in dates else labels(rows[c]) if kind[c] in ("thing", "state", "named", "ignore")
                             else to_numbers(rows[c]) for c in rows})

    def put(self, table):
        """Keeps the rows of a file, for everybody else."""
        save(self.folder / "rows", table.name, table.rows)
        self.kept[table.name] = table

    def describe(self, tables):
        """Writes down what the files and their columns are."""
        day = lambda t, best: best([t.rows[c].min() if best is min else t.rows[c].max() for c in t.columns("when")], default=pd.NaT)
        self.write("tables", [(t.name, t.shape, t.step, len(t.rows), day(t, min), day(t, max)) for t in tables])
        self.write("columns", [(t.name, c, t.kind[c], "no" if c in t.unsure else "yes") for t in tables for c in t.rows])

    def family(self, table, column):
        """Columns that hold the same things share a family. Without the Linker, that goes by their names."""
        if "families" not in self.kept:
            self.kept["families"] = {(r.file, r.column): r.family for r in self.read("things").itertuples()}
        known, file = self.kept["families"], table.split(": ")[0]       # "promotions: spring" came out of the file "promotions"
        return known.get((file, column), f"{file}.{column}") if known else column

    def context(self, table):
        """What the lists say about the things in this file, as {(thing column, fact): {thing: fact}}."""
        out, mine = {}, self.table(table)
        for t in map(self.table, self.names()):
            for name in [c for c in t.columns("thing") if t.shape == "facts" and t.name != table and t.rows[c].is_unique]:
                for c in mine.columns("thing"):
                    if self.family(table, c) == self.family(t.name, name):
                        facts = [f for f in t.columns("thing") if f != name and 1 < t.rows[f].nunique() < len(t.rows)]
                        out |= {(c, f): dict(zip(t.rows[name], t.rows[f].astype(object))) for f in facts}
        return out

    def called(self, n, things):
        """What the files say about each of these things of a number, as {name: one for each thing}: its store, its item, and the family of that item."""
        out = {c: things.get_level_values(k).to_numpy(object) for k, c in enumerate(n.things)}
        for (c, fact), facts in self.context(n.table).items():
            if c in n.things and fact not in out:
                out[fact] = np.array([facts.get(x) for x in things.get_level_values(n.things.index(c))], dtype=object)
                out[fact][pd.isna(out[fact])] = "(not in the list)"
        return out

    def groups(self, n, things=None):
        """Every way to put the things of a number together that the files know of, as {name: the group of each thing}: each store, and each family of its items."""
        out = self.called(n, self.wide(n).columns if things is None else things)
        return {name: g for name, g in out.items() if 1 < len(set(g)) < len(g) and not (len(n.things) == 1 and name in n.things)}

    def belongs(self, n, by, group, things):
        """Which of these things of a number belong to a group? `by` and `group` can hold two names at once, as in family|region and "snacks, North"."""
        use, ways = np.ones(len(things), bool), self.called(n, things) if by else {}
        for way, value in zip(by.split("|"), [group] if "|" not in by else group.split(", ")) if by else ():
            use &= ways[way].astype(str) == value
        return use

    def names_on(self, file, column, grid):
        """The name that a file gives to each step of a grid, such as a holiday, or nothing. A week with a named day in it has that name."""
        t = self.table(file)
        days = t.rows.set_index(t.columns("when")[0])[column].astype(object).dropna().sort_index()
        at, inside = place_in(days.index, grid)
        return days[inside].groupby(at[inside]).first().reindex(range(len(grid))).set_axis(grid)

    # Numbers

    def numbers(self, *kinds):
        """Every number of these kinds in the series, and with "amount" also rows with a date, such as orders, counted and added up."""
        out = []
        for t in map(self.table, self.names()):
            things = tuple(t.columns("thing"))
            if t.shape == "series":
                out += [Number(t.name, c, t.columns("when")[0], things) for c in t.columns(*kinds)]
            elif t.shape == "events" and "amount" in kinds and t.stages():
                out += [Number(t.name, c, t.stages()[0], things, True) for c in [""] + t.columns("fixed")]
        return out

    def number(self, name):
        """The number with this name, with the things that the Judge wants it for."""
        for r in self.read("numbers").itertuples():
            if r.number == name:
                return Number(r.file, r.column, r.when, tuple(filter(None, r.things.split("|"))), r.events == "yes")
        return next(n for n in self.numbers("amount", "level", "ahead") if str(n) == name)

    def flows(self, like, step=99):
        """Every number of things that really happened, in series and in rows with a date, for the same kinds of things as `like` is about. No step may be longer than this."""
        want = [self.family(like.table, c) for c in like.things]
        for t in map(self.table, self.names()):
            if t.shape not in ("series", "events") or t.step > step:
                continue
            places = [[c for c in t.columns("thing") if self.family(t.name, c) == f] for f in want]
            columns = t.columns("amount", "level") if t.shape == "series" else [""] + [c for c in t.columns("fixed") if pd.api.types.is_numeric_dtype(t.rows[c])]
            for things in product(*places):
                yield from (Number(t.name, c, when, things, t.shape == "events") for when, c in product(t.columns("when"), columns))

    def other(self, row):
        """The other number of a connection, a line of the table `connections`."""
        table, _, rest = row.other.partition(".")
        while table not in self.names():        # a dot in the name of a file
            more, _, rest = rest.partition(".")
            table += "." + more
        column, by, when = rest.rpartition(" by ") if self.table(table).shape == "events" else (rest, "", self.table(table).columns("when")[0])
        return Number(table, "" if by and column == "count" else column, when, tuple(filter(None, row.things.split("|"))), bool(by))

    def is_level(self, n):
        return self.table(n.table).kind.get(n.column) == "level"

    def step(self, n):
        return WEEKLY if n.events else self.table(n.table).step

    def wide(self, n, grid=None, late=False, average=False):
        """Dates x things, added up or averaged, and nothing where the file says nothing. On a grid, each date belongs to the step it falls in, or with `late` to the next one."""
        return pivot(self.table(n.table), n, grid, late, average) if grid is not None else self.keep((n, average), lambda: self.made_wide(n, average))

    def made_wide(self, n, average):
        t = self.table(n.table)
        if self.whole is None or t.shape != "series":
            return pivot(t, n, None, False, average)
        out = self.whole.wide(n, average=average)               # that is quicker than making it again
        out = out[:t.rows[n.when].max()] if t.kind.get(n.column) == "ahead" else out[ends(out.index, t.step) <= self.today]
        return out.loc[:, out.notna().any().to_numpy()]

    def history(self, n):
        """What really happened until today, in complete steps. Where the file says nothing, an amount is 0, and a level stays what it was, unless nothing comes any more."""
        return self.keep((n, "history"), lambda: self.made_history(n))

    def made_history(self, n):
        y = self.wide(n, self.weeks(n)) if n.events else self.wide(n)
        y = y if n.events else y[y.notna().any(axis=1).to_numpy() & (ends(y.index, self.step(n)) <= self.today)]
        return y.ffill().where(y.ffill(limit=GONE).notna() | y.bfill().notna()).fillna(0) if self.is_level(n) else y.fillna(0)

    def weeks(self, n):
        """The weeks for rows that have a date each. The last one ends today."""
        many = max(((self.today - self.table(n.table).rows[n.when].min()).days + 1) // WEEKLY, 1)
        return pd.date_range(self.today + DAY - pd.Timedelta(days=WEEKLY * many), periods=many, freq=f"{WEEKLY}D")

    # Forecasts

    def try_file(self, number, method, day, quick=False):
        """Where the forecast by one method lies, made at the end of one day. A quick one is about a part of the things only."""
        return self.folder / "tried" / slug(number) / f"{slug(method)}-{pd.Timestamp(day):%Y-%m-%d}{'-quick' if quick else ''}.quick"

    def tried(self, number, method, quick=False):
        """What a method said today about each date to come, as dates x things. None if it was not asked, or failed."""
        file = self.try_file(number, method, self.today, quick)
        return pd.read_pickle(file) if file.exists() else None

    def forecast(self, number):
        """What the method that got the job says about a number, for every date to come and every thing, with what a person wants different about it. None if there is no forecast of it."""
        if len(file := (d := self.read("directed")).file[d.number == number]):
            return pd.read_pickle(self.folder / file.iloc[0])
        chosen = self.read("chosen")
        method = next(iter(chosen.method[chosen.number == number]), None)
        return None if method is None else self.tried(number, method)


def until(t, day, today):
    """What a file would have held at the end of an earlier day. Rows that are in the order of their dates are only looked at, and not copied."""
    if t.shape not in ("series", "events") or not t.columns("when"):                    # lists, and dates that are all known in advance
        return t
    rows, when = t.rows, t.columns("when")
    if t.shape == "events":
        began = t.stages()[0]
        rows = first_rows(rows, began, day)
        return replace(t, rows=rows.assign(**{c: rows[c].where(rows[c] <= day) for c in when if c != began}))
    dates = np.sort(rows[when[0]].dropna().unique())
    done = dates[ends(dates, t.step) <= day]
    done = done[-1] if len(done) else dates[0] - DAY
    if not t.columns("ahead", "named"):
        return replace(t, rows=first_rows(rows, when[0], done))
    some = first_rows(rows, when[0], day + (rows[when[0]].max() - today))
    past = (some[when[0]] <= done).to_numpy()
    return replace(t, rows=some.assign(**{c: some[c].where(past) for c in t.columns("amount", "level")}))


def first_rows(rows, when, day):
    """The rows until a day, and that day too."""
    if rows[when].is_monotonic_increasing:
        return rows.iloc[:rows[when].searchsorted(day, "right")]
    return rows[(rows[when] <= day).to_numpy()]


def pivot(t, n, grid=None, late=False, average=False):
    """The rows of a table as dates x things, for one of its numbers. See `Run.wide`."""
    day, dates = pd.factorize(t.rows[n.when], sort=True)
    use = day >= 0
    if grid is not None:
        at, inside = place_in(pd.DatetimeIndex(dates), grid, late)
        day, use = at[day], use & inside[day]
    place, codes = np.zeros(len(t.rows), dtype=np.int64), [t.codes(c) for c in n.things]
    for code, names in codes:
        place = place * (len(names) + 1) + code
        use = use & (code >= 0)
    use = np.flatnonzero(use)
    at, some = (day[use], None) if grid is not None else pd.factorize(day[use], sort=True)
    dates = grid if grid is not None else dates[some]
    place, there = pd.factorize(place[use], sort=True)
    levels = []
    for code, names in reversed(codes):
        levels.insert(0, names[there % (len(names) + 1)])
        there = there // (len(names) + 1)
    things = pd.Index(["all"]) if not levels else pd.Index(levels[0], name=n.things[0]) if len(levels) == 1 else pd.MultiIndex.from_arrays(levels, names=n.things)
    value = t.rows[n.column].to_numpy(float)[use] if n.column else np.ones(len(use))
    known, cell = ~np.isnan(value), at * len(things) + place
    total, count = (np.bincount(cell[known], w, minlength=len(dates) * len(things)).reshape(len(dates), len(things)) for w in (value[known], None))
    return pd.DataFrame(np.where(count > 0, total / np.where(average, np.maximum(count, 1), 1), np.nan), pd.DatetimeIndex(dates), things)
