"""Codes: which whole numbers stand for something, and which are amounts? 5 can be a store, or what it sold."""
import re
from functools import cache
from itertools import combinations

import pandas as pd

from .cells import names_in, read_numbers, same_things, whole
from .rows import one_line_each

CODES = 5                                       # different ones such as M04 between numbers are no mistakes


def codes_between(names, name, c):
    """Are the few words between the numbers in this column codes, such as M04 between 1001 and 1002? Then there are many of the kind, or a column of another file holds them too, next to the same
    numbers."""
    mine = names[name][c]
    words = set(pd.Series(sorted(mine), dtype=object)[lambda x: read_numbers(x).isna()])
    if sum(re.fullmatch(r"[A-Za-z]{1,4}[-_]?\d+", w) is not None for w in words) >= CODES:
        return True
    return any(len(words & other) > len(words) / 2 and same_things(mine, other) for file, columns in names.items() if file != name for other in columns.values())


class Look:
    """What is in the columns of a table, worked out once."""

    def __init__(self, rows):
        self.names, self.whole, self.many = (cache(lambda c, what=what: what(rows[c])) for what in (names_in, whole, pd.Series.nunique))


def find_codes(t, look, known, others, lists, last):
    """Which whole numbers are codes for things? Those another file uses as things, or those that name the rows of each date."""
    rows, when = t.rows, t.columns("when")
    numbers = sorted((c for c in t.columns("number") if look.whole(c)), key=look.many)
    for c in numbers:
        values = look.names(c)
        every = values in known or values in lists and not rows[c].is_unique            # a list that runs from 1 can also be numbered by row, so there it has to be all of them
        if len(values) >= 5 and (every or any(len(values & things) >= .8 * len(values) for things in known)) and not (when and is_amount(t, c, every)):
            t.kind[c] = "thing"
    for c in t.columns("thing") if when else []:
        if rows[c].is_unique and not any(same_things(look.names(c), other) for other in others):
            t.kind[c] = "ignore"                # next to a date, a label that never comes back is a reference
    if len(when) == 1:
        key, few = when + t.columns("thing"), [c for c in numbers if t.kind[c] == "number" and look.many(c) <= len(rows) / 5]
        for many in range(1, 4) if few and not one_line_each(rows, key) else []:
            fits = [list(cs) for cs in combinations(few[:8], many) if one_line_each(rows, key + list(cs))]
            back = {tuple(cs): len(rows[key[1:] + cs].drop_duplicates()) for cs in fits}      # codes come back on every date. With an amount among them, they do not
            if fits and min(back.values()) <= len(rows) / 5:
                t.kind.update({c: "thing" for c in min(back, key=back.get)})
                break
    events = len(when) > 1 or len(when) == 1 and not one_line_each(rows, when + t.columns("thing"))
    for c in t.columns("number"):
        if look.whole(c) and look.many(c) == len(rows) and (events or rows[c].max() - rows[c].min() < 2 * len(rows)):
            counts = when or rows[c].min() <= 1                                 # row and order numbers never repeat. In a list of things, a code may not either
            t.kind[c] = "thing" if not counts else "ignore" if last else t.kind[c]                  # stores can also run from 1, so first see if another file has them


def is_amount(t, c, every):
    """Is this an amount, although its values are codes of something too? If stores have the numbers 1 to 60, a week with 5 sales looks like store 5. `every` says that it has every code of a list.

    In a file with one line for each date and thing, an amount is another one nearly every time, and most codes are not. Small amounts come up more often than large ones, while a code has no reason to.
    And only by chance does an amount have exactly the codes of a list, from the first to the last.
    """
    others, value = [o for o in t.columns("when")[:1] + t.columns("thing") if o != c], t.rows[c]
    often = value.value_counts()
    small = len(often) >= 8 and often.index.to_series().corr(often, method="spearman") < -.8
    if t.rows.duplicated(others).any():
        return small and not every
    same = t.rows.sort_values(others[0]).groupby(others[1:], observed=True)[c] if others[1:] else t.rows.sort_values(others[0])[[c]].groupby(lambda _: 0)[c]
    another = float((same.diff().fillna(0) != 0).mean())
    return another >= .5 and not every or small and another >= .05
