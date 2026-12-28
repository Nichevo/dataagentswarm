"""Lines that would be counted wrong: a total among the things, a line that is there twice, and a date or a number that cannot be right.

Every file has a few of these, and one of them is enough to turn sales into a plan for next year. What is surely wrong is put right, and `left_out` says so. For the rest, `asks`
has a question. `answer` gives what a person said to a question, in small letters, or nothing.
"""
import numpy as np
import pandas as pd

from .cells import different, labels, tidy
from .dates import DAY
from .words import a_list, amount, date

EVEN = .95                                      # share of the lines that are there more than once, which are there just as often as each other, if it is a copy
SLIPS = .02                                     # share of the lines that may be there twice by mistake. More than that, and it is a file with many lines for each thing and date
LINES = 100                                     # in a file, before a few of them can be odd
FEW, RARE = 3, .002                             # lines at an end that may be far from all others, or this share of them
APART, LATE, EARLY = {"series": 2.5, "events": 3}, 7, 60       # times the longest time without a line but for one, and at least so many days, after the others or before them
THIN, BEFORE = .05, 8                           # share of the lines that a date usually has, going by so many dates before it
HUGE = 1000                                     # times nearly all other numbers
MANY = 1_000_000                                # lines. Of a longer table, only the last dates are looked at for totals
YES = "yes", "y", "fine", "ok"


def lines(many):
    return f"{many:,} {'line' if many == 1 else 'lines'}"


def one_line_each(rows, key):
    """Is there one line for each date and thing, but for a few that are there twice by mistake? In a file with only a few of all pairs, two lines for the same one are less of a surprise."""
    rows = rows if rows[key[0]].notna().all() else rows[rows[key[0]].notna()]
    twice = rows.duplicated(key)
    return not twice.any() or bool(twice.mean() <= SLIPS * min(1, len(rows) / np.prod([float(rows[c].nunique()) for c in key])))


def copies(t):
    """A part of the file that is in there twice. If only sales that look the same by chance were in there twice, some others would be the same but for the number.
    And some would be there three times, such as three pallets of the same item on one day, where a copy has every line just as often."""
    twice = t.rows.duplicated() if t.columns("when") else pd.Series(False, t.rows.index)
    if not twice.any():
        return
    often = t.rows[t.rows.duplicated(keep=False)].value_counts(dropna=False).value_counts(normalize=True)
    if often.iloc[0] < EVEN:
        return
    once = t.rows[~twice]
    for c in t.columns("number"):
        same = float((once[c].value_counts(normalize=True) ** 2).sum())                         # how often two numbers are the same by chance
        if same ** twice.sum() < .001 and not once.duplicated([k for k in once if k != c]).any():
            t.rows = once.reset_index(drop=True)
            t.left_out[f"{lines(twice.sum())} that {'is' if twice.sum() == 1 else 'are'} there twice"] = "counted once"
            return


def drop_totals(t):
    """A row that equals the sum of the others is a total, and not a thing."""
    when, things, numbers = t.columns("when"), t.columns("thing"), t.columns("number")
    for c in things if len(when) == 1 and numbers else []:
        others = when + [o for o in things if o != c]
        rows = t.rows if len(t.rows) < MANY else t.rows[t.rows[when[0]] >= np.sort(t.rows[when[0]].unique())[-30:][0]]
        one = rows.groupby(others + [c], observed=True, sort=False)[numbers[0]].sum().reset_index(name="(value)")
        all_ = one.groupby(others, observed=True, sort=False)["(value)"].transform("sum")
        one, all_ = one[all_ > 0], all_[all_ > 0]
        twice = one[c][(2 * one["(value)"] - all_).abs() <= .01 * all_].value_counts() / max(len(one[others].drop_duplicates()), 1)
        if one[c].nunique() > 2 and len(total := twice[twice > .95].index):
            many = int(t.rows[c].isin(total).sum())
            t.left_out[f"{c}: {', '.join(map(str, total[:3]))}"] = f"{many:,} {'line is' if many == 1 else 'lines are'} the sum of the others"
            t.rows = t.rows[~t.rows[c].isin(total)].reset_index(drop=True)
            t.rows[c] = labels(t.rows[c])


def words(t, raw):
    """What is no number in a column of numbers."""
    for c in [c for c in t.columns("number") if t.rows[c].isna().any()]:
        place, names = different(raw[c])
        often = np.bincount(place[t.rows[c].isna().to_numpy() & (place >= 0)], minlength=len(names)) * (names != "")
        if often.any():
            t.left_out[f"{c}: {a_list([f'“{v}”' for v in names[often > 0]])}"] = f"no number, on {lines(int(often.sum()))}"


def one_spelling(t):
    """“s1” or “S 1” on a few lines, where all others have “S1”, is a slip of the keyboard and not another store."""
    for c in t.columns("thing"):
        often = t.rows[c].value_counts()
        alike = {}
        for name in often.index[often > 0]:                     # the most common ones first
            alike.setdefault(tidy(name).replace(" ", ""), []).append(name)
        slips = {name: names[0] for names in alike.values() for name in names[1:] if often[name] <= max(1, SLIPS * often[names[0]]) and often[names[0]] >= FEW}
        if slips:
            for name in list(slips)[:FEW]:
                t.left_out[f"{c}: “{name}”"] = f"taken for “{slips[name]}”, on {lines(int(often[name]))}"
            t.rows[c] = labels(pd.Series(np.append([slips.get(v, v) for v in t.rows[c].cat.categories], "")[t.rows[c].cat.codes], t.rows.index))


