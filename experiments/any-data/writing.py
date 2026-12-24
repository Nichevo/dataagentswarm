"""Writes down what the analysis found, as plain files that also open in Excel. This is the last thing the analysis swarm does.

    numbers.csv     every number, which method has the job, and how far off it is
    totals.csv      the last and the next 12 weeks, for everything, each group and each thing, and how far off the forecast is there
    history         a file for each number, with what happened: one line for each thing, and one column for each date
    forecast        the same for what is forecast, and for what would have been forecast on earlier days
    odd.csv         what was far from what was expected, and why, if anything in the files explains it
    waits.csv       everything that started in the last year, when it was promised and when it ended, or when it should
    shared.csv      numbers from above, such as a target for each region or for a year, and how they were shared out: see allocating.py
    shared          for each store and item, say, what its share of them is
    questions.csv   what only a person can say
    memory.csv      what the brains believe: see remembering.py

Whoever tells the story starts from these files, and so can anyone else.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

from allocating import Allocator, as_files
from answering import AHEAD, picks_apart, taken_into_account
from connecting import name_of
from noticing import Reasons, unexplained, worth_asking
from paper import on_paper, one_file, put_away, tidy_up
from reading import stages
from remembering import say

SHOWN = 546                                     # days of history to pass on


def levels(data, ask, n, y):
    """Every way to add up a number: {name of the level: group of each column of y}. The finest one is last."""
    names = lambda i: y.columns.get_level_values(i)
    out = {"everything": pd.Series("everything", range(y.shape[1]))}
    for (c, fact), facts in [f for f in data.context(n.table).items() if f[0][0] in n.things]:
        out[f"{fact} of {c}"] = pd.Series(names(n.things.index(c)).map(facts))
    for c, members in ask.found_groups(data, n, y).items():
        if not any((pd.factorize(known)[0] == pd.factorize(members)[0]).all() for known in out.values()):      # it may be a family that a file already lists
            out[f"group found in {c}"] = pd.Series([f"group {g + 1}" for g in members])
    for i, c in enumerate(n.things):
        size = y.tail(max(round(364 / data.tables[n.table].step), 1)).sum().abs().groupby(level=i).sum().sort_values(ascending=False)
        if len(size) >= 10:                                 # the few that make up most of it, and the many that do not
            big = size.index[size.cumsum().shift(fill_value=0) < .8 * size.sum()]
            out[f"size of {c}"] = pd.Series(np.where(names(i).isin(big), f"the biggest {len(big)}", f"the smallest {len(size) - len(big)}"))
    if len(n.things) > 1:
        out |= {c: pd.Series(names(i)) for i, c in enumerate(n.things)}
    if n.things:
        out[", ".join(n.things)] = pd.Series(list(map(name_of, y.columns)))
    return out


def looking_back(ask, n, only=None):
    """For each earlier day: what would have been forecast, with a method chosen on the other days, and what the past of each thing alone would have said.

    With `only`, it is about that day alone. So the days can be done side by side. What was said when the method was tried is not worked out again.
    """
    chosen = picks_apart(ask.marks[n]) if ask.marks.get(n) else []
    for i, past in ask.earlier_days(n, only):
        tool = chosen[i] if chosen else ask.picks[n]
        extra = tool.split(", with ")[1:]
        tools = ask.tools(past, n, ask.dates(past, n), taken_into_account(tool, ask.could_matter(n)))
        alone = ", with ".join(["pattern of each one", *extra])
        if tool in tools and alone in tools:
            made = {}
            for name in dict.fromkeys((tool, alone)):
                said = ask.said.get((n, name, past.today))
                made[name] = (tools[name]() if said is None else said).reindex(columns=ask.history(ask.data, n).columns).fillna(0)         # nothing is forecast for what was not there yet
            yield past.today, made[tool], made[alone]


def tables_of(data, ask, n, back):
    """What happened to a number, and what is forecast for it, for each thing."""
    y = ask.history(data, n, wanted=False)
    said = [on_paper(x, made_on=f"{day:%Y-%m-%d}") for day, x in [(data.today, ask.answer(data, n))] + [(day, x) for day, x, _ in back]]
    return dict(history=on_paper(y[y.index > data.today - pd.Timedelta(days=SHOWN)]), forecast=one_file(said))


def about_number(data, found, ask, n, back):
    """What there is to say about one number, as {name of the file: rows}. This is most of the work, and it can be done for each number apart. `back` is what `looking_back` says."""
    today, t, about, totals, odd = data.today, data.tables[n.table], say(data, n), [], []
    level, y, ahead = t.kind[n.column] == "level", ask.history(data, n, wanted=False), ask.answer(data, n)
    add_up = lambda x: x.mean() if level else x.sum()
    months = t.step >= 28
    last = y.tail(len(ahead)) if months else y[y.index > today - pd.Timedelta(days=AHEAD)]
    year = ahead.index - (pd.DateOffset(years=1) if months else pd.Timedelta(days=364))
    year = y.reindex(year) if year.isin(y.index).all() else y.iloc[:0]
    for name, group in levels(data, ask, n, y).items():
        by = lambda x: add_up(x.T.groupby(group.to_numpy()).sum().T)
        rows = pd.DataFrame({"last": by(last), "year_before": by(year) if len(year) else np.nan, "next": by(ahead)}).sort_index(key=lambda i: i.astype(str))
        chosen, alone = ([ask.misses(data, n, f[which], group.to_numpy()) for f in back] for which in (1, 2))
        rows["misses_by"], rows["one_by_one"] = np.mean(chosen, axis=0) if back else (np.nan, np.nan)
        rows["alone"], rows["members"] = np.mean(alone, axis=0)[1] if back else np.nan, ""
        for g, mine in group.groupby(group).groups.items() if re.search(" of | in ", name) else []:
            rows.loc[g, "members"] = "; ".join(sorted({str(x) for x in y.columns[list(mine)].get_level_values(n.things.index(re.split(" of | in ", name)[-1]))}))
        totals.append(rows.rename_axis("group").reset_index().assign(about=about, level=name))
    number = dict(about=about, kind="a level" if level else "an amount", every="month" if months else "day" if t.step < 2 else "week", steps=len(ahead), things=", ".join(n.things),
                  method=ask.picks[n], made_on=today, misses_by=totals[-1].one_by_one.mul(totals[-1]["last"].abs()).sum() / totals[-1]["last"].abs().sum() if back else np.nan)
    reasons = Reasons(data, found, n)
    for s in unexplained(data, found, n) if not level else []:
        why, other = reasons.why(s)
        odd.append(dict(about=about, first=s.first, last=s.last, thing=s.thing, size=s.size, score=s.score, why=why, other=say(data, other) if other else None))
    return dict(numbers=pd.DataFrame([number]), totals=pd.concat(totals)[["about", "level", "group", "last", "year_before", "next", "misses_by", "one_by_one", "alone", "members"]],
                odd=pd.DataFrame(odd, columns=["about", "first", "last", "thing", "size", "score", "why", "other"]))


def write(folder, data, found, ask, parts=None, more=(), shared=None):
    """Writes everything except the memory, which writes itself down. `parts` holds what `about_number` said for each number, if that has been worked out and put away already.

    `more` are questions of others, as (about, question). They come first. `shared` holds the numbers from above that are shared out already.
    """
    folder, today = Path(folder), data.today
    folder.mkdir(parents=True, exist_ok=True)
    if parts is None:
        parts, papers = [], dict(history={}, forecast={})
        for n in [n for n in data.numbers("amount", "level") if ask.pick(n)]:
            back = list(looking_back(ask, n))
            parts.append(about_number(data, found, ask, n, back))
            for name, table in tables_of(data, ask, n, back).items():
                papers[name][say(data, n)] = table
        for name, tables in papers.items():
            put_away(folder / name, tables)
            tidy_up(folder / name, tables)
    lines, tables, about_them = as_files(data, Allocator(data, ask, ways_of(folder)).everything() if shared is None else shared)
    put_away(folder / "shared", {about: on_paper(table) for about, table in tables.items()})
    tidy_up(folder / "shared", tables)

    waits = [pd.DataFrame(columns=["file", "row", "thing", "started", "promised", "ended", "expected"])]
    for t in [t for t in data.tables.values() if t.shape == "events" and len(stages(t)) > 1]:
        tool, tools, now, *_ = ask.wait(t.name)
        first, *_, last = stages(t)
        days, open_ = np.maximum(tools[tool](now, today), 1), t.rows[last].isna()
        code = next((c for c in t.rows if t.kind[c] == "ignore" and t.rows[c].is_unique), None)
        promise = t.columns("ahead")
        waits.append(pd.DataFrame(dict(file=t.name, row=t.rows[code] if code else t.rows.index + 1, thing=t.rows[t.columns("thing")].agg(", ".join, axis=1) if t.columns("thing") else "",
                                       started=t.rows[first], promised=t.rows[promise[0]] if promise else pd.NaT, ended=t.rows[last],
                                       expected=(today + pd.to_timedelta(np.round(days), unit="D")).where(open_)))[t.rows[first] > today - pd.Timedelta(days=364)])

    ask_ = [*more, *about_them]
    ask_ += [(f"{t.name}.{c}", f"Does {c} in {t.name} add up over time, or is it a reading at one moment?") for n in data.numbers("amount", "level")
            for t, c in [(data.tables[n.table], n.column)] if c in t.unsure and worth_asking(data, found, n)]
    ask_ += [(f"{t.name}.{c}", f"Is {c} in {t.name} a promise, or did it really happen then?") for t in data.tables.values() for c in t.unsure if t.shape == "events"]
    ask_ += [(link, f"{link} says which {' and '.join(data.tables[link].columns('thing'))} belong together. What goes into what?") for link in found["ask"]]
    together = {name: pd.concat([p[name] for p in parts if len(p[name])] or [parts[0][name]]) for name in ("numbers", "totals", "odd")}
    for name, rows in dict(together, waits=pd.concat(waits), shared=lines, questions=pd.DataFrame(ask_, columns=["about", "question"])).items():
        rows.to_csv(folder / f"{name}.csv", index=False, float_format="%.6g", date_format="%Y-%m-%d")


def ways_of(folder):
    """How each number from above was shared out the last time. That way keeps the job, unless another one does much better."""
    file = Path(folder) / "shared.csv"
    before = pd.read_csv(file, dtype=str, keep_default_na=False) if file.exists() else pd.DataFrame(columns=["source", "way"])
    return before.groupby("source").way.agg(lambda ways: ways.mode().iloc[0]).to_dict()
