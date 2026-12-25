"""Learns how a company gets from its sales forecast to what it buys, from the files that its planning systems write.

Nobody tells the brains what a file is or what a column means. They look for two plans:

    a plan with items and places        the DRP. ../drp/planning.py learns how it works
    a plan with parts only              the MRP. It is learned here, one level at a time, with the same building blocks

For each part of the MRP they find out
    who asks for it     the warehouse of the DRP, or the parts that it goes into, with an amount for each. The amounts come from the list of
                        recipes if it writes the same plan again, and from the plan itself if it does not
    when it starts      how long it takes, how much more is started than is wanted, and how many weeks can no longer change
    when and how much   the line that the stock may not fall under, batches, smallest orders, and how often
    the limit           a week in which a line is full. What does not fit is made earlier

Then the whole chain can be played with any sales forecast, and says what must be bought and when.
"""
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE / "any-data"), str(HERE / "drp")]
from planning import SURE, Setting, before, earlier, facts_about, find_balance, learn, learn_rule, place_of, roundest, sheet # noqa: E402

LONGEST = 16                                            # weeks that a part can take, at most
NEAR = .15                                              # a plan is written with one digit, and is a sum of a few of those


@dataclass
class Parts:
    """The MRP: how each part is asked for, started and planned. Rows are parts, in the order of `names`."""
    sheet: object
    balance: object
    arrive: str
    start: str
    takes: np.ndarray                                   # weeks from start to arrival
    more: np.ndarray                                    # how much is started for each one that is wanted
    fixed: np.ndarray                                   # weeks at the start of the plan that can no longer change
    recipe: np.ndarray                                  # parent x part
    asked: np.ndarray                                   # for each part the row of the DRP plan that asks for it, or -1
    levels: list                                        # rows of parts, those that others wait for first
    rules: list = field(default_factory=list)           # (rows, rule, share of cells it is right for), one for each level and kind
    limits: list = field(default_factory=list)          # (rows, those that are moved first come first; most in a week)
    told: list = field(default_factory=list)            # where the plan does not agree with the list of recipes

    @property
    def names(self):
        return self.sheet.rows.iloc[:, 0].to_numpy()

    def column(self, c):
        return self.sheet.x[c]

    @property
    def needed(self):
        return np.max([self.sheet.x[c] for c in self.balance.goes_out], axis=0)

    @property
    def due(self):
        return sum((self.sheet.x[c] for c in self.balance.comes_in if c != self.arrive), np.zeros(self.needed.shape))

    @property
    def stock(self):
        x = self.sheet.x
        return x[self.balance.left][:, 0] - self.due[:, 0] - x[self.arrive][:, 0] + self.needed[:, 0]


# Finding things out

def find_start(s, arrive, others):
    """Which column says when it is started or ordered? What arrives, moved forward by a number of weeks for each part, and a little more of it if some of it fails."""
    best = (0,)
    weeks = arrive.shape[1]
    for c in others:
        x, takes, more, clear = s.x[c], np.zeros(len(arrive), int), np.ones(len(arrive)), np.zeros(len(arrive), bool)
        for p in range(len(arrive)):
            top, all_fits = -1., []
            for k in range(min(LONGEST, weeks - 2) + 1):
                a, b = x[p, :weeks - k], arrive[p, k:]
                both = (a > 0) & (b > 0)
                if not both.any():
                    continue
                ratio = a[both].sum() / b[both].sum()
                on = (a > 0) | (b > 0)
                on = on & (np.arange(len(a)) >= 3) if on[3:].any() else on          # the first weeks may already be decided
                fits = (np.abs(a - b * ratio) <= NEAR + .0006 * b)[on].mean() - .01 * k - (.5 if not .99 < ratio < 1.5 else 0)
                all_fits.append(fits + .01 * k)
                if fits > top:
                    top, takes[p], more[p] = fits, k, ratio
            clear[p] = top > .8 and sum(f > max(all_fits) - .1 for f in all_fits) == 1       # no other number of weeks would do as well
        want = earlier(arrive, takes) * more[:, None]
        there = (np.arange(weeks) + takes[:, None] < weeks) & ((x > 0) | (want > 0))
        same = np.abs(x - want) <= NEAR + .0006 * want
        fixed = np.zeros(len(arrive), int)
        for p in range(len(arrive)):                    # the first weeks may already be decided
            wrong = ~same[p] & there[p]
            fixed[p] = np.argmin(wrong) if wrong[0] and not wrong[4:].any() else 0
        after = np.arange(weeks) >= fixed[:, None]
        share = same[there & after].mean() if (there & after).any() else 0
        if share > max(best[0], .8):
            best = share, c, takes, np.where(np.abs(more - 1) < .002, 1, np.round(more, 3)), fixed, clear
    return best[1:] if len(best) > 1 else None


