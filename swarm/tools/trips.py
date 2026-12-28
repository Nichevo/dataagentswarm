"""When will things arrive that are on their way? Not one date, but a range, for each way of shipping.

A range comes from real shipments: those of the same kind that took longer than this one already has, and what happened lately says more than what happened a year ago. In one
future, all shipments get their luck from the same time in the past, because when a port is busy, everything through it is late. And everything takes a bit longer or shorter than
it did, by as much as one month usually differs from those before it. Real parcels showed that this matters if you ask how many come in one week.

More about it, such as how to find out by itself which columns decide how long things take, is in experiments/air-and-sea.
"""
import numpy as np
import pandas as pd

LATELY = 91                                             # days
SHARE = .5                                              # of the futures get their luck from lately, as a busy port stays busy for a while. The others get it from any time
WIDER = 1.2                                             # two years hold only a few bad times, so the range is made wider, by a factor that was right for twelve practice importers
LEAST = 8                                               # shipments of a kind. With fewer, all kinds are taken together
MANY, START = 30, 3                                     # a month counts if so many arrived in it, and the first three do not, as only the quick ones had arrived by then
SAME_TIME = .06                                         # how far apart in time, as a share of all shipments of a kind, luck still is the same


def arrivals(table, today, stages, by, many=200, seed=0):
    """In how many days does each shipment arrive that is on its way? `stages` are the columns with its dates, from ordered to arrived, and those in `by` make a kind. Returns the rows of these
    shipments, and rows x futures."""
    x = np.stack([(table[c] - today).dt.days.to_numpy(float) for c in stages], axis=1)
    rows = np.flatnonzero(np.isnan(x[:, -1]))
    return rows, draw(x, table.groupby(by).ngroup().to_numpy(), rows, many, np.random.default_rng(seed))


def draw(x, codes, rows, many, rng):
    """In how many days each of these rows reaches its last stage: rows x futures. `x` is rows x stages, in days from today, and what is not known yet is empty."""
    out, stages = np.zeros((len(rows), many)), x.shape[1]
    luck, new = rng.random(many), rng.random(many) < SHARE                                  # the time in the past that each future gets its luck from
    slower = np.exp(changes(x, codes) * rng.standard_normal(many))
    at = (~np.isnan(x[rows])).cumsum(axis=1).argmax(axis=1)                                 # the latest stage that each has reached
    for kind in np.unique(codes[rows]):
        mine = codes[rows] == kind
        like = codes == kind
        for reached in np.unique(at[mine]):
            these = np.flatnonzero(mine & (at == reached))
            so_far = -x[rows[these], reached]
            days = np.zeros((len(these), many))
            for step in range(reached, stages - 1):
                took, share = finished(x, like, step)
                when = np.where(new, 1 - share * (1 - luck), luck)
                if step == reached:                                                         # it has already taken a while, so only those that took longer still count
                    each, same = np.unique(so_far, return_inverse=True)                     # many of them left on the same day
                    longer = took[None] > each[:, None]
                    n = longer.sum(axis=1)[same]
                    place = near(when, n, rng)
                    order = np.argsort(~longer, axis=1, kind="stable")                      # those that count, still in the order of time
                    days = took[order[same[:, None], place]] - so_far[:, None]
                    beyond = n == 0
                    if beyond.any():                                                        # longer than any before: nobody knows, so a part of the usual time
                        days[beyond] = 1 + rng.exponential(max(np.median(took) * .15, 1), (beyond.sum(), many))
                else:
                    days = days + took[near(when, np.full(len(these), len(took)), rng)]
            middle = np.median(days, axis=1, keepdims=True)
            out[these] = np.maximum((middle + (days - middle) * WIDER) * slower, 1)
    return out


def changes(x, codes):
    """How much a month usually differs from the three before it, in how long everything takes: about .1 if that is 10%. Months are by the day on which shipments arrived."""
    took = x[:, -1] - x[:, 0]
    done = ~np.isnan(took)
    month, took = np.floor(x[done, -1] / 30).astype(int), pd.Series(took[done])
    usual = (took / took.groupby(codes[done]).transform("median").clip(lower=1)).groupby(month).agg(["median", "size"])
    months = np.log(usual["median"][usual["size"] >= MANY].clip(lower=.05).to_numpy())[START:]
    apart = [months[i] - months[max(i - 3, 0):i].mean() for i in range(1, len(months))]
    return float(np.sqrt(np.mean(np.square(apart)))) if len(apart) >= 3 else 0.


def finished(x, like, step):
    """How long this step took for others, in the order in which they finished, and which share of them did lately. By when they finished: of those that began lately, only the quick ones have."""
    a, b = x[:, step], x[:, step + 1]
    done = ~np.isnan(a) & ~np.isnan(b)
    use = np.flatnonzero(done & like if (done & like).sum() >= LEAST else done)
    if not len(use):
        return np.ones(1), 1.
    use = use[np.argsort(b[use], kind="stable")]
    return b[use] - a[use], max((b[use] > -LATELY).mean(), min(LEAST / len(use), 1))


def near(luck, n, rng):
    """A place in a list of n for each future: all rows near the same moment."""
    n = np.maximum(n, 1)[:, None]
    p = luck[None] + rng.uniform(-SAME_TIME, SAME_TIME, (len(n), len(luck)))
    p = np.abs(np.where(p > 1, 2 - p, p))
    return np.minimum((p * n).astype(int), n - 1)
