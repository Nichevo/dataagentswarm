"""Reader: works out what each column is, from its values alone.

Reads   arranged, and the text of every file
Writes  tables, columns, left_out, the last day that the files know about, and the rows of every file in the folder `rows`
Cares   that nothing is lost, and nothing is counted twice

A column is one of
    when      dates
    thing     who, what or where: a label or a code that keeps coming back
    amount    a number that adds up over time. Each day starts again from nothing
    level     a reading at one moment. If yesterday was high, today is high too
    ahead     a number or a date that is known in advance, such as a plan or a promise
    state     a label that says how far a row is, such as "delivered" or "cancelled". It will be another one tomorrow, so nothing is split up by it
    named     a label for some dates, such as the name of a holiday
    fixed     a number that belongs to one row, such as the size of an item or of an order
    ignore    empty, always the same, different on every row, or only another way to write the date
and a file is one of
    series    numbers for each date, and for each thing if there are any
    events    rows with a start date, and often later dates
    links     which things go with which
    facts     one row for each thing, such as the family it belongs to
"""
import re
from functools import cache
from itertools import combinations

import numpy as np
import pandas as pd

from ..tools.cells import labels, names_in, read_column, read_numbers, same_things, whole
from ..tools.dates import DAY, next_date, step_of
from ..tools.folder import alone, load
from ..tools.lasting import is_state
from ..tools.layouts import FIGURES, figure
from ..tools.spells import as_days, is_spells, named_days
from ..tools.tables import Number, Table, pivot

CLOSED = 3                                      # days in a row that a business may be shut
NEARLY = .8                                     # share of a column in a list that has to be numbers
NOT_NOW = r"safety|\bmin|\bmax|target|minimum|maximum|reorder"               # a stock that somebody wants to have, and not what is there
RARE = 12                                       # different labels for special days, at most
MONTHLY = 20                                    # days in a step
MANY = 1_000_000                                # numbers. Of a longer table, only a part of the things is looked at


def work(run):
    raws = {name: load(run.folder / "text", name)[0] for name in run.files()}
    try:
        tables, today = read(raws, pd.Timestamp(run.about("clock")), run.ahead, run.share)
    except Exception:                           # one of the files makes it impossible, so it is left out
        for name in list(raws):
            try:
                tables, today = read({n: r for n, r in raws.items() if n != name}, pd.Timestamp(run.about("clock")), run.ahead)
            except Exception:
                continue
            run.ask("Reader", name, f"{name} does not go together with the other files. Is it what you expect? Everything else went on without it.")
            break
        else:
            raise
    yours = [b for b in run.read("beliefs").itertuples() if b.kind == "column" and b.yours not in ("", "no")]
    for t in tables:
        for b in yours:
            if (column := b.about.removeprefix(f"{t.name}.")) in t.kind and b.about.startswith(f"{t.name}."):
                t.kind[column] = b.yours
                t.unsure.discard(column)
        run.put(t)
    run.describe(tables)
    run.write("left_out", [(t.name, c, why) for t in tables for c, why in t.left_out.items()])
    run.note("today", f"{today:%Y-%m-%d}")


