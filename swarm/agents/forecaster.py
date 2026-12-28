"""Forecaster: tries one method on one number, at the end of one day.

Reads   the rows of every file, connections, waits, and what other Forecasters said about the numbers that this one leans on
Writes  offers (which methods fit this number), and a forecast for every try, in the folder `tried`
Cares   about one method at a time. Which one is best is for the Judge

If a method goes wrong, the Judge never sees a forecast by it, and takes another one. If every method goes wrong for a number, it gets the recent average,
which is worked out here in two lines, with nothing that others use.
"""
import numpy as np
import pandas as pd

from ..methods import linked, pattern, ready, together, totals
from ..methods.learn import can_learn
from ..methods.seen import seen as look, some_things, told_ahead, ways_to_group
from ..tools.folder import at_once

RECENT, STAYS, PATTERN, PLAN, MIX, BALANCE, TOGETHER = "recent average", "stays as it is", "pattern of ", "the plan, corrected", "what it goes into or comes from", "what comes in and goes out", "what all of them teach"
READY, TOLD = "what a ready-made model says", "a ready-made model that knows what is coming"             # the same model, see methods/ready.py. It only sees the numbers themselves, or what is known in advance too
MODELS = TOGETHER, READY, TOLD                  # each of them answers for all things at once, and can be averaged with any other
TOTALS, HALFWAY, DOWN = "what the totals say", "half of the way to what the total says", "all of the way to what the total says"
IN_ADVANCE = "what is known in advance"         # the name for all holidays, promotions, prices and so on together, for a person who wants to switch them off
FEW = 4                                         # with fewer things the total says little that they do not


def offer(run, number, slot):
    """Which methods fit this number, from simple to clever, and what a pattern could also take into account."""
    n = run.number(number)
    level, y, step = run.is_level(n), run.history(n), run.step(n)
    simple = [STAYS, RECENT] if level else [RECENT, STAYS]
    names = list(ways_to_group(run, n))
    facts = [name for name in names if name not in n.things]
    named = lambda name: name if name in ("everything", "each one") else f"each {name}"
    simple += [PATTERN + named(name) for name in ["everything", *facts, *[name for name in names if name in n.things], "each one"]]
    simple += [method for method, kind in ((PLAN, "plan for"), (MIX, "goes into"), (BALANCE, "in and out")) if linked.links(run, n, kind)]
    out = [(number, method, "simple") for method in simple]
    out += [(number, name, "known" if what is not None else "extra") for name, what in pattern.extras(run, n).items()]
    learns, asks = not level and together.enough(y, step), ready.enough(y, step, run.ahead)
    if learns and can_learn():
        out.append((number, TOGETHER, "all together"))
    if asks and ready.can_ask():
        something = told_ahead(run, n) or any(run.table(name).columns("named") for name in run.names())
        out += [(number, READY, "ready-made")] + ([(number, TOLD, "ready-made")] if something else [])
    if not level:
        out += [(number, TOTALS, "totals")] if totals.enough(y, step) else [(number, HALFWAY, "total"), (number, DOWN, "total")] if y.shape[1] >= FEW else []
    missing = [f"{what} left out, because {library} cannot be used here. To get it, type: conda install -c conda-forge {library.lower()}" for what, library, needed, there in (
        ("The methods that learn from everything together were", "LightGBM", learns, can_learn()), ("The small ready-made model was", "onnxruntime", asks, ready.can_ask())) if needed and not there]
    if missing:
        run.write("notes", missing, slot)
    not_allowed = {x.strip().lower() for x in run.about("not allowed").split(",") if x.strip()}
    kept = [o for o in out if not {o[1].lower(), *([IN_ADVANCE] if o[2] == "known" else [])} & not_allowed]
    if some_things(run, n) is not None:
        kept.append((number, "a quick look first", "quick"))
    run.write("offers", kept if any(o[2] == "simple" for o in kept) else [(number, RECENT, "simple")], slot)


def answer(run, number, method, day, quick=""):
    """Writes down what this method would have said at the end of a day. If it is asked for a number that another one leans on, it is worked out here if nobody did it yet."""
    n, day = run.number(number), pd.Timestamp(day)
    file = run.try_file(number, method, day, quick == "yes")
    if file.exists():
        return
    try:
        said = say(look(run, n, day, quick == "yes"), method)
    except Exception:
        if method != RECENT:
            raise
        y = run.at(day).wide(n)                                 # the last resort, for when even this goes wrong
        said = pd.DataFrame([y.tail(8).mean()] * 12, y.index[-1] + (y.index[-1] - y.index[-2]) * np.arange(1, 13), y.columns).fillna(0)
    keep(file, said)


def keep(file, said):
    file.parent.mkdir(parents=True, exist_ok=True)
    with at_once(file) as part:
        said.astype(float).to_pickle(part)


def leaned_on(seen, other):
    """What the method that got the job says about a number that this one leans on, at the end of the same day."""
    if seen.run.today == seen.now.today and str(other) in set(seen.now.read("directed").number):
        return seen.now.forecast(str(other))                    # with what a person wants different about it
    chosen = seen.now.read("chosen")
    method = next(iter(chosen.method[chosen.number == str(other)]), RECENT)
    said = seen.run.tried(str(other), method)
    return said if said is not None else say(look(seen.now, other, seen.run.today), method)


def say(seen, method):
    base, *takes = method.split(", with ")
    last = [k for k in takes if k in (TOTALS, HALFWAY, DOWN)]
    said = the_base(seen, base, [k for k in takes if k not in last])
    for k in last:
        said = totals.with_totals(seen, said) if k == TOTALS else totals.from_above(seen, said, .5 if k == HALFWAY else 1., takes)
    return said if seen.shut is None else said.mask(seen.shut[len(seen.y):], 0.)


def the_base(seen, base, takes):
    y, still = seen.y, lambda values: pd.DataFrame(np.tile(np.asarray(values, float), (len(seen.dates), 1)), seen.dates, seen.things)
    if base == STAYS:
        return still(y.ffill().fillna(0).iloc[-1])
    if base == RECENT:
        return still(pattern.recent(pattern.begun(y), seen.step).fillna(0))
    if base == PLAN:
        return linked.from_plan(seen, leaned_on)
    if base == MIX:
        return linked.from_mix(seen, leaned_on)
    if base == BALANCE:
        return linked.from_balance(seen, leaned_on)
    models = [k for k in (base, *takes) if k in MODELS]
    said = [by_a_model(seen, k) for k in models]
    if base not in MODELS:
        group = base[len(PATTERN):]
        said.append(pattern.answer(seen, group if group in ("everything", "each one") else group[len("each "):], [k for k in takes if k not in models]))
    return sum(said) / len(said)                                # what a model learned from very many things, and what the thing itself did, are both right about something


def by_a_model(seen, which):
    """This takes long, so it is only done once for each day. It is written down right away, for the agents that help with what comes after it."""
    said = seen.run.tried(str(seen.n), which, seen.quick)
    if said is not None:
        return said
    said = together.answer(seen) if which == TOGETHER else ready.ahead(pattern.begun(seen.y), seen.dates, together.what_is_known(seen)[0] if which == TOLD else (), seen.run.each_step, seen.now.share)
    keep(seen.now.try_file(str(seen.n), which, seen.run.today, seen.quick), said)
    return said
