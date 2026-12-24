"""Where does a number go from here, once the shape of the week and the year is taken out?

Nobody can tell in advance which way is best for one number. The big forecasting competitions keep finding that an
average of a few simple ways is hard to beat. So four ways each give an answer, and each has a say as large as its record:

    recent      goes on at the average of the last few steps
    settles     a level that follows changes as quickly as has worked best so far
    drifts      the same, plus half of the long trend
    fades       a trend that slowly dies out

Every table here has one row per step and one column per thing, with nothing in it before a thing began.
"""
import numpy as np

SPEEDS = np.array([.05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
FADING = np.array([(level, trend, lasts) for level in (.1, .3, .6, .9) for trend in (.05, .2, .4) for lasts in (.8, .9, .98)]).T[:, :, None]
LEAST = 6                                       # steps of history to be marked on
PART = 256                                      # columns to work on at a time


def in_parts(work):
    """Columns have nothing to do with each other. So a large table is done in narrow parts, which fit in the fast memory next to a core. That is several times as quick."""
    def do(y, *more):
        parts = [work(y[:, k:k + PART], *more) for k in range(0, y.shape[1], PART)]
        return tuple(map(np.concatenate, zip(*parts))) if isinstance(parts[0], tuple) else np.concatenate(parts, axis=-1)
    return do


@in_parts
def settled(y):
    """The last level of each column, and the speed that would have been best one step ahead."""
    first, columns = np.argmax(~np.isnan(y), axis=0), np.arange(y.shape[1])
    start = np.nanmean([y[np.minimum(first + k, len(y) - 1), columns] for k in range(3)], axis=0)
    level, off = np.tile(start, (len(SPEEDS), 1)), np.zeros((len(SPEEDS), len(columns)))
    for row in y:
        gap = np.where(np.isnan(row), 0, row - level)
        off += gap ** 2
        level = level + SPEEDS[:, None] * gap
    best = off.argmin(axis=0)
    return level[best, columns], SPEEDS[best]


@in_parts
def slope(y):
    """The long trend: how much each column goes up in one step."""
    on, t = ~np.isnan(y), np.arange(len(y))[:, None]
    t = np.where(on, t - (t * on).sum(axis=0) / np.maximum(on.sum(axis=0), 1), 0.)
    return (t * np.nan_to_num(y)).sum(axis=0) / np.maximum((t ** 2).sum(axis=0), 1e-9)


@in_parts
def faded(y, steps):
    first, columns = np.argmax(~np.isnan(y), axis=0), np.arange(y.shape[1])
    fast, turns, lasts = FADING
    start = y[first, columns]
    trend = np.nan_to_num(y[np.minimum(first + 3, len(y) - 1), columns] - start) / 3
    level, trend, off = (np.tile(x, (len(fast), 1)) for x in (start, trend, np.zeros(len(columns))))
    begun = np.arange(len(y))[:, None] >= first
    for row, on in zip(np.nan_to_num(y), begun & ~np.isnan(y)):
        trend = np.where(on, lasts * trend, trend)
        gap = on * (row - level - trend)
        off += gap * gap
        level = level + on * trend + fast * gap
        trend = trend + fast * turns * gap
    best = off.argmin(axis=0)
    return level[best, columns] + np.cumsum(lasts[best, 0] ** np.arange(1, steps + 1)[:, None], axis=0) * trend[best, columns]


def ways(y, steps, last):
    """What each way says, as ways x steps x columns."""
    ahead, known = np.arange(steps)[:, None], (~np.isnan(y)).sum(axis=0)
    level, speed = settled(y)
    drift = slope(y) / 2 * (ahead + 1 / speed - (1 - speed) ** known / speed)
    out = np.nan_to_num([np.nanmean(y[-last:], axis=0) + 0 * ahead, level + 0 * ahead, level + drift, faded(y, steps)])
    return np.maximum(out, 0) if np.nanmin(y) >= 0 else out


def says(y, steps, last):
    """How large a say each way has for each column: the better it did on three earlier days, the larger. A short record leans on everyone's."""
    off, days = [], []
    for back in sorted({steps + k * max(steps // 3, 1) for k in range(3)}):
        if len(y) - back >= LEAST:
            before = y[:len(y) - back]
            days.append((~np.isnan(before)).sum(axis=0) >= LEAST)
            off.append(np.where(days[-1], np.nanmean(np.abs(ways(before, steps, last) - y[len(before):][:steps]), axis=1), np.nan))
    if not off or not np.any(days):
        return np.full((4, 1), .25)
    off, days = np.nanmean(off, axis=0), np.sum(days, axis=0)
    off = off / np.maximum(off.mean(axis=0), 1e-9)
    everyone = np.nanmean(off, axis=1)[:, None]
    say = np.maximum((np.nan_to_num(off) * days + everyone) / (days + 1), .05) ** -3.
    return say / say.sum(axis=0)


def carry_on(y, steps, last=3):
    """The next steps of each column, as a vote."""
    nothing = np.isnan(y).all(axis=0)
    y = np.where(nothing, 0, y)
    with np.errstate(all="ignore"):
        return (ways(y, steps, last) * says(y, steps, last)[:, None]).sum(axis=0)
