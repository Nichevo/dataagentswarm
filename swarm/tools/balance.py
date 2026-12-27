"""Which column of a plan is what? What is left has to be what was left before, plus what comes in, minus what goes out. No name is needed for that."""
from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd

from .plans import NEAR, earlier, later, place_of

SURE = .9                                       # share of the cells that have to come out exactly right
LONGEST = 16                                    # weeks that something can take, at most


def last_digit(x):
    return next((u for u in (1, .1, .01) if np.abs(np.round(x / u) * u - x).max() < 1e-6), .001)


@dataclass
class Balance:
    left: str
    comes_in: list
    goes_out: tuple                                     # one column, or two of which the higher one counts
    share: float
    late: tuple = ()                                    # a column that only comes in some weeks later, and how many weeks for each row


def better(new, old, wrong=.003):
    """A longer explanation is only taken if it gets at least half of what was still wrong right. Shares of cells."""
    return new - old > max((1 - old) / 2, wrong)


def find_balance(s, last=(), most=20000):
    """Which column is the stock that is left? It must be right to the last digit, in nearly every cell.

    `last` holds numbers from other files, on the last day before the plan. If one of them is the stock, the first week can be checked too.
    """
    found = best = search_balance(s, None, most)
    fits = .5                                                           # any other number than the stock would hardly ever be right
    for x in last if found else ():
        if trial := search_balance(s, x, most):
            came = sum((s.x[c][:, 0] for c in trial.comes_in), 0) - np.max([s.x[c][:, 0] for c in trial.goes_out], axis=0)
            right = np.mean(np.abs(s.x[trial.left][:, 0] - came - x) <= .3)
            if right > fits:
                best, fits = trial, right
    return best


