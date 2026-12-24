"""A forecast that is already in the files: how good is it, and is it better than what the brains can make themselves?

A forecast made last week knows more than one made two months ago, so it only makes sense to compare two that look
equally far ahead. The file does not say when its forecast was made, but its own past does. When sales surprise, the next
forecast follows. The number of steps before it does is how far ahead it was made.

What was sold says nothing about a forecast if there was nothing left to sell. Those moments do not count.
"""
from dataclasses import replace

import numpy as np
import pandas as pd

from answering import CLEARLY, Forecaster, as_at, ends
from connecting import LUCK

BOTH = "halfway between the two"


def made_ahead(given, real, most=13):
    """How many steps ahead was a forecast made? Both are dates x things. None if it never follows the surprises."""
    surprise = ((real - given * (real.sum() / given.sum())) / real.mean().replace(0, np.nan)).fillna(0)
    changes = (given / given.mean()).diff()
    changes = changes.sub(changes.median(axis=1), axis=0).fillna(0)                                 # the season moves all of them at once
    surprise = surprise.sub(surprise.median(axis=1), axis=0)
    follows = [np.corrcoef(changes.to_numpy()[k:].ravel(), surprise.shift(k).to_numpy()[k:].ravel())[0, 1] for k in range(1, most + 1)]
    luck = 1 / np.sqrt(changes.size)
    return next((k for k, f in enumerate(follows, 1) if f > LUCK * luck and f > .5 * max(follows)), None)


def usual_lean(given, real, groupings):
    """What to multiply a forecast by, for each column. Its lean may be the same for everything, for each group, or for each thing: whichever would have worked best lately."""
    half, best = len(real) // 2, None
    ratio = lambda rows, g: (real.iloc[rows].sum().groupby(g).sum() / given.iloc[rows].sum().groupby(g).sum().replace(0, np.nan)).reindex(g).fillna(1).to_numpy()
    for name, g in groupings.items():
        off = (given.iloc[half:] * ratio(slice(0, half), g) - real.iloc[half:]).abs().sum().sum()
        if best is None or off < CLEARLY * best[0]:
            best = off, name, ratio(slice(None), g)
    return best[1:]


def could_go_out(data, found, n, y):
    """Was there anything left at the end of each step, of what this number is taken from? Always, if it is not taken from anything."""
    for level, (flows, _) in found["balance"].items():
        if any((flow.table, flow.column) == (n.table, n.column) and sign < 0 for flow, sign in flows):
            return data.wide(level).reindex(index=y.index, columns=y.columns).ffill() > 0
    return y.notna()


def compare(data, found, n, given, steps, memory=None, days=10):
    """Marks the given forecast, the same after correcting its usual lean, their own, and halfway between those two. All were made equally many `steps` ahead.

    Returns a table of dates x things for each, with what really happened, for `days` dates that are spread over the last year.
    """
    y, x = data.wide(n).dropna(how="all"), data.wide(given)
    x = x.reindex(columns=y.columns)
    there = could_go_out(data, found, n, y)
    ask = Forecaster(data, found, memory)
    tool = ask.pick(n)
    locked = {n: (memory or {}).get(n, {}) | {"method": tool}}
    grid, every = y.index, max(len(y) // 2 // days, 1)
    out = {k: [] for k in ("real", "given", "corrected", "their own", BOTH)}
    for at in range(len(grid) - steps, len(grid) // 2, -every)[:days]:
        day = ends(pd.Series(grid), data.tables[n.table].step).iloc[at - 1]                          # everything up to the step before
        past, when = as_at(data, day), grid[at + steps - 1]
        own = Forecaster(past, found, locked, look=False)
        own = own.answer(past, n).reindex(columns=y.columns)
        known = grid[max(at - 26, 0):at]
        use = there.loc[known]
        corrected = x.loc[when] * usual_lean(x.reindex(known).where(use).fillna(0), y.loc[known].where(use).fillna(0), ask.groupings(data, n, y))[1]
        for k, v in (("real", y.loc[when].where(there.loc[when])), ("given", x.loc[when]), ("corrected", corrected), ("their own", own.iloc[steps - 1]), (BOTH, (own.iloc[steps - 1] + corrected) / 2)):
            out[k].append(v.rename(when))
    return {k: pd.DataFrame(v).sort_index() for k, v in out.items()}


def marks(tables, groups=None):
    """How far off and how far too high each forecast is, for each group of things, as shares of what really happened."""
    real, rows = tables["real"], []
    groups = pd.Series("all", real.columns) if groups is None else pd.Series(groups, real.columns)
    for name, x in tables.items():
        if name != "real":
            off = (x - real).where(real.notna())
            size = real.sum().groupby(groups).sum()
            rows.append(pd.DataFrame({"forecast": name, "off": off.abs().sum().groupby(groups).sum() / size, "too high": off.sum().groupby(groups).sum() / size}))
    return pd.concat(rows).rename_axis("group").reset_index()
