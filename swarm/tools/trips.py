"""When will things arrive that are on their way? Not one date, but a range, for each way of shipping.

A range comes from real shipments: those of the same kind that took longer than this one already has, and what happened lately says more than what happened a year ago. In one
future, all shipments of a kind get their luck from the same time in the past, because when a port is busy, everything through it is late.

More about it, such as how to find out by itself which columns decide how long things take, is in experiments/air-and-sea.
"""
import numpy as np

LATELY = 91                                             # days
SHARE = .5                                              # of the futures get their luck from lately, as a busy port stays busy for a while. The others get it from any time
WIDER = 1.2                                             # two years hold only a few bad times, so the range is made wider, by a factor that was right for twelve practice importers
LEAST = 8                                               # shipments of a kind. With fewer, all kinds are taken together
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
    at = (~np.isnan(x[rows])).cumsum(axis=1).argmax(axis=1)                                 # the latest stage that each has reached
    for kind in np.unique(codes[rows]):
        mine = codes[rows] == kind
        like = codes == kind
        luck, new = rng.random(many), rng.random(many) < SHARE                              # the time in the past that each future gets its luck from
        for reached in np.unique(at[mine]):
            these = np.flatnonzero(mine & (at == reached))
            so_far = -x[rows[these], reached]
            days = np.zeros((len(these), many))
            for step in range(reached, stages - 1):
                took, share = finished(x, like, step)
                when = np.where(new, 1 - share * (1 - luck), luck)
                if step == reached:                                                         # it has already taken a while, so only those that took longer still count
                    longer = took[None] > so_far[:, None]
                    n = longer.sum(axis=1)
                    place = near(when, n, rng)
                    order = np.argsort(~longer, axis=1, kind="stable")                      # those that count, still in the order of time
                    days = took[np.take_along_axis(order, place, axis=1)] - so_far[:, None]
                    beyond = n == 0
                    if beyond.any():                                                        # longer than any before: nobody knows, so a part of the usual time
                        days[beyond] = 1 + rng.exponential(max(np.median(took) * .15, 1), (beyond.sum(), many))
                else:
                    days = days + took[near(when, np.full(len(these), len(took)), rng)]
            middle = np.median(days, axis=1, keepdims=True)
            out[these] = np.maximum(middle + (days - middle) * WIDER, 1)
    return out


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
