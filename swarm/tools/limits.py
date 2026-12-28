"""Lines that are full: what does not fit in a week is made earlier. Finds the limit of each line, and which part is moved first."""
from dataclasses import dataclass, replace

import numpy as np

from .plans import averaged, some, within
from .lines import roundest


def find_limits(arrive, size, groups):
    """Groups of parts that could share a line that is full in some weeks: again and again, the total of a week comes so close to the highest one that no batch would fit in any more.

    For each way to put the parts together: a list of (rows, the highest total, the smallest batch), and in which weeks nothing was moved because of it.
    """
    for g in groups.values():
        found, sure = [], np.ones(arrive.shape, bool)
        for k in np.unique(g):
            mine = np.flatnonzero(g == k)
            total, batch = arrive[mine].sum(axis=0), size[mine]
            full = total > total.max() - max(batch.max(), 1)
            if len(mine) > 1 and full.sum() >= 3 and (total > 0).sum() > 3:
                found.append((mine, float(total.max()), float(max(batch.min(), 1))))
                sure[mine] = ~full & ((arrive[mine] <= 0) | ~np.append(full[1:], False))
        yield found, sure


def pick(tries, many):
    """The best tries, of which no more than two with the same rule."""
    out = []
    for x in sorted(tries, key=lambda x: -x[0]):
        if len(out) < many and sum(x[1] is y[1] for y in out) < 2:
            out.append(x)
    return out


@dataclass
class Again:
    """The same plan, made again with a rule and a limit, from the first week on."""
    needed: np.ndarray
    stock: np.ndarray
    due: np.ndarray
    real: np.ndarray

    def __post_init__(self):
        self.weeks, self.check = self.real.shape[1], int(self.real.shape[1] * .7)               # the last weeks hang on weeks that the plan does not show

    def run(self, rule, rows):
        """`rule` has a row for each of `rows`."""
        return averaged(rule, self.weeks).run(self.needed[rows], self.stock[rows], self.due[rows])[0]

    def right(self, rule, most=0, rows=slice(None), want=None):
        """The share of arrivals that come out the same, less how far the total is off over time. `most` is the limit that these rows share."""
        want, there = self.run(rule, rows) if want is None else want, self.real[rows][:, :self.check]
        want = (within(want, rule.size, [(np.arange(len(want)), most)], rule.first) if most else want)[:, :self.check]
        use = (want > 0) | (there > 0)
        return np.mean((np.abs(want - there) <= .5)[use]) - np.abs((want - there).cumsum(axis=1)).sum() / max(there.cumsum(axis=1).sum(), 1e-9) if use.any() else 1.

    def settle(self, rule, line, most):
        """On a full line, hardly any week says by itself what the stock of a part may not fall under. So that number is moved up and down, one part after the other, until the whole plan comes out the same.

        Returns how right it is, the rule for these rows, the rows and the limit.
        """
        mine, size = some(rule, line), np.where(rule.size > 0, rule.size, 1)[line]
        if pieces_of(rule) is None:
            return self.right(mine, most, line), mine, line, most
        value = np.nan_to_num(mine.line[pieces_of(rule)].value).clip(0)
        mine = with_value(mine, slice(None), value)
        have, want = self.stock[line][:, None] + (self.due - self.needed)[line].cumsum(axis=1)[:, :self.weeks], self.run(mine, line)
        top = self.right(mine, most, line, want)
        for _ in range(4):
            before = top
            for j in range(len(line)) if top < 1 - 1e-9 else ():
                steps = np.unique(np.round(np.mod(have[j], size[j]), 1))                                       # what the rule does only changes at these numbers
                steps = np.concatenate([[0], *(steps + n * size[j] for n in range(int(max(value[j] - size[j], 0) // size[j]), int((value[j] + size[j]) // size[j]) + 1))])
                low, high = steps[:-1][np.diff(steps) > 0], steps[1:][np.diff(steps) > 0]
                same = np.full(len(low), j)
                trial, scores = self.run(with_value(some(mine, same), slice(None), (low + high) / 2), line[same]), []
                for x in trial:
                    want_now = want.copy()
                    want_now[j] = x
                    scores.append(self.right(mine, most, line, want_now))
                if max(scores) > top + 1e-9:
                    good = np.flatnonzero(np.array(scores) >= max(scores) - 1e-9)
                    n = good[np.argmin(np.abs((low + high)[good] / 2 - value[j]))]
                    value[j], top, want[j] = roundest(low[n], high[n]), scores[n], trial[n]
            if top <= before + 1e-9:
                break
        return top, with_value(mine, slice(None), value), line, most


def pieces_of(rule):
    """Which setting of the line is a number of pieces for each part, that no list says?"""
    return next((k for k, x in enumerate(rule.line) if x.unit == "pieces" and not x.source), None) if rule.full is rule.line else None


def with_value(rule, rows, value):
    """The same rule, with other numbers of pieces for some rows."""
    k, line = pieces_of(rule), list(rule.line)
    new = np.nan_to_num(line[k].value).copy()
    new[rows] = value
    line[k] = replace(line[k], value=new, by="each item and place")
    return replace(rule, line=line, full=line)
