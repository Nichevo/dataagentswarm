"""Learns the plan for what is made and bought: who asks for each part, how much of it goes into what, how long it takes, and by which rule."""
from dataclasses import replace

import numpy as np
import pandas as pd

from .balance import SURE, before, find_balance, find_start
from .chain import Parts
from .limits import Again, find_limits, pick
from .lines import roundest
from .plans import NEAR, Setting, longer, sheet, some
from .rules import facts_about, learn_rule


def learn_parts(tables, places=None):
    """Finds the plan for parts among the tables, and works out how the system that wrote it works. `places` is the plan with items and places, if there is one. None if there is no plan for parts."""
    for t in tables:
        if t.shape != "series" or len(t.columns("thing")) != 1 or len(t.columns("ahead", "amount", "level")) < 3:
            continue
        s, others = sheet(t), [o for o in tables if o is not t]
        if (places and s.dates[-1] <= places.sheet.dates[0]) or not (balance := find_balance(s, before(s, tables, t))):
            continue
        arrive = goes_on(s, balance.comes_in)
        found = find_start(s, s.x[arrive], [c for c in s.x if c not in (balance.left, *balance.comes_in, *balance.goes_out)])
        if not found:
            continue
        start, takes, more, fixed, clear = found
        takes = takes_of_the_rest(s, takes, clear, others)
        needed = np.max([s.x[c] for c in balance.goes_out], axis=0)
        asked = who_asks(s, needed, places) if places else np.full(len(s.rows), -1)
        recipe, told, links = find_recipe(s, needed, s.x[start], others, set(np.flatnonzero(asked >= 0)))
        parts = Parts(t.name, s, balance, arrive, start, takes, more, fixed, recipe, asked, in_order(recipe), told=told, links=links)
        for mine in parts.levels:                       # within a level, what is made has other rules than what is bought
            if len(mine):
                parts.fixed[mine] = np.bincount(parts.fixed[mine]).argmax()
                find_rule(parts, mine, others, recipe[mine].any())
        return parts


def goes_on(s, columns):
    """Of the columns with what comes in, the one that goes on until the end of the plan. The others are on their way already."""
    return max(columns, key=lambda c: (s.x[c][:, -len(s.dates) // 3:] > 0).mean())


def who_asks(s, needed, places):
    """For each part the row of the other plan that asks for it: there, exactly this much leaves in each week."""
    names, item = s.rows.iloc[:, 0].astype(str), pd.Series(places.item).astype(str)
    rows = places.rules["feeds others"][0] if "feeds others" in places.rules else np.arange(len(item))
    asked, leaves, at = np.full(len(names), -1), places.sheet.x[places.start], places.sheet.dates.get_indexer(s.dates)
    for p, name in enumerate(names):
        for r in rows[(item.iloc[rows] == name).to_numpy()]:
            if (at >= 0).any() and np.mean(np.abs(leaves[r, at[at >= 0]] - needed[p, at >= 0]) <= NEAR) >= SURE:
                asked[p] = r
    return asked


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
        if right(now @ start, p) >= SURE:                                       # half an explanation is none
            recipe[:, p] = now
            told += [(source, names[q], names[p], float(was[q]), float(now[q])) for q in range(n) if abs(was[q] - now[q]) > .02 * max(was[q], now[q])]
    return recipe, told, source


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


def find_rule(parts, rows, tables, made=True):
    """The rule for some parts. If it does not write the same plan again, and the parts are made here, some lines may be full: then a limit is tried for each line of each group."""
    s, needed, real, left = parts.sheet, parts.demand(), parts.sheet.x[parts.arrive], parts.sheet.x[parts.balance.left]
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
