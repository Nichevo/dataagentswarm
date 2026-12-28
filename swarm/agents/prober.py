"""Prober: what could another plan still change?

Reads   numbers, chosen, connections, and the rows of every file
Writes  could: what a number would be in the next four weeks without something that is planned, such as promotions, and with as much of it as in the busiest four weeks so far
Cares   about what a person can still decide, and what the method with the job does better with

How important something is, is not the same as what it does right now. Promotions can matter a lot in a month without any. So the same forecast is made again with other plans,
and with everything else as it is. That says what the swarm expects, and is no proof that one thing causes the other. The busiest four weeks are taken as they were, for all things
at once, because a mix of the best weeks of each thing may never happen.
"""
import numpy as np

from ..methods.pattern import answer, extras
from ..methods.seen import seen as look
from ..tools.dates import DAY

SPAN = 28                                       # days
OFTEN = .25                                     # something that a person can leave out was not there at least this part of the time. That is not so for a price or the weather
PATTERN = "pattern of "


def work(run):
    chosen = run.read("chosen")

    def one(k):
        r, out = chosen.iloc[k], []
        n, (base, *takes) = run.number(r.number), r.method.split(", with ")
        group = base[len(PATTERN):].removeprefix("each ") if base.startswith(PATTERN) and base != PATTERN + "each one" else "each one" if base.startswith(PATTERN) else "everything"
        could, ahead = extras(run, n), run.forecast(r.number)
        takes = [k for k in takes if k in could]
        for name in takes:
            if could[name] is not None and not isinstance(could[name], tuple) and ahead is not None and not run.is_level(n):
                out += probe(run, look(run, n), ahead, group, takes, name, could[name])
        return out
    run.write("could", [row for some in run.share("numbers", range(len(chosen)), one) for row in some])


def probe(run, seen, ahead, group, takes, name, driver):
    """One number, and one thing that is planned: what it would be without, as planned, and with the most."""
    plan, known = seen.lined_up(driver).fillna(0), len(seen.y)
    soon = np.flatnonzero(plan.index[known:] <= run.today + SPAN * DAY) + known
    past = plan.to_numpy(float)[:known]
    if not len(soon) or len(past) < 3 * len(soon) or past.min() < 0 or (past == 0).mean() < OFTEN:
        return []
    size = seen.y.tail(len(soon)).mean().fillna(0).to_numpy()
    busy = np.convolve(past @ size, np.ones(len(soon)), "valid")
    most, first = past[busy.argmax():][:len(soon)], answer(seen, group, takes)
    out = []
    for there in np.zeros_like(most), most:
        other = plan.copy()
        other.iloc[soon] = there
        changed = (answer(seen, group, takes, {name: other}) / first.where(first > 0)).reindex(index=ahead.index, columns=ahead.columns).fillna(1)
        out.append(float((ahead * changed)[ahead.index <= run.today + SPAN * DAY].sum().sum()))
    return [(str(seen.n), name, out[0], float(ahead[ahead.index <= run.today + SPAN * DAY].sum().sum()), out[1], plan.index[busy.argmax()])]