def put_together(t, answer):
    """The few lines of a series that are there twice: once if they are the same, and else added up."""
    key, numbers = t.columns("when", "thing"), t.columns("number")
    same = t.rows.duplicated(key + numbers) & t.rows[key[0]].notna()
    if same.any():
        t.left_out[f"{lines(same.sum())} that {'is' if same.sum() == 1 else 'are'} there twice"] = "counted once"
        t.rows = t.rows[~same].reset_index(drop=True)
    twice = t.rows.duplicated(key, keep=False) & t.rows[key[0]].notna()
    if not twice.any():
        return
    pairs = t.rows[twice]
    by = pairs.groupby(key, observed=True, sort=False, dropna=False)
    other = [c for c in numbers if (by[c].nunique() > 1).any()]
    first = pairs.iloc[-1]
    question = (f"In {t.name}, {lines(int(t.rows.duplicated(key).sum()))} came with the same {a_list(key)} as another one, but with other numbers, such as "
                f"{a_list([date(first[c]) if c in t.columns('when') else first[c] for c in key])}. The two were added up. If only the last one counts, answer “last”.")
    t.asks.append(question)
    new = by.tail(1).copy()
    if answer(question) != "last":
        new[other] = by[other].transform("sum").loc[new.index]
    t.rows = pd.concat([t.rows[~twice], new]).sort_index().reset_index(drop=True)


def lone_dates(t, columns, answer):
    """The few dates at an end that are far away from all others, such as next year, or that hardly any line has: a slip, or a week that is not complete yet. One of them would be enough
    to take everything for a plan, or to add years in which nothing happened."""
    for c in columns if len(t.rows) >= LINES else []:
        seen = t.rows[c].value_counts().sort_index()
        few = max(FEW, int(RARE * seen.sum()))
        middle = seen[(seen.cumsum() > few) & (seen[::-1].cumsum()[::-1] > few)].index
        if len(middle) < BEFORE:
            continue
        gap, odd = APART[t.shape] * np.sort(np.diff(middle))[-2], []
        days, many = seen.index.to_numpy(), seen.to_numpy()
        for d, m, least in ((days, many, LATE), (days[::-1], many[::-1], EARLY)):
            far = max(gap, np.timedelta64(least, "D"))
            odd += [day for k in range(1, FEW + 1) if m[-k:].sum() <= few and abs(d[-k] - d[-k - 1]) > far for day in d[-k:]]
        thin = [k for k in range(1, FEW + 2) if (many[-k:] <= THIN * np.median(many[-k - BEFORE:-k])).all()] if t.shape == "series" else []
        odd += list(days[-max(thin):]) if thin and max(thin) <= FEW else []                     # if there are more of them, it is no slip but how the file ends
        for day in sorted(set(odd)):
            question = f"In {t.name}, “{c}” is {date(day)} on only {lines(int(seen[day]))}, and that does not go with all other dates. Is it right? Until you say yes, that date counts as empty."
            t.asks.append(question)
            if answer(question) not in YES:
                t.rows[c] = t.rows[c].mask(t.rows[c] == day)
    if t.shape == "series" and (none := t.rows[columns[0]].isna()).any():
        t.left_out[f"{lines(int(none.sum()))} without a date"] = "nobody can tell when it was"
        t.rows = t.rows[~none].reset_index(drop=True)


def onto_steps(t):
    """A few lines with a Tuesday, in a file where the others have a Monday, belong to that week."""
    c = t.columns("when")[0]
    seen = t.rows[c].value_counts().sort_index()
    days, many = seen.index, seen.to_numpy()
    close = np.append(np.diff(days) <= np.timedelta64(int(12 * t.step), "h"), False)            # less than half a step before the next one, so one of the two is odd: the one with fewer lines
    odd = close & (many < np.roll(many, -1)) | np.roll(close & (many > np.roll(many, -1)), 1)
    if t.step < 2 or not odd.any() or odd.mean() > SLIPS:
        return
    for day in days[odd]:
        before = days[~odd & (days < day)]
        if len(before) and (day - before[-1]) / DAY < t.step:
            t.rows[c] = t.rows[c].mask(t.rows[c] == day, before[-1])
            t.left_out[f"{c}: {date(day)}"] = f"counted as {date(before[-1])}, on {lines(int(seen[day]))}"


def too_large(t, answer):
    """A number that is a thousand times as large as nearly all others is a code in the wrong column, or a key that got stuck."""
    for c in t.columns("number"):
        size = t.rows[c].abs()
        some = size[size > 0].to_numpy()
        few = max(FEW, int(RARE * len(some)))
        if len(some) < LINES or some.max() <= HUGE * (usual := np.partition(some, -1 - few)[-1 - few]):
            continue
        for k in np.flatnonzero(size > HUGE * usual):
            row = t.rows.loc[k]
            where = a_list([date(row[x]) if x in t.columns("when") else row[x] for x in t.columns("when", "thing") if pd.notna(row[x])])
            question = f"In {t.name}, “{c}” is {amount(row[c])} for {where}, and nearly always below {amount(usual)}. Is it right? Until you say yes, it counts as empty."
            t.asks.append(question)
            if answer(question) not in YES:
                t.rows.loc[k, c] = np.nan