def read(raws, clock, ahead, share=alone):
    """All files as tables, and the last day that they know about. Nothing that really happened can be later than the clock of the PC."""
    tables, names = [], {name: {c: names_in(raw[c]) for c in raw} for name, raw in raws.items()}
    held = [(name, c) for name, raw in raws.items() for c in raw]
    held = dict(zip(held, share("columns", held, lambda x: read_column(raws[x[0]][x[1]]))))
    for name, raw in raws.items():
        columns = {c: held[name, c] for c in raw}
        if all(k != "when" for k, _ in columns.values()):       # in a list, a few words between the numbers are most likely mistakes. The List checker looks at them
            columns = {c: read_column(raw[c], NEARLY) if k in ("label", "note") and not codes_elsewhere(names, name, c) else (k, v) for c, (k, v) in columns.items()}
        tables.append(Table(name, pd.DataFrame({c: v for c, (_, v) in columns.items()}), {c: {"label": "thing"}.get(k, k) for c, (k, _) in columns.items()}))
    for t in tables:                            # a name that is different on every row is a thing if another file uses it too
        for c in t.columns("note"):
            others = [names_in(o.rows[d]) for o in tables if o is not t for d in o.columns("thing", "note")]
            alone = len(tables) == 1 and not t.columns("when")
            t.kind[c] = "thing" if alone or any(same_things(names_in(t.rows[c]), other) for other in others) else "ignore"
    known = lambda some: [names_in(t.rows[c]) for t in some for c in t.columns("thing")]
    looks = [Look(t.rows) for t in tables]
    for turn in range(4):                       # again, as codes found in one file help to find them in another
        held = [(t, look.names(c)) for t, look in zip(tables, looks) for c in t.columns("thing")]
        lists = [(t, look.names(c)) for t, look in zip(tables, looks) if turn == 2 and not t.columns("when") for c in t.columns("number") if look.whole(c) and t.rows[c].is_unique]
        for t, look in zip(tables, looks):
            find_codes(t, look, [names for _, names in held], [names for o, names in held if o is not t], [names for o, names in lists if o is not t], turn == 3)
    for t in tables:
        only_the_date(t)
        for c in t.columns("thing", "named"):
            t.rows[c] = labels(t.rows[c])
    for t in tables:
        spell_out(t, known([o for o in tables if o is not t]))
        drop_totals(t)
        give_shape(t)
    for t in [t for t in tables if t.shape == "events"]:        # a list of items may say when each of them began
        if any(t.rows[c].is_unique and any(same_things(names_in(t.rows[c]), names_in(s.rows[d])) for s in tables if s.shape == "series" for d in s.columns("thing")) for c in t.columns("thing")):
            t.shape = "facts"
    spells = [t for t in tables if t.shape == "events" and is_spells(t)]
    tables = [t for t in tables if t not in spells]
    today = find_today(tables, clock)
    tables = [t.shape == "events" and named_days(t, known([o for o in tables if o is not t]), today, ahead) or t for t in tables]
    tables += [new for t in list(tables) for new in only_today(t, tables, today)]
    for t in tables:
        t.left_out |= {c: why_not(t, c) for c in t.rows if t.kind[c] == "ignore" and c not in t.left_out}
        t.rows = t.rows[[c for c in t.rows if t.kind[c] != "ignore"]]
        t.kind = {c: k for c, k in t.kind.items() if c in t.rows}
        judge_numbers(t, today, tables)
    for t in spells:
        tables += as_days(t, known(tables), min(o.rows[o.columns("when")[0]].min() for o in tables if o.columns("when")), today + ahead * DAY)
    return tables, today


# Things

def codes_elsewhere(names, name, c):
    """Are the few words between the numbers in this column codes, such as M04 between 1001 and 1002? Then a column of another file holds them too, next to the same numbers."""
    mine = names[name][c]
    words = set(pd.Series(sorted(mine), dtype=object)[lambda x: read_numbers(x).isna()])
    return any(len(words & other) > len(words) / 2 and same_things(mine, other) for file, columns in names.items() if file != name for other in columns.values())


class Look:
    """What is in the columns of a table, worked out once."""

    def __init__(self, rows):
        self.names, self.whole, self.many = (cache(lambda c, what=what: what(rows[c])) for what in (names_in, whole, pd.Series.nunique))


def find_codes(t, look, known, others, lists, last):
    """Which whole numbers are codes for things? Those another file uses as things, or those that name the rows of each date."""
    rows, when = t.rows, t.columns("when")
    numbers = sorted((c for c in t.columns("number") if look.whole(c)), key=look.many)
    for c in numbers:
        values = look.names(c)
        every = values in known or values in lists and not rows[c].is_unique            # a list that runs from 1 can also be numbered by row, so there it has to be all of them
        if len(values) >= 5 and (every or any(len(values & things) >= .8 * len(values) for things in known)) and not (when and is_amount(t, c, every)):
            t.kind[c] = "thing"
    for c in t.columns("thing") if when else []:
        if rows[c].is_unique and not any(same_things(look.names(c), other) for other in others):
            t.kind[c] = "ignore"                # next to a date, a label that never comes back is a reference
    if len(when) == 1:
        key, few = when + t.columns("thing"), [c for c in numbers if t.kind[c] == "number" and look.many(c) <= len(rows) / 5]
        for many in range(1, 4) if few and rows.duplicated(key).any() else []:
            fits = [list(cs) for cs in combinations(few[:8], many) if not rows.duplicated(key + list(cs)).any()]
            back = {tuple(cs): len(rows[key[1:] + cs].drop_duplicates()) for cs in fits}      # codes come back on every date. With an amount among them, they do not
            if fits and min(back.values()) <= len(rows) / 5:
                t.kind.update({c: "thing" for c in min(back, key=back.get)})
                break
    events = len(when) > 1 or len(when) == 1 and rows.duplicated(when + t.columns("thing")).any()
    for c in t.columns("number"):
        if look.whole(c) and look.many(c) == len(rows) and (events or rows[c].max() - rows[c].min() < 2 * len(rows)):
            counts = when or rows[c].min() <= 1                                 # row and order numbers never repeat. In a list of things, a code may not either
            t.kind[c] = "thing" if not counts else "ignore" if last else t.kind[c]                  # stores can also run from 1, so first see if another file has them


