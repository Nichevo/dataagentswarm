"""Dates: steps, the end of a step, and what comes after the last one."""
import numpy as np
import pandas as pd

DAY = pd.Timedelta(days=1)
MONTH = 28                                      # days. Four weeks, so that every month has the same weekdays in it


def next_date(date, step):
    """The first day of the next step. A step of 28 days or more is a month, a quarter or a year."""
    if step < 28:
        return date + pd.Timedelta(days=max(round(step), 1))
    after = date + pd.DateOffset(months=max(round(step / 30.44), 1))
    return after + pd.offsets.MonthEnd(0) if date.is_month_end else after


def ends(dates, step):
    """The day on which each step is complete. `dates` go up, and are the first days of the steps."""
    dates = pd.DatetimeIndex(dates)
    return dates[1:].append(pd.DatetimeIndex([next_date(dates[-1], step)])) - DAY if len(dates) else dates


def step_of(dates):
    """The usual number of days between dates that go up."""
    return float(np.median(np.diff(dates)) / np.timedelta64(1, "D")) if len(dates) > 1 else 1.


def days_apart(dates):
    """The average number of days between dates that go up. In a business that is closed on Sundays this is a little over 1."""
    return (dates[-1] - dates[0]).days / max(len(dates) - 1, 1)


def dates_after(past, step, last):
    """The steps to come, up to and including the one that ends on the day `last`. Weekdays that it is always closed are left out."""
    day, out = past[-1], []
    while next_date(next_date(day, step), step) - DAY <= last:
        day = next_date(day, step)
        out.append(day)
    out = pd.DatetimeIndex(out)
    return out[out.dayofweek.isin(past[-60:].dayofweek)] if step < 2 and len(out) else out


def place_in(dates, grid, late=False):
    """The step of the grid that each date falls in, and which dates are inside the grid. With `late`, each date belongs to the next step."""
    at = grid.searchsorted(dates, "left") if late else grid.searchsorted(dates, "right") - 1
    last = grid[-1] + (grid[-1] - grid[-2] if len(grid) > 1 else DAY)
    return at, (at >= 0) & (at < len(grid)) & (True if late else np.asarray(dates < last))


def share_within(dates, step, first, last):
    """How much of each step lies between two days, both of them included. Nothing for a day that is not known means that there is no such limit."""
    start, end = dates.to_numpy(), (ends(dates, step) + DAY).to_numpy()
    low, high = (np.maximum(start, np.datetime64(first)) if pd.notna(first) else start), (np.minimum(end, np.datetime64(last + DAY)) if pd.notna(last) else end)
    return np.clip((high - low) / (end - start), 0, 1)


def in_weeks(x, today, how):
    """Days put together in weeks that end today, or begin tomorrow: the "sum", the "mean" or the "last" one of each. Every week has its first day as its date.

    The first or the last week is left out if its days are not all there. A day in between on which nothing was written down counts as nothing, or as no change.
    """
    if not len(x):
        return x
    begin = today + DAY
    first, last = -(((begin - x.index[0]).days + 1) // 7), ((x.index[-1] - begin).days - 5) // 7           # one day may be missing at each end
    weeks = x.groupby((x.index - begin).days // 7).agg(how).reindex(range(first, last + 1))
    return (weeks.fillna(0) if how == "sum" else weeks.ffill()).set_axis(begin + pd.to_timedelta(7 * np.arange(first, last + 1), "D"))


def spread(y, step, begin, weeks, level=False):
    """Months, or any other steps longer than a week, as weeks that start a number of `weeks` from the day `begin`: things x weeks, and which weeks are known.

    An amount is spread evenly over the days of its month. A level is what it was at the end of a month, and moves in a straight line in between.
    """
    dates = pd.DatetimeIndex(y.index)
    start, end = np.asarray((dates - begin).days, float), np.asarray((ends(dates, step) - begin).days, float) + 1
    if start[0] < 0 < end[-1] and max(weeks) <= 0:                                          # the last month is not over yet, so it holds what there was until today
        end[-1] = 0
    left, right = 7. * np.asarray(weeks), 7. * np.asarray(weeks) + 7
    values = np.nan_to_num(y.to_numpy(float))
    known = (right > start[0]) & (left < end[-1])
    if level:
        at = np.clip(np.searchsorted(end, right), 1, max(len(end) - 1, 1)) if len(end) > 1 else np.zeros(len(right), int)
        far = np.clip((right - end[at - 1]) / np.maximum(end[at] - end[at - 1], 1), 0, 1)[:, None]
        return (values[at - 1] * (1 - far) + values[at] * far).T * known, known
    share = np.clip(np.minimum(end, right[:, None]) - np.maximum(start, left[:, None]), 0, None) / np.maximum(end - start, 1)
    return (share @ values).T, known
