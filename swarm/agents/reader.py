"""Reader: works out what each column is, from its values alone.

Reads   opened
Writes  tables, columns, the last day that the files know about, and the rows of every file in the folder `rows`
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
from itertools import combinations

import numpy as np
import pandas as pd

from ..tools.cells import labels, names_in, read_column, same_things, whole
from ..tools.dates import DAY, step_of
from ..tools.folder import load
from ..tools.lasting import is_state
from ..tools.tables import Number, Table, pivot

CLOSED = 3                                      # days in a row that a business may be shut
NEARLY = .8                                     # share of a column in a list that has to be numbers
RARE = 12                                       # different labels for special days, at most
MANY = 1_000_000                                # numbers. Of a longer table, only a part of the things is looked at


def work(run):
    raws = {name: load(run.folder / "text", name)[0] for name in run.read("opened").file}
    try:
        tables, today = read(raws, pd.Timestamp(run.about("clock")), run.ahead)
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
    run.note("today", f"{today:%Y-%m-%d}")


def read(raws, clock, ahead):
    """All files as tables, and the last day that they know about. Nothing that really happened can be later than the clock of the PC."""
    tables = []
    for name, raw in raws.items():
        columns = {c: read_column(raw[c]) for c in raw}
        if all(k != "when" for k, _ in columns.values()):       # in a list, a few words between the numbers are most likely mistakes. The List checker looks at them
            columns = {c: read_column(raw[c], NEARLY) if k in ("label", "note") else (k, v) for c, (k, v) in columns.items()}
        tables.append(Table(name, pd.DataFrame({c: v for c, (_, v) in columns.items()}), {c: {"label": "thing"}.get(k, k) for c, (k, _) in columns.items()}))
    for t in tables:                            # a name that is different on every row is a thing if another file uses it too
        for c in t.columns("note"):
            others = [names_in(o.rows[d]) for o in tables if o is not t for d in o.columns("thing", "note")]
            alone = len(tables) == 1 and not t.columns("when")
            t.kind[c] = "thing" if alone or any(same_things(names_in(t.rows[c]), other) for other in others) else "ignore"
    known = lambda some: [names_in(t.rows[c]) for t in some for c in t.columns("thing")]
    for turn in range(4):                       # again, as codes found in one file help to find them in another
        held = [(t, names_in(t.rows[c])) for t in tables for c in t.columns("thing")]
        lists = [(t, names_in(t.rows[c])) for t in tables if turn == 2 and not t.columns("when") for c in t.columns("number") if whole(t.rows[c]) and t.rows[c].is_unique]
        for t in tables:
            find_codes(t, [names for _, names in held], [names for o, names in held if o is not t], [names for o, names in lists if o is not t], turn == 3)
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
    for t in tables:
        t.rows = t.rows[[c for c in t.rows if t.kind[c] != "ignore"]]
        t.kind = {c: k for c, k in t.kind.items() if c in t.rows}
        judge_numbers(t, today, tables)
    for t in spells:
        tables += as_days(t, known(tables), min(o.rows[o.columns("when")[0]].min() for o in tables if o.columns("when")), today + ahead * DAY)
    return tables, today


# Things

def find_codes(t, known, others, lists, last):
    """Which whole numbers are codes for things? Those another file uses as things, or those that name the rows of each date."""
    rows, when = t.rows, t.columns("when")
    numbers = sorted((c for c in t.columns("number") if whole(rows[c])), key=lambda c: rows[c].nunique())
    for c in numbers:
        values = names_in(rows[c])
        every = values in known or values in lists and not rows[c].is_unique            # a list that runs from 1 can also be numbered by row, so there it has to be all of them
        if len(values) >= 5 and (every or any(len(values & things) >= .8 * len(values) for things in known)) and not (when and is_amount(t, c, every)):
            t.kind[c] = "thing"
    for c in t.columns("thing") if when else []:
        if rows[c].is_unique and not any(same_things(names_in(rows[c]), other) for other in others):
            t.kind[c] = "ignore"                # next to a date, a label that never comes back is a reference
    if len(when) == 1:
        key, few = when + t.columns("thing"), [c for c in numbers if t.kind[c] == "number" and rows[c].nunique() <= len(rows) / 5]
        for many in range(1, 4) if few and rows.duplicated(key).any() else []:
            fits = [list(cs) for cs in combinations(few[:8], many) if not rows.duplicated(key + list(cs)).any()]
            back = {tuple(cs): len(rows[key[1:] + cs].drop_duplicates()) for cs in fits}      # codes come back on every date. With an amount among them, they do not
            if fits and min(back.values()) <= len(rows) / 5:
                t.kind.update({c: "thing" for c in min(back, key=back.get)})
                break
    events = len(when) > 1 or len(when) == 1 and rows.duplicated(when + t.columns("thing")).any()
    for c in t.columns("number"):
        if whole(rows[c]) and rows[c].nunique() == len(rows) and (events or rows[c].max() - rows[c].min() < 2 * len(rows)):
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
            t.rows = t.rows[~t.rows[c].isin(total)].reset_index(drop=True)
            t.rows[c] = labels(t.rows[c])


def give_shape(t):
    when, things = t.columns("when"), t.columns("thing")
    if not when:
        t.shape = "facts" if any(t.rows[c].is_unique for c in things) else "links"
    elif len(when) == 1 and t.columns("number") and not t.rows.duplicated(when + things).any():
        t.shape, t.step = "series", step_of(np.sort(t.rows[when[0]].dropna().unique()))
    else:
        t.shape = "events"


# Dates

def last_day(t, column):
    """The last day that a column covers."""
    if t.shape == "events":
        return t.rows[column].max()
    return t.rows[t.columns("when")[0]][t.rows[column].notna()].max() + (max(round(t.step), 1) - 1) * DAY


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
        if last_day(t, c) > today + (max(round(t.step), 1) - 1) * DAY:
            t.kind[c] = "ahead"
        else:
            like = level_or_amount(t, c)
            t.kind[c] = "level" if like > .5 else "amount"
            if .35 < like < .6 or t.rows.loc[t.rows[c].notna(), t.columns("when")[0]].nunique() < 12:
                t.unsure.add(c)
    for c in t.columns("special"):
        if last_day(t, c) > today + (max(round(t.step), 1) - 1) * DAY:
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


# Lists of special days

def is_spells(t):
    """Is it a list of dates from and until? Then both are filled in on every row, and there are never two at once for the same thing."""
    if len(t.columns("when")) != 2:
        return False
    (first, last), things = t.stages(), t.columns("thing")
    rows = t.rows.sort_values(first)
    before = rows.groupby(things, observed=True)[last].shift() if things else rows[last].shift()
    return bool(rows[[first, last]].notna().all().all() and (rows[first] <= rows[last]).all() and not (rows[first] <= before).any())


def as_days(t, known, begin, end):
    """A list of when something held, from one date until another, as a number for every day. It is 0 on all other days.

    Such a list is known in advance: school holidays, a promotion, a closed road. What other files use as a thing stays a thing. Any other label
    becomes a table of its own.
    """
    first, last = t.stages()
    things = [c for c in t.columns("thing") if any(same_things(names_in(t.rows[c]), other) for other in known)]
    says, out = [c for c in t.columns("thing") if c not in things], []
    days = pd.date_range(min(begin, t.rows[first].min()), max(end, t.rows[last].max()))
    for label, rows in t.rows.groupby(says, observed=True) if says else [((), t.rows)]:
        spells = pd.DataFrame({"day": [pd.date_range(a, b) for a, b in zip(rows[first], rows[last])]}, rows.index).explode("day")
        for c in t.columns("number") or [None]:
            on = rows[things].join(spells).assign(on=rows[c] if c else 1.)
            on = on.pivot_table("on", "day", things or (lambda _: 0), "sum", observed=True).reindex(days).fillna(0)
            on = on.stack(list(range(on.columns.nlevels)), future_stack=True).rename("on").reset_index() if things else on.iloc[:, 0].rename("on").rename_axis("day").reset_index()
            on = on.set_axis(["day", *things, "on"], axis=1)
            name = ": ".join([t.name, *map(str, label), *([str(c)] if c else [])])
            out.append(Table(name, on.assign(**{o: labels(on[o]) for o in things}), {"day": "when", "on": "ahead"} | dict.fromkeys(things, "thing"), "series", 1.))
    return out


def named_days(t, known, today, ahead):
    """A list of days with a name, such as the holidays, with a row for every day. None if it is a list of something else.

    It must go on after today, or have names that come back once a year. A day that is not in the list has no name, and that is known for as far as we look ahead.
    """
    when, says = t.columns("when"), [c for c in t.columns("thing", "ignore") if t.rows[c].nunique() > 1 and not pd.api.types.is_numeric_dtype(t.rows[c])]         # most holidays have a name of their own
    if len(when) != 1 or not says or t.columns("number") or not t.rows[when[0]].is_unique or any(same_things(names_in(t.rows[c]), other) for c in says for other in known):
        return None
    again = [t.rows.sort_values(when[0]).groupby(c, observed=True)[when[0]].diff().dropna().dt.days for c in says]
    if t.rows[when[0]].max() <= today and not any(len(gaps) >= 3 and gaps.between(300, 430).mean() >= .8 for gaps in again):
        return None
    rows = t.rows.dropna(subset=when).set_index(when[0])[says]
    days = pd.date_range(rows.index.min(), max(rows.index.max(), today + ahead * DAY), name=when[0])
    return Table(t.name, rows.reindex(days).reset_index(), {when[0]: "when"} | dict.fromkeys(says, "named"), "series", 1.)
