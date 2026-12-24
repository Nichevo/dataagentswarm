"""Where does a number go from here, once the shape of the week and the year is taken out?

Nobody can tell in advance which way is best for one number. The big forecasting competitions keep finding that an
average of a few simple ways is hard to beat. So four ways each give an answer, and each has a say as large as its record:

    recent      goes on at the average of the last few steps
    settles     a level that follows changes as quickly as has worked best so far
    drifts      the same, plus half of the long trend
    fades       a trend that slowly dies out

Every table here has one row per step and one column per thing, with nothing in it before a thing began.
"""
import warnings

import numpy as np

SPEEDS = np.array([.05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
FADING = np.array([(level, trend, lasts) for level in (.1, .3, .6, .9) for trend in (.05, .2, .4) for lasts in (.8, .9, .98)]).T[:, :, None]
LEAST = 6                                       # steps of history to be marked on
TRUST = 6                                       # how much more say a better record gives. With 6, a way that was 10% further off has about half as large a say
PART = 256                                      # columns to work on at a time


def walk(y, cuts):
    """Goes through the history once, and stops at each of the cuts: how things looked with only the steps before it.

    Returns two tables for each stop, one row for each thing it knows and one column for each column of y: for a level that settles, where it is
    and its speed, and for a trend that fades, where it is, the trend, and how much of the trend is left after each step. In both, the
    speeds are the ones that would have been best one step ahead until then. Columns have nothing to do with each other, so a large table is done
    in narrow parts, which fit in the fast memory next to a core.
    """
    parts = [[], []]
    for k in range(0, y.shape[1], PART):
        for out, stops in zip(parts, (settling, fading)):
            out.append(stops(y[:, k:k + PART], cuts))
    return [np.concatenate(p, axis=2) for p in parts]


def first_steps(y):
    first, columns = np.argmax(~np.isnan(y), axis=0), np.arange(y.shape[1])
    return first, lambda k: y[np.minimum(first + k, len(y) - 1), columns]


def settling(y, cuts):
    first, at = first_steps(y)
    known, columns, out = ~np.isnan(y), np.arange(y.shape[1]), []
    level, off = np.tile(np.nanmean([at(k) for k in range(3)], axis=0), (len(SPEEDS), 1)), np.zeros((len(SPEEDS), len(columns)))
    speeds, all_, y, gap = SPEEDS[:, None], known.all(axis=1), np.where(known, y, 0.), np.empty_like(off)
    for i, row in enumerate(y):
        np.subtract(row, level, out=gap)
        if not all_[i]:
            gap *= known[i]
        level += speeds * gap
        gap *= gap
        off += gap
        if i + 1 in cuts:
            best = off.argmin(axis=0)
            out.append((level[best, columns], SPEEDS[best]))
    return np.array(out)


def fading(y, cuts):
    first, at = first_steps(y)
    known, columns, out, (fast, turns, lasts) = ~np.isnan(y), np.arange(y.shape[1]), [], FADING
    start = at(0)
    level, trend, off = (np.tile(x, (len(fast), 1)) for x in (start, np.nan_to_num(at(3) - start) / 3, np.zeros(len(columns))))
    all_, y, gap, turned = known.all(axis=1), np.where(known, y, 0.), np.empty_like(off), fast * turns
    for i, row in enumerate(y):
        if all_[i]:
            trend *= lasts
            level += trend
            np.subtract(row, level, out=gap)
        else:                                                   # a column that has not begun, or misses a step, stays as it was
            on = known[i]
            trend *= np.where(on, lasts, 1.)
            level += on * trend
            np.subtract(row, level, out=gap)
            gap *= on
        level += fast * gap
        trend += turned * gap
        gap *= gap
        off += gap
        if i + 1 in cuts:
            best = off.argmin(axis=0)
            out.append((level[best, columns], trend[best, columns], lasts[best, 0]))
    return np.array(out)


def slope(y, known):
    """The long trend: how much each column goes up in one step."""
    t = np.arange(len(y))[:, None]
    t = np.where(known, t - (t * known).sum(axis=0) / np.maximum(known.sum(axis=0), 1), 0.)
    return (t * np.where(known, y, 0.)).sum(axis=0) / np.maximum((t ** 2).sum(axis=0), 1e-9)


def ways(y, steps, last, settles, fades):
    """What each way says, as ways x steps x columns."""
    known = ~np.isnan(y)
    ahead, many, (level, speed), (high, trend, lasts) = np.arange(steps)[:, None], known.sum(axis=0), settles, fades
    drift = slope(y, known) / 2 * (ahead + 1 / speed - (1 - speed) ** many / speed)
    out = np.nan_to_num([np.nanmean(y[-last:], axis=0) + 0 * ahead, level + 0 * ahead, level + drift, high + np.cumsum(lasts ** (ahead + 1), axis=0) * trend])
    return np.maximum(out, 0) if np.nanmin(y) >= 0 else out


def says(tried, y):
    """How large a say each way has for each column: the better it did on three earlier days, the larger. A short record leans on everyone's."""
    off, days = [], []
    for before, said in tried:
        days.append((~np.isnan(y[:before])).sum(axis=0) >= LEAST)
        off.append(np.where(days[-1], np.nanmean(np.abs(said - y[before:][:said.shape[1]]), axis=1), np.nan))
    if not off or not np.any(days):
        return np.full((4, 1), .25)
    off, days = np.nanmean(off, axis=0), np.sum(days, axis=0)
    off = off / np.maximum(off.mean(axis=0), 1e-9)
    everyone = np.nanmean(off, axis=1)[:, None]
    say = np.maximum((np.nan_to_num(off) * days + everyone) / (days + 1), .05) ** -float(TRUST)
    return say / say.sum(axis=0)


def carry_on(y, steps, last=3):
    """The next steps of each column, as a vote."""
    y = np.where(np.isnan(y).all(axis=0), 0, y)
    cuts = sorted({len(y) - steps - k * max(steps // 3, 1) for k in range(3)})
    cuts = [cut for cut in cuts if cut >= LEAST] + [len(y)]
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        said = [ways(y[:cut], steps, last, *stop) for cut, *stop in zip(cuts, *walk(y, cuts))]
        return (said[-1] * says(list(zip(cuts[:-1], said)), y)[:, None]).sum(axis=0)
