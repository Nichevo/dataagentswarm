"""Two questions, asked of everything: what comes next, and how long will it take?

Every answer is reviewed in the same way. Go back to an earlier day, hide everything after it,
let each tool answer, and compare with what really happened. A tool is marked on how far off it was, for all units
together, for the typical thing, and for the total of each group, and on whether it always leaned the same way.
The simplest tool keeps the job unless another one clearly does better.
"""
from dataclasses import replace

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from carrying import carry_on
from connecting import Data, Named, learn_mix, moves
from reading import AHEAD, stages

MONTH = 28                                      # days
CLEARLY = .98                                   # a tool must score at least 2% better than a simpler one
PROVEN = .997                                   # for something that is already known to matter, any real gain will do
MUCH = .9                                       # and at least 10% better than the one that already has the job
EVERY_YEAR = "what comes back every year"
VOTE = "a vote on where it is heading"
IN_ADVANCE = "what is known in advance"         # such as promotions and holidays
ALWAYS = ("recent average", "stays as it is", "pattern of everything", "pattern of each one")       # these fit any number
STEPS = 240                                     # how far back the vote looks
NOTHING = .02                                   # a level has run out below 2% of its average
MOST = .01                                      # the largest share of the marks for one thing, or five times the average if there are few


def ends(dates, step):
    """The day each step is complete."""
    dates = pd.DatetimeIndex(np.sort(dates.unique()))
    after = dates[1:].append(pd.DatetimeIndex([next_date(dates[-1], step)]))
    return pd.Series(after - pd.Timedelta(days=1), dates)


def next_date(date, step):
    if step < 28:
        return date + pd.Timedelta(days=max(round(step), 1))
    after = date + pd.DateOffset(months=round(step / 30.44))            # a month, a quarter or a year
    return after + pd.offsets.MonthEnd(0) if date.is_month_end else after


def as_at(data, day):
    """The data as it would have looked at the end of an earlier day. A plan is known no further ahead than it is today."""
    tables = []
    for t in data.tables.values():
        rows, when = t.rows, t.columns("when")
        if t.shape == "series":
            done = rows[when[0]].map(ends(rows[when[0]], t.step)) <= day
            real = t.columns("amount", "level")
            rows = rows[done] if not t.columns("ahead") else rows.assign(**{c: rows[c].where(done) for c in real})
            rows = rows[rows[when[0]] <= day + (t.rows[when[0]].max() - data.today)] if t.columns("ahead") else rows
        elif t.shape == "events":
            rows = rows[rows[stages(t)[0]] <= day]
            rows = rows.assign(**{c: rows[c].where(rows[c] <= day) for c in when})
        tables.append(replace(t, rows=rows))
    past = object.__new__(Data)
    past.tables, past.today, past.family = {t.name: t for t in tables}, day, data.family
    return past


# How long will it take?

