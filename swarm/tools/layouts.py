"""Layouts: one table in any of the ways that people and planning systems lay one out, as a plain one with a row for each fact.

    plain(raw, known, name)     the plain table, and what was done to it

    a pivot table               a name is only on the first line that it is for
    a wide table                dates or things as headings, also as in "Sales 01.2026", and also months without a year next to a column with years
    a date in two columns       a year, and a month or a week
    key figures                 sales, stock and forecast below each other, with a column that says which is which
"""
import re

import numpy as np
import pandas as pd

from .balance import find_balance
from .cells import different, names_in, read_column, read_dates, read_numbers, same_things, whole
from .periods import PART, from_parts, in_heading
from .plans import Sheet

WIDE = 4                                        # headings that are dates, before it is a wide table
CLOSE = .02                                     # a total may be this far from the sum
LINES = 15                                      # of a plan, for one thing, at most
TOTAL = r"(?i)\b(?:grand |sub ?)?totals?\b"
PARTS = r"\b(?:month|mth|week|wk|period|per|quarter|qtr|calendar|kw|cw)"        # headings of a column that goes with a year
DAY = r"day|dd|day of (?:the )?month|day_of_month"
FIGURES = {                                     # words that tell a key figure from the name of a thing
    "forecast": r"forecasts?|fcst|projected|projection|plan|planned|budget|target",
    "stock": r"stock|on ?hand|soh|inventory|closing|opening|balance",
    "supply": r"receipts?|received|arrivals?|production|produced|purchases?|purchased|in ?transit|on ?order|open orders?|requirements?|supply|deliver(?:y|ies|ed)",
    "sales": r"sales|sold|demand|consumption|usage|used|shipped|shipments?|orders?|actuals?",
    "price": r"prices?|rates?|index|temperature|percent(?:age)?",
    "money": r"costs?|values?|revenue|turnover|margins?",
}


def figure(name):
    """Which key figure a name stands for, or None. "Safety stock" and "Stock on hand" are both stock, and "Sales forecast" is a forecast."""
    text = re.sub(r"[^a-z]+", " ", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name)).lower())
    return next((kind for kind, words in FIGURES.items() if re.search(rf"\b(?:{words})\b", text)), None)


def plain(raw, known, name):
    did = []
    for step in filled_down, unfolded, year_and_part, figures_apart:
        raw, how = step(raw, known) if step in (unfolded, figures_apart) else step(raw)
        did += how
    return raw, did


def there(column):
    """On which rows is something written?"""
    place, names = different(column)
    return np.append(names != "", False)[place]


def filled_down(raw):
    """A name that is only on its first line goes on all lines that it is for. Lines with a subtotal are left out."""
    rows, gaps, did = raw, [], []
    for c in raw.columns[:-1]:
        if there(raw[c]).mean() > .7:
            break
        gaps.append(c)
    if not gaps or len(raw) < 4 or read_column(raw[gaps[0]])[0] == "ignore":
        return raw, []
    inner = [c for c in raw if c not in gaps][0]
    sums = np.zeros(len(raw), bool)
    for c in [*gaps, inner]:
        place, names = different(raw[c])
        sums |= np.append([bool(re.search(TOTAL, n)) for n in names], False)[place]
    rows = raw[~sums].reset_index(drop=True)
    full = {c: there(rows[c]) for c in gaps}
    if not all(f[0] for f in full.values()) or any((full[a] & ~full[b]).any() for a, b in zip(gaps, gaps[1:])):
        return raw, []                          # a new store, but no item: the gaps mean something else
    blank = {c: rows[c].astype(object).where(full[c]) for c in gaps}
    new = {c: v.ffill() for c, v in blank.items()}
    once = pd.DataFrame(new)[full[gaps[-1]]]
    if once.duplicated().any():                 # in a pivot table, everything about a name is together
        return raw, []
    did.append(f"a pivot table, so {' and '.join(map(str, gaps))} went on all lines")
    if sums.any():
        did.append(f"{int(sums.sum()):,} lines with totals were left out")
    return rows.assign(**{c: v.astype("category") for c, v in new.items()}), did


def numbers_in(columns):
    """The numbers in columns of text that belong together, so that all of them are read in the same way. None if they hold anything else."""
    parts = [different(c) for c in columns]
    text = pd.Series(np.concatenate([names for _, names in parts]), dtype=object)
    used = np.concatenate([np.bincount(place[place >= 0], minlength=len(names)) > 0 for place, names in parts])
    filled = (text != "").to_numpy() & used
    every = text[filled].drop_duplicates()
    found = text.map(dict(zip(every, read_numbers(every)))).to_numpy(float) if filled.any() else np.full(len(text), np.nan)
    if filled.any() and np.isnan(found[filled]).mean() > .02:
        return None
    starts = np.cumsum([0] + [len(names) for _, names in parts])
    return [np.append(found[a:b], np.nan)[place] for (place, _), a, b in zip(parts, starts, starts[1:])]


