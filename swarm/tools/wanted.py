"""What was wanted, and not only what went out. A shelf that is empty sells nothing, and that says nothing about how many people came for it."""
import numpy as np
import pandas as pd

from .layouts import figure

NOTHING = .02                                   # a level has run out below 2% of its average
AROUND = 9                                      # steps, or weeks if there is a number for every day


def things_as(number, things, like):
    """The name that each thing of a number has in another table, by the columns that both have. `like` says which column of the number goes with each column of the other one."""
    names = [things.get_level_values(number.things.index(c)) for c in like]
    return None if not names else names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names)


def about_the_same(run, n):
    """The amounts with a forecast that are about the same things as a stock. If there are several, only the one that is called sales."""
    family = lambda n: sorted(run.family(n.table, c) for c in n.things)
    uses = [m for m in run.numbers("amount") if not m.events and family(m) == family(n) and run.forecast(str(m)) is not None]
    return uses if len(uses) == 1 else [m for m in uses if (figure(m.column) or figure(m.table)) == "sales"]


def added_up(run, n, x, like):
    """A table of dates x things of the number `n`, or one row of it, added up for the kinds of things in `like`."""
    at = [next(k for k, c in enumerate(n.things) if run.family(n.table, c) == f) for f in like]
    names = [x.axes[-1].get_level_values(k).astype(str).rename(f) for k, f in zip(at, like)]
    return x.T.groupby(names[0] if len(names) == 1 else names).sum().T


def nothing_left(run, n, y):
    """The steps in which what this number comes out of was empty at the end, such as a shelf. None if that never happens, or if it is the usual state of things."""
    for c in run.read("connections").itertuples():
        if c.kind != "in and out" or c.other != str(n) or c.size >= 0:
            continue
        level = run.number(c.number)
        mine = [next((k for k in n.things if run.family(n.table, k) == run.family(level.table, m)), None) for m in level.things]
        if None in mine:
            continue
        have = run.wide(level).reindex(y.index)
        have = have.shift(-1) if c.how == "opening" else have               # what is there at the start of the next step is what was left
        names = things_as(n, y.columns, mine)
        have = have.reindex(columns=names) if names is not None else have.iloc[:, [0] * y.shape[1]]
        empty = (have <= NOTHING * have.mean()).to_numpy() & have.notna().to_numpy()
        empty &= empty.mean(axis=0) < .5
        return pd.DataFrame(empty, y.index, y.columns) if empty.any() else None
    return None


def wanted(y, empty):
    """What would have gone out if there had always been enough: the usual amount around that time, if that is more. What was sold before it ran out was wanted, so it never becomes less."""
    if empty is None or not empty.to_numpy().any():
        return y
    empty, out = empty.reindex(index=y.index, columns=y.columns, fill_value=False).to_numpy(bool), y.to_numpy(float, copy=True)
    daily = len(y) > 1 and (y.index[-1] - y.index[0]).days / (len(y) - 1) < 2
    for some in [y.index.dayofweek == k for k in range(7)] if daily else [np.ones(len(y), bool)]:       # a Monday next to other Mondays
        was, gone = out[some], empty[some]
        was[gone] = np.fmax(was[gone], usual(np.where(gone, np.nan, was), gone))
        out[some] = was
    return pd.DataFrame(out, y.index, y.columns)


def usual(x, gone):
    """The median of the steps around each one that is `gone`. If there is nothing in any of those, it is the last one before that, or else the first one after."""
    step, thing = np.nonzero(gone)
    near = step[:, None] + np.arange(AROUND) - AROUND // 2
    near = np.sort(np.where((near >= 0) & (near < len(x)), x[np.clip(near, 0, len(x) - 1), thing[:, None]], np.nan), axis=1)
    many = (~np.isnan(near)).sum(axis=1)
    middle = lambda k: np.take_along_axis(near, k[:, None], axis=1)[:, 0]
    out, far = (middle(np.maximum(many - 1, 0) // 2) + middle(many // 2)) / 2, many == 0
    if far.any():
        things, at = np.unique(thing[far], return_inverse=True)
        out[far] = pd.DataFrame(x[:, things]).ffill().bfill().to_numpy()[step[far], at]
    return out


def went_short(run, n, y):
    """Where less went out than was wanted, because nothing was left. No forecast is marked on that. None if it never happens."""
    empty = None if run.is_level(n) else nothing_left(run, n, y)
    return None if empty is None else empty & (y < wanted(y, empty))