def same_for_all(value, group):
    """One value for each group: the one that most of its rows have."""
    return pd.Series(value).groupby(group).transform(lambda x: x.mode().iloc[-1]).to_numpy()


def find_recipe(s, needed, start, tables, free):
    """How much of each part goes into which other one. Rows in `free` are asked for by somebody else.

    A list that links parts with parts is tried first, in both directions. For a part that it gets wrong, the plan itself says what is missing or
    old: as few lines as possible are changed or added, until the plan comes out the same.
    """
    names = s.rows.iloc[:, 0].astype(str)
    row, n, told = pd.Series(range(len(names)), names), len(names), []
    def right(want, p):
        """The share of weeks in which the amount is as in the plan. Weeks without any count only if the other one has some."""
        use = (needed[p] > 0) | (want > .05)
        return (np.abs(want - needed[p]) <= NEAR + .002 * needed[p])[use].mean() if use.any() else 1.

    best = 0, np.zeros((n, n)), ""
    for t in tables:
        things = [c for c in t.columns("thing") if t.rows[c].astype(str).isin(names).mean() > .8] if t.shape in ("links", "facts", "events") else []
        numbers = [c for c in t.rows if t.kind[c] not in ("thing", "when", "ignore") and pd.api.types.is_numeric_dtype(t.rows[c])]
        for a, b in [(a, b) for a in things for b in things if a != b]:
            for c in numbers:
                rows = t.rows[t.rows[a].astype(str).isin(names) & t.rows[b].astype(str).isin(names)]
                recipe = np.zeros((n, n))
                np.add.at(recipe, (row[rows[a].astype(str)].to_numpy(), row[rows[b].astype(str)].to_numpy()), rows[c].fillna(0).to_numpy(float))
                want = recipe.T @ start
                share = np.mean([right(want[p], p) for p in range(n) if p not in free and recipe[:, p].any()] or [0])
                if share > best[0]:
                    best = share, recipe, t.name
    recipe, source = best[1].copy(), best[2]
    for p in range(n):
        if p in free or right(recipe[:, p] @ start, p) >= SURE:
            continue
        was, now, changed = recipe[:, p].copy(), recipe[:, p].copy(), []
        while right(now @ start, p) < SURE and len(changed) < 8:                # change one line of the list more, or add one: the one that explains most
            missing, tries = needed[p] - was @ start, []
            for q in np.flatnonzero(start.any(axis=1)):
                if q != p and q not in changed:
                    who = [*changed, q]
                    new = was.copy()
                    new[who] = np.maximum(new[who] + np.linalg.lstsq(start[who].T, missing, rcond=None)[0], 0)
                    tries.append((right(new @ start, p) > SURE, -np.abs(needed[p] - new @ start).sum(), q, new))
            if not tries:
                break
            _, _, q, now = max(tries, key=lambda x: x[:3])
            changed.append(q)
        now = np.where(now < .0005, 0, np.round(now, 4))
        if right(now @ start, p) > right(was @ start, p):
            recipe[:, p] = now
            told += [(source, names[q], names[p], float(was[q]), float(now[q])) for q in range(n) if abs(was[q] - now[q]) > .02 * max(was[q], now[q])]
    return recipe, told


