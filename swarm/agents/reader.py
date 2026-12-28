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

import numpy as np
import pandas as pd

from ..tools.cells import labels, names_in, read_column, same_things, whole
from ..tools.codes import Look, codes_between, find_codes
from ..tools.dates import DAY, next_date, step_of
from ..tools.folder import alone, load
from ..tools.lasting import is_state
from ..tools.layouts import FIGURES, figure
from ..tools.rows import copies, drop_totals, lone_dates, one_line_each, one_spelling, onto_steps, put_together, too_large, words
from ..tools.spells import as_days, is_spells, named_days
from ..tools.tables import Number, Table, pivot

CLOSED = 3                                      # days in a row that a business may be shut
NEARLY = .8                                     # share of a column in a list that has to be numbers
NOT_NOW = r"safety|\bmin|\bmax|target|minimum|maximum|reorder"               # a stock that somebody wants to have, and not what is there
REMARK = .98                                    # share of the lines that have the same in a column of remarks, most of all nothing
RARE = 12                                       # different labels for special days, at most
MONTHLY = 20                                    # days in a step
MANY = 1_000_000                                # numbers. Of a longer table, only a part of the things is looked at


def work(run):
    raws = {name: load(run.folder / "text", name)[0] for name in run.files()}
    try:
        tables, today = read(raws, pd.Timestamp(run.about("clock")), run.ahead, run.share, run.answer)
    except Exception:                           # one of the files makes it impossible, so it is left out
        for name in list(raws):
            try:
                tables, today = read({n: r for n, r in raws.items() if n != name}, pd.Timestamp(run.about("clock")), run.ahead, answer=run.answer)
            except Exception:
                continue
            run.ask("Reader", name, f"{name} does not go together with the other files. Is it what you expect? Everything else went on without it.")
            break
        else:
            raise
    yours = [b for b in run.read("beliefs").itertuples() if b.kind == "column" and b.yours not in ("", "no")]
    for t in tables:
        for question in t.asks:
            run.ask("Reader", t.name, question)
        for b in yours:
            if (column := b.about.removeprefix(f"{t.name}.")) in t.kind and b.about.startswith(f"{t.name}."):
                t.kind[column] = b.yours
                t.unsure.discard(column)
        run.put(t)
    run.describe(tables)
    run.write("left_out", [(t.name, c, why) for t in tables for c, why in t.left_out.items()])
    run.note("today", f"{today:%Y-%m-%d}")


def read(raws, clock, ahead, share=alone, answer=lambda question: ""):
    """All files as tables, and the last day that they know about. Nothing that really happened can be later than the clock of the PC."""
    tables, names = [], {name: {c: names_in(raw[c]) for c in raw} for name, raw in raws.items()}
    held = [(name, c) for name, raw in raws.items() for c in raw]
    held = dict(zip(held, share("columns", held, lambda x: read_column(raws[x[0]][x[1]]))))
    for name, raw in raws.items():
        columns = {c: ("label", labels(raw[c])) if k == "number" and v.isna().any() and codes_between(names, name, c) else (k, v) for c, (k, v) in ((c, held[name, c]) for c in raw)}
        if all(k != "when" for k, _ in columns.values()):       # in a list, a few words between the numbers are most likely mistakes. The List checker looks at them
            columns = {c: read_column(raw[c], NEARLY) if k in ("label", "note") and not codes_between(names, name, c) else (k, v) for c, (k, v) in columns.items()}
        tables.append(Table(name, pd.DataFrame({c: v for c, (_, v) in columns.items()}), {c: {"label": "thing"}.get(k, k) for c, (k, _) in columns.items()}))
        words(tables[-1], raw)
        copies(tables[-1])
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
        one_spelling(t)
    for t in tables:
        others = known([o for o in tables if o is not t])
        spell_out(t, others)
        remarks(t, others)
        drop_totals(t)
        give_shape(t, answer)
    for t in [t for t in tables if t.shape == "events"]:        # a list of items may say when each of them began
        if any(t.rows[c].is_unique and any(same_things(names_in(t.rows[c]), names_in(s.rows[d])) for s in tables if s.shape == "series" for d in s.columns("thing")) for c in t.columns("thing")):
            t.shape = "facts"
    for t in [t for t in tables if t.shape == "events"]:
        first, *later = t.stages()
        lone_dates(t, [first] + [c for c in later if filled_later(t, c)], answer)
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

