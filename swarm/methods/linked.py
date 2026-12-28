"""Methods that use another number: a plan that comes true for a part, a recipe, or what comes in and goes out."""
from dataclasses import replace

import numpy as np
import pandas as pd

from ..tools.dates import ends
from ..tools.lasting import days_left
from ..tools.season import pattern as shape_of
from ..tools.sums import recipes
from ..tools.tables import pivot
from .pattern import recent, simple

BACK = 104                                      # steps to learn a recipe from


def links(run, n, kind):
    c = run.read("connections")
    return list(c[(c.kind == kind) & (c.number == str(n))].itertuples())


def steps_of(seen, x):
    """A forecast with other steps, added up into the steps of this number."""
    at = seen.dates.searchsorted(x.index, "right") - 1
    return x[at >= 0].groupby(seen.dates[at[at >= 0]]).sum()


def forecast_of(seen, other, answer):
    """What comes next for a number that this one leans on, in the steps of this one, for the things that this one needs."""
    whole = seen.now.number(str(other)) if any(str(other) == name for name in seen.now.read("numbers").number) else None
    x = None if whole is None or seen.now.step(whole) > seen.step or not set(other.things) <= set(whole.things) else answer(seen, whole)
    if x is None:                                               # nobody made a forecast of it that fits, so it goes on as usual
        y = seen.run.wide(other, seen.y.index).fillna(0)
        return simple(y, seen.dates, seen.step)
    if not other.things:                                        # all of it together, such as everybody who came in next to the beds of each ward
        x = x.sum(axis=1).to_frame(seen.run.wide(other, seen.y.index).columns[0])
    elif len(whole.things) > len(other.things) or whole.things != other.things:
        x = x.T.groupby(level=[whole.things.index(c) for c in other.things]).sum().T
    return steps_of(seen, x) if len(x.index) != len(seen.dates) or (x.index != seen.dates).any() else x


def from_plan(seen, answer):
    """The plan, times the usual ratio of real to planned. A monthly plan is shared out over the days or weeks in it."""
    run, n, y, dates = seen.run, seen.n, seen.y, seen.dates
    name = run.other(links(seen.now, n, "plan for")[0])
    plan, step = run.wide(name).reindex(columns=y.columns), run.step(name)
    real = run.wide(n, plan.index).reindex(columns=y.columns).fillna(0)[ends(plan.index, step) <= run.today].tail(26 if step < 28 else 12)
    plan = plan * (real.sum() / plan.reindex(real.index).sum().replace(0, np.nan))
    if step <= seen.step:
        out, beyond = plan.reindex(dates).fillna(0), dates > plan.dropna(how="all").index[-1]
        if beyond.any():
            out[beyond] = simple(y, dates, seen.step)[beyond]           # the plan does not reach this far
        return out
    within = plan.index.searchsorted(dates, "right") - 1
    days = (ends(plan.index, step) - plan.index).days.to_numpy() + 1
    return pd.DataFrame(plan.to_numpy()[within] / days[within, None] * seen.step * shape_of(y.tail(364).sum(axis=1).to_frame(), dates)[1], dates, y.columns).fillna(0)


def from_mix(seen, answer):
    """What it goes into or comes from, by a recipe that is learned from the past."""
    c, y = links(seen.now, seen.n, "goes into")[0], seen.y
    source, (link, a) = seen.now.other(c), c.how.split("|")
    t = seen.now.table(link)
    b = next(k for k in t.columns("thing") if k != a and seen.now.family(link, k) == seen.now.family(seen.n.table, seen.n.things[0]))
    x = seen.run.wide(source, y.index).fillna(0)
    mix = recipes(x[-BACK:], y[-BACK:], t.rows, a, b)
    ahead = forecast_of(seen, source, answer).reindex(index=seen.dates, columns=x.columns).fillna(0)
    fix = y.tail(13).sum().to_numpy() / np.maximum((x.tail(13).to_numpy() @ mix).sum(axis=0), 1e-9)
    return pd.DataFrame(ahead.to_numpy() @ mix * fix, seen.dates, y.columns)


def from_balance(seen, answer):
    """What there is now, plus what comes in, minus what goes out."""
    run, y, dates, flows = seen.run, seen.y, seen.dates, links(seen.now, seen.n, "in and out")
    change, others = pd.DataFrame(0., dates, y.columns), [(seen.now.other(c), c.size) for c in flows]
    for flow, size in others:
        t = run.table(flow.table)
        if t.shape == "series":
            x = forecast_of(seen, flow, answer)
        elif len(t.stages()) > 1 and flow.when != t.stages()[0]:
            x = on_the_way(seen, flow)
        else:
            x = usual_rows(seen, flow)
        change += size * x.reindex(index=dates, columns=y.columns).fillna(0)
    if flows[0].how == "opening":                               # a level read at the start of each step already lags by one
        latest = sum(size * run.wide(flow, y.index).reindex(columns=y.columns).fillna(0).iloc[-1] for flow, size in others)
        change = change.shift().fillna(latest)
    level, floor, out = y.iloc[-1].to_numpy(float), 0 if (y.to_numpy() >= 0).all() else -np.inf, []
    for step in change.to_numpy():                              # what never went below nothing stays at nothing until more comes in
        level = np.maximum(level + step, floor)
        out.append(level)
    return pd.DataFrame(out, dates, y.columns)


def usual_rows(seen, flow):
    """Rows with a date, such as orders, that go on as usual."""
    x = seen.run.wide(flow, seen.y.index).reindex(columns=seen.things).fillna(0)
    past, future = shape_of(x.sum(axis=1).to_frame(), seen.dates)
    return pd.DataFrame(recent(x / past.clip(.05), seen.run.table(flow.table).step or 7).to_numpy() * future, seen.dates, seen.things)


def on_the_way(seen, flow):
    """What has started and is expected to end in each step, plus the usual amount from what has not started yet."""
    run, t = seen.run, seen.run.table(flow.table)
    first, today = t.stages()[0], run.today
    days = np.maximum(days_left(run, flow.table, flow.when), 1)
    open_ = ~np.isnan(days) & t.rows[flow.when].isna().to_numpy()
    rows = t.rows[open_].assign(**{flow.when: today + pd.to_timedelta(np.round(days[open_]), unit="D")})
    x = pivot(replace(t, rows=rows), flow, seen.dates).reindex(columns=seen.things).fillna(0) if len(rows) else 0.
    took = (t.rows[flow.when] - t.rows[first]).dt.days.dropna().tail(2000)
    share = np.array([(took <= (d - today).days).mean() for d in seen.dates]) if len(took) else np.zeros(len(seen.dates))
    return x + usual_rows(seen, flow) * share[:, None]