def in_order(recipe):
    """Levels of parts. A part comes after everything that it goes into, and what is bought comes last."""
    bought = np.flatnonzero(~recipe.any(axis=1))
    left, levels = set(range(len(recipe))) - set(bought), []
    while left:
        now = [p for p in left if not (set(np.flatnonzero(recipe[:, p])) & left)] or list(left)
        levels.append(np.array(sorted(now)))
        left -= set(now)
    return [*levels, bought]


def find_trucks(rows, arrive, first, groups):
    """How often can something arrive? The same rhythm for all parts, or for a group of them, as one part alone does not come often enough to tell."""
    best = np.ones(len(rows), int), np.zeros(len(rows), int), 0
    for g in groups.values():
        every, day = np.ones(len(rows), int), np.zeros(len(rows), int)
        for k in np.unique(g):
            mine = g == k
            weeks = np.nonzero((arrive[mine] > 0) & (np.arange(arrive.shape[1]) >= first[mine][:, None]))[1]
            if len(weeks) >= 8:
                every[mine], day[mine] = max(k for k in (1, 2, 3, 4) if ((weeks - weeks[0]) % k == 0).all()), weeks[0]
        if (every > 1).sum() > best[2]:
            best = every, day, (every > 1).sum()
    return first, best[0], best[1]


def groups_of(names, tables):
    """Every way to put the parts together that a list knows: by family, line, supplier, and so on."""
    names, groups = pd.Series(names.astype(str)), {"everything": np.zeros(len(names), int)}
    for t in tables:
        for key in t.columns("thing") if t.shape == "facts" else ():
            if t.rows[key].is_unique and names.isin(t.rows[key].astype(str)).mean() >= .9:
                for c in [c for c in t.columns("thing") if c != key]:
                    g = pd.factorize(t.rows.set_index(t.rows[key].astype(str))[c].reindex(names))[0]
                    if 0 < g.max() < len(names) - 1:
                        groups[f"{t.name}.{c}"] = g
    return groups


def find_limits(arrive, size, groups):
    """Groups of parts that could share a line that is full in some weeks: again and again, the total of a week comes so close to the highest one that no batch would fit in any more.

    For each way to put the parts together: a list of (rows, the highest total, the smallest batch), and in which weeks nothing was moved because of it.
    """
    for g in groups.values():
        found, sure = [], np.ones(arrive.shape, bool)
        for k in np.unique(g):
            mine = np.flatnonzero(g == k)
            total, batch = arrive[mine].sum(axis=0), size[mine]
            full = total > total.max() - max(batch.max(), 1)
            if len(mine) > 1 and full.sum() >= 3 and (total > 0).sum() > 3:
                found.append((mine, float(total.max()), float(max(batch.min(), 1))))
                sure[mine] = ~full & ((arrive[mine] <= 0) | ~np.append(full[1:], False))
        yield found, sure


def within(arrive, size, limits, first):
    """What does not fit in a week is made earlier, one batch after the other, and what does not fit there either is made later. The first ones of a line are moved first."""
    arrive, size = arrive.copy(), np.where(size > 0, size, 1)
    for mine, most in limits:
        total = arrive[mine].sum(axis=0)
        for step, weeks in ((-1, range(arrive.shape[1] - 1, 0, -1)), (1, range(arrive.shape[1] - 1))):
            for w in weeks:
                for i in mine if total[w] > most + NEAR else ():
                    if total[w] <= most + NEAR:
                        break
                    if arrive[i, w] > 0 and (step == 1 or w > first[i]):
                        moved = min(np.ceil((total[w] - most - NEAR) / size[i]) * size[i], arrive[i, w])
                        arrive[i, w], arrive[i, w + step] = arrive[i, w] - moved, arrive[i, w + step] + moved
                        total[w], total[w + step] = total[w] - moved, total[w + step] + moved
    return arrive


