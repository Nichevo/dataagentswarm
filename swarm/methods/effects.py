"""What else changes a number: a year ago, what comes back every year, days with a name, prices, promotions. All of them are factors around 1."""
import numpy as np
import pandas as pd

from ..tools.dates import MONTH, days_apart
from ..tools.season import of_the_week, pattern


def a_year_ago(y, dates):
    """The shape of the week, times how large each column of y was a year earlier. For when there is too little to see a year twice. Before there was a year to look back on, it is flat."""
    step, week = days_apart(y.index), of_the_week(y)
    flat = (y / week[y.index.dayofweek].clip(.05)).rolling(max(round(7 / step), 1), center=True, min_periods=1).mean()
    back = lambda d, years: d - pd.DateOffset(years=years) if step >= 28 else d - pd.Timedelta(days=364 * years)
    ago = lambda days: pd.DatetimeIndex([back(d, max(-(-(d - y.index[-1]).days // 364), 1)) for d in days])
    was = [flat.reindex(ago(days), method="nearest", tolerance=pd.Timedelta(days=max(step / 2, 3))).to_numpy() for days in (y.index, dates)]
    first, size = flat.iloc[:max(round(56 / step), 1)].mean().to_numpy(), np.maximum(np.nan_to_num(np.nanmean(flat.to_numpy(), axis=0)), 1e-9)
    lately = y.index > y.index[-1] - pd.Timedelta(days=2 * MONTH)
    grown = np.nan_to_num(flat[lately].mean().to_numpy() / np.nanmean(np.where(np.isnan(was[0][lately]), 0, was[0][lately]), axis=0).clip(1e-9))
    alike = (grown > .5) & (grown < 2)                          # twice as large as a year ago is a thing that had just begun, or is ending. That says nothing about the time of year
    return tuple(np.where(alike, np.clip(np.where(np.isnan(x), first, x) / size, .2, 5), 1) * week[d.dayofweek] for x, d in zip(was, (y.index, dates)))


def expected(y, days):
    """The level around each date, times the shape of the week and the year. Only for looking back."""
    shape = np.clip(pattern(y, y.index[-1:])[0], .05, None)
    size = max(round(days / max(days_apart(y.index), 1)) | 1, 5)
    return shape * (y / shape).rolling(size, center=True, min_periods=size // 2).median()


def every_year(y, dates, days):
    """What happens at the same time every year, as a factor for each past and future date. It is 1 if nothing does, or if there are no two years to see it in."""
    y = y.sum(axis=1).to_frame()
    step = max(round(days_apart(y.index)), 1)
    if (y.index[-1] - y.index[0]).days + step < 2 * 364 or step >= 28:          # each month already has a factor of its own
        return np.ones(len(y)), np.ones(len(dates))
    place = lambda d: ((d - y.index[0]).days // step) % round(364 / step)
    off = (y / expected(y, days) - 1).iloc[:, 0].rolling(5 if step < 2 else 1, center=True, min_periods=1).mean()
    years = off.groupby([place(y.index), (y.index - y.index[0]).days // 364]).mean().unstack()
    wobble = 1.4826 * (off - off.median()).abs().median()
    sure = (years.count(axis=1) > 1) & ((years.min(axis=1) > 2 * wobble) | (years.max(axis=1) < -2 * wobble))
    size = 1 + years.mean(axis=1).where(sure, 0).clip(-.8, None)
    return tuple(size.reindex(place(d)).fillna(1).to_numpy() for d in (y.index, dates))


def on_named_days(names, y, dates):
    """What usually happens on a day with a name, as a factor for each of the dates and column of y, as far as it is clearly more than luck."""
    off = (y / expected(y, MONTH)).replace([np.inf, -np.inf], np.nan)
    wobble = 2 * 1.4826 * (off - off.median()).abs().median().to_numpy()
    out, past = np.ones((len(dates), y.shape[1])), names.reindex(y.index).to_numpy()
    for name in set(names.dropna()):
        days = off[past == name]
        size, luck = days.mean().fillna(1).to_numpy() - 1, wobble ** 2 / np.maximum(days.notna().sum().to_numpy(), 1)
        out[names.reindex(dates).to_numpy() == name] = 1 + np.clip(1 - luck / np.maximum(size ** 2, 1e-12), 0, 1) * size
    return out


def surroundings(z, around):
    """The sum of the steps around each step."""
    total, half, at = np.concatenate([np.zeros((1, z.shape[1])), np.cumsum(z, axis=0)]), around // 2, np.arange(len(z))
    return total[np.minimum(at + half + 1, len(z))] - total[np.maximum(at - half, 0)]


def adds(x, y):
    """The effect of an outside influence that each thing has a number of its own for, such as a price or a promotion, as a factor for each date and column of x.

    `y` has the shape of the week and the year taken out. Every thing compares its own days with the days around them. How much 1 more of x does
    is learned from all things together, and a thing only goes its own way as far as that is clearly more than luck.
    """
    names, around, x, y = (x.index, x.columns), max(round(MONTH / max(days_apart(y.index), 1)) | 1, 5), x.to_numpy(float), y.to_numpy(float)
    average = lambda z: np.nan_to_num(np.nansum(z, axis=0) / np.maximum((~np.isnan(z)).sum(axis=0), 1))
    usual, size = average(x[:len(y)]), average(y)
    if np.nanmin(x) > 0:
        x, usual = x / np.where(usual > 0, usual, 1), np.where(usual > 0, 1., 0.)       # a price: what counts is how it differs from what is usual for this thing
    x, known = np.where(np.isnan(x), usual, x), ~np.isnan(y)
    many = surroundings(known.astype(float), around)
    near = lambda z: surroundings(np.where(known, z, 0), around) / np.maximum(many, 1)
    level = near(y)
    use = known & (many >= around // 2) & (level > 0)
    dx, off = np.where(use, x[:len(y)] - near(x[:len(y)]), 0), np.where(use, np.minimum(y / np.where(level > 0, level, 1) - 1, 4), 0)
    both, much, square, days = (dx * off).sum(axis=0), (dx ** 2).sum(axis=0), (off ** 2).sum(axis=0), use.sum(axis=0)
    slope = (size * both).sum() / max((size * much).sum(), 1e-9)
    wrong = (square - 2 * slope * both + slope ** 2 * much) / np.maximum(days - 1, 1)
    own, luck, on = both / np.maximum(much, 1e-9), 2 * wrong / np.maximum(much, 1e-9), (much > 1e-6) & (wrong > 0)
    differ = max(np.average((own[on] - slope) ** 2 - luck[on], weights=1 / luck[on] ** 2), 0) if on.any() else 0
    slope = slope + np.where(on, differ / np.maximum(differ + luck, 1e-12), 0) * (own - slope)
    return pd.DataFrame(np.maximum(1 + slope * (x - usual), .1), *names)


def same_for_all(x, y):
    """The effect of an influence that is the same for all things, but may move one column of y more than another, as factors for every date of x."""
    around, flat = max(round(MONTH / max(days_apart(y.index), 1)) | 1, 9), y / np.clip(pattern(y, y.index[-1:])[0], .05, None)
    near = lambda z: z - pd.DataFrame(z).rolling(around, center=True, min_periods=around // 2).mean().to_numpy()
    a, b = near(np.repeat(x.reindex(y.index).to_numpy(float)[:, None], y.shape[1], 1)), near((flat / flat.mean().replace(0, np.nan)).to_numpy())
    use = ~np.isnan(a) & ~np.isnan(b)
    a, b = np.where(use, a, 0), np.where(use, b, 0)
    much = np.maximum((a ** 2).sum(axis=0), 1e-9)
    size = (a * b).sum(axis=0) / much
    luck = ((b - a * size) ** 2).sum(axis=0) / np.maximum(use.sum(axis=0) - 1, 1) / much
    size = np.clip(1 - luck / np.maximum(size ** 2, 1e-12), 0, 1) * size
    return np.clip(1 + np.outer((x - x.reindex(y.index).mean()).fillna(0), size), .1, None)
