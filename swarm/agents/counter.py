"""Counter: adds up and counts, and does nothing clever.

Reads   tables, columns, things, and the rows of every file
Writes  counts
Cares   that a number is exactly right, or is not there at all

What can be counted follows from the kind of a column, so nobody has to say what a file is about:

    sum         an amount over the last four weeks, or the last month if there is one number a month, for everything together and for each group. A level is added up over things, but never over time:
                the stock of Monday plus the stock of Tuesday is no stock
    different   how many different things have something going on? Not how many are in the list
    open        how many rows have started and not ended? That is the order book, or the backlog
    late        and how many of those are past the day that was promised?

Each number is there for now, a year ago and five years ago. If a file does not go back that far there is no number.
"""
import numpy as np
import pandas as pd

from ..tools.dates import DAY, step_of

SPAN = 28                                       # days that an amount is added up over
YEARS = {0: "now", 1: "year_ago", 5: "five_years_ago"}
MOST = 200                                      # groups. With more, nobody would read them one by one


def work(run):
    found = {}
    for n in run.numbers("amount", "level"):
        if not n.events:
            series(run, n, found)
    for name in [name for name in run.names() if run.table(name).shape == "events"]:
        events(run, run.table(name), found)
    run.write("counts", [dict(zip(("what", "file", "column", "by", "group"), key)) | values for key, values in found.items()])


def moment(dates, today, years, need):
    """Where in these dates is "so many years ago"? It is the same weekday, so weeks are held against weeks. None if the file starts later, or if fewer than `need` days come before it."""
    last = dates.searchsorted(today, "right") - 1
    step = step_of(dates[max(last - 50, 0):last + 1])
    at = dates.searchsorted(dates[last] - 7 * round(years * 365.25 / 7) * DAY, "right") - 1 if step <= 7 else last - years * round(365.25 / step)
    return None if at < 0 or (dates[at] - dates[0]).days + step < need else at


def add(found, key, years, value):
    found.setdefault(key, {})[YEARS[years]] = float(value)


def series(run, n, found):
    level = run.is_level(n)
    x = run.wide(n) if level else run.history(n)                    # an amount only counts in steps that are over
    ways = {"": np.full(x.shape[1], "")} | {by: g for by, g in run.groups(n).items() if len(set(g)) <= MOST}
    for years in YEARS:
        if not len(x) or (at := moment(x.index, run.today, years, 0 if level else SPAN)) is None:
            continue
        first = x.index.searchsorted(x.index[at] - SPAN * DAY, "right")
        value = np.nan_to_num(x.to_numpy()[at]) if level else np.nansum(x.to_numpy()[first:at + 1], axis=0)
        for by, group in ways.items():
            for name, total in pd.Series(value).groupby(group).sum().items():
                add(found, ("sum", n.table, n.column, by, name), years, total)
            for k, thing in enumerate(n.things):
                if thing != by:
                    here = pd.DataFrame(dict(thing=x.columns.get_level_values(k), group=group))[value > 0]
                    for name, many in here.groupby("group").thing.nunique().items():
                        add(found, ("different", n.table, thing, by, name), years, many)


def events(run, t, found):
    """What has started, and did not get to its end yet: how many rows, and what they add up to. Also how much of it is past its promise."""
    dates = t.stages()
    if len(dates) < 2 or not t.rows[dates[-1]].isna().any():
        return
    first, due = dates[0], t.columns("ahead")
    ways = {"": pd.Series("", t.rows.index)} | {c: t.rows[c].astype(object) for c in t.columns("thing") if t.rows[c].nunique() <= MOST}
    ways |= {fact: t.rows[c].astype(object).map(facts) for (c, fact), facts in run.context(t.name).items() if len(set(facts.values())) <= MOST}
    numbers = ["", *[c for c in t.columns("fixed") if pd.api.types.is_numeric_dtype(t.rows[c])]]
    about = lambda c: min(dates[1:], key=lambda r: (t.rows[r] - t.rows[c]).abs().median())             # the step that a promise is about: the one that comes closest to it
    for until in [c for c in dates[1:] if t.rows[c].isna().any()]:
        for years in YEARS:
            day = run.today - DAY * round(years * 365.25 / 7) * 7
            if day < t.rows[first].min() + SPAN * DAY:
                continue
            is_open = (t.rows[first] <= day) & ~(t.rows[until] <= day)
            for what, mine in [("open", is_open)] + [("late", is_open & (t.rows[c] < day)) for c in due if about(c) == until]:
                for by, group in ways.items():
                    for c in numbers:
                        total = mine.groupby(group.to_numpy()).sum() if not c else t.rows[c].where(mine, 0).groupby(group.to_numpy()).sum()
                        for name, value in total.items():
                            add(found, (f"{what}: not {until}", t.name, c or "rows", by, name), years, value)