def is_amount(t, c, every):
    """Is this an amount, although its values are codes of something too? If stores have the numbers 1 to 60, a week with 5 sales looks like store 5. `every` says that it has every code of a list.

    In a file with one line for each date and thing, an amount is another one nearly every time, and most codes are not. Small amounts come up more often than large ones, while a code has no reason to.
    And only by chance does an amount have exactly the codes of a list, from the first to the last.
    """
    others, value = [o for o in t.columns("when")[:1] + t.columns("thing") if o != c], t.rows[c]
    often = value.value_counts()
    small = len(often) >= 8 and often.index.to_series().corr(often, method="spearman") < -.8
    if t.rows.duplicated(others).any():
        return small and not every
    same = t.rows.sort_values(others[0]).groupby(others[1:], observed=True)[c] if others[1:] else t.rows.sort_values(others[0])[[c]].groupby(lambda _: 0)[c]
    another = float((same.diff().fillna(0) != 0).mean())
    return another >= .5 and not every or small and another >= .05


def only_the_date(t):
    """In a file with one row for each date, a label can only be about the date. It is ignored if it is only another way to write the date, and it is a name if most dates have none."""
    when = t.columns("when")
    if len(when) != 1 or not t.rows[when[0]].is_unique or len(t.rows) < 30:
        return
    for c in t.columns("thing", "number"):
        there = t.rows[t.rows[c].notna()]
        seen, values = there[when[0]].dt, there[c].astype(str).to_numpy()
        parts = seen.dayofweek, seen.month, seen.year, seen.day, seen.quarter, seen.isocalendar().week.astype(int), seen.dayofyear
        if any(len(set(values)) == part.nunique() == len(set(zip(values, part))) for part in parts):
            t.kind[c] = "ignore"
        elif t.kind[c] == "thing" and len(there) < len(t.rows) / 2:
            t.kind[c] = "named"


def spell_out(t, known):
    """A label that is nearly always the same, and now and then something else for a day, such as the kind of holiday, says something about that day.

    It is no thing with numbers of its own. Each of the rare labels becomes a number: 1 on the days that have it, and 0 on all others.
    """
    when = t.columns("when")
    for c in t.columns("thing") if len(when) == 1 else []:
        others, label = [o for o in t.columns("thing") if o != c], t.rows[c].astype(object).fillna("").astype(str)
        often = label.value_counts(normalize=True)
        elsewhere = max(map(len, often.index)) > 1 and any(same_things(names_in(t.rows[c]), other) for other in known)               # single letters are the same by accident
        if not 2 <= len(often) <= RARE or often.iloc[0] < .8 or not others or elsewhere or t.rows.duplicated(when + others).any():
            continue
        if (t.rows[others].assign(label=label).groupby(others, observed=True).label.nunique() > 1).mean() >= .5:         # otherwise it belongs to the thing, and not to the day
            t.rows = t.rows.drop(columns=c).assign(**{f"{c}: {name}": (label == name).astype(float) for name in often.index[1:]})
            t.kind = {k: v for k, v in t.kind.items() if k != c} | {f"{c}: {name}": "special" for name in often.index[1:]}


def drop_totals(t):
    """A row that equals the sum of the others is a total, and not a thing."""
    when, things, numbers = t.columns("when"), t.columns("thing"), t.columns("number")
    for c in things if len(when) == 1 and numbers else []:
        others = when + [o for o in things if o != c]
        rows = t.rows if len(t.rows) < MANY else t.rows[t.rows[when[0]] >= np.sort(t.rows[when[0]].unique())[-30:][0]]
        one = rows.groupby(others + [c], observed=True, sort=False)[numbers[0]].sum().reset_index(name="(value)")
        all_ = one.groupby(others, observed=True, sort=False)["(value)"].transform("sum")
        one, all_ = one[all_ > 0], all_[all_ > 0]
        twice = one[c][(2 * one["(value)"] - all_).abs() <= .01 * all_].value_counts() / max(len(one[others].drop_duplicates()), 1)
        if one[c].nunique() > 2 and len(total := twice[twice > .95].index):
            many = int(t.rows[c].isin(total).sum())
            t.left_out[f"{c}: {', '.join(map(str, total[:3]))}"] = f"{many:,} {'line is' if many == 1 else 'lines are'} the sum of the others"
            t.rows = t.rows[~t.rows[c].isin(total)].reset_index(drop=True)
            t.rows[c] = labels(t.rows[c])