def only_parts(raw):
    """The headings that are months or weeks without a year, such as Jan to Dec, or none if there are too few."""
    parts = [c for c in raw if re.fullmatch(PART, str(c).strip(), re.I)]
    fine = len(parts) >= WIDE and from_parts(pd.Series(2024, range(len(parts))), pd.Series(parts).astype(str)) is not None
    return parts if fine else []


def with_year(raw, name):
    """A file for each year, with the months as headings, only says in its name which year it is about."""
    years = set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", name))
    return raw.assign(year=pd.Categorical([years.pop()] * len(raw))) if len(years) == 1 and only_parts(raw) and not years_in(raw) else raw


def headings(raw, known):
    """What the headings of a wide table hold, as {heading: (date or thing, which number)}, and "date", "part" or "thing"."""
    heads = {c: str(c).strip() for c in raw}
    split = {c: found for c, h in heads.items() if (found := in_heading(h))}
    if len(split) >= WIDE:
        days = read_dates(pd.Series({c: day for c, (day, _) in split.items()}, dtype=object))
        if days is not None:
            return {c: (f"{day:%Y-%m-%d}", split[c][1]) for c, day in days.dropna().items()}, "date"
    if years_in(raw) and (parts := only_parts(raw)):
        return {c: (heads[c], "") for c in parts}, "part"
    for things in known:
        named = {c: (h, "") for c, h in heads.items() if h in things}
        if len(named) >= 3 and len(named) >= .5 * len(heads):
            return named, "thing"
    return {}, ""


def unfolded(raw, known):
    """A table with dates or things as headings becomes one with a row for each."""
    held, name = headings(raw, known)
    numbers = dict(zip(held, numbers_in([raw[c] for c in held]) or [])) if held else {}
    if not numbers:
        return raw, []
    side, did = [c for c in raw if c not in held and says_something(raw[c], known)], []
    sums = np.nansum(list(numbers.values()), axis=0)
    for c in [c for c in side if re.search(TOTAL, str(c)) or read_column(raw[c])[0] == "number"] if len({w for _, w in held.values()}) == 1 else []:
        total = (numbers_in([raw[c]]) or [np.full(len(raw), np.nan)])[0]
        if (np.abs(total - sums) <= CLOSE * np.abs(sums) + .5).mean() > .95 and (sums != 0).mean() > .5:
            side.remove(c)
            did.append(f"the column {c} is the sum of the others, and was left out")
    fresh = lambda want: want if want not in side else fresh(want + " ")
    days, which = list(dict.fromkeys(day for day, _ in held.values())), list(dict.fromkeys(w for _, w in held.values()))
    long = {}
    for c in side:
        column = raw[c].astype("category")
        long[c] = pd.Categorical.from_codes(np.tile(column.cat.codes, len(days)), column.cat.categories)
    long[fresh({"part": "month"}.get(name, name))] = pd.Categorical.from_codes(np.repeat(np.arange(len(days)), len(raw)), days)
    at, values = {(day, w): c for c, (day, w) in held.items()}, []
    for w in which:
        values.append(fresh(w or "value"))
        long[values[-1]] = np.concatenate([numbers[at[day, w]] if (day, w) in at else np.full(len(raw), np.nan) for day in days])
    out = pd.DataFrame(long)
    return out[out[values].notna().any(axis=1)].reset_index(drop=True), [f"a wide table, with {'things' if name == 'thing' else 'dates'} as headings"] + did


def says_something(column, known):
    """Is it more than a row number, a note, or nothing at all?"""
    kind, values = read_column(column)
    if kind == "number" and whole(values) and values.is_unique and values.min() <= 1:
        return False
    names = names_in(column)
    if kind == "ignore":                        # one key figure, or one year, for the whole table
        return bool(names) and (figure(next(iter(names))) is not None or bool(years_in(column.to_frame())))
    return kind in ("when", "label", "number") or kind == "note" and (np.mean([len(n) for n in names]) <= 20 or any(same_things(names, things) for things in known))


def years_in(raw):
    """The columns that hold nothing but years."""
    return [c for c in raw if (names := names_in(raw[c])) and len(names) <= 60 and all(re.fullmatch(r"(?:19[5-9]|20\d)\d(?:\.0)?", n) for n in names)]


