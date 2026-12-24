"""From a sales forecast and the stock on hand to shipments and stock levels: what should be sent, and what will really happen.

    what should be sent         the plan again, by the rules that were learned, from whichever forecast is best
    what will really happen     the company goes on as it does now: its own forecast makes the plan, trucks take as long as
                                they really do, and customers buy what the best forecast says

The best forecast is the one that is already in the files, the same with its usual lean taken out, one the brains make
themselves, or halfway between the last two. The one that did best on earlier weeks is used.
"""
from dataclasses import replace

import numpy as np
import pandas as pd

from answering import Forecaster
from comparing import BOTH, compare, could_go_out, made_ahead, marks, usual_lean
from connecting import Data
from planning import earlier
from replaying import Played

CLEARLY_BETTER = .9


def with_wanted(data, past):
    """The same files, but with what customers would have bought where the shelf was empty."""
    n = past.names["sold"]
    t = data.tables[n.table]
    rows = pd.MultiIndex.from_frame(past.things)
    wide = pd.DataFrame(past.wanted.T, past.dates, rows)
    columns = [next(c for c in t.columns("thing") if set(past.things[mine]) & set(t.rows[c])) for mine in past.things]
    long = wide.stack(list(range(wide.columns.nlevels)), future_stack=True).rename("wanted").rename_axis([n.when, *columns]).reset_index()
    filled = t.rows.merge(long, how="left", on=[n.when, *columns])
    out = object.__new__(Data)
    out.tables, out.today, out.family = data.tables | {t.name: replace(t, rows=filled.assign(**{n.column: filled["wanted"].fillna(filled[n.column])})[list(t.rows)])}, data.today, data.family
    return out


def forecasts(data, found, learned, past, memory=None, used=None, over=()):
    """Every forecast of sales for the weeks of the plan, how good each one was, which one to use, and how the brains make their own. Rows are items and places.

    The one in the files has the job, and its usual lean is taken out if that helps. `used` is the one of last time. Another one only gets the
    job if it is clearly better, or the numbers would jump up and down each week for next to nothing. `over` are leans that somebody has put
    right since, so what was before that does not count any more.
    """
    rows, weeks = learned.rules["sells"][0], len(learned.sheet.dates)
    n, given, full = past.names["sold"], past.names["forecast"], with_wanted(data, past)
    mine = pd.MultiIndex.from_frame(past.things) if past.things.shape[1] > 1 else pd.Index(past.things.iloc[:, 0])
    line_up = lambda table: table.T.reindex(mine).to_numpy()
    step = data.tables[n.table].step
    ask = Forecaster(full, found, memory, ahead=round(min(weeks, 13 if step < 28 else 6) * step) + 3)
    own = line_up(ask.answer(full, n))
    own = np.concatenate([own, own[:, -1:] * past.shape[len(past.dates) + own.shape[1]:][:weeks - own.shape[1]] / past.shape[len(past.dates) + own.shape[1] - 1]], axis=1)[:, :weeks]
    out = {"their own": own}
    if given:
        steps = made_ahead(data.wide(given), data.wide(n)) or 1
        tables = compare(full, found, n, given, steps, memory)
        theirs = learned.sheet.x[learned.expected][rows]
        y, x = full.wide(n).dropna(how="all").tail(26), data.wide(given)
        there = could_go_out(data, found, n, y)
        counts = pd.DataFrame(True, past.dates, mine)
        for d in over:
            counts.iloc[:d.last + 1, d.rows] = False
        there &= counts.reindex(index=there.index, columns=there.columns, fill_value=True)
        lean = pd.Series(usual_lean(x.reindex(index=y.index, columns=y.columns).where(there).fillna(0), y.where(there).fillna(0), ask.groupings(full, n, y))[1], y.columns)
        lean = line_up(lean.to_frame().T)[:, 0]
        out = {"given": theirs, "corrected": theirs * lean[:, None], "their own": own, BOTH: (theirs * lean[:, None] + own) / 2}
        table = marks(tables).set_index("forecast")
        off = lambda name: table.loc[name, "off"]
        best = used if used in out else "corrected" if off("corrected") < .98 * off("given") else "given"
        other = min(out, key=off)
        if off(other) < CLEARLY_BETTER * off(best):
            best = other
        return out, best, tables, steps, lean, ask.pick(n)
    return out, "their own", None, None, None, ask.pick(n)


def should_send(learned, forecast):
    """The plan again, by the same rules, from another forecast for the places that sell. Works through to the warehouse."""
    rows = learned.rules["sells"][0]
    demand = learned.demand()
    demand[rows] = forecast
    return learned.plan(demand)


def will_happen(learned, past, forecast, weeks=None, **changes):
    """Goes on from today, week by week. The plan is made from the forecast in the file, and customers buy what `forecast` says. Returns stock, sales and shipments."""
    rows, rule, _ = learned.rules["sells"]
    rule = replace(rule, first=learned.weeks[rows] + learned.fixed)
    plan, takes, count = learned.demand()[rows], learned.weeks[rows], len(rows)
    weeks = min(weeks or 13, plan.shape[1] // 2)
    longer = np.array([int(np.round(np.median(x))) for x in past.longer])
    booked = np.concatenate([learned.due[rows], np.zeros((count, 60))], axis=1)
    coming, now = np.zeros(booked.shape), len(past.dates)
    open_ = past.trips[past.trips["arrived"].isna()]
    np.add.at(coming, (open_["row"], np.maximum(open_["left"] - now + (takes + longer)[open_["row"]], 0)), open_["sent"])
    for w in range(learned.fixed):                                          # decided, but not on its way yet
        np.add.at(coming, (np.arange(count), w + takes + longer), learned.sheet.x[learned.ship][rows, w])
    have, overdue = learned.stock[rows].astype(float), np.zeros(count)
    stock, sold, ship = (np.zeros((count, weeks)) for _ in range(3))
    ship[:, :learned.fixed] = learned.sheet.x[learned.ship][rows, :learned.fixed]
    for t in range(weeks):
        due = booked[:, t:t + plan.shape[1] - t].copy()
        due[:, 0] += overdue
        arrive, _ = rule.run(plan[:, t:], have, due, now=t, only=int(rule.first.max()) + 1)
        new = arrive[np.arange(count), rule.first]
        if t + learned.fixed < weeks:
            ship[:, t + learned.fixed] = new
        booked[np.arange(count), t + learned.fixed + takes] += new
        coming[np.arange(count), t + learned.fixed + takes + longer] += new
        overdue = overdue + booked[:, t] - coming[:, t]
        have = have + coming[:, t]
        sold[:, t] = np.minimum(have, forecast[:, t])
        have = have - sold[:, t]
        stock[:, t] = have
    return Played(stock, sold, forecast[:, :weeks], ship)
