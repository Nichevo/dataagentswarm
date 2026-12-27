"""Spells: lists of special days, such as holidays, promotions and closed roads, as a number or a name for every day."""
import pandas as pd

from .cells import labels, names_in, same_things
from .dates import DAY
from .tables import Table


def is_spells(t):
    """Is it a list of dates from and until? Then both are filled in on every row, and there are never two at once for the same thing."""
    if len(t.columns("when")) != 2:
        return False
    (first, last), things = t.stages(), t.columns("thing")
    rows = t.rows.sort_values(first)
    before = rows.groupby(things, observed=True)[last].shift() if things else rows[last].shift()
    return bool(rows[[first, last]].notna().all().all() and (rows[first] <= rows[last]).all() and not (rows[first] <= before).any())


def as_days(t, known, begin, end):
    """A list of when something held, from one date until another, as a number for every day. It is 0 on all other days.

    Such a list is known in advance: school holidays, a promotion, a closed road. What other files use as a thing stays a thing. Any other label
    becomes a table of its own.
    """
    first, last = t.stages()
    things = [c for c in t.columns("thing") if any(same_things(names_in(t.rows[c]), other) for other in known)]
    says, out = [c for c in t.columns("thing") if c not in things], []
    days = pd.date_range(min(begin, t.rows[first].min()), max(end, t.rows[last].max()))
    for label, rows in t.rows.groupby(says, observed=True) if says else [((), t.rows)]:
        spells = pd.DataFrame({"day": [pd.date_range(a, b) for a, b in zip(rows[first], rows[last])]}, rows.index).explode("day")
        for c in t.columns("number") or [None]:
            on = rows[things].join(spells).assign(on=rows[c] if c else 1.)
            on = on.pivot_table("on", "day", things or (lambda _: 0), "sum", observed=True).reindex(days).fillna(0)
            on = on.stack(list(range(on.columns.nlevels)), future_stack=True).rename("on").reset_index() if things else on.iloc[:, 0].rename("on").rename_axis("day").reset_index()
            on = on.set_axis(["day", *things, "on"], axis=1)
            name = ": ".join([t.name, *map(str, label), *([str(c)] if c else [])])
            out.append(Table(name, on.assign(**{o: labels(on[o]) for o in things}), {"day": "when", "on": "ahead"} | dict.fromkeys(things, "thing"), "series", 1.))
    return out


def named_days(t, known, today, ahead):
    """A list of days with a name, such as the holidays, with a row for every day. None if it is a list of something else.

    It must go on after today, or have names that come back once a year. A day that is not in the list has no name, and that is known for as far as we look ahead.
    """
    when, says = t.columns("when"), [c for c in t.columns("thing", "ignore") if t.rows[c].nunique() > 1 and not pd.api.types.is_numeric_dtype(t.rows[c])]         # most holidays have a name of their own
    if len(when) != 1 or not says or t.columns("number") or not t.rows[when[0]].is_unique or any(same_things(names_in(t.rows[c]), other) for c in says for other in known):
        return None
    again = [t.rows.sort_values(when[0]).groupby(c, observed=True)[when[0]].diff().dropna().dt.days for c in says]
    if t.rows[when[0]].max() <= today and not any(len(gaps) >= 3 and gaps.between(300, 430).mean() >= .8 for gaps in again):
        return None
    rows = t.rows.dropna(subset=when).set_index(when[0])[says]
    days = pd.date_range(rows.index.min(), max(rows.index.max(), today + ahead * DAY), name=when[0])
    return Table(t.name, rows.reindex(days).reset_index(), {when[0]: "when"} | dict.fromkeys(says, "named"), "series", 1.)