def year_and_part(raw):
    """A column with years and one with months or weeks become one with dates."""
    years = years_in(raw)
    if not years:
        return raw, []
    parts = []
    for c in [c for c in raw if c not in years and 0 < raw[c].nunique() <= 60]:
        text = pd.Series(sorted(names_in(raw[c])), dtype=object)
        if (re.search(PARTS, str(c), re.I) or text.str.fullmatch(PART, flags=re.I).mean() > .98) and from_parts(pd.Series(2024, text.index), text) is not None:
            parts.append(c)
    if not parts or any(read_column(raw[c])[0] == "when" for c in raw if c not in years):
        return raw, []
    part = max(parts, key=lambda c: raw[c].nunique())                                           # a week says more than its month
    use = [years[0], part]
    pairs = raw[use].astype(str).drop_duplicates()
    days = from_parts(pairs[years[0]], pairs[part])
    if days is not None and raw[part].nunique() <= 12 and (day := next((c for c in raw if re.fullmatch(DAY, str(c).strip(), re.I)), None)) is not None:
        use.append(day)
        pairs = raw[use].astype(str).drop_duplicates()
        days = from_parts(pairs[years[0]], pairs[part]) + pd.to_timedelta(pd.to_numeric(pairs[day], errors="coerce") - 1, unit="D")
    if days is None or days.isna().mean() > .02:
        return raw, []
    at = pd.MultiIndex.from_frame(raw[use].astype(str)).map(dict(zip(pairs.itertuples(index=False, name=None), days.dt.strftime("%Y-%m-%d"))))
    first = min(map(raw.columns.get_loc, use))
    out = raw.drop(columns=[*use, *(p for p in parts if p not in use)])
    out.insert(min(first, out.shape[1]), "date" if "date" not in out else "date ", pd.Categorical(at))
    return out, [f"{', '.join(map(str, use[:-1]))} and {use[-1]} together are a date"]


def figures_apart(raw, known=()):
    """Key figures below each other become columns next to each other. Either their names say what they are, or they add up as the lines of a plan do."""
    kinds = {c: read_column(raw[c])[0] for c in raw}
    numbers = sorted((c for c, k in kinds.items() if k == "number"), key=lambda c: -raw[c].nunique())
    for c in [c for c, k in kinds.items() if k == "label" and 2 <= raw[c].nunique() <= 25]:
        names = names_in(raw[c])
        sorts = [figure(n) for n in names]
        said = len(set(sorts) - {None}) >= 2 and np.mean([s is None for s in sorts]) <= .3
        if not said and (not 3 <= len(names) <= LINES or any(same_things(names, things) for things in known)):
            continue
        for many in range(1, len(numbers) + 1):
            values = numbers[:many]
            key = [k for k in raw if k not in values and k != c]
            key = [k for k in key if raw.groupby(c, observed=True)[k].nunique().max() > 1]      # a unit that only depends on the key figure says nothing
            if not key or raw.duplicated([*key, c]).any():
                continue
            if raw.duplicated(key).mean() < .2:
                break                           # each thing has a key figure of its own, so that is no key figure
            rows = raw.assign(**{v: read_column(raw[v])[1] for v in values}).set_index([*key, c])[values].unstack(c)
            if not said and not (many == 1 and adds_up(rows)):
                break
            rows.columns = [str(f) if many == 1 else f"{f} {v}" for v, f in rows.columns]
            return rows.reset_index(), [f"{c} holds the names of {len(names)} key figures, so each of them got a column"]
    return raw, []


def adds_up(rows):
    """Is one of these columns always what it was before, plus some of the others, minus some? That is a plan, whatever its lines are called."""
    keys = rows.index.names
    when = [k for k in keys if read_dates(pd.Series(rows.index.get_level_values(k).unique().astype(str))) is not None]
    if len(when) != 1 or len(keys) < 2 or rows.isna().to_numpy().mean() > .02:
        return False
    wide = rows.droplevel(0, axis=1).fillna(0).unstack(when[0]).dropna()
    days = read_dates(pd.Series(wide.columns.get_level_values(1).astype(str))).to_numpy()
    if not 4 <= len(np.unique(days)) <= 400 or not len(wide):
        return False
    x = {str(c): wide[c].to_numpy(float)[:, np.argsort(days[wide.columns.get_level_values(0) == c])] for c in rows.columns.get_level_values(1)}
    return find_balance(Sheet(wide.index.to_frame(index=False), pd.DatetimeIndex(np.unique(days)), x), most=4000) is not None
