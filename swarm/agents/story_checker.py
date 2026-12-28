"""Story checker: works out every number in the story again, and stops what is not true.

Reads   the text of your files, the forecasts, story, claims
Writes  checked
Cares   about the words in the line, and not about how anybody got to them

It uses none of the shared tools for dates, sums or words, and does its own sums straight from the text of your files. So a mistake in those tools is caught here, and not confirmed.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..second_look import Own

ROUND = .012                                    # what rounding may do to a percentage
CLOSE = .02                                     # and to an amount
SAME = .03


def work(run):
    own, claims, story = Own(run), run.read("claims"), run.read("story")

    def one(k):
        line, wrong = story.iloc[k], []
        for k, c in enumerate(claims[claims.line == line.line].itertuples()):
            try:
                if c.words not in line.text and line.kind != "count":
                    said = "the words are not in the line"
                else:
                    said = ASKS[c.asks](own, c)
            except Exception as error:
                said = f"it could not be worked out again ({type(error).__name__})"
            if said:
                wrong.append((k, said))
        fine = "no" if any(k == 0 for k, _ in wrong) or wrong and not line.instead else "first part" if wrong else "yes" if len(claims[claims.line == line.line]) else "nothing to work out"
        return line.line, fine, "; ".join(why for _, why in wrong)
    run.write("checked", run.share("lines", range(len(story)), one))


# The questions. Each answer is what is wrong, or nothing

def percentage(words, size):
    """Do these words, such as "about 9% higher", fit this change?"""
    if words == "about the same":
        return "" if abs(size) <= SAME + ROUND else None
    many, way = re.search(r"([\d.]+)% (higher|lower)", words).groups()
    return "" if abs(float(many) / 100 * (1 if way == "higher" else -1) - size) <= ROUND + .02 * abs(size) else f"it is {100 * size:+.0f}%"


def compared(own, c, back=None):
    ahead = own.said(c.number, c.by, c.group)
    before = own.span(c.number, ahead, c.by, c.group, back)
    size = own.total(ahead, c.number) / own.total(before, c.number) - 1
    fits = percentage(c.words, size)
    if fits is None:                            # "about the same" can also mean that the forecast is not sure enough to say more
        return "" if abs(size) <= missed(own, c, True) + ROUND else f"it is {100 * size:+.0f}%"
    return fits


def within(dates, step, more):
    """How much of each step lies between two days. `more` holds both days, and one that is empty is no limit."""
    first, last = (pd.Timestamp(d) if d else None for d in more.split("|"))
    out = []
    for d in dates:
        end = d + (pd.DateOffset(months=round(step / 30.44)) if step >= 28 else pd.Timedelta(days=max(round(step), 1)))
        low, high = max(d, first) if first is not None else d, min(end, last + pd.Timedelta(days=1)) if last is not None else end
        out.append(max((high - low) / (end - d), 0))
    return np.array(out)


def in_the_forecast(own, c):
    """What the forecast adds up to between two days, or how it is on average if it is a reading."""
    said = own.said(c.number, c.by, c.group)
    share = within(said.index, own.numbers[c.number].step, c.more)
    total = (said.to_numpy() * share).sum() / (share.sum() if own.level(c.number) else 1)
    return agree(re.search(r"[\d.,]*\d", c.words)[0], total)


def is_now(own, c):
    way, line = c.more.split("|")
    real = own.wide(c.number).ffill() if own.level(c.number) else own.real(c.number, c.by, c.group)
    if own.level(c.number):
        names = {k: pd.Series([x.split(", ")[i] for x in real.columns]) for i, k in enumerate(own.about(c.number)[3])}
        real = real.loc[:, own.among("", (), c.by, c.group, names)].sum(axis=1)
    now = real.iloc[-1]
    return agree(c.words, now) or ("" if now < float(line) and way == "below" or now > float(line) and way == "above" else "it is not past that line")


def ever(own, c):
    """The first date of the forecast on which something is past a line, if there is one."""
    way, line = c.more.split("|")
    said = own.said(c.number, c.by, c.group)
    hit = said.index[(said < float(line)) if way == "below" else (said > float(line))]
    if c.words.startswith("not"):
        return f"it is so on {hit[0]:%Y-%m-%d}" if len(hit) else ""
    return "" if len(hit) and hit[0] == pd.Timestamp(c.words) else "the date is a different one"


def ever_each(own, c):
    """For how many names of one kind that is so at some time."""
    way, line = c.more.split("|")
    table = pd.read_pickle(own.run.folder / own.chosen[c.number].file)
    if c.by in own.about(c.number)[3]:
        totals = table.T.groupby(table.columns.get_level_values(own.about(c.number)[3].index(c.by)).astype(str)).sum().T
    else:
        lists = [f for f, shape in own.shape.items() if shape == "facts" and c.by in own.columns[f]]
        totals = pd.DataFrame({g: own.said(c.number, c.by, g) for f in lists for g in own.name(f, c.by).unique()})
        totals = totals.loc[:, [len(table.columns) > 0 and totals[g].abs().sum() > 0 or way == "above" for g in totals]]
    hit = ((totals < float(line)) if way == "below" else (totals > float(line))).any()
    return "" if (c.words.startswith("no ") and not hit.any()) or c.words.startswith(f"{hit.sum()} of the {len(hit)} ") else f"it is {hit.sum()} of {len(hit)}"


def runs_out(own, c):
    empty, all_ = emptied(own, c.number)
    return "" if c.words.startswith(f"{len(empty)} of the {all_} ") else f"it is {len(empty)} of {all_}"


def emptied(own, number):
    """For everything that will be empty in the next four weeks, and is not yet: when."""
    def make():
        ahead, table = pd.read_pickle(own.run.folder / own.chosen[number].file), own.wide(number).ffill()
        ahead.columns = [", ".join(map(str, x)) if isinstance(x, tuple) else str(x) for x in ahead.columns]
        table, out = table.reindex(columns=ahead.columns), {}
        for name in ahead:
            line, soon = .02 * table[name].fillna(0).mean(), ahead[name][ahead.index <= own.today + pd.Timedelta(days=28)]
            if table[name].iloc[-1] > line and (soon <= line).any():
                out[name] = soon.index[(soon <= line).to_numpy().argmax()]
        return out, ahead.shape[1]
    return own.once(("empty", number), make)


def first_out(own, c):
    empty = emptied(own, c.number)[0]
    return "" if empty.get(c.group) == min(empty.values()) == pd.Timestamp(c.words) else "it is not the first, or the date is different"


def waiting(own, c):
    """The rows that are not there yet, with the days between the promised and the expected date."""
    file, _, to = c.number.rpartition(".")
    rows = own.run.read("expected")
    rows = rows[(rows.file == file) & (rows.to == to) & rows.promised.notna()]
    due = next(k for k in own.columns[file] if own.kind[file, k] == "ahead")
    there, promised = own.day(file, to), own.day(file, due)
    at = rows.row.astype(int).to_numpy()
    if (there.to_numpy()[at] <= np.datetime64(own.today)).any() or (promised.to_numpy()[at] != rows.promised.to_numpy()).any():
        raise ValueError("the dates are not the ones in the file")
    return (rows.expected - rows.promised).dt.days, rows


def late(own, c):
    by, _ = waiting(own, c)
    return "" if c.words == (f"{(by > 0).sum()} of the {len(by)}" if (by <= 0).any() else f"all {len(by)}") else f"it is {(by > 0).sum()} of {len(by)}"


def latest(own, c):
    by, rows = waiting(own, c)
    return "" if int(re.search(r"\d+", c.words)[0]) == by.max() and rows.row[by.idxmax()] == c.more else f"the latest is {by.max():.0f} days late"


def given_up(own, c):
    """Rows that will probably never get their last date: they still have none, and say what the line says or have waited for a long time."""
    file, _, to = c.number.rpartition(".")
    rows = own.run.read("given_up").query("file == @file and to == @to")
    first = min((k for k in own.columns[file] if own.kind[file, k] == "when"), key=lambda k: own.day(file, k).mean())
    began, there = own.day(file, first), own.day(file, to)
    at, long = rows.row.astype(int).to_numpy(), (own.today - began).dt.days > (there - began).dt.days.quantile(.95)
    fine = [there[r.row] != there[r.row] and (long[r.row] if not r.word else str(own.text(file)[r.column].iloc[r.row]).strip() == r.word) for r in rows.astype({"row": int}).itertuples()]
    return "" if len(set(at)) == len(rows) and all(fine) and c.words == f"{len(rows):,}" else f"it is {sum(fine)}"


def before_and_after(own, c):
    """What came in each week since a date, and in the 8 weeks before."""
    now, was = (float(x.replace(",", "")) for x in re.findall(r"about ([\d.,]*\d)", c.words))
    real, since = own.real(c.number, c.by, c.group), pd.Timestamp(c.more)
    n = own.numbers[c.number]
    until = real.index[-1] + pd.Timedelta(days=n.step) if n.step >= 7 and n.events == "no" else own.today + pd.Timedelta(days=1)
    weeks = max(int(np.ceil((until - since).days / 7)), 1)
    after, before = real[real.index >= since].sum() / weeks, real[(real.index < since) & (real.index >= since - pd.Timedelta(days=56))].sum() / 8
    return "" if close(now, after) and close(was, before) else f"it is {after:,.3g} and {before:,.3g}"


def took_over(own, c):
    """The new one begins on that day, and around that time the old one ends."""
    new, old = (own.real(c.number, c.by, x).pipe(lambda x: x[x > 0]) for x in (c.group, c.more))
    if abs(new.index[0] - pd.Timestamp(c.words)).days > 7:
        return f"it began on {new.index[0]:%Y-%m-%d}"
    return "" if old.index[0] < new.index[0] and -56 <= (new.index[0] - old.index[-1]).days <= 42 else "the other one did not end around that time"


def close(said, real):
    return abs(said - real) <= max(CLOSE * abs(real), .6 if abs(real) >= 100 else 0)


def forecast_then(own, c):
    """The forecast of an earlier run for the same dates."""
    then = Path(c.more)
    old = pd.concat([pd.read_csv(f, dtype=str) for f in (then / "chosen").glob("*.csv")])
    a, b = pd.read_pickle(then / old.file[old.number == c.number].iloc[0]).sum(axis=1), own.said(c.number)
    same = a.index.intersection(b.index)
    fits = percentage(c.words, b[same].sum() / a[same].sum() - 1)
    return "it changed" if fits is None else fits


def missed(own, c, together):
    """How far off the chosen method was on earlier days, over blocks of four weeks, for a group together or for the things in it one by one."""
    n, marks, wrong, much = own.numbers[c.number], own.run.read("marks"), 0., 0.
    real = own.wide(c.number)
    for m in marks[(marks.number == c.number) & (marks.method == own.chosen[c.number].method) & (marks.quick == "no") & marks.miss.notna()].itertuples():
        said = pd.read_pickle(own.run.folder / m.file)
        said.columns = [", ".join(map(str, x)) if isinstance(x, tuple) else str(x) for x in said.columns]
        said = said.reindex(columns=[*said.columns, *real.columns.difference(said.columns)]).fillna(0)          # what began later also came
        names = {k: pd.Series([x.split(", ")[i] for x in said.columns]) for i, k in enumerate(own.about(c.number)[3])}
        use = own.among("", (), c.by, c.group, names)
        said = said.loc[:, use if len(use) == said.shape[1] else slice(None)]
        came = own.real_steps(real, c.number, said.index).reindex(columns=said.columns).fillna(0)
        block = np.arange(len(said)) // max(round(28 / n.step), 1)
        a, b = (x.groupby(block).sum().to_numpy() for x in (said, came))
        if together:
            a, b = a.sum(axis=1), b.sum(axis=1)
        wrong, much = wrong + np.abs(a - b).sum(), much + np.abs(b).sum()
    return wrong / max(much, 1e-9)


def off_by(together):
    def ask(own, c):
        said, real = float(re.search(r"\d+", c.words)[0]) / 100, missed(own, c, together)
        return "" if abs(said - real) <= .015 + .05 * real else f"it is {100 * real:.0f}%"
    return ask


# How many and how much. `more` holds how many years ago, and the date that is still empty for what is open

def step(dates):
    """How many days there usually are between two dates. A day without anything may not be in the file."""
    return int(np.median(np.diff(dates[-50:]) / np.timedelta64(1, "D"))) if len(dates) > 1 else 1


def back(own, dates, years):
    """The same weekday so many years ago, or the same month if there is one number for each month."""
    last = dates[-1]
    then = last - pd.DateOffset(years=years) if len(dates) > 2 and step(dates) >= 28 else last - pd.Timedelta(days=7 * round(years * 365.25 / 7))
    return dates[np.abs(np.asarray(dates - then)).argmin()]


def count(own, c):
    what, (years, until) = c.asks.split(" ")[1], c.more.split("|")
    years, file = int(years), max((f for f in own.shape if c.number.startswith(f + ".")), key=len)
    column = c.number[len(file) + 1:]
    if what in ("open", "late"):
        steps, day = [k for k in own.columns[file] if own.kind[file, k] == "when"], own.today - pd.Timedelta(days=7 * round(years * 365.25 / 7))
        first = min(steps, key=lambda k: (own.day(file, k) - own.day(file, steps[0])).mean())
        use = (own.day(file, first) <= day) & ~(own.day(file, until) <= day)
        if what == "late":
            use &= own.day(file, next(k for k in own.columns[file] if own.kind[file, k] == "ahead")) < day
        return agree(c.words, use.sum() if column == "rows" else own.value(file, column)[use].sum())
    if what == "sum":
        return agree(c.words, own.value(file, column)[around(own, file, column, years)].sum())
    several = [own.name(file, column)[around(own, file, v, years) & (own.value(file, v) > 0)].nunique() for v in own.columns[file] if own.kind[file, v] in ("amount", "level")]
    return "" if any(not agree(c.words, many) for many in several) else f"it is {several[0]}"


def around(own, file, column, years):
    """Which rows count for so many years ago? The last reading of a level. Or an amount over four weeks, from what is over and filled in."""
    day, known = own.day(file, next(k for k in own.columns[file] if own.kind[file, k] == "when")), own.value(file, column).notna()
    known &= day <= own.today
    if own.kind[file, column] == "level":
        return known & (day == back(own, pd.DatetimeIndex(day[known].unique()).sort_values(), years))
    dates = pd.DatetimeIndex(day[known].unique()).sort_values()
    long = step(dates)
    until = day + (pd.DateOffset(months=1) if 28 <= long <= 31 else pd.Timedelta(days=long))
    known &= until - pd.Timedelta(days=1) <= own.today
    at = back(own, pd.DatetimeIndex(day[known].unique()).sort_values(), years)
    return known & (day > at - pd.Timedelta(days=28)) & (day <= at)


def measure(own, c):
    """Pieces times the size of each, and shared out over containers."""
    what, (when, note) = c.asks.split(" ")[1], c.more.split("|", 1)
    sizes = own.run.read("sizes").set_index("thing")
    by = float(re.search(r"holds ([\d,.]+)", note)[1].replace(",", "")) if what == "TEU" else 1
    each = sizes.kilos if what == "kilos" or what == "TEU" and "kilos" in note else sizes.m3
    real, days = own.wide(c.number), pd.Timedelta(days=28)
    if when == "next":
        x = pd.read_pickle(own.run.folder / own.chosen[c.number].file)
        x.columns = [", ".join(map(str, k)) if isinstance(k, tuple) else str(k) for k in x.columns]
        x = x[x.index < x.index[0] + days]
        x = x.iloc[-1] if own.level(c.number) else x.sum()
    else:
        end = own.today - pd.Timedelta(days=364 * int(when))
        x = real[real.index <= end]
        if not own.level(c.number) and step(x.index) + x.index[-1].toordinal() - 1 > end.toordinal():        # the last one is not over yet
            x = x[:-1]
        x = x[x.index > x.index[-1] - days]
        x = x.ffill().iloc[-1] if own.level(c.number) else x.sum()
    pieces = x.fillna(0).groupby([next(p for p in name.split(", ") if p in each.index) if any(p in each.index for p in name.split(", ")) else "?" for name in x.index]).sum()
    return agree(c.words, (pieces * each.reindex(pieces.index).fillna(each.median())).sum() / by)


def agree(words, real):
    said = float(words.replace(",", ""))
    return "" if abs(said - real) <= max(CLOSE * abs(real), .6 if abs(real) >= 100 else 1e-9) else f"it is {real:,.4g}"


def believed(own, c):
    tests = next(b.tests for b in own.run.read("memory").itertuples() if b.about == c.number and b.says == c.more)
    way, times = tests[-1], int(re.search(r"\d+", c.words)[0])
    return "" if c.words.startswith("right" if way == "y" else "wrong") and tests.endswith(way * times) else "the memory says otherwise"


ASKS = {"in the forecast": in_the_forecast, "is now": is_now, "ever": ever, "ever each": ever_each,
        "next to last": compared, "next to a year ago": lambda own, c: compared(own, c, pd.Timedelta(days=364)),
        "runs out": runs_out, "first out": first_out, "late": late, "latest": latest, "given up": given_up, "before and after": before_and_after, "forecast then": forecast_then, "took over": took_over,
        "believed": believed, "off one by one": off_by(False), "off together": off_by(True),
        **{f"count {k}": count for k in ("sum", "different", "open", "late")}, **{f"measure {k}": measure for k in ("m3", "kilos", "TEU")}}