def why_not(t, c):
    """Why nobody looks at this column."""
    there = t.rows[c].dropna()
    if there.nunique() < 2:
        return "empty" if there.empty else f"always “{there.iloc[0]}”"
    if there.is_unique or there.nunique() > .5 * len(there):
        return "another one on nearly every line, such as a number of the line or a note"
    return "it says nothing that the date does not say" if t.columns("when") else "it says nothing that the other columns do not say"


def give_shape(t):
    when, things = t.columns("when"), t.columns("thing")
    if not when:
        t.shape = "facts" if any(t.rows[c].is_unique for c in things) else "links"
    elif len(when) == 1 and t.columns("number") and not t.rows.duplicated(when + things).any():
        t.shape, t.step = "series", step_of(np.sort(t.rows[when[0]].dropna().unique()))
        if t.step > MONTHLY and t.rows[when[0]].dropna().dt.is_month_end.all():              # 31 January stands for January, and not for the days after it
            t.rows[when[0]] = t.rows[when[0]].dt.to_period("M").dt.start_time
    else:
        t.shape = "events"


# Dates

def last_day(t, column):
    """The last day that a column covers."""
    return t.rows[column].max() if t.shape == "events" else next_date(last_step(t, column), t.step) - DAY


def last_step(t, column):
    """The first day of the last step that a series says something about."""
    return t.rows[t.columns("when")[0]][t.rows[column].notna()].max()


def only_today(t, tables, today):
    """A list of what is in stock right now has no date in it. It gets the date of today, as a table of its own if the list says more than that. The numbers cannot tell, so a word has to."""
    things = t.columns("thing")
    known = any(same_things(names_in(t.rows[c]), names_in(o.rows[d])) for o in tables if o.shape in ("series", "events") for c in things for d in o.columns("thing"))
    stocks = [c for c in t.columns("number") if (figure(c) or figure(t.name)) == "stock" and not re.search(NOT_NOW, f"{c} {t.name}", re.I)]
    if t.columns("when") or not known or not stocks:
        return []
    key = next(([c] for c in things if t.rows[c].is_unique), things)
    if t.rows.duplicated(key).any():
        return []
    rest = [c for c in t.columns("thing", "number") if c not in key + stocks]
    new = Table(t.name if not rest else f"{t.name} today", t.rows[key + stocks].assign(date=today), dict.fromkeys(key, "thing") | dict.fromkeys(stocks, "level") | {"date": "when"}, "series", 1.)
    if not rest:
        tables.remove(t)
    t.kind.update(dict.fromkeys(stocks, "ignore"))
    t.left_out |= dict.fromkeys(stocks, f"it is how much there is today, so it is in a table of its own, {new.name}")
    return [new]


def filled_later(t, column):
    """Is a date missing from the newest rows only? Then it is written down when it happens, so it is not a promise."""
    start, blank = t.rows[t.stages()[0]], t.rows[column].isna()
    return blank.any() and start[blank].median() > start.quantile(.9)


def find_today(tables, clock):
    """The day that fits the most files. Each file says: this is my last day, and my next row is not due yet."""
    fits = []
    for t in tables:
        if t.shape == "series":
            start, days = t.rows[t.columns("when")[0]].min(), [last_day(t, c) for c in t.columns("number", "special")]
            last, step = min(d for d in days if d >= start + (max(days) - start) / 2), t.step     # columns that go on for longer may be plans
        elif t.shape == "events":
            first, *later = t.stages()
            last = max(last_day(t, c) for c in [first] + [c for c in later if filled_later(t, c)])
            step = pd.Series(np.sort(t.rows[first].dropna().unique())).diff().quantile(.95) / DAY
        else:
            continue
        fits.append((last, last + DAY * (np.nan_to_num(step) + CLOSED)))
    votes = {day: sum(a <= day <= b for a, b in fits) for day, _ in fits if day <= clock}
    return min(votes, key=lambda day: (-votes[day], day), default=clock.normalize())


