"""Two questions, asked of everything: what comes next, and how long will it take?

Every answer is reviewed in the same way. Go back to an earlier day, hide everything after it,
let each tool answer, and compare with what really happened. A tool is marked on how far off it was, for all units
together, for the typical thing, and for the total of each group, and on whether it always leaned the same way.
The simplest tool keeps the job unless another one clearly does better.
"""
from dataclasses import replace

import numpy as np
import pandas as pd

import ready_made
import sharing
import totalling
from carrying import carry_on
from connecting import Data, Named, a_slice, learn_mix, moves
from reading import AHEAD, Grid, ends, next_date, stages
from sums import in_tree

MONTH = 28                                      # days
CLEARLY = .98                                   # a tool must score at least 2% better than a simpler one
PROVEN = .997                                   # for something that is already known to matter, any real gain will do
MUCH = .9                                       # and at least 10% better than the one that already has the job
EVERY_YEAR = "what comes back every year"
YEAR_AGO = "what came a year ago"               # for when there is too little to see a year twice
VOTE = "a vote on where it is heading"
TOGETHER = "what all of them teach"             # one model that learns from all things at once, see sharing.py
READY = "what a ready-made model says"           # one that others have trained on very many series, see ready_made.py
TOLD = "a ready-made model that knows what is coming"     # the same one, with what is known in advance
MODELS = TOGETHER, READY, TOLD                   # each of them answers for all things at once, and can be averaged with any other
TOTALS = "what the totals say"                  # a model for the totals of the groups. The things are put right so that they add up to it, see totalling.py
HALFWAY = "half of the way to what the total says"  # the total of everything gets a forecast of its own. This is the average of from the top down and one by one
DOWN = "all of the way to what the total says"   # from the top down
ABOUT = 1.03                                    # an average of two ways is seldom far off, so it gets the job unless it did this much worse
LEFT = .05                                      # it only gets a turn if the best of the others misses by more than this. Half of it for the ready-made ones
FEW_THINGS = 100                                # with so few, a ready-made one answers in a second or two, so it always gets a turn
SURE = .01                                      # and this one only if the totals of the groups are off by more than this
IN_ADVANCE = "what is known in advance"         # such as promotions and holidays
ALWAYS = ("recent average", "stays as it is", "pattern of everything", "pattern of each one")       # these fit any number
STEPS = 240                                     # how far back the vote looks
CLOSED = .2                                     # a day on which everything together does less than this, next to usual, is as good as closed
NOTHING = .02                                   # a level has run out below 2% of its average
MOST = .01                                      # the largest share of the marks for one thing, or five times the average if there are few
EARLIER = range(1, 11)                          # months back to try the ways to tell how long something takes
CROWD = 1000                                    # things that are held against each other, one by one, to see which ones are alike
FEW = 4                                         # with fewer things the total says little that they do not
QUICK = 1000                                    # things to look at for a quick look, if there are at least twice as many
CLOSE = 1.03                                    # what is no more than 3% worse than the best in a quick look, is worth a detailed one


def events_at(t, day):
    """What was known at the end of an earlier day about things that start and end."""
    kept = np.flatnonzero((t.rows[stages(t)[0]] <= day).to_numpy())
    rows = t.rows.iloc[kept]
    out = replace(t, rows=rows.assign(**{c: rows[c].where(rows[c] <= day) for c in t.columns("when")}))
    out.later = t, kept
    return out


def as_at(data, day):
    """The data as it would have looked at the end of an earlier day. A plan is known no further ahead than it is today."""
    tables = []
    for t in data.tables.values():
        if isinstance(t, Grid):
            tables.append(t.until(day, day + (t.dates[-1] - data.today)) if len(t.dates) else t)          # on an early day there may be nothing in it yet
            continue
        rows, when = t.rows, t.columns("when")
        if t.shape == "series":
            done = rows[when[0]].map(ends(rows[when[0]], t.step)) <= day
            real = t.columns("amount", "level")
            rows = rows[done] if not t.columns("ahead") else rows.assign(**{c: rows[c].where(done) for c in real})
            rows = rows[rows[when[0]] <= day + (t.rows[when[0]].max() - data.today)] if t.columns("ahead") else rows
        tables.append(events_at(t, day) if t.shape == "events" else replace(t, rows=rows))
    past = object.__new__(Data)
    past.tables, past.today, past.family = {t.name: t for t in tables}, day, data.family
    return past


# How long will it take?