def takes_of_the_rest(s, takes, clear, tables):
    """A part that is hardly ordered in the plan does not show how long it takes. A list may say it, or the orders of the past, if they are right for the other parts. If not, it is as with the others."""
    takes, names, said = takes.copy(), pd.Series(range(len(takes)), s.rows.iloc[:, 0].astype(str)), []
    step = np.median(np.diff(s.dates.to_numpy())) / np.timedelta64(1, "D")
    for days in facts_about(s, tables, np.arange(len(takes)))[0].values():
        said += [days / unit for unit in (1, 7, 30) if np.isfinite(days).all()]
    for t in tables:
        key = next((c for c in t.columns("thing") if t.rows[c].astype(str).isin(names.index).mean() > .98), None) if t.shape == "events" else None
        dates = [c for c in t.rows if pd.api.types.is_datetime64_any_dtype(t.rows[c])] if key else []
        for a, b in [(a, b) for a in dates for b in dates if a != b]:
            days = (t.rows[b] - t.rows[a]).dt.days.groupby(t.rows[key].astype(str)).median()
            said.append(days.reindex(names.index).to_numpy() / step)
    for weeks in said:
        there = np.isfinite(weeks)
        if (clear & there).sum() >= 5 and np.mean(np.abs(np.round(np.where(there, weeks, 0)) - takes)[clear & there] < .5) > SURE and len(np.unique(takes[clear & there])) > 1:
            takes = np.where(clear | ~there, takes, np.round(np.where(there, weeks, 0)).astype(int))
            clear = clear | there
    if clear.any():
        takes[~clear & (takes == 0)] = int(np.median(takes[clear]))
    return takes


