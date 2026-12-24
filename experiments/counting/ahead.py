"""What comes next, when not everything goes as planned.

A production plan is a promise that is hardly ever kept to the last piece. The brains learn which share of it is really made, and that share goes into
everything that hangs on it: the containers, the open orders and the stock. Each answer is one small sum with a few inputs. So for each input they can
say how far the answer moves if it turns out lower or higher.

How sure they are does not come from a formula. They do the same sum for earlier moments with the rest hidden, and look how far off it was.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).parents[1] / d) for d in ("any-data", "drp")]
from sensitivity import how_far, one_at_a_time

BLOCK, EARLIER = 8, 14                                          # weeks to look ahead, and how many earlier stretches of eight weeks are played again
GUESS = .35                                                     # a size that was worked out is hardly ever further off than this. With many of them, too large and too small even out


@dataclass
class Weeks:
    """What happened in each week, as weeks x items. `now` is the row of this week. Only the plan has numbers after it."""
    plan: np.ndarray
    made: np.ndarray
    ordered: np.ndarray
    sent: np.ndarray
    sold: np.ndarray
    held: np.ndarray                                            # in all places, at the end of the week
    coming: np.ndarray                                          # on the way to the warehouse, at the end of the week
    teu: np.ndarray
    now: int
    trip: int                                                   # weeks from the factory to the warehouse
    groups: dict                                                # ways to put items together, such as {"line": …}, with a code for each item

    def last(self, x, t, blocks=1):
        """The total of the last stretches of eight weeks before the end of week t."""
        return x[max(t + 1 - BLOCK * blocks, 0):t + 1].sum(0)

    def next(self, x, t, weeks=BLOCK):
        return x[t + 1:t + 1 + weeks].sum(0)


def share(weeks, t, way):
    """Which part of the plan was really made in the last 24 weeks, for each item, if its group `way` has a share of its own. A group with little in it leans on the share of everything."""
    made, plan, g = weeks.last(weeks.made, t, 3), weeks.last(weeks.plan, t, 3), weeks.groups[way]
    total, many = made.sum() / max(plan.sum(), 1e-9), g.max() + 1
    lean = .1 * plan.sum() / many + 1e-9
    return ((np.bincount(g, made, many) + lean * total) / (np.bincount(g, plan, many) + lean))[g]


def achieved(weeks):
    """The way to put items together that said best, in the last six stretches, how much of each line's plan would be made. Simple first: the others have to be 3% better."""
    lines = weeks.groups.get("line", next(iter(weeks.groups.values())))
    by_line = lambda x: np.bincount(lines, x)
    off = {way: sum(np.abs(by_line(weeks.next(weeks.plan, t) * share(weeks, t, way) - weeks.next(weeks.made, t))).sum() for t in range(weeks.now - BLOCK, weeks.now - 7 * BLOCK, -BLOCK)) for way in weeks.groups}
    return min(off, key=lambda way: off[way] * (1 if way == "everything" else 1.03))


@dataclass
class Outlook:
    """An answer, what it hangs on, and how far it moves with each of those."""
    what: str
    value: float
    low: float                                                  # in 8 out of 10 earlier stretches reality was between these two
    high: float
    how: str                                                    # "the sum", or "as it is now" if that was closer in earlier stretches
    off: dict                                                   # how far each of the two was off in earlier stretches
    inputs: pd.DataFrame                                        # the answer with each input low and high, the one that matters most first
    calculate: object
    values: dict
    now: float