def left_to_run(past, so_far):
    """The middle past duration, among those that lasted longer than this one already has."""
    past = np.sort(past)
    first = np.searchsorted(past, so_far, "right")
    return np.where(first < len(past), past[np.minimum((first + len(past)) // 2, len(past) - 1)], so_far + 1)


def groups(t, by):
    return t.rows.groupby(by).indices if by else {"all": np.arange(len(t.rows))}


def with_context(data, name):
    """An event table, with what other files say about its things as extra columns. Returns the names of all its groupings."""
    t, extra = data.tables[name], {f"{fact} of {c}": t_.map(facts) for (c, fact), facts in data.context(name).items() for t_ in [data.tables[name].rows[c]]}
    return replace(t, rows=t.rows.assign(**extra), kind=t.kind | {c: "context" for c in extra}), t.columns("thing") + list(extra)


def expected_end(t, day, dates, by, recent=182):
    """When will each unfinished row reach the last of these dates? `dates` holds the stages to go through."""
    x = (t.rows[dates].to_numpy(dtype="datetime64[D]") - np.datetime64(day, "D")).astype(float)
    x[np.isnat(t.rows[dates].to_numpy(dtype="datetime64[D]"))] = np.nan
    answer = np.full(len(x), np.nan)
    for rows in groups(t, by).values():
        part = x[rows]
        at = part[:, 0].copy()
        moving = np.zeros(len(rows), bool)              # past its latest known stage: from here on it is all guesswork
        for a, b in zip(part.T[:-1], part.T[1:]):
            known = b[~np.isnan(b) & (b > -recent)] - a[~np.isnan(b) & (b > -recent)]
            known = known if len(known) >= 10 else (b - a)[~np.isnan(b)]
            if not len(known):
                return answer
            waiting = np.isnan(b) & ~moving
            guess = np.where(waiting, at + left_to_run(known, -at), at + np.median(known))
            moving = moving | np.isnan(b)
            at = np.where(np.isnan(b), guess, b)
        answer[rows] = np.where(moving, at, np.nan)
    return answer


def how_long_tools(t, groupings):
    """Simplest first."""
    dates, things, promise = stages(t), t.columns("thing"), t.columns("ahead")
    options = [[]] + [[c] for c in groupings] + ([things] if len(things) > 1 else [])
    tools = {"the promised date": lambda past, day: (past.rows[promise[0]] - day).dt.days.to_numpy(float)} if promise else {}
    for name, through in {"usual time": [dates[0], dates[-1]], "stage by stage": dates}.items():
        for by in options if name == "usual time" or len(dates) > 2 else []:
            tools[name + (f", for each {' and '.join(map(str, by))}" if by else "")] = lambda past, day, by=by, through=through: expected_end(past, day, through, by)
    return tools


def late_by(t, past, day, answer):
    """Days from the real to the expected end, for everything unfinished on that day. Below zero is too early."""
    end = stages(t)[-1]
    real = (t.rows.loc[past.rows.index, end] - day).dt.days.to_numpy(float)
    off = (np.maximum(answer, 1) - real)[past.rows[end].isna().to_numpy()]
    return off[~np.isnan(off)]


def how_long(data, name, locked=None, look=True):
    """Try every tool on ten earlier days, and keep the simplest good one, or the one that already had the job.

    Returns its name, all the tools, the table they work on, and how many days off it expects to be.
    """
    now, groupings = with_context(data, name)
    tools, marks = how_long_tools(now, groupings), {}
    if locked in tools and not look:
        return locked, tools, now, np.nan
    for back in range(1, 11):
        day = data.today - pd.Timedelta(days=MONTH * back)
        t = with_context(as_at(data, day), name)[0]
        if t.rows[stages(now)[-1]].notna().sum() < 20:
            continue                                            # too few have finished to learn from
        for tool, ask in tools.items():
            if len(off := late_by(now, t, day, ask(t, day))):
                marks.setdefault(tool, []).append((np.abs(off).mean(), off.mean()))
    return pick(marks, locked) or locked or next(iter(tools)), tools, now, promise(marks) if marks else 0.


def score(marks):
    """How far off, plus how far it leans the same way time after time. Misses that cancel out only count once. Lower is better.

    If there are other marks, each of them counts just as much: a tenth better on one is worth a tenth on any other.
    """
    miss, lean, *others = np.transpose(marks)
    parts = [miss.mean() + abs(lean.mean()), *(m.mean() for m in others)]
    return float(np.exp(np.mean(np.log(np.maximum(parts, 1e-9)))))


def better(new, old, by=CLEARLY):
    return score(new) < by * score(old)


def pick(marks, locked=None):
    """The simplest tool, unless a later one clearly does better.

    A tool that already has the job keeps it, unless the new one does much better, and on at least three out of four days.
    """
    best = next(iter(marks), None)
    for tool, m in marks.items():
        if better(m, marks[best]):
            best = tool
    if locked in marks and best != locked:
        wins = np.mean([new[0] < old[0] for new, old in zip(marks[best], marks[locked])])
        if wins < .75 or score(marks[best]) > MUCH * score(marks[locked]):
            return locked
    return best


def fair(marks):
    """Only the tools that could be tried on every one of the days."""
    most = max(map(len, marks.values()), default=0)
    return {tool: m for tool, m in marks.items() if m and len(m) == most}


def picks_apart(marks):
    """The tool for each earlier day, chosen on the other days only."""
    marks = {tool: m for tool, m in marks.items() if len(m) == max(map(len, marks.values()))}
    days = range(len(next(iter(marks.values()))))
    return [pick({tool: m[:d] + m[d + 1:] for tool, m in marks.items()}) if len(days) > 1 else next(iter(marks)) for d in days]


def promise(marks):
    """How far off the chosen tool will be. Each earlier day in turn is kept apart: choose on the other days, and mark on that one."""
    return np.mean([marks[tool][d][0] for d, tool in enumerate(picks_apart(marks))])


# What comes next?

def wave(dates):
    angle = 2 * np.pi * dates.dayofyear.to_numpy() / 365.25
    return np.stack([np.ones(len(dates)), np.sin(angle), np.cos(angle)], axis=1)


def careful(factors, luck):
    """Factors around 1, pulled back to 1 as far as luck alone could have made them differ. `luck` is the squared error of one factor."""
    return 1 + np.clip(1 - luck / np.maximum(np.nanmean((factors - 1) ** 2, axis=0), 1e-12), 0, 1) * (factors - 1)


def days_apart(y):
    return (y.index[-1] - y.index[0]).days / max(len(y) - 1, 1)


def shape_of_year(y):
    """One smooth wave through the year for each column of y, to go with `wave`. None if there is less than a year and a half to see it in."""
    year = round(364 / max(days_apart(y), 1))
    if len(y) < 1.5 * year:
        return None
    level = y.rolling(year, min_periods=round(.9 * year)).mean().shift(-(year // 2))       # a few days may be missing
    ratio, x = (y / level.replace(0, np.nan)).fillna(1).where(level.notna()), wave(y.index)
    on, ratio = ratio.notna().to_numpy(), ratio.fillna(0).to_numpy()
    seen = on.sum(axis=0) >= year / 2                               # the others began too late to tell
    ways, sums = np.einsum("ti,tj,tn->nij", x, x, on.astype(float)), np.einsum("ti,tn->ni", x, ratio * on)
    fit = np.linalg.solve(np.where(seen[:, None, None], ways, np.eye(3)), np.where(seen[:, None], sums, [1., 0, 0])[:, :, None])[:, :, 0].T
    month = np.arange(len(y)) // max(round(MONTH / max(days_apart(y), 1)), 1)
    rest = pd.DataFrame(np.where(on, ratio - x @ fit, np.nan)).groupby(month).mean()        # what the wave leaves over, in blocks of a month
    luck = 4 * rest.var().fillna(0).to_numpy() / np.maximum(rest.notna().sum().to_numpy(), 1)
    size = fit[1:] / np.where(fit[:1] == 0, 1, fit[:1])
    return np.concatenate([np.ones((1, y.shape[1])), np.clip(1 - luck / np.maximum((size ** 2).sum(axis=0), 1e-12), 0, 1) * size])


def shape_of_week(y):
    """A factor for each day of the week and column of y. All 1 if there is less than a number a day."""
    if days_apart(y) >= 2:
        return np.ones((7, y.shape[1]))
    days = (y / y.mean().replace(0, np.nan)).groupby(y.index.dayofweek)
    return careful(days.mean().reindex(range(7)).fillna(1).to_numpy(), (days.var().mean() / days.count().mean().clip(lower=1)).fillna(0).to_numpy())


def place_in_year(dates, first, places):
    """Which month or quarter of the year each date is in, whatever day of the month it is written as."""
    part = 365.25 / places
    return np.round(dates.dayofyear.to_numpy() / part - (first.dayofyear / part) % 1).astype(int) % places


def shape_of_months(y, dates):
    """A factor for each month or quarter of the year and each column of y, for y itself and for the dates to come. None if y is too short, or a year is one step."""
    places = round(364 / days_apart(y))
    if places < 2 or len(y) < 2 * places + 1:
        return None
    level, half = y.rolling(places).mean(), places // 2                     # a full year around each step
    level = level.shift(-half) if places % 2 else (level.shift(-half) + level.shift(1 - half)) / 2
    ratio = y / level.where(level > 0)
    by = ratio.groupby(place_in_year(y.index, y.index[0], places))
    size, times = by.mean().reindex(range(places)), by.count().reindex(range(places)).fillna(0)
    luck = by.var().mean() / times.mean().clip(lower=1)
    factors = np.where(times.min() >= 2, careful((size / size.mean()).to_numpy(), luck.fillna(0).to_numpy()), 1.)
    return tuple(np.nan_to_num(factors, nan=1)[place_in_year(d, y.index[0], places)] for d in (y.index, dates))


def pattern(y, dates, year=None):
    """The shape of the week and the year, as factors around 1, for each column of y. `year` is what is remembered of it, for when y is too short."""
    if days_apart(y) >= 28 and (months := shape_of_months(y, dates)) is not None:
        return tuple(np.clip(m, .05, None) for m in months)
    week = shape_of_week(y)
    seen = shape_of_year(y / week[y.index.dayofweek].clip(.05)) if days_apart(y) < 300 else None
    year = seen if seen is not None else np.outer((1, 0, 0) if year is None else year, np.ones(y.shape[1]))
    return tuple(week[d.dayofweek] * np.clip(wave(d) @ year, .2, None) for d in (y.index, dates))


def shape_so_far(y, unseen=0):
    """The shape of the week and the year for each date of y. The last dates, if they are to be judged, may not help to work it out.

    They cannot just be left out, because then there may be too little left to see the year. So they are filled in with what was usual, again and again.
    """
    shape = lambda x: np.clip(pattern(x, x.index[-1:])[0], .05, None)
    if not unseen or len(y) < 3 * unseen:
        return shape(y)
    x = y.astype(float).copy()
    for _ in range(5):
        now = shape(x)
        x.iloc[-unseen:] = now[-unseen:] * (y.iloc[-2 * unseen:-unseen] / now[-2 * unseen:-unseen]).median().to_numpy()
    return shape(x)


def expected(y, days=AHEAD, unseen=0):
    """The level around each date, times the shape of the week and the year. Only for looking back."""
    shape = shape_so_far(y, unseen)
    size = max(round(days / max(days_apart(y), 1)) | 1, 5)
    return shape * (y / shape).rolling(size, center=True, min_periods=size // 2).median()


def alike(y, most=8):
    """Puts the columns of y that rise and fall together in one group. Returns the group of each, or None if there is nothing to gain.

    More groups are only made for as long as each column is described clearly better by the rest of its own group than before.
    """
    size, things = max(round(MONTH / max(days_apart(y), 1)), 1), y.shape[1]
    if things < 4 or len(y) < 8 * size:
        return None
    months = y.iloc[len(y) % size:].groupby(np.arange(len(y) - len(y) % size) // size).sum()
    curve = np.sqrt((months / months.mean().replace(0, np.nan)).fillna(1).clip(lower=0)).to_numpy().T
    same = np.nan_to_num(np.corrcoef(curve))
    np.fill_diagonal(same, 1)
    tree, best, group = linkage(squareform(1 - same, checks=False), "average"), np.inf, None
    for k in range(1, min(most, things - 1) + 1):
        g = fcluster(tree, k, "maxclust")
        others = (g[:, None] == g) & ~np.eye(things, dtype=bool)
        others[~others.any(axis=1)] = ~np.eye(things, dtype=bool)[~others.any(axis=1)]      # one on its own has only everyone else to go by
        off = ((curve - others / others.sum(axis=1, keepdims=True) @ curve) ** 2).sum(axis=1)
        off = (off / np.maximum(((curve - curve.mean(axis=1, keepdims=True)) ** 2).sum(axis=1), 1e-9)).mean()
        if off < .95 * best:
            best, group = off, g - 1
    return group if group is not None and group.max() > 0 else None


def in_spells(dates, spells):
    """The size of the spell each date is in, as a factor. A spell goes from one day of the year to another, such as "20 Dec" to "3 Jan"."""
    size, day = np.ones(len(dates)), dates.month * 100 + dates.day
    for first, last, share in spells:
        a, b = (100 * d.month + d.day for d in (first, last))
        size[(day >= a) & (day <= b) if a <= b else (day >= a) | (day <= b)] = 1 + share
    return size


def filled_in(y, empty):
    """What would have gone out if there had always been enough. In a step that ended with nothing left, less may have gone out than was wanted, and nobody knows how much less.

    So if it was less than usual, the usual amount around that time takes its place. What was sold before it ran out was wanted, so it never becomes less.
    """
    total = y.sum(axis=1).to_frame()
    shape = np.clip(pattern(total, total.index[-1:])[0], .05, None)
    size = max(round(MONTH / max(days_apart(y), 1)) | 1, 5)
    usual = (y / shape).where(~empty).rolling(2 * size - 1, center=True, min_periods=1).median().ffill().bfill() * shape
    return y.where(~empty | ~(usual > y), usual)


def comes_back(y, dates, spells=(), told=()):
    """What happens at the same time every year, as a factor for each past and future date. It is 1 if nothing does.

    `spells` is what is remembered of it, for when y is too short. `told` came from a person, and always wins.
    """
    y = y.sum(axis=1).to_frame()
    step = max(round((y.index[-1] - y.index[0]).days / max(len(y) - 1, 1)), 1)
    if (y.index[-1] - y.index[0]).days + step < 2 * 364 or step >= 28:          # each month already has a factor of its own
        return tuple(in_spells(d, [*spells, *told]) for d in (y.index, dates))
    place = lambda d: ((d - y.index[0]).days // step) % round(364 / step)
    off = (y / expected(y) - 1).iloc[:, 0].rolling(5 if step < 2 else 1, center=True, min_periods=1).mean()
    years = off.groupby([place(y.index), (y.index - y.index[0]).days // 364]).mean().unstack()
    wobble = 1.4826 * (off - off.median()).abs().median()
    sure = (years.count(axis=1) > 1) & ((years.min(axis=1) > 2 * wobble) | (years.max(axis=1) < -2 * wobble))
    size = 1 + years.mean(axis=1).where(sure, 0).clip(-.8, None)
    return tuple(np.where((said := in_spells(d, told)) != 1, said, size.reindex(place(d)).fillna(1)) for d in (y.index, dates))


def moved_by(data, n, driver, slope, y):
    """The effect of an outside influence, as a factor for each date and thing in y. `n` and `driver` name their things in the same way."""
    x = data.wide(replace(driver, things=tuple(data.tables[driver.table].columns("thing"))), y.index, average=True)
    if (days := round(data.tables[driver.table].step / max((y.index[-1] - y.index[0]).days / max(len(y) - 1, 1), 1))) > 1:
        x = x.ffill(limit=days - 1)                         # a number for a whole week holds on each day of it
    names = [y.columns.get_level_values(n.things.index(c)) for c in driver.things]
    x = x.reindex(columns=names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names)) if names else x.iloc[:, [0] * y.shape[1]]
    return (1 + slope * (x - x.mean())).clip(.1).set_axis(y.columns, axis=1).fillna(1)


def label(known):
    return str(known[0]) if isinstance(known, tuple) else str(known)


def taken_into_account(tool, could):
    """What this tool takes into account, in the order in which it was added. Its name is only right in that order."""
    return tuple(k for name in tool.split(", with ")[1:] for k in could if label(k) == name)


def skills(tool):
    """The methods that together make this tool, by the names that a person can allow or forbid."""
    base, *extra = tool.split(", with ")
    if base.startswith("pattern of each ") and base != "pattern of each one":
        base = "pattern of each group it found" if base.startswith("pattern of each group found in ") else "pattern of each group"
    return [base.split(", for each ")[0], *dict.fromkeys(e if e in (EVERY_YEAR, VOTE) else IN_ADVANCE for e in extra)]


def recent(y, step):
    return y.tail(max(round(56 / step), 3)).mean()


def begun(y):
    """Nothing counts before the first number that is not zero."""
    return y.where((y != 0).cumsum() > 0)


def level_ahead(y, shape, dates, step, vote):
    """The level in each step to come: the recent average, or a vote between simple ways to go on. `shape` is the pattern y had."""
    shape = pd.DataFrame(np.clip(shape, .05, None), y.index, y.columns).where(y.notna())
    if not vote:
        return (recent(y, step) / recent(shape, step)).fillna(0).to_numpy()[None]
    weeks = 7 if step < 2 else 1                                    # weekly numbers, if there is one for every day
    ago = (y.index[-1] - y.index).days.to_numpy() // 7 if weeks == 7 else np.arange(len(y))[::-1]
    ahead = ((dates - y.index[-1]).days.to_numpy() - 1) // 7 if weeks == 7 else np.arange(len(dates))
    both = [x[ago < STEPS].groupby(-ago[ago < STEPS]).sum(min_count=1) for x in (y, shape)]
    return carry_on((both[0] / both[1]).to_numpy(), ahead.max() + 1, max(round(56 / step / weeks), 3))[ahead]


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


def slopes(x, y):
    """How much 1 more of x adds to each column of y, as a share of its average, next to its own surroundings of about a month."""
    around = max(round(MONTH / max(days_apart(y), 1)) | 1, 9)
    x = x.reindex(y.index).to_numpy(float)
    near = lambda z: z - pd.DataFrame(z).rolling(around, center=True, min_periods=around // 2).mean().to_numpy()
    x, y = near(np.repeat(x[:, None], y.shape[1], 1)), near((y / y.mean().replace(0, np.nan)).to_numpy())
    use = ~np.isnan(x) & ~np.isnan(y)
    x, y = np.where(use, x, 0), np.where(use, y, 0)
    size = (x * y).sum(axis=0) / np.maximum((x ** 2).sum(axis=0), 1e-9)
    luck = ((y - x * size) ** 2).sum(axis=0) / np.maximum(use.sum(axis=0) - 1, 1) / np.maximum((x ** 2).sum(axis=0), 1e-9)
    return np.clip(1 - luck / np.maximum(size ** 2, 1e-12), 0, 1) * size


def decide(n):
    """How a tool is chosen for a number. Start with the simple tools. Then take one more thing into account at a time, for as long as that clearly helps.

    `n` holds what `Forecaster.before` knows. This is a plan and not a calculation: it yields what it wants to see tried, as a list of (what is
    known, which shape only), and gets the marks of each. So the tries can be done one by one, or by many brains at the same time.
    Returns the tool, what it takes into account, and all marks.
    """
    locked, could, needs, known, going = n["locked"], n["could"], n["needs"], (), True
    if not n["simple"]:
        return None, (), None                                   # nothing may be used for it, so it is not forecast
    if locked and not n["look"]:
        return locked, needs, None
    marks, = yield [((), None)]
    marks = dict(marks)
    best = pick({tool: m[-3:] for tool, m in marks.items()}) or next(iter(n["simple"]))
    could, shape = could if marks else [], pick({tool: m for tool, m in marks.items() if tool.startswith("pattern of ")})
    while going and shape:
        going, trials, more = False, {}, [k for k in could if k not in known]
        for one_more, trial in zip(more, (yield [((*known, k), shape) for k in more])):
            marks |= trial
            trials |= {tool: (one_more, m) for tool, m in trial.items() if better(m, marks[best], CLEARLY if isinstance(one_more, str) else PROVEN)}
        if trials:                                              # take the one that helps most, and see what else still helps after that
            best = min(trials, key=lambda tool: score(trials[tool][1]))
            going, known = True, (*known, trials[best][0])
    if known:                                                   # shapes that were almost as good get another chance with all of this
        close = [tool for tool, m in marks.items() if tool.startswith("pattern of ") and ", with " not in tool and tool != shape and score(m) < score(marks[shape]) / CLEARLY ** 2]
        for trial in (yield [(known, other) for other in close]):
            marks |= trial
            best = min((best, *trial), key=lambda tool: score(marks[tool]))
    if locked and locked != best and marks:
        if locked not in marks:
            trial, = yield [(needs, locked.split(", with ")[0])]
            marks |= trial
        if locked in marks and pick({best: marks[best], locked: marks[locked]}, locked) == locked:
            best, known = locked, needs
    return best, known, marks


class Forecaster:
    """Answers "what comes next?" for any number, using its own past, anything it is connected to, and what is remembered about it."""

    def __init__(self, data, found, memory=None, look=True, ahead=AHEAD, allowed=None):
        """`memory` holds what is remembered about each number. Unless told to `look`, a tool that already has the job is not reviewed again.

        `allowed` says whether a method may be used for a number. One that may not is never in the toolbox, whoever opens it.
        """
        self.data, self.found, self.memory, self.look, self.ahead, self.allowed = data, found, memory or {}, look, ahead, allowed or (lambda skill, about: True)
        self.picks, self.known, self.past, self.promised, self.marks, self.seen_as = {}, {}, {}, {}, {}, {}

    def history(self, data, n, grid=None):
        level = data.tables[n.table].kind.get(n.column) == "level"
        known = data.__dict__.setdefault("histories", {})           # asked for by every tool
        if grid is None and (n, level) in known:
            return known[n, level]
        y = data.wide(n, grid)
        if grid is None and data.tables[n.table].shape == "series":
            y = y[y.notna().any(axis=1)]
        y = y.ffill().fillna(0) if level else y.fillna(0)
        if not level and (empty := self.nothing_left(data, n, y)) is not None:
            y = filled_in(y, empty)
        if grid is None:
            known[n, level] = y
        return y

    def nothing_left(self, data, n, y):
        """The steps in which what this number comes out of was empty at the end, such as a shelf. None if that never happens, or if it is the usual state of things."""
        for level, (flows, (_, opening)) in self.found["balance"].items():
            if any(sign < 0 and (flow.table, flow.column, flow.when) == (n.table, n.column, n.when) for flow, sign in flows) and set(level.things) <= set(n.things):
                have = data.wide(level).reindex(y.index)
                have = have.shift(-1) if opening else have                      # what is there at the start of the next step is what was left
                names = [y.columns.get_level_values(n.things.index(c)) for c in level.things]
                have = have.reindex(columns=names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names)) if names else have.iloc[:, [0] * y.shape[1]]
                empty = (have <= NOTHING * have.mean()).to_numpy() & have.notna().to_numpy()
                empty &= empty.mean(axis=0) < .5
                return pd.DataFrame(empty, y.index, y.columns) if empty.any() else None

    def tools(self, data, n, dates, known=()):
        """Every tool that fits, simplest first, as functions that return a table of dates x things.

        `known` is what the patterns take into account besides the week and the year: see `could_matter`.
        """
        step = data.tables[n.table].step
        y = self.history(data, n)
        still = lambda values: pd.DataFrame(np.tile(np.asarray(values, float), (len(dates), 1)), dates, y.columns)

        tools = {"stays as it is": lambda: still(y.iloc[-1]), "recent average": lambda: still(recent(begun(y), step).fillna(0))}
        if data.tables[n.table].kind[n.column] != "level":
            tools = dict(reversed(tools.items()))
        for name, group in self.groupings(data, n, y).items():
            tools[", with ".join([f"pattern of {name}", *map(label, known)])] = lambda g=group: self.shaped(data, n, y, dates, g, known)
        if n in self.found["plan"]:
            tools["the plan, corrected"] = lambda: self.from_plan(data, n, y, dates)
        if n in self.found["mix"] and self.can(self.found["mix"][n][0]):
            tools["what it goes into or comes from"] = lambda: self.from_mix(data, n, y, dates)
        if n in self.found["balance"] and all(self.can(flow) for flow, _ in self.found["balance"][n][0]):
            tools["what comes in and goes out"] = lambda: self.from_balance(data, n, y, dates)
        return {tool: ask for tool, ask in tools.items() if all(self.allowed(skill, str(n)) for skill in skills(tool))}

    def can(self, n):
        """Is there a method left that may be used for this number?"""
        return any(self.allowed(skill, str(n)) for skill in ALWAYS)

    def leans_on(self, n):
        """The other numbers that have to be answered first, before every tool for this one can be tried, and the files of which it has to be known how long things take."""
        source, (flows, _) = self.found["mix"].get(n, (None, None))[0], self.found["balance"].get(n, ([], None))
        series = [f for f, _ in flows if self.data.tables[f.table].shape == "series"]
        waits = [f.table for f, _ in flows if f not in series and len(stages(self.data.tables[f.table])) > 1 and f.when != stages(self.data.tables[f.table])[0]]
        return ([source] if source else []) + series, waits

    def groupings(self, data, n, y):
        """Every way to share a pattern, from everything together to each one alone, with the group of each column of y."""
        shared = {"everything": np.zeros(y.shape[1], int)}
        for (c, fact), facts in [f for f in data.context(n.table).items() if f[0][0] in n.things]:
            shared[f"each {fact}"] = pd.factorize(y.columns.get_level_values(n.things.index(c)).map(facts))[0]
        for c, members in self.found_groups(data, n, y).items():
            shared[f"each group found in {c}"] = members
        if len(n.things) > 1:
            shared |= {f"each {c}": pd.factorize(y.columns.get_level_values(i))[0] for i, c in enumerate(n.things)}
        shared["each one"] = np.arange(y.shape[1])
        return {name: group for name, group in shared.items() if name in ("everything", "each one") or 0 < group.max() < y.shape[1] - 1}

    def found_groups(self, data, n, y):
        """Things that move alike, whether or not any file says that they belong together. For each kind of thing, the group of each column."""
        known = data.__dict__.setdefault("groups", {})
        if n not in known:
            known[n] = {}
            for i, c in enumerate(n.things):
                total = y.T.groupby(level=i).sum().T
                if (group := alike(total)) is not None:
                    known[n][c] = y.columns.get_level_values(i).map(dict(zip(total.columns, group))).to_numpy()
        return known[n]

    def dates(self, data, n):
        step, past = data.tables[n.table].step, self.history(data, n).index
        day, out = past[-1], []
        while next_date(next_date(day, step), step) - pd.Timedelta(days=1) <= data.today + pd.Timedelta(days=self.ahead):
            day = next_date(day, step)
            out.append(day)
        out = pd.DatetimeIndex(out)
        return out[out.dayofweek.isin(past.dayofweek)] if step < 2 else out         # leave out the days it is always closed

    def from_plan(self, data, n, y, dates):
        """The plan, times the usual ratio of real to planned. A monthly plan is shared out over the days or weeks in it."""
        name = self.found["plan"][n]
        plan = data.wide(name).reindex(columns=y.columns)
        grid, step = plan.index, data.tables[name.table].step
        real = data.wide(n, grid).reindex(columns=y.columns).fillna(0)[ends(pd.Series(grid), step).to_numpy() <= data.today].tail(26 if step < 28 else 12)
        plan = plan * (real.sum() / plan.reindex(real.index).sum().replace(0, np.nan))
        if step <= data.tables[n.table].step:
            answer, beyond = plan.reindex(dates).fillna(0), dates > plan.dropna(how="all").index[-1]
            answer[beyond] = self.shaped(data, n, y, dates, np.zeros(y.shape[1], int))[beyond]      # the plan does not reach this far
            return answer
        within = grid.searchsorted(dates, "right") - 1
        days = ((ends(pd.Series(grid), step) - ends(pd.Series(grid), step).index).dt.days + 1).to_numpy()
        shape = pattern(y.tail(364).sum(axis=1).to_frame(), dates)[1]
        return pd.DataFrame(plan.to_numpy()[within] / days[within, None] * data.tables[n.table].step * shape, dates, y.columns).fillna(0)

    def from_mix(self, data, n, y, dates):
        source, (link, a, b) = self.found["mix"][n]
        x = self.history(data, source, y.index).fillna(0)
        t = data.tables[link]
        pairs = set(zip(t.rows[a], t.rows[b]))
        linked = np.array([[(i, j) in pairs for j in y.columns] for i in x.columns])
        mix = learn_mix(x.to_numpy()[-104:], y.to_numpy()[-104:], linked)
        ahead = self.answer(data, source).reindex(columns=x.columns).fillna(0)
        fix = y.tail(13).sum().to_numpy() / np.maximum((x.tail(13).to_numpy() @ mix).sum(axis=0), 1e-9)
        return pd.DataFrame(ahead.reindex(dates).fillna(0).to_numpy() @ mix * fix, dates, y.columns)

    def could_matter(self, n):
        """What comes back every year, where the level is heading, and whatever moves this number, or its total over some of its things, and is known in advance."""
        found = [(driver, number) for number, drivers in self.found["driver"].items() for _, _, driver in drivers
                 if (number.table, number.column, number.when) == (n.table, n.column, n.when) and set(number.things) <= set(n.things)
                 and self.data.tables[driver.table].kind[driver.column] == "ahead"]
        return [EVERY_YEAR, VOTE, *self.data.named(), *found]

    def shaped(self, data, n, y, dates, group, known=()):
        """The level, with the shape of the week and the year of its group, and the effect of everything else that is known to matter."""
        y, about, step = begun(y), self.memory.get(n, {}), data.tables[n.table].step
        effect = pd.DataFrame(1., y.index.union(dates), y.columns)
        usual = lambda: (y / effect.loc[y.index]).where(effect.loc[y.index] > .2)       # a day it was as good as closed says nothing about other days
        together = lambda y: y.T.groupby(group).sum(min_count=1).T
        for k in known:
            if isinstance(k, Named):
                effect = effect * on_named_days(data.names(k, effect.index), together(usual()), effect.index)[:, group]
            elif isinstance(k, tuple) and k[0].things:
                driver, number = k
                slope = moves(data, driver, number, sure=False)[1]          # learned again, from this data only
                effect = effect * moved_by(data, n, replace(driver, things=number.things), slope, effect)
            elif isinstance(k, tuple):
                effect = effect * self.moves_groups(data, k[0], together(usual()), effect)[:, group]
        past, future = pattern(together(usual()), dates, about.get("year"))
        past, future = past[:, group], future[:, group]
        if EVERY_YEAR in known:
            clean = usual()
            back = comes_back(clean.fillna(clean.rolling(29, center=True, min_periods=1).mean()), dates, about.get("spells", ()), about.get("told", ()))
            past, future = (shape * size[:, None] for shape, size in zip((past, future), back))
        return pd.DataFrame(level_ahead(y, past * effect.loc[y.index].to_numpy(), dates, step, VOTE in known) * future, dates, y.columns) * effect.loc[dates]

    def moves_groups(self, data, driver, total, effect):
        """The effect of something that is the same for all things, but may move one group more than another."""
        x = data.wide(driver, effect.index, average=True).iloc[:, 0]
        size = slopes(x, total / np.clip(pattern(total, total.index[-1:])[0], .05, None))
        return (1 + np.outer((x - x[total.index].mean()).fillna(0), size)).clip(.1)

    def from_balance(self, data, n, y, dates):
        flows, (_, opening) = self.found["balance"][n]
        change = pd.DataFrame(0., dates, y.columns)
        for flow, size in flows:
            t = data.tables[flow.table]
            if t.shape == "series":
                x = self.answer(data, flow)
                x = x.groupby(dates[np.clip(dates.searchsorted(x.index, "right") - 1, 0, None)]).sum()      # days into weeks, if need be
            elif len(stages(t)) > 1 and flow.when != stages(t)[0]:
                x = self.on_the_way(data, flow, y, dates)
            else:
                x = self.usual_events(data, flow, y, dates)
            change += size * x.reindex(index=dates, columns=y.columns).fillna(0)
        if opening:                                             # a level read at the start of each step already lags by one
            latest = sum(size * data.wide(flow, y.index).reindex(columns=y.columns).fillna(0).iloc[-1] for flow, size in flows)
            change = change.shift().fillna(latest)
        level, floor, levels = y.iloc[-1].to_numpy(float), 0 if (y.to_numpy() >= 0).all() else -np.inf, []
        for step in change.to_numpy():                          # what never went below nothing stays at nothing until more comes in
            level = np.maximum(level + step, floor)
            levels.append(level)
        return pd.DataFrame(levels, dates, y.columns)

    def usual_events(self, data, flow, y, dates):
        x = data.wide(flow, y.index).reindex(columns=y.columns).fillna(0)
        past, future = pattern(x.sum(axis=1).to_frame(), dates)
        return pd.DataFrame(recent(x / past.clip(.05), data.tables[flow.table].step or 7).to_numpy() * future, dates, y.columns)

    def on_the_way(self, data, flow, y, dates):
        """What has started and is expected to end in each step, plus the usual amount from what has not started yet."""
        t = data.tables[flow.table]
        tool, tools, *_ = self.wait(flow.table)
        days = np.maximum(tools[tool](with_context(data, flow.table)[0], data.today), 1)
        open_ = ~np.isnan(days) & t.rows[stages(t)[-1]].isna().to_numpy()
        rows = t.rows[open_].assign(**{flow.when: data.today + pd.to_timedelta(np.round(days[open_]), unit="D")})
        known = replace(t, rows=rows)
        past = object.__new__(Data)
        past.tables, past.family = {flow.table: known}, data.family
        x = past.wide(flow, dates).reindex(columns=y.columns).fillna(0) if len(rows) else pd.DataFrame(0., dates, y.columns)
        took = (t.rows[flow.when] - t.rows[stages(t)[0]]).dt.days.dropna().tail(2000)
        share = np.array([(took <= (d - data.today).days).mean() for d in dates])
        return x + self.usual_events(data, flow, y, dates) * share[:, None]

    def wait(self, name):
        if name not in self.picks:
            self.picks[name] = how_long(self.data, name, self.memory.get(name, {}).get("method"), self.look)
        return self.picks[name]

    def answer(self, data, n):
        tool = self.pick(n)
        return self.tools(data, n, self.dates(data, n), self.known.get(n, ()))[tool]()

    def pick(self, n):
        """The tool that has the job for this number. The first time, it is chosen by `decide`, and everything that has to be tried is tried here, one by one."""
        if n not in self.picks:
            self.picks[n], steps, marks = "recent average", decide(self.before(n)), None        # until the review is done, so that two numbers never wait for each other
            while True:
                try:
                    marks = [self.review(n, *ask) for ask in steps.send(marks)]
                except StopIteration as end:
                    self.settle(n, end.value)
                    break
        return self.picks[n]

    def settle(self, n, decision):
        """Takes over what was decided for a number: the tool, what it takes into account, and how every tool did."""
        self.picks[n], self.known[n], marks = decision
        if marks is not None:
            self.promised[n], self.marks[n] = promise(marks) if marks else np.nan, marks

    def before(self, n):
        """All that has to be known before a tool can be chosen: the simple tools, what could matter besides, and which tool has the job now."""
        locked, could = self.memory.get(n, {}).get("method"), self.could_matter(n)
        needs = taken_into_account(locked or "", could)
        if locked not in self.tools(self.data, n, self.dates(self.data, n), needs):
            locked = None                                       # something it was based on is gone, or it may not be used any more
        return dict(simple=list(self.tools(self.data, n, self.dates(self.data, n))), could=could, locked=locked, needs=needs, look=self.look)

    def earlier_days(self, n):
        """This day a year ago and three later days, or as many of them as the history allows. Returns each day with everything after it hidden.

        What only happens in August can only be tested in August. That is what the first day is for.
        """
        dates = self.data.wide(n).dropna(how="all").index
        last = self.data.today - self.ahead * pd.Timedelta(days=1)
        backs = [k * self.ahead for k in (3, 2, 1)] if (dates <= last - pd.Timedelta(days=2 * self.ahead)).sum() >= 8 else [5 * self.ahead // 3, 4 * self.ahead // 3, self.ahead]
        for back in [364] * (self.ahead < 364) + backs:
            day = self.data.today - pd.Timedelta(days=back)
            if (dates <= day).sum() < 8 or back == 364 and (day - dates[0]).days < 350:
                continue                                        # too little history to go back this far
            if day not in self.past:
                self.past[day] = as_at(self.data, day)
            yield self.past[day]

    def review(self, n, known=(), only=None):
        """The marks of every tool, on each of the earlier days. With something `known`, only of this one pattern."""
        usable = [tool for tool in self.tools(self.data, n, self.dates(self.data, n), known) if not known or tool.split(", with ")[0] == only]
        return fair({tool: self.try_out(n, tool, known) for tool in usable})

    def try_out(self, n, tool, known=()):
        """The marks of one tool on each of the earlier days."""
        tried = [(past, self.tools(past, n, self.dates(past, n), known).get(tool)) for past in self.earlier_days(n)]
        return [self.mark(self.data, n, ask()) for _, ask in tried if ask]

    def views(self, n, columns):
        """The groups that these columns belong to: everything together, and each grouping that a file knows of. None if no file says that they belong together."""
        if n not in self.seen_as:
            y = self.data.wide(n)
            known = {k: g for k, g in self.groupings(self.data, n, y).items() if k != "each one" and "found" not in k and g.max() < 200}
            self.seen_as[n] = pd.DataFrame(known if len(known) > 1 else {}, index=y.columns)
        return [g.to_numpy() for _, g in self.seen_as[n].reindex(columns).fillna(0).astype(int).items()]

    def misses(self, data, n, forecast, group):
        """The share missed for each group, in its total and for its things one by one. The same as `mark` says for one group, but for all of them at once."""
        real, level, step = data.wide(n).reindex(index=forecast.index, columns=forecast.columns), data.tables[n.table].kind[n.column] == "level", data.tables[n.table].step
        held = self.held_back(data, n, forecast)
        if held is not None:
            forecast, real = forecast.mask(held), real.mask(held)
        size, group = max(round(MONTH / step), 1), np.unique(np.asarray(group, dtype=object).astype(str), return_inverse=True)[1]
        if level:
            forecast, real = forecast[:size], real[:size]

        def parts(forecast, real):
            """For each column, how much it was off, and how much there was."""
            big = np.nansum(np.abs(real), axis=0)
            if not level and step < MONTH:
                blocks = np.arange(len(forecast)) // size
                forecast, real = forecast.groupby(blocks).sum(), real.fillna(0).groupby(blocks).sum()
            return np.nansum(np.abs((forecast - real).to_numpy()), axis=0), big

        off, big = parts(*(x.T.groupby(group).sum(min_count=1).T for x in (forecast, real)))
        each, large = parts(forecast, real)
        add_up = lambda x: np.bincount(group, x)
        fair = np.minimum(np.maximum(MOST, 5 / np.bincount(group))[group] * add_up(large)[group] / np.maximum(large, 1e-9), 1)
        return np.where(big > 0, off / np.maximum(big, 1e-9), 0), add_up(fair * each) / np.maximum(add_up(fair * large), 1e-9)

    def held_back(self, data, n, forecast):
        """Where fewer went out than usual because nothing was left, for the dates and things of a forecast. That does not show what was wanted, so no forecast is marked on it. None if that never happens."""
        known = data.__dict__.setdefault("held back", {})
        if n not in known:
            y = data.wide(n)
            y = (y[y.notna().any(axis=1)] if data.tables[n.table].shape == "series" else y).fillna(0)
            empty = self.nothing_left(data, n, y) if data.tables[n.table].kind.get(n.column) != "level" else None
            known[n] = None if empty is None else empty & (y < self.history(data, n))
        return None if known[n] is None else known[n].reindex(index=forecast.index, columns=forecast.columns, fill_value=False)

    def mark(self, data, n, forecast, group=None):
        """The share missed, the share too high or too low overall, the share missed for the typical thing, and in the totals of its groups.

        Each thing is marked over blocks of four weeks if it is an amount, and step by step over four weeks if it is a level.
        The totals are marked step by step. A few giants may not decide for everyone, so no thing counts for more than `MOST`.
        With `group`, only the total of each group has to be right.
        """
        real, held = data.wide(n).reindex(index=forecast.index, columns=forecast.columns), self.held_back(data, n, forecast)
        if held is not None:
            forecast, real = forecast.mask(held), real.mask(held)
        if group is not None:
            forecast, real = (x.T.groupby(group).sum(min_count=1).T for x in (forecast, real))
        step, size = data.tables[n.table].step, max(round(MONTH / data.tables[n.table].step), 1)
        if data.tables[n.table].kind[n.column] == "level":
            forecast, real = forecast[:size], real[:size]
        big = np.nansum(np.abs(real), axis=0)
        fair = np.minimum(max(MOST, 5 / len(big)) * big.sum() / np.maximum(big, 1e-9), 1)
        forecast, real = forecast * fair, real * fair
        all_ = max(np.nansum(np.abs(real)), 1e-9)
        wrong = np.nan_to_num((forecast.where(real.notna()) - real).to_numpy())
        views = self.views(n, forecast.columns) if group is None else []
        totals = [np.mean([np.abs(wrong @ np.eye(v.max() + 1)[v]).sum() for v in views]) / all_] if views else []
        if data.tables[n.table].kind[n.column] != "level" and step < MONTH:
            blocks = np.arange(len(forecast)) // size
            forecast, real = forecast.groupby(blocks).sum(), real.fillna(0).groupby(blocks).sum()
        off, both = (forecast - real).to_numpy(), (forecast.abs() + real.abs()).sum().to_numpy()
        typical = (np.nansum(np.abs(off), axis=0)[both > 0] / both[both > 0]).mean() if (both > 0).any() else 0.      # between 0 and 1, so that tiny things cannot run away with it
        return np.nansum(np.abs(off)) / all_, np.nansum(off) / all_, 2 * typical, *totals
