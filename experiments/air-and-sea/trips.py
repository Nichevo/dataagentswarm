"""When will things arrive that are on their way? Not one date, but a range, for each way of shipping.

It is told nothing about ships and planes. It gets a list of shipments, and works out:

    the stages       the dates in the list, in the order in which they happen. A stage that is still empty has yet to come
    what decides     the columns that tell how long things take, such as the way of shipping, the supplier, or both together
    how far back     what happened lately says more about a busy port than what happened a year ago. How much more differs
    two ways         if no column says how things are shipped, but some take days and others weeks, that shows in the dates

Which columns is not a guess: every choice is tried on earlier days, with everything after that day hidden.

A range comes from real shipments: those of the same kind that took longer than this one already has. In one future, all shipments of a
kind get their luck from the same time in the past, because when a port is busy, everything through it is late.
"""
from itertools import combinations

import numpy as np
import pandas as pd

LOW, HIGH = .1, .9                                      # the range holds eight of ten
LATELY = 91                                             # days
SHARE = .5                                              # of the futures get their luck from lately, as a busy port stays busy for a while. The others get it from any time
WIDER = 1.2                                             # two years hold only a few bad times, so the range is made wider, by a factor that was right for twelve practice importers
LEAST = 8                                               # shipments of a kind. With fewer, all kinds are taken together
CLEARLY = .97                                           # another choice has to be so much better
EARLIER = range(28, 28 * 9, 28)                         # days back
SAME_TIME = .06                                         # how far apart in time, as a share of all shipments of a kind, luck still is the same


def quantile_loss(draws, real):
    """How good is a range? A wide one that holds the truth is as bad as a narrow one that does not. In days."""
    q = np.quantile(draws, [LOW, .5, HIGH], axis=1)
    return sum(np.maximum(p * (real - x), (p - 1) * (real - x)) for p, x in zip((LOW, .5, HIGH), q)) * 2 / 3