def search_balance(s, before, most):
    some = np.random.default_rng(0).permutation(len(s.rows))[:max(most // len(s.dates), 50)]
    x, unit = {c: v[some] for c, v in s.x.items()}, {c: last_digit(v) for c, v in s.x.items()}

    def options():
        """Every way to add up, shortest first, with what is still missing in each cell and how much of that is only rounding."""
        for many in range(1, min(len(x), 6)):
            for left in x:
                others = [c for c in x if c != left]
                change = np.diff(x[left], axis=1, prepend=np.nan if before is None else before[some, None])
                for out in [(c,) for c in others] + list(combinations(others, 2)):
                    taken = np.max([x[c] for c in out], axis=0)
                    for ins in combinations([c for c in others if c not in out], many - len(out)) if many >= len(out) else ():
                        off = change + taken - sum((x[c] for c in ins), np.zeros(change.shape))
                        use = ~np.isnan(off) & ((change != 0) | (taken != 0))
                        yield left, ins, out, off, use, sum(unit[c] for c in (left, left, *out, *ins)) / 2 + 1e-6

    best = Balance("", [], (), 0)
    for left, ins, out, off, use, slack in options():
        share = np.mean(np.abs(off[use]) <= slack) if use.any() else 0
        if better(share, best.share):
            best = Balance(left, list(ins), out, share)
    if best.share < SURE:                                               # is what is missing something that left some weeks before?
        for left, ins, out, off, use, slack in list(options()):
            if np.mean(np.abs(off[use]) <= slack) > .15:                    # so it is right in the first weeks
                for c in [c for c in x if c not in (left, *ins, *out)]:
                    share, weeks = arrives_later(s, some, off, use, x[c], slack + unit[c] / 2)
                    if better(share, best.share):
                        best = Balance(left, list(ins), out, share, (c, weeks))
    return best if best.share >= SURE else None


def arrives_later(s, some, off, use, x, slack):
    """Does this column explain what is still missing, if each place gets it a number of weeks later?"""
    place, lags, good = s.rows.iloc[some, place_of(s.rows)].to_numpy(), {}, np.zeros(off.shape, bool)
    for p in np.unique(place):
        mine = place == p
        trials = [np.abs(np.nan_to_num(off[mine]) - later(x[mine], np.full(mine.sum(), k))) <= slack for k in range(13)]
        lags[p] = int(np.argmax([t[use[mine]].mean() for t in trials]))
        good[mine] = trials[lags[p]]
    return good[use].mean(), s.rows.iloc[:, place_of(s.rows)].map(lags).to_numpy()


def find_leaving(s, balance, arrive):
    """Which column says when it leaves? The one that is what arrives, moved forward by the same number of weeks for all of a place.

    Returns the column, the weeks for each row, and how many weeks at the start do not follow it because they can no longer change.
    """
    place, best = s.rows.iloc[:, place_of(s.rows)].to_numpy(), (0,)
    for c in [c for c in s.x if c not in (balance.left, *balance.comes_in, *balance.goes_out)]:
        weeks = np.zeros(len(place), int)
        for p in np.unique(place):
            mine, trials = place == p, []
            for k in range(13):
                a, b = s.x[c][mine][:, :len(s.dates) - k], arrive[mine][:, k:]
                on = (a > 0) | (b > 0)
                trials.append((np.abs(a - b) <= .1 + 1e-6)[on].mean() if on.any() else 0)
            weeks[mine] = int(np.argmax(trials))
        same = np.abs(s.x[c] - earlier(arrive, weeks)) <= .1 + 1e-6
        there = (np.arange(len(s.dates)) + weeks[:, None] < len(s.dates)) & ((s.x[c] > 0) | (earlier(arrive, weeks) > 0))
        wrong = (~same & there).sum(axis=0) / np.maximum(there.sum(axis=0), 1) > .1
        fixed = int(np.argmin(wrong)) if wrong[0] else 0
        share = same[:, fixed:][there[:, fixed:]].mean()
        if share > max(best[0], SURE):
            best = share, c, weeks, fixed
    return best[1:] if len(best) > 1 else None


def find_feeding(s, out, ship):
    """The places whose demand is what leaves for all the others, for each item."""
    names, places = s.rows.columns, s.rows.iloc[:, place_of(s.rows)]
    item, found = s.rows[[c for c in names if c != places.name]].astype(str).agg(" ".join, axis=1), []
    for p in places.unique():
        mine, rest = (places == p).to_numpy(), pd.DataFrame(ship[(places != p).to_numpy()]).groupby(item[(places != p).to_numpy()].to_numpy()).sum()
        total = rest.reindex(item[mine].to_numpy()).to_numpy()
        use = (total > 0) | (out[mine] > 0)
        if use.any() and np.mean(np.abs(total - out[mine])[use] <= .5) >= SURE:
            found.append(p)
    return found


def find_start(s, arrive, others):
    """Which column says when it is started or ordered? What arrives, moved forward by a number of weeks for each part, and a little more of it if some of it fails."""
    best = (0,)
    weeks = arrive.shape[1]
    for c in others:
        x, takes, more, clear = s.x[c], np.zeros(len(arrive), int), np.ones(len(arrive)), np.zeros(len(arrive), bool)
        for p in range(len(arrive)):
            top, all_fits = -1., []
            for k in range(min(LONGEST, weeks - 2) + 1):
                a, b = x[p, :weeks - k], arrive[p, k:]
                both = (a > 0) & (b > 0)
                if not both.any():
                    continue
                ratio = a[both].sum() / b[both].sum()
                on = (a > 0) | (b > 0)
                on = on & (np.arange(len(a)) >= 3) if on[3:].any() else on          # the first weeks may already be decided
                fits = (np.abs(a - b * ratio) <= NEAR + .0006 * b)[on].mean() - .01 * k - (.5 if not .99 < ratio < 1.5 else 0)
                all_fits.append(fits + .01 * k)
                if fits > top:
                    top, takes[p], more[p] = fits, k, ratio
            clear[p] = top > .8 and sum(f > max(all_fits) - .1 for f in all_fits) == 1       # no other number of weeks would do as well
        want = earlier(arrive, takes) * more[:, None]
        there = (np.arange(weeks) + takes[:, None] < weeks) & ((x > 0) | (want > 0))
        same = np.abs(x - want) <= NEAR + .0006 * want
        fixed = np.zeros(len(arrive), int)
        for p in range(len(arrive)):                    # the first weeks may already be decided
            wrong = ~same[p] & there[p]
            fixed[p] = np.argmin(wrong) if wrong[0] and not wrong[4:].any() else 0
        after = np.arange(weeks) >= fixed[:, None]
        share = same[there & after].mean() if (there & after).any() else 0
        if share > max(best[0], .8):
            best = share, c, takes, np.where(np.abs(more - 1) < .002, 1, np.round(more, 3)), fixed, clear
    return best[1:] if len(best) > 1 else None


def before(s, tables, plan):
    """The last numbers before the plan starts for each row, from every file about the same items and places."""
    found = []
    for t in tables:
        if t is plan or t.shape != "series" or len(t.columns("thing")) != s.rows.shape[1]:
            continue
        match = {mine: c for mine in s.rows for c in t.columns("thing") if len(set(s.rows[mine]) & set(t.rows[c])) >= .8 * min(s.rows[mine].nunique(), t.rows[c].nunique())}
        when = t.columns("when")[0]
        if len(match) == s.rows.shape[1]:
            last = t.rows[t.rows[when] == t.rows[when][t.rows[when] < s.dates[0]].max()].set_index([match[c] for c in s.rows])
            last = last[t.columns("level", "amount")].reindex(pd.MultiIndex.from_frame(s.rows) if s.rows.shape[1] > 1 else s.rows.iloc[:, 0])
            found += list(last.to_numpy(float).T)
    return found
