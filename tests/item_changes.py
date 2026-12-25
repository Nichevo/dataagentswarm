"""A business in which items replace each other, new ones begin, and others stop. For the tests."""
import numpy as np
import pandas as pd

from made_up import TODAY

WEEK = pd.Timedelta(days=7)


def change(files, column, rng, replaced=4, new=3, earlier=5, stopped=2, amount=("sales", "units")):
    """Changes the things in one column. Returns the files, what replaced what and when, what is new and when, and what stopped.

    A replaced item goes on under another code from one week to the next, in every file. In the first two weeks the shops still sell what is left of the old one. A new
    item is one that nobody knew before, and it takes some weeks to get going: it begins with a third of what it will sell.
    """
    lists = {n for n, (rows, kinds) in files.items() if not set(kinds.values()) & {"when", "start"}}
    codes = sorted({v for n, (rows, kinds) in files.items() if column in rows for v in rows[column].dropna().astype(str)})
    codes = [codes[k] for k in rng.permutation(len(codes))]
    take = lambda many: [codes.pop() for _ in range(min(many, len(codes)))]
    out = {n: (rows.copy(), kinds) for n, (rows, kinds) in files.items()}
    truth = dict(replaced={}, new={}, earlier={}, stopped={})
    number = max([int(c) for c in codes if c.isdigit()] or [0])
    begin = lambda rows, kinds: rows[next(c for c, k in kinds.items() if k in ("when", "start"))]
    monday = TODAY - pd.Timedelta(days=TODAY.dayofweek)
    for old in take(replaced):
        number += int(rng.integers(3, 40))
        fresh, day = str(number) if old.isdigit() else f"{old} new", monday - WEEK * int(rng.integers(3, 30))
        truth["replaced"][fresh] = old, day
        for n, (rows, kinds) in out.items():
            if column not in rows:
                continue
            is_old = rows[column].astype(str) == old
            if n in lists:
                rows = pd.concat([rows, rows[is_old].assign(**{column: fresh})], ignore_index=True)
            else:
                rows[column] = rows[column].astype(object).where(~(is_old & (begin(rows, kinds) >= day)), type(rows[column].iloc[0])(fresh))
                if n == amount[0]:              # what is left of the old one
                    when = begin(rows, kinds)
                    left = rows[(rows[column].astype(str) == fresh) & (when < day + 2 * WEEK)].copy()
                    share = np.where(begin(left, kinds) < day + WEEK, .5, .2)
                    rows.loc[left.index, amount[1]] = np.round(left[amount[1]] * (1 - share))
                    rows = pd.concat([rows, left.assign(**{column: type(rows[column].iloc[0])(old), amount[1]: np.round(left[amount[1]] * share)})], ignore_index=True)
            out[n] = rows, kinds
    for kind, many, low, high in (("new", new, 3, 13), ("earlier", earlier, 40, 110)):
        for code in take(many):
            day = monday - WEEK * int(rng.integers(low, high))
            truth[kind][code] = day
            for n, (rows, kinds) in out.items():
                if column in rows and n not in lists:
                    rows = rows[~((rows[column].astype(str) == code) & (begin(rows, kinds) < day))].copy()
                    if n == amount[0]:
                        mine = rows[column].astype(str) == code
                        age = (begin(rows, kinds)[mine] - day).dt.days // 7
                        rows.loc[mine, amount[1]] = np.round(rows.loc[mine, amount[1]] * (1 - .67 * np.exp(-age / 4)))
                    out[n] = rows, kinds
    for code in take(stopped):
        day = monday - WEEK * int(rng.integers(3, 30))
        truth["stopped"][code] = day
        for n, (rows, kinds) in out.items():
            if column in rows and n not in lists:
                out[n] = rows[~((rows[column].astype(str) == code) & (begin(rows, kinds) >= day))].copy(), kinds
    return out, truth
