"""Comparer: where would your own plan be different, if it had better input?

Reads   the rules that the Rule learner found, the forecast of what is sold with its ranges, how long things really took, and your plan
Writes  causes: what goes into your plan that the files do not bear out
        differs, differs_steps: the lines of the plan that would be different, by how much, when, and because of which cause
Cares   about not bothering anybody with a line that would come out about the same

It does not make a plan of its own. It lets your own planning system, as the Rule learner understood it, make its plan once more: with the forecast put right where
the swarm is sure that it is off, and with the time that things really take. What that changes is added to your plan, so where the rules are not quite right, that cancels out.
"""
import numpy as np
import pandas as pd

from ..tools.causes import forecasts, late
from ..tools.dates import DAY, ends
from .rule_learner import FILE

AHEAD = 91                                      # days that a line is added up over
WORTH = .15                                     # a line has to change by this share of it, and by a whole batch
RARE = .15                                      # share of the lines with the same rule, at most, that somebody can have changed by hand
SINGLE, HELPS = 12, .3                          # causes that are worked out one by one, and the share of a change that has to come from one of them
LINES, BY_HAND = 3000, -1                       # lines at most, and what stands in place of a cause if a line does not follow the rules of its own system


def work(run):
    if not (run.folder / FILE).exists():
        return
    chain = pd.read_pickle(run.folder / FILE)
    found = [*forecasts(run, chain), *late(run, chain)]
    causes = [c for c in found if c.kind in ("forecast", "late")]
    better, why = changed(chain, causes), reasons(chain, causes, run.today)
    lines, steps = [], []
    for name, plan in chain.plans.items():
        theirs, many = plan.sheet.x[plan.start], ahead(plan, run.today)
        last, names = ends(plan.sheet.dates, plan.sheet.step), called(chain, name)
        total, more, size = theirs[:, :many].sum(axis=1), moved(better[name], many), batches(name, plan)
        use, off = worth(more, total, size), np.zeros(len(theirs))
        own, until = theirs - chain.usual[name], plan.until()
        for r in np.flatnonzero(until >= 4):                                    # does the plan follow the rules of its own system?
            off[r] = moved(own[[r]], min(many, until[r]))[0]
        by_hand = worth(off, total, size)
        for rows in chain.alike(name):
            by_hand[rows] &= by_hand[rows].sum() <= max(RARE * len(rows), 1)    # if many do not, it is the rule that is wrong
        for r in np.flatnonzero(use | by_hand):
            instead, new = (total[r] + more[r], theirs[r] + better[name][r]) if use[r] else (total[r] - off[r], chain.usual[name][r])
            lines.append([plan.file, *names[r], size[r], plan.sheet.dates[0], last[many - 1], total[r], max(instead, 0), why(name, r, more[r]) if use[r] else BY_HAND, off[r] if by_hand[r] else 0])
            steps.append((plan.sheet.dates[:many], theirs[r, :many], np.maximum(new[:many], 0)))
    usual = pd.DataFrame(lines).groupby(1)[7].mean() if lines else {}
    order = sorted(range(len(lines)), key=lambda k: -abs(lines[k][8] - lines[k][7]) / max(usual[lines[k][1]], 1e-9))[:LINES]                   # the largest first, and pieces are not compared with kilos
    many = pd.Series([line[-2] for line in lines], dtype=int).value_counts()
    earlier = lambda c: sum(int(((more > 0) & (chain.plans[name].sheet.x[chain.plans[name].start].sum(axis=1) > 0)).sum()) for name, more in c.slower.items())
    run.write("causes", [(k, c.kind, c.by, c.group, *c.dates, c.theirs, c.ours, c.low, c.high, c.lean, earlier(c) or many.get(k, 0) if k <= len(causes) else 0)
                         for k, c in enumerate([*causes, *(c for c in found if c.kind not in ("forecast", "late"))], 1)])
    run.write("differs", [(k, *lines[j]) for k, j in enumerate(order, 1)])
    run.write("differs_steps", [(k, *row) for k, j in enumerate(order, 1) for row in zip(*steps[j])])


def ahead(plan, today):
    """The steps of a plan that a line is added up over."""
    return max(int((plan.sheet.dates <= today + AHEAD * DAY).sum()), 1)


def batches(name, plan):
    """How many pieces go together, for each row of a plan. Nothing if it is exactly what is needed."""
    size = np.zeros(len(plan.takes))
    for rows, rule, *_ in plan.rules.values() if name == "places" else plan.rules:
        size[rows] = rule.size
    return size


def reasons(chain, causes, today):
    """A function that says which cause moves a row most. The largest causes are worked out one by one, and each of the others is about a single thing, so for that it is clear."""
    order = sorted(range(len(causes)), key=lambda k: (causes[k].kind != "late", -abs(causes[k].theirs - causes[k].ours)))
    alone = [{name: moved(x, ahead(chain.plans[name], today)) for name, x in changed(chain, [causes[k]]).items()} for k in order[:SINGLE]]
    sells = chain.places.rules["sells"][0] if chain.places else None

    def why(name, row, more):
        pull = [x[name][row] * np.sign(more) for x in alone]
        if pull and max(pull) >= HELPS * abs(more):
            return order[int(np.argmax(pull))] + 1
        if name == "places" and row in sells:
            return next((k + 1 for k in order[SINGLE:] if causes[k].factor is not None and causes[k].factor[np.flatnonzero(sells == row)[0]] != 1), 0)
        return 0
    return why


def changed(chain, causes):
    """What is sent, made and bought more than in the plan, if these causes are put right."""
    factor, slower = None, {}
    for c in causes:
        if c.factor is not None:
            factor = c.factor * (1 if factor is None else factor)
        slower = {**slower, **{k: v + slower.get(k, 0) for k, v in c.slower.items()}}
    new = chain.play(factor, slower)
    return {name: new[name] - chain.usual[name] for name in chain.plans}


def moved(more, steps):
    """How much more over so many steps. A batch that only just moves into the next step says nothing, so it is the middle one of a few numbers of steps."""
    some = max(steps // 3, 1)
    return np.median(more.cumsum(axis=1)[:, max(steps - 1 - some, 0):steps + some], axis=1)


def worth(more, total, size):
    return (np.abs(more) >= np.maximum(size, 1) - .5) & (np.abs(more) >= WORTH * np.maximum(total, 1e-9))


def called(chain, name):
    """For each row of a plan what happens to it, the item, and the place."""
    plan = chain.plans[name]
    if name == "places":
        return [("send", str(item), str(place)) for item, place in zip(plan.item, plan.sheet.rows.iloc[:, plan.place])]
    return [("make" if made else "buy", str(item), "") for made, item in zip(plan.recipe.any(axis=1), plan.names)]