def only_the_date(t):
    """In a file with one row for each date, a label can only be about the date. It is ignored if it is only another way to write the date, and it is a name if most dates have none."""
    when = t.columns("when")
    rows = t.rows[t.rows[when[0]].notna()] if when else t.rows
    if len(when) != 1 or not rows[when[0]].is_unique or len(rows) < 30:
        return
    for c in t.columns("thing", "number"):
        there = rows[rows[c].notna()]
        seen, values = there[when[0]].dt, there[c].astype(str).to_numpy()
        parts = seen.dayofweek, seen.month, seen.year, seen.day, seen.quarter, seen.isocalendar().week.astype(int), seen.dayofyear
        if any(len(set(values)) == part.nunique() == len(set(zip(values, part))) for part in parts):
            t.kind[c] = "ignore"
        elif t.kind[c] == "thing" and len(there) < len(rows) / 2:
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
        if not 2 <= len(often) <= RARE or often.iloc[0] < .8 or not others or elsewhere or not one_line_each(t.rows, when + others):
            continue
        if (t.rows[others].assign(label=label).groupby(others, observed=True).label.nunique() > 1).mean() >= .5:         # otherwise it belongs to the thing, and not to the day
            t.rows = t.rows.drop(columns=c).assign(**{f"{c}: {name}": (label == name).astype(float) for name in often.index[1:]})
            t.kind = {k: v for k, v in t.kind.items() if k != c} | {f"{c}: {name}": "special" for name in often.index[1:]}


def remarks(t, known):
    """A label that nearly every line has, or that nearly no line has, is a remark if the lines can be told apart without it. As a thing, it would cut the numbers of a few things in two."""
    when, things = t.columns("when"), t.columns("thing")
    for c in things if len(when) == 1 else []:
        most, others = t.rows[c].value_counts(normalize=True, dropna=False).iloc[0], [o for o in things if o != c and t.kind[o] == "thing"]
        if REMARK <= most < 1 and others and not any(same_things(names_in(t.rows[c]), other) for other in known) and one_line_each(t.rows, when + others):
            t.kind[c] = "ignore"
            t.left_out[c] = "a remark on a few lines"


def why_not(t, c):
    """Why nobody looks at this column."""
    there = t.rows[c].dropna()
    if there.nunique() < 2:
        return "empty" if there.empty else f"always “{there.iloc[0]}”"
    if there.is_unique or there.nunique() > .5 * len(there):
        return "another one on nearly every line, such as a number of the line or a note"
    return "it says nothing that the date does not say" if t.columns("when") else "it says nothing that the other columns do not say"


def give_shape(t, answer):
    when, things = t.columns("when"), t.columns("thing")
    if not when:
        t.shape = "facts" if any(t.rows[c].is_unique for c in things) else "links"
    elif len(when) == 1 and t.columns("number") and one_line_each(t.rows, when + things):
        t.shape = "series"
        t.step = step_of(np.sort(t.rows[when[0]].dropna().unique()))
        onto_steps(t)
        lone_dates(t, when, answer)
        t.step = step_of(np.sort(t.rows[when[0]].dropna().unique()))
        put_together(t, answer)
        if t.step > MONTHLY and t.rows[when[0]].dropna().dt.is_month_end.all():              # 31 January stands for January, and not for the days after it
            t.rows[when[0]] = t.rows[when[0]].dt.to_period("M").dt.start_time
    else:
        t.shape = "events"
    if when:
        too_large(t, answer)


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