def learn_parts(tables, drp):
    """The MRP among the files, or None."""
    for t in tables:
        if t.shape != "series" or len(t.columns("thing")) != 1 or len(t.columns("ahead", "amount", "level")) < 3:
            continue
        s = sheet(t)
        others = [o for o in tables if o is not t]
        if (s.dates[-1] <= drp.sheet.dates[0]) or not (balance := find_balance(s, before(s, tables, t))):
            continue
        to_end = lambda c: (s.x[c][:, -len(s.dates) // 3:] > 0).mean()
        arrive = max(balance.comes_in, key=to_end)
        found = find_start(s, s.x[arrive], [c for c in s.x if c not in (balance.left, *balance.comes_in, *balance.goes_out)])
        if not found:
            continue
        start, takes, more, fixed, clear = found
        takes = takes_of_the_rest(s, takes, clear, others)
        needed = np.max([s.x[c] for c in balance.goes_out], axis=0)
        # Who asks for it: the DRP, or other parts
        names, item = s.rows.iloc[:, 0].astype(str), drp.sheet.rows.iloc[:, 1 - place_of(drp.sheet.rows)].astype(str)
        rows = drp.rules["feeds others"][0] if "feeds others" in drp.rules else np.arange(len(item))
        asked, leaves = np.full(len(names), -1), drp.sheet.x[drp.ship]
        weeks = min(len(s.dates), len(drp.sheet.dates))
        for p, name in enumerate(names):
            for r in rows[(item.iloc[rows] == name).to_numpy()]:
                if np.mean(np.abs(leaves[r, :weeks] - needed[p, :weeks]) <= NEAR) >= SURE:
                    asked[p] = r
        recipe, told = find_recipe(s, needed, s.x[start], others, set(np.flatnonzero(asked >= 0)))
        parts = Parts(s, balance, arrive, start, takes, more, fixed, recipe, asked, in_order(recipe), told=told)
        # The rules, for each level. Within a level, what is made has other rules than what is bought
        for mine in parts.levels:
            if len(mine):
                parts.fixed[mine] = np.bincount(parts.fixed[mine]).argmax()
                find_rule(parts, mine, others, recipe[mine].any())
        return parts


def find_rule(parts, rows, tables, made=True):
    """The rule for some parts. If it does not write the same plan again, and the parts are made here, some lines may be full: then a limit is tried for each line of each group."""
    s, needed, real, left = parts.sheet, parts.needed, parts.column(parts.arrive), parts.sheet.x[parts.balance.left]
    groups, weeks = groups_of(parts.names[rows], tables), real.shape[1]
    trucks = find_trucks(rows, real[rows], parts.takes[rows] + parts.fixed[rows], groups)
    learned = lambda mine=slice(None), sure=None: learn_rule(s, rows[mine], needed, real, left, tables, tuple(x[mine] for x in trucks), sure)[:2]
    again = Again(longer(needed[rows], weeks + 13), parts.stock[rows], longer(parts.due[rows], weeks + 13, 0), real[rows])
    plain, share = learned()
    best, full = again.right(plain), []
    for found, sure in find_limits(real[rows], plain.size, groups) if best < .95 and made else ():
        rest = np.ones(real.shape, bool)
        rest[rows] = sure
        forms, lines = [plain, *([learned(sure=rest)[0]] if found else [])], []
        lowest = np.where(sure, left[rows], np.inf).min(axis=1)
        own = Setting("pieces", "each item and place", np.where(np.isfinite(lowest), np.maximum(lowest, 0), 0))
        for ahead in {(x.unit, float(np.nanmedian(x.value))) for form in forms for x in form.line if x.unit != "pieces" and x.by == "everything"} | {None}:
            line = [own] + ([Setting(ahead[0], "everything", np.full(len(rows), ahead[1]))] if ahead else [])
            forms.append(replace(plain, line=line, full=line))
        for mine, most, batch in found:
            tries, sells = [], needed[rows].sum(axis=1)
            for rule in forms:
                for order in (np.arange(len(rows)), -np.arange(len(rows)), sells, -sells, rule.size, -rule.size):
                    line = mine[np.argsort(order[mine], kind="stable")]
                    tries.append((again.right(some(rule, line), most, line), rule, line))
            settled = [again.settle(rule, line, limit) for _, rule, line in pick(tries, 4) for limit in {most, float(roundest(most - 1e-6, most + batch - NEAR))}]
            right, rule, line, limit = max(settled, key=lambda x: x[0])
            if right > again.right(some(plain, mine), 0, mine) + .1:
                lines.append((right, rule, line, limit))
        others = np.setdiff1d(np.arange(len(rows)), np.concatenate([line for _, _, line, _ in lines] or [[]]).astype(int))
        now = (sum(right * len(line) for right, _, line, _ in lines) + (again.right(some(plain, others), 0, others) * len(others) if len(others) else 0)) / len(rows)
        if lines and now > best + (0 if full else .03):
            best, full = now, lines
    others = np.setdiff1d(np.arange(len(rows)), np.concatenate([line for _, _, line, _ in full] or [[]]).astype(int))
    for right, rule, line, most in full:
        parts.rules.append((rows[line], rule, right))
        parts.limits.append((rows[line], most))
    if len(others):
        rule = some(plain, others)
        if full:
            rule, share = max(((rule, share), learned(others)), key=lambda x: again.right(x[0], 0, others))
        parts.rules.append((rows[others], rule, share))


def pick(tries, many):
    """The best tries, of which no more than two with the same rule."""
    out = []
    for x in sorted(tries, key=lambda x: -x[0]):
        if len(out) < many and sum(x[1] is y[1] for y in out) < 2:
            out.append(x)
    return out


@dataclass
class Again:
    """The same plan, made again with a rule and a limit, from the first week on."""
    needed: np.ndarray
    stock: np.ndarray
    due: np.ndarray
    real: np.ndarray

    def __post_init__(self):
        self.weeks, self.check = self.real.shape[1], int(self.real.shape[1] * .7)               # the last weeks hang on weeks that the plan does not show

    def run(self, rule, rows):
        """`rule` has a row for each of `rows`."""
        return averaged(rule, self.weeks).run(self.needed[rows], self.stock[rows], self.due[rows])[0]

    def right(self, rule, most=0, rows=slice(None), want=None):
        """The share of arrivals that come out the same, less how far the total is off over time. `most` is the limit that these rows share."""
        want, there = self.run(rule, rows) if want is None else want, self.real[rows][:, :self.check]
        want = (within(want, rule.size, [(np.arange(len(want)), most)], rule.first) if most else want)[:, :self.check]
        use = (want > 0) | (there > 0)
        return np.mean((np.abs(want - there) <= .5)[use]) - np.abs((want - there).cumsum(axis=1)).sum() / max(there.cumsum(axis=1).sum(), 1e-9) if use.any() else 1.

    def settle(self, rule, line, most):
        """On a full line, hardly any week says by itself what the stock of a part may not fall under. So that number is moved up and down, one part after the other, until the whole plan comes out the same.

        Returns how right it is, the rule for these rows, the rows and the limit.
        """
        mine, size = some(rule, line), np.where(rule.size > 0, rule.size, 1)[line]
        if pieces_of(rule) is None:
            return self.right(mine, most, line), mine, line, most
        value = np.nan_to_num(mine.line[pieces_of(rule)].value).clip(0)
        mine = with_value(mine, slice(None), value)
        have, want = self.stock[line][:, None] + (self.due - self.needed)[line].cumsum(axis=1)[:, :self.weeks], self.run(mine, line)
        top = self.right(mine, most, line, want)
        for _ in range(4):
            before = top
            for j in range(len(line)) if top < 1 - 1e-9 else ():
                steps = np.unique(np.round(np.mod(have[j], size[j]), 1))                                       # what the rule does only changes at these numbers
                steps = np.concatenate([[0], *(steps + n * size[j] for n in range(int(max(value[j] - size[j], 0) // size[j]), int((value[j] + size[j]) // size[j]) + 1))])
                low, high = steps[:-1][np.diff(steps) > 0], steps[1:][np.diff(steps) > 0]
                same = np.full(len(low), j)
                trial, scores = self.run(with_value(some(mine, same), slice(None), (low + high) / 2), line[same]), []
                for x in trial:
                    want_now = want.copy()
                    want_now[j] = x
                    scores.append(self.right(mine, most, line, want_now))
                if max(scores) > top + 1e-9:
                    good = np.flatnonzero(np.array(scores) >= max(scores) - 1e-9)
                    n = good[np.argmin(np.abs((low + high)[good] / 2 - value[j]))]
                    value[j], top, want[j] = roundest(low[n], high[n]), scores[n], trial[n]
            if top <= before + 1e-9:
                break
        return top, with_value(mine, slice(None), value), line, most


def pieces_of(rule):
    """Which setting of the line is a number of pieces for each part, that no list says?"""
    return next((k for k, x in enumerate(rule.line) if x.unit == "pieces" and not x.source), None) if rule.full is rule.line else None


def with_value(rule, rows, value):
    """The same rule, with other numbers of pieces for some rows."""
    k, line = pieces_of(rule), list(rule.line)
    new = np.nan_to_num(line[k].value).copy()
    new[rows] = value
    line[k] = replace(line[k], value=new, by="each item and place")
    return replace(rule, line=line, full=line)


def some(rule, rows):
    """The same rule, for only some of the rows, or for a row more than once."""
    line = [replace(x, value=x.value[rows]) for x in rule.line]
    return replace(rule, line=line, full=line if rule.full is rule.line else [replace(x, value=x.value[rows]) for x in rule.full],
                   **{k: getattr(rule, k)[rows] for k in ("size", "least", "first", "every", "day")})


# The whole chain

def longer(x, weeks, value=None):
    """More weeks at the end: the average of the last eight, or `value`."""
    more = max(weeks - x.shape[1], 0)
    return np.concatenate([x[:, :weeks], np.repeat(x[:, -8:].mean(axis=1, keepdims=True), more, axis=1) if value is None else np.full((len(x), more), float(value))], axis=1)


def averaged(rule, weeks):
    """The same rule, for a plan that is longer. Where it uses an average, that is still the one over the weeks that the company looks at."""
    line = [replace(x, over=weeks) for x in rule.line]
    return replace(rule, line=line, full=line if rule.full is rule.line else [replace(x, over=weeks) for x in rule.full])


@dataclass
class Chain:
    drp: object
    parts: Parts

    def play(self, sales=None, recipe=None, further=26):
        """The whole chain with another sales forecast (rows of the DRP that sell x weeks). Returns what is needed, arrives, is left and is started, for each part and week.

        A material can take months, so what has to be bought in the last weeks of the plan is for sales after it. The forecast may go on for as
        long as you like. If it is shorter than the plan and `further` weeks, it goes on at the level of its last eight weeks.
        """
        drp, m = self.drp, self.parts
        demand = drp.demand()
        shown, (rows, _, _) = demand.shape[1], drp.rules["sells"]
        demand = longer(demand, max(shown + further, 0 if sales is None else sales.shape[1]))
        if sales is not None:
            demand[rows] = longer(sales, demand.shape[1])
        ship = replace(drp, rules={k: (r, averaged(rule, shown), x) for k, (r, rule, x) in drp.rules.items()}).plan(demand, due=longer(drp.due, demand.shape[1], 0))["ship"]
        return {k: x[:, :shown] for k, x in self.explode(ship[m.asked[m.asked >= 0]], recipe).items()}

    def explode(self, asked, recipe=None):
        """From what the warehouse asks for to what is started and bought."""
        m, weeks = self.parts, asked.shape[1]
        needed = longer(m.needed, weeks)                # what nobody else in the files asks for stays as it is
        needed[m.asked >= 0] = asked
        out = self.steps(needed[None], m.stock[None], longer(m.due, weeks, 0)[None], m.column(m.start)[None, :, :max(m.fixed.max(), 1)], m.recipe if recipe is None else recipe)
        return {k: x[0] for k, x in out.items()}

    def steps(self, needed, stock, due, decided, recipe, now=0):
        """The MRP, level by level, for many plans at the same time: plans x parts x weeks. `decided` is what will start in the weeks that can no longer change."""
        m, (many, _, weeks) = self.parts, needed.shape
        needed, arrive, left, start = needed.copy(), *(np.zeros(needed.shape) for _ in range(3))
        flat = lambda x, rows: x[:, rows].reshape(-1, *x.shape[2:])
        for rows, rule, _ in m.rules:
            fed = rows[recipe[:, rows].any(axis=0)]
            needed[:, fed] = np.round(np.einsum("pq,fpw->fqw", recipe[:, fed], start), 1)
            rule = averaged(some(rule, np.tile(np.arange(len(rows)), many)), m.needed.shape[1])
            come, stays = rule.run(flat(needed, rows), flat(stock, rows), flat(due, rows), now)
            limit = next((most for who, most in m.limits if set(who) == set(rows)), None)
            if limit:
                come = within(come, rule.size, [(np.arange(len(rows)) + k * len(rows), limit) for k in range(many)], rule.first)
                stays = flat(stock, rows)[:, None] + (flat(due, rows) - flat(needed, rows) + come).cumsum(axis=1)
            arrive[:, rows], left[:, rows] = come.reshape(many, len(rows), weeks), stays.reshape(many, len(rows), weeks)
            start[:, rows] = np.round(earlier(come, np.tile(m.takes[rows], many)) * np.tile(m.more[rows], many)[:, None], 1).reshape(many, len(rows), weeks)
            for p in rows[m.fixed[rows] > 0]:
                start[:, p, :m.fixed[p]] = decided[:, p, :m.fixed[p]]
        return dict(needed=needed, arrive=arrive, left=left, start=start)

    @property
    def bought(self):
        return np.flatnonzero(~self.parts.recipe.any(axis=1) & (self.parts.asked < 0))

    def until(self):
        """How many weeks of what is started can be worked out, for each part. The end of the plan hangs on weeks that it does not show."""
        m, drp = self.parts, self.drp
        far = np.full(len(m.names), len(m.sheet.dates))
        if (m.asked >= 0).any():
            far[m.asked >= 0] = (drp.until() - drp.weeks)[m.asked[m.asked >= 0]]
        for rows, rule, _ in m.rules:
            for p in rows:
                parents = np.flatnonzero(m.recipe[:, p])
                if len(parents):
                    far[p] = (far[parents]).min()
            ahead = np.max([np.where(x.unit == "ahead", np.nan_to_num(x.value), 0) for x in rule.line + rule.full], axis=0)
            far[rows] -= np.ceil(ahead).astype(int) + rule.every - 1 + m.takes[rows]
        return np.maximum(far, 0)


def understand(tables):
    """Both plans, tied together. None if one of them is not there."""
    drp = learn([t for t in tables if len(t.columns("thing")) > 1 or t.shape != "series"])
    parts = learn_parts(tables, drp) if drp else None
    return Chain(drp, parts) if parts else None
