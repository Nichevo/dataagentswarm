"""The shape of the week and of the year. Every table has a row for each step and a column for each thing or group.

A shape is a factor around 1. It is pulled back to 1 as far as luck alone could have made it differ.
"""
import numpy as np
import pandas as pd

from .dates import MONTH, days_apart


def wave(dates):
    angle = 2 * np.pi * dates.dayofyear.to_numpy() / 365.25
    return np.stack([np.ones(len(dates)), np.sin(angle), np.cos(angle)], axis=1)


def careful(factors, luck):
    """Factors around 1, pulled back to 1 as far as luck alone could have made them differ. `luck` is the squared error of one factor."""
    return 1 + np.clip(1 - luck / np.maximum(np.nanmean((factors - 1) ** 2, axis=0), 1e-12), 0, 1) * (factors - 1)


def of_the_week(y):
    """A factor for each day of the week and column of y. All 1 if there is less than a number a day."""
    if days_apart(y.index) >= 2:
        return np.ones((7, y.shape[1]))
    days = (y / y.mean().replace(0, np.nan)).groupby(y.index.dayofweek)
    return careful(days.mean().reindex(range(7)).fillna(1).to_numpy(), (days.var().mean() / days.count().mean().clip(lower=1)).fillna(0).to_numpy())


def of_the_year(y):
    """One smooth wave through the year for each column of y, to go with `wave`. None if there is less than a year and a half to see it in."""
    year = round(364 / max(days_apart(y.index), 1))
    if len(y) < 1.5 * year:
        return None
    level = y.rolling(year, min_periods=round(.9 * year)).mean().shift(-(year // 2))       # a few days may be missing
    ratio, x = (y / level.replace(0, np.nan)).fillna(1).where(level.notna()), wave(y.index)
    on, ratio = ratio.notna().to_numpy(), ratio.fillna(0).to_numpy()
    seen = on.sum(axis=0) >= year / 2                               # the others began too late to tell
    ways, sums = np.einsum("ti,tj,tn->nij", x, x, on.astype(float)), np.einsum("ti,tn->ni", x, ratio * on)
    fit = np.linalg.solve(np.where(seen[:, None, None], ways, np.eye(3)), np.where(seen[:, None], sums, [1., 0, 0])[:, :, None])[:, :, 0].T
    month = np.arange(len(y)) // max(round(MONTH / max(days_apart(y.index), 1)), 1)
    rest = pd.DataFrame(np.where(on, ratio - x @ fit, np.nan)).groupby(month).mean()        # what the wave leaves over, in blocks of a month
    luck = 4 * rest.var().fillna(0).to_numpy() / np.maximum(rest.notna().sum().to_numpy(), 1)
    size = fit[1:] / np.where(fit[:1] == 0, 1, fit[:1])
    return np.concatenate([np.ones((1, y.shape[1])), np.clip(1 - luck / np.maximum((size ** 2).sum(axis=0), 1e-12), 0, 1) * size])


def of_the_months(y, dates):
    """A factor for each month or quarter of the year, for y itself and for the dates to come. None if y is too short, or a year is one step."""
    places = round(364 / days_apart(y.index))
    if places < 2 or len(y) < 2.25 * places:                                # with less, one wave for the year does better
        return None
    part, half = 365.25 / places, places // 2
    place = lambda d: np.round(d.dayofyear.to_numpy() / part - (y.index[0].dayofyear / part) % 1).astype(int) % places       # whatever day of the month it is written as
    level = y.rolling(places).mean()                                        # a full year around each step
    level = level.shift(-half) if places % 2 else (level.shift(-half) + level.shift(1 - half)) / 2
    by = (y / level.where(level > 0)).groupby(place(y.index))
    size, times = by.mean().reindex(range(places)), by.count().reindex(range(places)).fillna(0)
    luck = (by.var() * (times - 1)).sum() / (times - 1).clip(lower=0).sum().clip(lower=1) * (1 / times.clip(lower=1)).mean()
    factors = np.where(times.min() >= 1, careful((size / size.mean()).to_numpy(), luck.to_numpy()), 1.)
    return tuple(np.nan_to_num(factors, nan=1)[place(d)] for d in (y.index, dates))


def pattern(y, dates):
    """The shape of the week and the year, for each column of y: for its own dates and for the dates to come."""
    if days_apart(y.index) >= 28 and (months := of_the_months(y, dates)) is not None:
        return tuple(np.clip(m, .05, None) for m in months)
    week = of_the_week(y)
    seen = of_the_year(y / week[y.index.dayofweek].clip(.05)) if days_apart(y.index) < 300 else None
    year = seen if seen is not None else np.outer((1, 0, 0), np.ones(y.shape[1]))
    return tuple(week[d.dayofweek] * np.clip(wave(d) @ year, .2, None) for d in (y.index, dates))