def judge_numbers(t, today, tables):
    """Whatever goes further than today is a plan or a promise. The other numbers of a series are amounts or levels."""
    if t.shape == "events":
        first, *later = t.stages()
        sure = any(filled_later(t, c) for c in later) or sum(o.shape in ("series", "events") for o in tables) > 1
        for c in t.columns("when"):
            if last_day(t, c) > today:
                t.kind[c] = "ahead"
                t.unsure |= set() if sure else {c}
            elif c != first and t.rows[c].notna().all():
                t.unsure.add(c)                 # nothing still to come, and nothing after today: did it happen, or is it a promise?
        for c in t.columns("thing") if len(t.stages()) > 1 else []:
            if is_state(t, c) and not any(same_things(names_in(t.rows[c]), names_in(o.rows[d])) for o in tables if o is not t and o.shape != "events" for d in o.columns("thing")):
                t.kind[c] = "state"
                t.unsure.add(c)
    for c in t.columns("number") if t.shape == "series" else []:
        if last_step(t, c) > today:
            t.kind[c] = "ahead"
        else:
            like = level_or_amount(t, c)
            if t.step > MONTHLY or .35 < like < .6:                                          # within a month, stock is used up and filled again, so the numbers cannot tell. A word may
                like = {"stock": 1., "price": 1., "sales": 0., "supply": 0., "forecast": 0.}.get(figure(c) or figure(t.name), like)
            t.kind[c] = "level" if like > .5 else "amount"
            if .35 < like < .6 or t.rows.loc[t.rows[c].notna(), t.columns("when")[0]].nunique() < 12:
                t.unsure.add(c)
    flows = [t.rows[c].mean() for c in t.columns("amount") if figure(c) != "forecast"]
    for c in t.columns("level") if t.shape == "series" else []:                                  # a forecast is as smooth as a level, but about as large as what it is a forecast of
        if figure(c) == "forecast" and not re.search(FIGURES["stock"], c, re.I) and any(.5 < t.rows[c].mean() / flow < 2 for flow in flows if flow > 0):
            t.kind[c] = "amount"
    for c in t.columns("special"):
        if last_step(t, c) > today:
            t.kind[c] = "ahead"
    for c in t.columns("number", "special"):
        t.kind[c] = "fixed" if t.kind[c] == "number" else "ignore"
        if len(tables) == 1 and whole(t.rows[c]) and t.rows[c].nunique() < len(t.rows) / 10:
            t.unsure.add(c)                     # with no other file to compare with, a whole number could be a code


def level_or_amount(t, column):
    """How much a number behaves like a level, from 0 to 1, once the shape of the week and the year is taken out.

    It looks for three signs, because any one of them can mislead:
        memory      in an amount, one step up is followed by a step down. A level stays where it went
        distance    in an amount, next week is no closer to today than next month is. A level drifts away slowly
        lopsided    what is used up and filled again goes down in many small steps and up in a few big ones
    """
    wide = pivot(t, Number(t.name, column, t.columns("when")[0], tuple(t.columns("thing"))))
    wide = wide.iloc[:, ::max(wide.size // MANY, 1)].dropna(how="all").dropna(how="all", axis=1)
    there = wide.notna().to_numpy()
    between = np.logical_or.accumulate(there) & np.logical_or.accumulate(there[::-1])[::-1]     # things come and go. Only the holes in between count
    if there.sum() < between.sum() / 2:
        return 0.                               # rows that only appear when something happens are amounts
    if t.step < 2:
        wide = wide - wide.groupby(wide.index.dayofweek).transform("mean")
    if (wide.index[-1] - wide.index[0]).days >= 540:                                            # one smooth wave through the year
        angle = 2 * np.pi * wide.index.dayofyear.to_numpy() / 365.25
        wave = np.stack([np.ones(len(wide)), np.sin(angle), np.cos(angle)], axis=1)
        filled = np.where(wide.isna(), wide.mean(), wide)
        wide = wide - wave[:, 1:] @ np.linalg.lstsq(wave, filled, rcond=None)[0][1:]
    steps = wide.diff().iloc[1:]
    alike = (steps / steps.std().replace(0, np.nan)).to_numpy().ravel()
    alike = pd.Series(alike[np.abs(np.nan_to_num(alike)) > 1e-9])
    if abs(skew := alike.skew()) > .6 and np.sign(skew) * (.5 - (alike > 0).mean()) > .1:
        return 1.                               # a few giant steps are not enough. In sales they go up as often as down
    memory = np.clip(1 + 2 * (steps * steps.shift()).sum().sum() / max((steps ** 2).sum().sum(), 1e-9), 0, 1)
    apart = np.array([(wide.diff(k) ** 2).mean().to_numpy() for k in (1, 2, 3, 4)])
    start = np.clip(np.polyfit((1, 2, 3, 4), np.nan_to_num(apart), 1)[1] / np.maximum(np.nan_to_num(apart[0]), 1e-9), 0, 1)
    return float(memory + 1 - np.average(start, weights=np.nan_to_num(wide.var().to_numpy()) + 1e-9)) / 2