def sums(weeks, t, size, box, way):
    """The three answers for the eight weeks after week t, each as a sum with its inputs, and only from what was known then."""
    made = weeks.next(weeks.plan, t) * share(weeks, t, way)
    real = made.sum() / max(weeks.next(weeks.plan, t).sum(), 1e-9)                                       # the share of all of the plan
    made, soon = made / real, weeks.next(weeks.plan, t, max(BLOCK - weeks.trip, 0)) * share(weeks, t, way) / real
    each, m3 = (size.volume if box.limit == "room" else size.weight).to_numpy(), size.volume.to_numpy()
    waiting = weeks.ordered[:t + 1].sum() - weeks.sent[:t + 1].sum()
    sells = weeks.last(weeks.sold, t).sum()                                                              # not the forecast of the brains: the next eight weeks sell as much as the last eight
    orders = sells * weeks.last(weeks.ordered, t, 12).sum() / max(weeks.last(weeks.sold, t, 12).sum(), 1e-9)      # orders jump up and down, but over two years they follow the sales
    load, held, coming, leaves = made @ each, weeks.held[t] @ m3, weeks.coming[t] @ m3, weeks.last(weeks.sold, t) @ m3
    name = "m3 in a container" if box.limit == "room" else "kilos in a container"
    return {
        "TEU": (lambda **x: load * x["made of the plan"] * x["size of the goods"] / x[name], {"made of the plan": real, name: box.each, "size of the goods": 1.}, weeks.last(weeks.teu, t).sum()),
        "open orders": (lambda **x: max(waiting + x["new orders"] - made.sum() * x["made of the plan"], 0), {"made of the plan": real, "new orders": orders}, waiting),
        "m3 in stock": (lambda **x: (held + coming + soon @ m3 * x["made of the plan"] - leaves * x["sales"]) * x["size of the goods"], {"made of the plan": real, "sales": 1., "size of the goods": 1.}, held),
    }


def really(weeks, t, size):
    """What came of it, eight weeks after week t. `inputs` are the inputs of the sums as they turned out, next to what was said."""
    then, m3 = t + BLOCK, size.volume.to_numpy()
    return {"TEU": weeks.next(weeks.teu, t).sum(), "open orders": weeks.ordered[:then + 1].sum() - weeks.sent[:then + 1].sum(), "m3 in stock": weeks.held[then] @ m3}, \
           {"made of the plan": weeks.next(weeks.made, t).sum() / max(weeks.next(weeks.plan, t).sum(), 1e-9), "new orders": weeks.next(weeks.ordered, t).sum(), "sales": (weeks.next(weeks.sold, t) @ m3) / max(weeks.last(weeks.sold, t) @ m3, 1e-9)}


def outlook(weeks, size, box, way=None):
    """The containers, the open orders and the stock of the next eight weeks."""
    way = way or achieved(weeks)
    earlier = [t for t in range(weeks.now - BLOCK, weeks.now - BLOCK * (EARLIER + 1), -BLOCK) if t > 100]
    past, now, out = [(sums(weeks, t, size, box, way), *really(weeks, t, size)) for t in earlier], sums(weeks, weeks.now, size, box, way), []
    usual = lambda x, q: float(np.quantile(x, q, method="weibull")) if len(x) > 4 else 1 + (q - .5) / 2
    guessed = (size.guessed != "").to_numpy()
    for what, (calculate, values, as_now) in now.items():
        real = np.array([r[what] for _, r, _ in past])
        said = {"the sum": np.array([s[what][0](**s[what][1]) for s, *_ in past]), "as it is now": np.array([s[what][2] for s, *_ in past])}
        off = {how: float(np.abs(x - real).sum() / max(real.sum(), 1e-9)) for how, x in said.items()}
        how = "as it is now" if off["as it is now"] < .98 * off["the sum"] else "the sum"
        value, ratio = calculate(**values) if how == "the sum" else as_now, real / np.maximum(said[how], 1e-9)
        inputs = {}
        for name, x in values.items():                          # how far each input was off in earlier stretches
            if name == "size of the goods":
                m3 = weeks.next(weeks.plan, weeks.now) * size.volume.to_numpy()
                unsure = .005 + GUESS * float(np.sqrt((m3[guessed] ** 2).sum()) / max(m3.sum(), 1e-9))
                inputs[name] = (1 - unsure, 1., 1 + unsure)
            elif name.endswith("in a container"):
                inputs[name] = (box.spread[0], x, box.spread[1]) if box.learned else (x * .85, x, x * 1.12)
            else:
                r = np.array([came[name] / max(s[what][1][name], 1e-9) for s, _, came in past])
                inputs[name] = (x * min(usual(r, .1), 1), x, x * max(usual(r, .9), 1))
        out.append(Outlook(what, value, value * usual(ratio, .1), value * usual(ratio, .9), how, off, one_at_a_time(calculate, inputs)[0], calculate, values, float(as_now)))
    return out


def enough(orders):
    """The least share of the plan that has to be made to keep the open orders from growing."""
    return how_far(orders.calculate, "made of the plan", 0, 1.5, orders.now, orders.values)