class Trips:
    def __init__(self, table, today, stages=None, by=None):
        """`table` has a row for each shipment. Dates that are in the future for open rows are plans, and no stage."""
        self.table, self.today = table.reset_index(drop=True), pd.Timestamp(today)
        dates = [c for c in table if pd.api.types.is_datetime64_any_dtype(table[c])]
        done = table[dates].dropna()
        order = sorted(dates, key=lambda c: (done[c] - done[dates[0]]).dt.days.mean())
        self.stages = stages or [c for c in order if table[c].max() < self.today and (table[c].isna().any() or c == order[0])]
        self.plan = next((c for c in order if c not in self.stages), None)
        self.x = np.stack([(self.table[c] - self.today).dt.days.to_numpy(float) for c in self.stages], axis=1)
        self.groups = [c for c in table if c not in dates and not pd.api.types.is_numeric_dtype(table[c]) and 1 < table[c].nunique() <= 60]
        self.ways = self.two_ways()
        if self.ways:
            self.groups.append("way that was found")
            self.table["way that was found"] = self.found
        self.by, self.tried = by or [], {}
        if by is None:
            self.choose()

    # Is there more than one way, and does no column say so?

    def two_ways(self):
        """If the times fall apart in two clear heaps, and no column splits them in the same way: the longest of the quick ones, and the shortest of the slow ones, in days."""
        took = self.x[:, -1] - self.x[:, 0]
        logs = np.sort(np.log(np.maximum(took[~np.isnan(took)], .5)))
        some = max(int(len(logs) * .02), 5)
        if len(logs) < 60:
            return None
        inside = np.arange(some, len(logs) - some)
        k = inside[np.argmax(logs[inside] - logs[inside - 1])]
        quick, slow = logs[:k], logs[k:]
        apart = (np.median(slow) - np.median(quick)) / max(quick.std() + slow.std(), .05)
        if logs[k] - logs[k - 1] < .15 or apart < 2.5:
            return None
        fast = pd.Series(took <= np.exp(logs[k - 1]) + .01, self.table.index).where(~np.isnan(took))
        for c in self.groups:
            if (fast.groupby(self.table[c]).mean().sub(.5).abs() > .45).mean() > .9:
                return None                                                                 # this column says it
        so_far = -self.x[:, 0]
        label = np.where(np.isnan(took), np.where(so_far > np.exp(logs[k - 1]), "slow", None), np.where(took <= np.exp(logs[k - 1]) + .01, "quick", "slow"))
        self.found = pd.Series(label, self.table.index, dtype=object)
        return float(np.exp(logs[k - 1])), float(np.exp(logs[k])), float(np.nanmean(fast.astype(float)))

    # Which columns

    def codes(self, by, table=None):
        """A number for the kind of each row. -1 if it is not known."""
        table = self.table if table is None else table
        if not by:
            return np.zeros(len(table), int)
        key = pd.MultiIndex.from_frame(self.table[by].astype(str))
        codes = pd.Series(np.arange(len(u := key.unique())), u)
        out = codes.reindex(pd.MultiIndex.from_frame(table[by].astype(str))).fillna(-1).to_numpy(int)
        return np.where(table[by].isna().any(axis=1), -1, out)

    def hidden(self, day):
        """What was known on an earlier day (in days from today)."""
        x = np.where(self.x < day, self.x, np.nan)
        return x[~np.isnan(x[:, 0])] - day, ~np.isnan(x[:, 0])

    def choose(self):
        marks, best = {}, None
        def mark(by):
            if tuple(by) in marks:
                return marks[tuple(by)]
            loss, many, codes = 0., 0, self.codes(by)
            for back in EARLIER:
                x, there = self.hidden(-back)
                soon = (self.x[:, 0] >= -back) & (self.x[:, 0] < 28 - back)                   # what was ordered in the month after: as if that was on this very day
                x = np.concatenate([x, np.where(np.arange(x.shape[1]) == 0, 0, np.full((soon.sum(), x.shape[1]), np.nan))])
                there = np.concatenate([np.flatnonzero(there), np.flatnonzero(soon)])
                real = self.x[there, -1] + np.where(np.arange(len(there)) < len(there) - soon.sum(), back, -self.x[there, 0])
                on = np.isnan(x[:, -1]) & ~np.isnan(real)
                if on.sum() < 5 or (~np.isnan(x[:, -1])).sum() < 30:
                    continue
                loss, many = loss + quantile_loss(draw(x, codes[there], np.flatnonzero(on), 40, np.random.default_rng(back)), real[on]).sum(), many + on.sum()
            marks[tuple(by)] = loss / max(many, 1)
            return marks[tuple(by)]
        choice, best = [], None
        for size in (1, 2):                                                                 # simplest first
            for by in map(list, combinations(self.groups, size)):
                if (size == 1 or set(choice) & set(by)) and mark(by) < CLEARLY * mark(choice) and (best is None or mark(by) < mark(best)):
                    best = by                                                               # a second column only next to the one that is best alone
            choice, best = best or choice, None
        self.by, self.tried = choice, marks

    # What comes next

    def arrivals(self, many=200, seed=0, new=None):
        """For each open shipment, in how many days it arrives, in `many` futures. `new` is a table with shipments that do not exist yet and would be ordered today. Returns (rows, draws, draws of the new ones)."""
        x, codes = self.x, self.codes(self.by)
        open_ = np.flatnonzero(np.isnan(x[:, -1]))
        if new is not None:
            extra = np.full((len(new), x.shape[1]), np.nan)
            extra[:, 0] = 0
            x, codes = np.concatenate([x, extra]), np.concatenate([codes, self.codes(self.by, new)])
        rows = np.concatenate([open_, np.arange(len(self.x), len(x))])
        out = draw(x, codes, rows, many, np.random.default_rng(seed))
        return open_, out[:len(open_)], out[len(open_):]


def draw(x, codes, rows, many, rng):
    """In how many days each of these rows reaches its last stage: rows x futures. `x` is rows x stages, in days from today, and what is not known yet is empty."""
    out, stages = np.zeros((len(rows), many)), x.shape[1]
    at = (~np.isnan(x[rows])).cumsum(axis=1).argmax(axis=1)                                 # the latest stage that each has reached
    for kind in np.unique(codes[rows]):
        mine = codes[rows] == kind
        like = codes == kind if kind >= 0 else np.ones(len(x), bool)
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