class Lasted:
    """How long things took, for each group apart: sorted, so that the middle one of those that took longer than a number of days is quickly found."""

    def __init__(self, days, group, many):
        order = np.lexsort((days, group))
        self.days, group = days[order], group[order]
        self.many = np.bincount(group, minlength=many)
        self.first, self.size = np.cumsum(self.many) - self.many, 1. + 2 * np.abs(days).max(initial=0)
        self.key = group * self.size + self.days                # goes up all the way, through one group after the other
        middle = lambda k: self.days[np.minimum(self.first + k, max(len(self.days) - 1, 0))] if len(self.days) else np.zeros(many)
        self.median = (middle(np.maximum(self.many - 1, 0) // 2) + middle(self.many // 2)) / 2

    def left_to_run(self, group, so_far):
        """The middle one of those in the same group that lasted longer than this one already has."""
        first, many = self.first[group], self.many[group]
        longer = np.searchsorted(self.key, group * self.size + np.clip(so_far, -self.size / 2, self.size / 2), "right") - first
        at = first + np.minimum((longer + many) // 2, many - 1)
        return np.where(longer < many, self.days[np.minimum(at, len(self.days) - 1)], so_far + 1)


def groups(t, by):
    """The number of the group of each row, and how many groups there are. Rows that do not say it are a group too."""
    if not by:
        return np.zeros(len(t.rows), int), 1
    if hasattr(t, "later") and all(c in t.later[0].rows for c in by):
        group, many = groups(t.later[0], by)
        return group[t.later[1]], many
    known = t.__dict__.setdefault("groups", {})
    if tuple(by) not in known:
        group = np.zeros(len(t.rows), int)
        for code in (pd.factorize(t.rows[c])[0] for c in by):
            group = pd.factorize(group * (code.max(initial=0) + 2) + code + 1)[0]
        known[tuple(by)] = group, group.max(initial=0) + 1
    return known[tuple(by)]


def with_context(data, name):
    """An event table, with what other files say about its things as extra columns. Returns the names of all its groupings."""
    t, extra = data.tables[name], {f"{fact} of {c}": t_.map(facts) for (c, fact), facts in data.context(name).items() for t_ in [data.tables[name].rows[c]]}
    return replace(t, rows=t.rows.assign(**extra), kind=t.kind | {c: "context" for c in extra}), t.columns("thing") + list(extra)


def days_from(t, dates, day):
    """The days from this day to each date in these columns. Below zero is in the past."""
    known = t.__dict__.setdefault("days from", {})              # every way to answer starts with this
    for c in dates:
        if (c, day) not in known:
            x = t.rows[c].to_numpy(dtype="datetime64[D]")
            known[c, day] = np.where(np.isnat(x), np.nan, (x - np.datetime64(day, "D")).astype(float))
    return [known[c, day] for c in dates]


def expected_end(t, day, dates, by, recent=182):
    """When will each unfinished row reach the last of these dates? `dates` holds the stages to go through. In a group where nothing has finished yet, things take as long as anywhere."""
    x = days_from(t, dates, day)
    group, many = groups(t, by)
    open_ = np.flatnonzero(np.isnan(x[-1]) | np.any([np.isnan(b) for b in x], axis=0))
    mine, at, moving = group[open_], x[0][open_].copy(), np.zeros(len(open_), bool)          # `moving` is past its latest known stage: from here on it is all guesswork
    for a, b in zip(x[:-1], x[1:]):
        done = ~np.isnan(b) & ~np.isnan(a)
        if not done.any():
            return np.full(len(x[0]), np.nan)
        late = done & (b > -recent)
        few = np.bincount(group[late], minlength=many) < 10     # then older ones count as well
        use = late | done & few[group]
        lasted, here = Lasted((b - a)[use], group[use], many), mine
        if (lasted.many == 0).any():                            # and otherwise everything does
            everything = Lasted((b - a)[done], np.zeros(done.sum(), int), 1)
            none = lasted.many[mine] == 0
        else:
            none = np.zeros(len(open_), bool)
        guess, b = np.empty(len(open_)), b[open_]
        for which, past, g in ((~none, lasted, here), (none, everything if none.any() else None, np.zeros(len(open_), int))):
            if which.any():
                guess[which] = np.where(np.isnan(b[which]) & ~moving[which], at[which] + past.left_to_run(g[which], -at[which]), at[which] + past.median[g[which]])
        moving |= np.isnan(b)
        at = np.where(np.isnan(b), guess, b)
    answer = np.full(len(x[0]), np.nan)
    answer[open_] = np.where(moving, at, np.nan)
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


def tried_on(now, tools, day):
    """How far off each tool was on an earlier day. Nothing if too few had finished by then to learn from."""
    t = events_at(now, day)
    if t.rows[stages(now)[-1]].notna().sum() < 20:
        return {}
    off = {tool: late_by(now, t, day, ask(t, day)) for tool, ask in tools.items()}
    return {tool: (np.abs(x).mean(), x.mean()) for tool, x in off.items() if len(x)}


def how_long(data, name, locked=None, look=True, tried=None):
    """Try every tool on ten earlier days, and keep the simplest good one, or the one that already had the job.

    Returns its name, all the tools, the table they work on, and how many days off it expects to be. `tried` holds what
    `tried_on` says for each of those days, if that has been worked out already.
    """
    now, groupings = with_context(data, name)
    tools, marks = how_long_tools(now, groupings), {}
    if locked in tools and not look:
        return locked, tools, now, np.nan
    for day in tried or (tried_on(now, tools, data.today - pd.Timedelta(days=MONTH * back)) for back in EARLIER):
        for tool, mark in day.items():
            marks.setdefault(tool, []).append(mark)
    return pick(marks, locked) or locked or next(iter(tools)), tools, now, promise(marks) if marks else 0.


def spread_as(forecast, real, promised, came, blocks):
    """The forecast, with the total of each block put right. What is still wrong then is only on which day or in which week it comes."""
    even, promised = 1 / np.bincount(blocks)[blocks, None], promised.to_numpy()[blocks]
    return np.where(promised > 0, forecast.to_numpy() / np.where(promised > 0, promised, 1), even) * came.to_numpy()[blocks]


def score(marks):
    """How far off, plus how far it leans the same way time after time. Misses that cancel out only count once. Lower is better.

    If there are other marks, each of them counts just as much: a tenth better on one is worth a tenth on any other.
    """
    miss, lean, *others = np.transpose(marks)
    parts = [miss.mean() + abs(lean.mean()), *(m.mean() for m in others)]
    return float(np.exp(np.mean(np.log(np.maximum(parts, 1e-9)))))


def better(new, old, by=CLEARLY):
    return score(new) < by * score(old)


def mostly(new, old):
    """Better on at least half of the days? One day on which the other went badly wrong says little."""
    return np.mean([a[0] <= b[0] for a, b in zip(new, old)]) >= .5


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


def a_year_ago(y, dates):
    """The shape of the week, times how large each column of y was a year earlier, for y itself and for the dates to come. Before there was a year to look back on, it is flat."""
    step, week = days_apart(y), shape_of_week(y)
    flat = (y / week[y.index.dayofweek].clip(.05)).rolling(max(round(7 / step), 1), center=True, min_periods=1).mean()
    back = lambda d, years: d - pd.DateOffset(years=years) if step >= 28 else d - pd.Timedelta(days=364 * years)
    was = [flat.reindex(pd.DatetimeIndex([back(d, max(-(-(d - y.index[-1]).days // 364), 1)) for d in days]), method="nearest", tolerance=pd.Timedelta(days=max(step / 2, 3))).to_numpy() for days in (y.index, dates)]
    first = flat.iloc[:max(round(56 / step), 1)].mean().to_numpy()
    size = np.maximum(np.nan_to_num(np.nanmean(flat.to_numpy(), axis=0)), 1e-9)
    lately = y.index > y.index[-1] - pd.Timedelta(days=2 * MONTH)
    grown = np.nan_to_num(flat[lately].mean().to_numpy() / np.nanmean(np.where(np.isnan(was[0][lately]), 0, was[0][lately]), axis=0).clip(1e-9))
    alike = (grown > .5) & (grown < 2)                          # twice as large as a year ago is a thing that had just begun, or is ending. That says nothing about the time of year
    return tuple(np.where(alike, np.clip(np.where(np.isnan(x), first, x) / size, .2, 5), 1) * week[d.dayofweek] for x, d in zip(was, (y.index, dates)))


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

    More groups are only made for as long as each column is described clearly better by the rest of its own group than before. With very many
    columns, the biggest ones make the groups, and each of the others joins the group that it looks most like.
    """
    size, things = max(round(MONTH / max(days_apart(y), 1)), 1), y.shape[1]
    if things < 4 or len(y) < 8 * size:
        return None
    months = y.iloc[len(y) % size:].groupby(np.arange(len(y) - len(y) % size) // size).sum()
    curve = np.sqrt((months / months.mean().replace(0, np.nan)).fillna(1).clip(lower=0)).to_numpy().T
    if things > CROWD:
        big = np.sort(np.argsort(-months.sum().to_numpy(), kind="stable")[:CROWD])
        found = in_groups(curve[big], most)
        if found is None:
            return None
        middle = np.array([curve[big][found == g].mean(axis=0) for g in range(found.max() + 1)])
        even = lambda x: (x - x.mean(axis=1, keepdims=True)) / np.maximum(x.std(axis=1, keepdims=True), 1e-9)
        group = (even(curve) @ even(middle).T).argmax(axis=1)
        group[big] = found
        return pd.factorize(group)[0]
    return in_groups(curve, most)


def in_groups(curve, most):
    """The group of each row, for rows that rise and fall together. None if one group for all does as well."""
    things, same = len(curve), np.nan_to_num(np.corrcoef(curve))
    np.fill_diagonal(same, 1)
    tree, best, group = in_tree(1 - same, most), np.inf, None
    for k in range(1, min(most, things - 1) + 1):
        g = tree[k]
        others = (g[:, None] == g) & ~np.eye(things, dtype=bool)
        others[~others.any(axis=1)] = ~np.eye(things, dtype=bool)[~others.any(axis=1)]      # one on its own has only everyone else to go by
        off = ((curve - others / others.sum(axis=1, keepdims=True) @ curve) ** 2).sum(axis=1)
        off = (off / np.maximum(((curve - curve.mean(axis=1, keepdims=True)) ** 2).sum(axis=1), 1e-9)).mean()
        if off < .95 * best:
            best, group = off, pd.factorize(g)[0]               # numbered in the order in which they come, as the last digit of a sum may change the order in the tree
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
    return y.where(~empty | ~(usual > y), usual).copy()             # a copy, because the median leaves every column in a block of its own, and that slows down everything after it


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
    x = lined_up(data, n, driver, y)
    return (1 + slope * (x - x.mean())).clip(.1).set_axis(y.columns, axis=1).fillna(1)


def adds(x, y):
    """The effect of an outside influence that each thing has a number of its own for, such as a price or a promotion, as a factor for each date and column of x.

    `y` has the shape of the week and the year taken out. Every thing compares its own days with the days around them. How much 1 more of x does
    is learned from all things together, and a thing only goes its own way as far as that is clearly more than luck.
    """
    names, around, x, y = (x.index, x.columns), max(round(MONTH / max(days_apart(y), 1)) | 1, 5), x.to_numpy(float), y.to_numpy(float)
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


def surroundings(z, around):
    """The sum of the steps around each step."""
    total, half, last = np.concatenate([np.zeros((1, z.shape[1])), np.cumsum(z, axis=0)]), around // 2, len(z)
    at = np.arange(last)
    return total[np.minimum(at + half + 1, last)] - total[np.maximum(at - half, 0)]


def closed(x, y):
    """The value of x that says that nothing can happen on that day, such as 0 for a shop that is not open. None if x is not a yes or no, or does not say that."""
    x, was = x.to_numpy(float), y.to_numpy(float)
    past = x[:len(was)]
    for value in np.nanmin(x), np.nanmax(x):
        on, off = was[past == value], was[(past != value) & ~np.isnan(past)]
        if np.sum(~np.isnan(on)) >= 10 and np.nansum(off) > 0 and np.nanmean(on) < NOTHING * np.nanmean(off):
            return value
    return None


def lined_up(data, n, driver, y):
    """An outside influence, such as a promotion, for each date and thing in y."""
    x, names = on_dates(data, n, driver, y)
    return x.reindex(columns=names) if names is not None else x.iloc[:, [0] * y.shape[1]]


def on_dates(data, n, driver, y):
    """An outside influence for each date in y, and the name that each thing in y has there, or None if it is the same for all things."""
    x = data.wide(replace(driver, things=tuple(data.tables[driver.table].columns("thing"))), y.index, average=True)
    if (days := round(data.tables[driver.table].step / max((y.index[-1] - y.index[0]).days / max(len(y) - 1, 1), 1))) > 1:
        x = x.ffill(limit=days - 1)                         # a number for a whole week holds on each day of it
    names = [y.columns.get_level_values(n.things.index(c)) for c in driver.things]
    return x, (names[0] if len(names) == 1 else pd.MultiIndex.from_arrays(names)) if names else None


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
    return [base.split(", for each ")[0], *dict.fromkeys(e if e in (EVERY_YEAR, YEAR_AGO, VOTE, *MODELS, TOTALS, HALFWAY, DOWN) else IN_ADVANCE for e in extra)]


def recent(y, step):
    return y.tail(max(round(56 / step), 3)).mean()


def added_up(y, group):
    """The total of each group of columns, or nothing where none of them has a number. A group is a number from 0."""
    x, out = y.to_numpy(float), np.full((len(y), group.max() + 1), np.nan)
    if len(group) == out.shape[1] and (group == np.arange(len(group))).all():
        return pd.DataFrame(x, y.index)
    order = np.argsort(group, kind="stable")
    starts = np.flatnonzero(np.diff(group[order], prepend=-1))
    total, some = (np.add.reduceat(z[:, order], starts, axis=1) for z in (np.nan_to_num(x), ~np.isnan(x)))
    out[:, group[order][starts]] = np.where(some > 0, total, np.nan)
    return pd.DataFrame(out, y.index)


def begun(y):
    """Nothing counts before the first number that is not zero."""
    return y.where(((y != 0) & y.notna()).cumsum() > 0)


def level_ahead(y, shape, dates, step, vote):
    """The level in each step to come: the recent average, or a vote between simple ways to go on. `shape` is the pattern y had."""
    shape = pd.DataFrame(np.where(np.isnan(y.to_numpy()), np.nan, np.clip(shape, .05, None)), y.index, y.columns)
    if not vote:
        return (recent(y, step) / recent(shape, step)).fillna(0).to_numpy()[None]
    weeks = 7 if step < 2 else 1                                    # weekly numbers, if there is one for every day
    ago = (y.index[-1] - y.index).days.to_numpy() // 7 if weeks == 7 else np.arange(len(y))[::-1]
    ahead = ((dates - y.index[-1]).days.to_numpy() - 1) // 7 if weeks == 7 else np.arange(len(dates))
    old = len(ago) - (ago < STEPS).sum()
    each = old + np.flatnonzero(np.diff(ago[old:], prepend=-1))     # where each week starts
    came, usual = (np.add.reduceat(np.nan_to_num(x.to_numpy(float)), each, axis=0) for x in (y, shape))
    return carry_on(np.where(usual > 0, came / np.where(usual > 0, usual, 1), np.nan), ahead.max() + 1, max(round(56 / step / weeks), 3))[ahead]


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
    """How a tool is chosen for a number. With many things, first a quick look: every tool is tried on a small part of them. Then a detailed one: only
    the tools that came out close to the best are tried on everything.

    `n` holds what `Forecaster.before` knows. This is a plan and not a calculation: it yields what it wants to see tried, as a list of (tool, what
    it takes into account, whether a quick look will do), and gets the marks of each. So the tries can be done one by one, or by many brains at the
    same time. Returns the tool, what it takes into account, and all marks.
    """
    locked, needs = n["locked"], n["needs"]
    if not n["simple"]:
        return None, (), None                                   # nothing may be used for it, so it is not forecast
    if locked and not n["look"]:
        return locked, needs, None
    best, known, marks = yield from search(n)
    if n["quick"] and marks:
        takes = {tool: taken_into_account(tool, n["could"]) for tool in worth_a_look(marks, best)} | {best: known}
        first = {m: () for m in MODELS if any(m in (tool.split(", with ")[0], *k) for tool, k in takes.items())}        # these take long, so that is done once, and the others use it
        rest, marks = {tool: k for tool, k in takes.items() if tool not in first}, {}
        for some in filter(None, (first, rest)):
            marks |= dict(zip(some, (yield [(tool, k, False) for tool, k in some.items()])))
        marks, takes = fair(marks), first | takes
        ahead = min(marks, key=lambda tool: score(marks[tool]), default=best)
        simpler = ahead.count(", with ") < best.count(", with ")
        best = ahead if best not in marks or simpler or better(marks[ahead], marks[best]) else best
        known = takes[best]
    if TOTALS in n["could"] and marks and best.startswith("pattern of ") and np.mean(marks[best], axis=0)[3] > SURE:          # the last word, so that it is about everything that was taken into account. A part of the things says little about a total
        tool, takes = f"{best}, with {TOTALS}", (*known, TOTALS)
        if marks[best] and (m := (yield [(tool, takes, False)])[0]):
            marks[tool] = m
            if better(m, marks[best]):
                best, known = tool, takes
    if HALFWAY in n["could"] and marks:
        halfway, down = tries = [(f"{best}, with {k}", (*known, k), False) for k in (HALFWAY, DOWN)]
        marks |= fair({tool: m for (tool, *_), m in zip(tries, (yield tries)) if m and len(m) == len(marks[best])})
        by_a_model = any(m in (best.split(", with ")[0], *known) for m in MODELS)              # those know enough about the total
        for (tool, takes, _), by in ((halfway, CLEARLY if by_a_model else ABOUT), (down, MUCH)):
            if tool in marks and better(marks[tool], marks[best], by):
                best, known = tool, takes
    if locked and locked != best and marks:
        if locked not in marks:
            marks |= fair({locked: (yield [(locked, needs, False)])[0]})
        if locked in marks and pick({best: marks[best], locked: marks[locked]}, locked) == locked:
            best, known = locked, needs
    return best, known, marks


def worth_a_look(marks, best, most=3):
    """After a quick look: the tools that deserve a detailed one. The best few, and the ones that did best for the things one by one, and for the totals of groups. A part of the things says less about those."""
    different = {best: marks[best]}                             # one more thing to take into account that changed nothing makes no other tool
    for tool, m in marks.items():
        if tool != best and not any(np.allclose(m, other) for other in different.values()):
            different[tool] = m
    close = sorted((tool for tool, m in different.items() if score(m) <= CLOSE * score(marks[best])), key=lambda tool: score(marks[tool]))[:most]
    different = {tool: m for tool, m in different.items() if all(m in best for m in MODELS if m in tool)}          # these take long, so one only gets a detailed look if it did best in the quick one
    close = [tool for tool in close if tool in different]
    parts = {tool: np.mean(m, axis=0) for tool, m in different.items()}
    leaders = [min(parts, key=lambda tool: parts[tool][k] + (abs(parts[tool][1]) if k == 0 else 0)) for k in range(len(parts[best])) if k != 1]
    return [tool for tool in marks if tool in {best, *close, *leaders}]


def search(n):
    """Starts with the simple tools. Then takes one more thing into account at a time, for as long as that clearly helps."""
    could, quick, known, going = [k for k in n["could"] if k not in (*MODELS, TOTALS, HALFWAY, DOWN)], n["quick"], (), True
    simple = [tool for tool in n["simple"] if tool not in MODELS] or n["simple"]
    marks = fair(dict(zip(simple, (yield [(tool, (), quick) for tool in simple]))))
    best = pick({tool: m[-3:] for tool, m in marks.items()}) or simple[0]
    if not marks and READY in n["could"]:                     # with too little history to try anything, one that has seen thousands of others is the best guess
        return READY, (), marks
    could, shape = could if marks else [], pick({tool: m for tool, m in marks.items() if tool.startswith("pattern of ")})
    named = lambda shape, known: ", with ".join([shape, *map(label, known)])
    while going and shape:
        going, trials, more = False, {}, [k for k in could if k not in known]
        for one_more, m in zip(more, (yield [(named(shape, (*known, k)), (*known, k), quick) for k in more])):
            if m:
                tool = named(shape, (*known, one_more))
                marks[tool] = m
                if better(m, marks[best], CLEARLY if isinstance(one_more, str) else PROVEN):
                    trials[tool] = one_more
        if trials:                                              # take the one that helps most, and see what else still helps after that
            best = min(trials, key=lambda tool: score(marks[tool]))
            going, known = True, (*known, trials[best])
    if known:                                                   # shapes that were almost as good get another chance with all of this
        close = [tool for tool, m in marks.items() if tool.startswith("pattern of ") and ", with " not in tool and tool != shape and score(m) < score(marks[shape]) / CLEARLY ** 2]
        tried = {named(other, known): m for other, m in zip(close, (yield [(named(other, known), known, quick) for other in close])) if m}
        marks |= tried
        best = min((best, *tried), key=lambda tool: score(marks[tool]))
    left = max(np.mean(marks[best], axis=0)[[0, -1]]) if marks else 0
    models = [k for k in n["could"] if k in MODELS and left > (LEFT if k == TOGETHER else 0 if n["few"] else LEFT / 2)]
    if models and best not in MODELS:                           # they take long, so they come last, and only if there is much left to win
        alone = {}
        for k in models:                                        # one after the other, because each takes a lot of memory
            m, = yield [(k, (), quick)]
            alone |= {k: m} if m else {}
        if READY in alone and TOLD in alone:                    # only the better one of these two goes on
            del alone[TOLD if score(alone[READY]) <= score(alone[TOLD]) else READY]
        shape, own = best.split(", with ")[0], known
        ways = {tool: () for tool in alone}
        for some in [[k] for k in alone] + [list(alone)] * (len(alone) > 1):
            ways |= {named(some[0], some[1:]): tuple(some[1:])} if len(some) > 1 else {}
            ways |= {named(shape, (*own, *some)): (*own, *some)} if best.startswith("pattern of ") else {}
        rest = [tool for tool in ways if tool not in alone]
        tried = alone | {tool: m for tool, m in zip(rest, (yield [(tool, ways[tool], quick) for tool in rest])) if m}
        marks |= tried
        ahead = min(tried, key=lambda tool: score(tried[tool]), default=None)
        if ahead and better(tried[ahead], marks[best]) and mostly(tried[ahead], marks[best]):
            best, known = ahead, ways[ahead]
    return best, known, marks


class Forecaster:
    """Answers "what comes next?" for any number, using its own past, anything it is connected to, and what is remembered about it."""

    def __init__(self, data, found, memory=None, look=True, ahead=AHEAD, allowed=None, quick=None, each_step=False):
        """`memory` holds what is remembered about each number. Unless told to `look`, a tool that already has the job is not reviewed again.

        `allowed` says whether a method may be used for a number. One that may not is never in the toolbox, whoever opens it. A `quick` look is at
        about this many things. With 0 there are no quick looks, and everything is tried on everything.

        What counts is that four weeks together are right, and that it does not lean to one side, because that is what stock needs. With `each_step`
        it only counts how far off every single number is, as in most competitions. That is another aim: the middle of what could happen is then better than the average.
        """
        self.data, self.found, self.memory, self.look, self.ahead, self.allowed, self.quick = data, found, memory or {}, look, ahead, allowed or (lambda skill, about: True), QUICK if quick is None else quick
        self.each_step = each_step
        self.picks, self.known, self.past, self.promised, self.marks, self.seen_as, self.parts, self.said, self.closing = {}, {}, {}, {}, {}, {}, {}, {}, {}

    def history(self, data, n, grid=None, wanted=True):
        """A table of dates x things. What went out while a shelf was empty is filled in with what was probably wanted. With wanted=False it is what really happened."""
        level = data.tables[n.table].kind.get(n.column) == "level"
        known = data.__dict__.setdefault("histories", {})           # asked for by every tool
        if grid is None and (n, level, wanted) in known:
            return known[n, level, wanted]
        y = data.wide(n, grid)
        if grid is None and data.tables[n.table].shape == "series":
            y = y[y.notna().any(axis=1)]
        y = y.ffill().fillna(0) if level else y.fillna(0)
        if wanted and not level and (empty := self.nothing_left(data, n, y)) is not None:
            y = filled_in(y, empty)
        if grid is None:
            known[n, level, wanted] = y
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
        y, shut = self.history(data, n), self.shut(data, n, dates)
        if shut is not None:                                        # a closed day says nothing about the others
            y = y.mask(shut[:len(y)])
        still = lambda values: pd.DataFrame(np.tile(np.asarray(values, float), (len(dates), 1)), dates, y.columns)

        tools = {"stays as it is": lambda: still(y.ffill().fillna(0).iloc[-1]), "recent average": lambda: still(recent(begun(y), step).fillna(0))}
        if data.tables[n.table].kind[n.column] != "level":
            tools = dict(reversed(tools.items()))
        above, known = [k for k in known if k in (HALFWAY, DOWN)], tuple(k for k in known if k not in (HALFWAY, DOWN))
        for name, group in self.groupings(data, n, y).items():
            tools[", with ".join([f"pattern of {name}", *map(label, known)])] = lambda g=group: self.shaped(data, n, y, dates, g, known)
        models = [k for k in MODELS if k in self.could_matter(n)]
        for k in models:                                            # one of them alone, or the average of it and others
            others = tuple(m for m in known if m in models and m != k)
            tools[", with ".join([k, *others])] = lambda k=k, others=others: sum(self.from_model(m, data, n, y, dates) for m in (k, *others)) / (1 + len(others))
        if n in self.found["plan"]:
            tools["the plan, corrected"] = lambda: self.from_plan(data, n, y, dates)
        if n in self.found["mix"] and self.can(self.found["mix"][n][0]):
            tools["what it goes into or comes from"] = lambda: self.from_mix(data, n, y, dates)
        if n in self.found["balance"] and all(self.can(flow) for flow, _ in self.found["balance"][n][0]):
            tools["what comes in and goes out"] = lambda: self.from_balance(data, n, y, dates)
        for k in above:
            tools = {f"{tool}, with {k}": lambda ask=ask: self.from_above(data, n, dates, known, ask(), .5 if k == HALFWAY else 1.) for tool, ask in tools.items()}
        if shut is not None:
            tools = {tool: lambda ask=ask: ask().mask(shut[len(y):], 0.) for tool, ask in tools.items()}
        return {tool: ask for tool, ask in tools.items() if all(self.allowed(skill, str(n)) for skill in skills(tool))}

    def says_closed(self, n):
        """What says in advance that nothing can happen, such as a list of the days on which each shop is open, with the value that says so. That needs no test: nobody sells anything in a closed shop."""
        if n not in self.closing:
            self.closing[n], y = [], self.history(self.data, n)
            for driver in self.told_ahead(n) if self.data.tables[n.table].kind.get(n.column) != "level" else []:
                x = self.data.wide(replace(driver, things=tuple(self.data.tables[driver.table].columns("thing"))), y.index, average=True).to_numpy(float)
                if not np.isnan(x).all() and ((x == np.nanmin(x)) | (x == np.nanmax(x)) | np.isnan(x)).all() and np.nanmin(x) < np.nanmax(x) \
                        and (value := closed(lined_up(self.data, n, driver, y), begun(y))) is not None:
                    self.closing[n].append((driver, value))
        return self.closing[n]

    def shut(self, data, n, dates):
        """For each step until now and each one to come, and for each thing: is it known in advance that nothing can happen? None if nothing ever says so."""
        if not (says := self.says_closed(n)):
            return None
        y = self.history(data, n)
        both = y.reindex(y.index.append(dates))
        return np.any([lined_up(data, n, driver, both).to_numpy(float) == value for driver, value in says], axis=0)

    def can(self, n):
        """Is there a method left that may be used for this number?"""
        return any(self.allowed(skill, str(n)) for skill in ALWAYS)

    def leans_on(self, n):
        """The other numbers that have to be answered first, before every tool for this one can be tried, and the files of which it has to be known how long things take."""
        source, (flows, _) = self.found["mix"].get(n, (None, None))[0], self.found["balance"].get(n, ([], None))
        series = [f for f, _ in flows if self.data.tables[f.table].shape == "series"]
        waits = [f.table for f, _ in flows if f not in series and len(stages(self.data.tables[f.table])) > 1 and f.when != stages(self.data.tables[f.table])[0]]
        return ([source] if source else []) + series, waits

    def steady(self, n, above=()):
        """Is there no circle in what it leans on? In a circle, somebody goes first with a rough guess, so what was said then is not the last word, and is not kept."""
        return n not in above and all(self.steady(m, (*above, n)) for m in self.leans_on(n)[0])

    def groupings(self, data, n, y):
        """Every way to share a pattern, from everything together to each one alone, with the group of each column of y."""
        shared = {"everything": np.zeros(y.shape[1], int)}
        for (c, fact), facts in [f for f in data.context(n.table).items() if f[0][0] in n.things]:
            shared[f"each {fact}"] = pd.factorize(y.columns.get_level_values(n.things.index(c)).map(facts), use_na_sentinel=False)[0]      # those that the list does not have go together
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
            known[n], y = {}, self.history(data, n)                 # always from the same numbers, whoever asks first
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

    def from_all(self, data, n, y, dates):
        """One model that learned from everything together. It sees the groups in the files, and whatever is known in advance.

        On some days with a name, such as the first of January, everybody is as good as closed. It does not learn from those. Otherwise two Sundays on which everybody was
        closed would make it think that Sundays are quiet.
        """
        said = self.said.get((n, TOGETHER, data.today))
        if said is None:
            groups = [group for name, group in self.groupings(data, n, y).items() if name != "each one" and "found" not in name][:6]
            influences, open_ = self.influences(data, n, y, dates)
            said = sharing.ahead(begun(y).where(np.repeat(open_[:len(y), None] == 1, y.shape[1], axis=1)), dates, groups, influences, self.each_step, sharing.RUNS if data.today == self.data.today else 1).mul(open_[len(y):], axis=0)
            self.said[n, TOGETHER, data.today] = said
        return said

    def from_model(self, which, data, n, y, dates):
        return self.from_all(data, n, y, dates) if which == TOGETHER else self.from_ready(data, n, y, dates, which)

    def from_ready(self, data, n, y, dates, which=READY):
        """A model that others have trained on very many series. It only sees the numbers themselves, or what is known in advance too."""
        said = self.said.get((n, which, data.today))
        if said is None:
            said = ready_made.ahead(begun(y), dates, self.influences(data, n, y, dates)[0] if which == TOLD else (), self.each_step)
            self.said[n, which, data.today] = said
        return said

    def influences(self, data, n, y, dates):
        """Everything that is known in advance, for all steps so far and the ones to come, each with the column for each thing. And how much was open on each step: below 1 if everybody was as good as closed."""
        both = y.reindex(y.index.append(dates))
        influences, everything, open_ = [], np.zeros(y.shape[1], int), np.ones(len(both))
        for k in data.named():
            effect = on_named_days(data.names(k, both.index), y.sum(axis=1).to_frame(), both.index)
            open_ = np.where(effect[:, 0] < CLOSED, effect[:, 0], open_)
            influences.append((effect, everything))
        for driver in self.told_ahead(n):
            x, names = on_dates(data, n, driver, both)
            influences.append((np.column_stack([x, np.zeros(len(x))]), everything if names is None else x.columns.get_indexer(names)))        # the last column is for things that it says nothing about
        return influences, open_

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
        shut = {(driver.table, driver.column) for driver, _ in self.says_closed(n)}
        found = [(driver, number) for driver, number in found if (driver.table, driver.column) not in shut]
        level = self.data.tables[n.table].kind[n.column] == "level"
        y, step = self.history(self.data, n), self.data.tables[n.table].step
        more = [name for name, enough in ((TOGETHER, sharing.enough), (READY, ready_made.enough), (TOLD, ready_made.enough), (TOTALS, totalling.enough)) if enough(y, step) and not (level and name in (TOGETHER, TOTALS))]
        more = [name for name in more if name != TOLD or self.data.named() or self.told_ahead(n)]
        more += [HALFWAY, DOWN] if not level and TOTALS not in more and y.shape[1] >= FEW else []
        days = (y.index[-1] - y.index[0]).days                  # as long as some of the earlier days have less than two years before them, last year is all they can go by
        seen_once = [YEAR_AGO] if not level and step < 300 and 364 + MONTH <= days < 2 * 364 + 3 * self.ahead else []
        return [EVERY_YEAR, *seen_once, VOTE, *self.data.named(), *found, *more]

    def told_ahead(self, n):
        """Every number that is known in advance for the things of this one, or for some kind of them, such as a price, or the days a store is closed. Whether it matters is for the model to find out."""
        out = []
        for driver in self.data.numbers("ahead"):
            fits = [next((mine for mine in n.things if self.data.family[n.table, mine][0] == self.data.family[driver.table, c][0]), None) for c in driver.things]
            if None not in fits and len(set(fits)) == len(fits) and driver != self.found["plan"].get(n):
                out.append(replace(driver, things=tuple(fits)))
        return out

    def from_totals(self, data, n, y, dates):
        """The ways to add this number up, and what a model of its own says about the totals in the smallest groups."""
        about = {f"each {fact}": c for (c, fact), _ in data.context(n.table).items() if c in n.things} | {f"each {c}": c for c in n.things}
        groups = [(about[name], group) for name, group in self.groupings(data, n, y).items() if name in about]
        ways = totalling.ways(groups, y.shape[1])
        said = self.said.get((n, TOTALS, data.today))
        if said is None:
            both = y.reindex(y.index.append(dates))
            names = [pd.factorize(data.names(k, both.index).fillna(""))[0] for k in self.could_matter(n) if isinstance(k, Named)]
            moves = [np.nan_to_num(lined_up(data, n, replace(k[0], things=k[1].things), both).to_numpy(float)) for k in self.could_matter(n) if isinstance(k, tuple) and not isinstance(k, Named)]
            said = pd.DataFrame(totalling.ahead(begun(y), dates, ways, names, moves)[-1], dates)
            self.said[n, TOTALS, data.today] = said
        return ways[-1], said.to_numpy()

    def from_above(self, data, n, dates, known, said, part):
        """The total of everything gets a forecast of its own, and what was said about the things goes that `part` of the way to it. This is for when there is too little for a model of the totals."""
        y = self.history(data, n)
        total = added_up(begun(y), np.zeros(y.shape[1], int)).fillna(0)
        simple = [k for k in known if isinstance(k, Named) or k in (EVERY_YEAR, YEAR_AGO)]                  # what is only known for the things, such as a promotion, is in their own forecast
        ahead, now = self.shaped(data, n, total, dates, np.zeros(1, int), (*simple, VOTE)).to_numpy(), said.sum(axis=1).to_numpy()[:, None]
        return totalling.put_right(said, np.zeros(y.shape[1], int), now + part * (ahead - now))

    def shaped(self, data, n, y, dates, group, known=()):
        """The level, with the shape of the week and the year of its group, and the effect of everything else that is known to matter."""
        if TOTALS in known:
            return totalling.put_right(self.shaped(data, n, y, dates, group, tuple(k for k in known if k != TOTALS)), *self.from_totals(data, n, y, dates))
        if models := [k for k in known if k in MODELS]:         # what a model learned from everything, and what the thing itself did, are both right about something
            return (self.shaped(data, n, y, dates, group, tuple(k for k in known if k not in models)) + sum(self.from_model(k, data, n, y, dates) for k in models)) / (1 + len(models))
        y, about, step = begun(y), self.memory.get(n, {}), data.tables[n.table].step
        effect, group = pd.DataFrame(1., y.index.append(dates), y.columns), np.asarray(group)
        size, there = np.nan_to_num(np.nanmean(y.to_numpy(float), axis=0)), np.maximum.accumulate(y.notna().to_numpy(), axis=0)

        def together(z):
            """The total of each group. If some of its things are closed, it is what the total would have been if they were as large as usual next to the others."""
            total = added_up(z, group)
            if (z.notna().to_numpy() == there).all():
                return total
            open_, everything = (added_up(pd.DataFrame(np.where(on, size, 0.), y.index), group).to_numpy() for on in (z.notna().to_numpy(), there))
            share = open_ / np.maximum(everything, 1e-9)
            return (total / np.where(share > .1, share, 1)).where(share > .1)

        def usual():
            """The numbers without the effects so far. A day it was as good as closed says nothing about other days."""
            so_far = effect.to_numpy()[:len(y)]
            return pd.DataFrame(np.where(so_far > CLOSED, y.to_numpy(float) / np.maximum(so_far, CLOSED), np.nan), y.index, y.columns)
        for k in known:
            if isinstance(k, Named):
                effect = effect * on_named_days(data.names(k, effect.index), together(usual()), effect.index)[:, group]
            elif isinstance(k, tuple) and k[0].things:
                driver, number = k
                x, now = lined_up(data, n, replace(driver, things=number.things), effect).set_axis(y.columns, axis=1), usual()
                effect = effect * adds(x, now / np.clip(pattern(together(now), dates)[0][:, group], .05, None))
            elif isinstance(k, tuple):
                effect = effect * self.moves_groups(data, k[0], together(usual()), effect)[:, group]
        past, future = a_year_ago(together(usual()), dates) if YEAR_AGO in known else pattern(together(usual()), dates, about.get("year"))
        past, future = past[:, group], future[:, group]
        if EVERY_YEAR in known:
            clean = usual()
            back = comes_back(clean.fillna(clean.rolling(29, center=True, min_periods=1).mean()), dates, about.get("spells", ()), about.get("told", ()))
            past, future = (shape * size[:, None] for shape, size in zip((past, future), back))
        return pd.DataFrame(level_ahead(y, past * effect.to_numpy()[:len(y)], dates, step, VOTE in known) * future * effect.to_numpy()[len(y):], dates, y.columns)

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
        """What the chosen tool says. If it has said it before, it is not asked again."""
        tool = self.pick(n)
        mine = (data is self.data or data is self.past.get(data.today)) and self.steady(n)
        said = self.said.get((n, tool, data.today)) if mine else None
        if said is None:
            said = self.tools(data, n, self.dates(data, n), self.known.get(n, ()))[tool]()
            if mine:
                self.said[n, tool, data.today] = said
        return said

    def pick(self, n):
        """The tool that has the job for this number. The first time, it is chosen by `decide`, and everything that has to be tried is tried here, one by one."""
        if n not in self.picks:
            self.picks[n], steps, marks = "recent average", decide(self.before(n)), None        # until the choice is made, so that two numbers never wait for each other
            while True:
                try:
                    marks = [self.try_out(n, *ask) for ask in steps.send(marks)]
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
        same, twins = [], set()                                 # things that turned out to move alike can be the very families that a file already lists
        for name, group in self.groupings(self.data, n, self.history(self.data, n)).items():
            group = pd.factorize(group)[0].tolist()
            twins |= {f"pattern of {name}"} if "found" in name and group in same else set()
            same.append(group)
        return dict(simple=[tool for tool in self.tools(self.data, n, self.dates(self.data, n)) if tool not in twins], could=could, locked=locked, needs=needs, look=self.look, quick=self.many(n), few=self.data.wide(n).shape[1] <= FEW_THINGS)

    def many(self, n):
        """The share of the things that is enough for a quick look. 0 if there are too few things for that to save any work."""
        many = self.data.wide(n).shape[1]
        return self.quick / many if 0 < 2 * self.quick <= many else 0

    def part(self, n):
        """This brain with only a part of the things in front of it. It is a part that looks like the whole: every tenth item, say, from the biggest to the smallest, with all of its stores."""
        if n not in self.parts:
            y = self.data.wide(n)
            names = max((y.columns.get_level_values(i) for i in range(y.columns.nlevels)), key=lambda names: names.nunique())
            size = y.abs().sum().groupby(names.to_numpy()).sum().sort_values(ascending=False, kind="stable")
            some = y.columns[names.isin(size.index[::round(1 / self.many(n))])]
            self.parts[n] = Forecaster(a_slice(self.data, n, some), self.found, None, False, self.ahead, self.allowed, 0, self.each_step)
            self.parts[n].said = self.said.aside() if hasattr(self.said, "aside") else {}
        part, (series, waits) = self.parts[n], self.leans_on(n)
        for other in series:                                    # what this number leans on is decided with everything in front of it
            self.pick(other)
        part.picks, part.known = {m: tool for m, tool in self.picks.items() if isinstance(tool, str)}, self.known
        part.memory = self.memory | {name: dict(method=self.wait(name)[0]) for name in waits}
        return part

    def days(self, n):
        """This day a year ago and three later days, or as many of them as the history allows. What only happens in August can only be tested in August. That is what the first day is for."""
        dates = self.data.wide(n).dropna(how="all").index
        last = self.data.today - self.ahead * pd.Timedelta(days=1)
        backs = [k * self.ahead for k in (3, 2, 1)] if (dates <= last - pd.Timedelta(days=2 * self.ahead)).sum() >= 8 else [5 * self.ahead // 3, 4 * self.ahead // 3, self.ahead]
        days = [(back, self.data.today - pd.Timedelta(days=back)) for back in [364] * (self.ahead < 364) + backs]
        return [day for back, day in days if (dates <= day).sum() >= 8 and not (back == 364 and (day - dates[0]).days < 350)]          # otherwise there is too little history to go back this far

    def earlier_days(self, n, only=None):
        """The number of each earlier day, or of one of them, and the data with everything after it hidden."""
        for i, day in enumerate(self.days(n)):
            if only in (None, i):
                if day not in self.past:
                    self.past[day] = as_at(self.data, day)
                yield i, self.past[day]

    def try_out(self, n, tool, known=(), quick=False, only=None):
        """The marks of one tool on each of the earlier days. What it said for everything is kept, because the one that gets the job is looked at again."""
        if quick:
            return self.part(n).try_out(n, tool, known, only=only)
        marks = []
        for i, past in self.earlier_days(n, only):
            ask = self.tools(past, n, self.dates(past, n), known).get(tool)
            if ask:
                said = ask()
                marks.append(self.mark(self.data, n, said))
                if self.quick and self.steady(n):
                    self.said[n, tool, past.today] = said
        return marks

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
        if data.tables[n.table].kind[n.column] == "level" and not self.each_step:
            forecast, real = forecast[:size], real[:size]
        if self.each_step and group is None:
            off = np.nansum(np.abs((forecast - real).to_numpy())) / max(np.nansum(np.abs(real.to_numpy()[forecast.notna().to_numpy()])), 1e-9)
            return off, 0., off, off, off
        big = np.nansum(np.abs(real), axis=0)
        fair = np.minimum(max(MOST, 5 / len(big)) * big.sum() / np.maximum(big, 1e-9), 1)
        forecast, real = forecast * fair, real * fair
        all_ = max(np.nansum(np.abs(real)), 1e-9)
        wrong = np.nan_to_num((forecast.where(real.notna()) - real).to_numpy())
        views = self.views(n, forecast.columns) if group is None else []
        totals = [np.mean([np.abs(wrong @ np.eye(v.max() + 1)[v]).sum() for v in views]) / all_] if views else []
        if data.tables[n.table].kind[n.column] != "level" and step < MONTH:
            blocks = np.arange(len(forecast)) // size
            steps, forecast, real = (forecast, real), forecast.groupby(blocks).sum(), real.fillna(0).groupby(blocks).sum()
            totals.append(np.nansum(np.abs(spread_as(*steps, forecast, real, blocks) - steps[1].to_numpy())) / all_)
        off, both = (forecast - real).to_numpy(), (forecast.abs() + real.abs()).sum().to_numpy()
        typical = (np.nansum(np.abs(off), axis=0)[both > 0] / both[both > 0]).mean() if (both > 0).any() else 0.      # between 0 and 1, so that tiny things cannot run away with it
        return np.nansum(np.abs(off)) / all_, np.nansum(off) / all_, 2 * typical, *totals
