"""Connector: finds what moves with what, between files and columns.

Reads   tables, columns, things, reading, and the rows of every file
Writes  connections, and the kind of a column if a connection makes it certain
Cares   about links that really hold, and not about coincidences

    in and out    a level changes by what comes in and what goes out
    goes into     one set of amounts is made up of another, along the links in a file
    plan for      something that was known in advance follows something that really happened
    forecast of   a column that already is a forecast of another one
    moves         when this is unusually high, so is that, far more than on the wrong dates

Every rule is learned from the earlier part of the history, and only counts if it also holds for the rest.
"""
from itertools import product

import numpy as np
import pandas as pd

from ..tools.layouts import figure
from ..tools.sums import recipes
from ..tools.words import a_list

LUCK = 5                                        # how many times further than usual something must be before it is not luck
SLICE = 300                                     # things to look at if there are many more. What holds for these holds for the others
SURE = .9                                       # share of the changes that has to be explained
LEARN = .7                                      # share of the history to learn from


def work(run):
    run_ = Connector(run)
    looks = [(run_.in_and_out, n) for n in run.numbers("amount", "level") if not n.events] + [(run_.goes_into, name) for name in run.names() if run.table(name).shape == "links"]
    looks += [(run_.plan_for, n) for n in run.numbers("ahead")] + [(run_.forecast_of, n) for n in run.numbers("amount", "level") if not n.events]
    looks += [(run_.moves, n) for n in run.numbers("amount", "level", "ahead") if not n.events]

    def one(k):
        look, about = looks[k]
        try:
            return look(about), None
        except Exception as error:              # one look that fails is no reason to give up the others
            return [], error
    found = run.share("looks", range(len(looks)), one)
    rows, failed = [r for some, _ in found for r in some], [error for _, error in found if error]
    if failed and not rows:
        raise failed[0]
    for (look, link), (some, error) in zip(looks, found):
        if look == run_.goes_into and not some and not error and link not in {*run.read("reading").file, *run.read("rules")["list"].dropna()}:       # the Mapper or the Rule learner may know
            read = a_list([c.replace("_", " ") for c in run.table(link).rows], 5)
            run.ask("Connector", link, f"What is {link} for? {f'It was read as a list of {read}, and the' if read else 'The'} numbers in the other files do not follow it, so it is not used.")
    no = {(b.about, b.says) for b in run.read("beliefs").itertuples() if b.kind == "link" and b.yours == "no"} | {(about, says) for kind, about, says in run.taken_out() if kind == "link"}
    rows = [r for r in rows if (r[1], f"{r[0]}: {r[2]}") not in no]                                   # a person said that this one is wrong
    called = {r[2] for r in rows if r[0] == "forecast of" and figure(r[2].rpartition(".")[2]) == "forecast"}                                              # and what is called a forecast fills no stock
    rows = [r for r in rows if not (r[0] == "in and out" and r[2] in called)]
    balance = [(r[1], r[2]) for r in rows if r[0] == "in and out"]
    rows = [r for r in rows if not (r[0] == "forecast of" and any((level, r[1]) in balance and (level, r[2]) in balance for level, _ in balance))]          # who leaves is not a forecast of who comes
    plans = {r[2] for r in rows if r[0] in ("plan for", "forecast of")}
    run.write("connections", [r for r in rows if not (r[0] == "moves" and r[2] in plans)], "found")          # a plan is not an outside influence
    for kind, number, other, *_ in [r for r in rows if r[0] == "in and out"]:                        # now it is certain what is a level
        for name, is_ in (number, "level"), (other, "amount"):
            t = next((t for t in map(run.table, run.names()) if t.shape == "series" and name.startswith(t.name + ".") and name[len(t.name) + 1:] in t.rows), None)
            if t is not None:
                t.kind[name[len(t.name) + 1:]] = is_
                t.unsure.discard(name[len(t.name) + 1:])
    run.describe([run.table(name) for name in run.names()])


def explained(x, y):
    return 1 - ((y - x) ** 2).sum() / max((y ** 2).sum(), 1e-9)


def usual(y, window=4):
    """What a simple recent average would have said."""
    return y.rolling(window, min_periods=1).mean().shift()


def miss(forecast, real):
    both = (forecast.notna() & real.notna()).to_numpy()
    return np.abs(forecast - real).to_numpy()[both].sum() / max(np.abs(real.to_numpy()[both]).sum(), 1e-9)


class Connector:
    def __init__(self, run):
        self.run, self.today = run, run.today

    def some(self, n):
        """Dates x things, with no more things than needed to see how numbers hang together. They are spread evenly."""
        x = self.run.wide(n)
        return x if x.shape[1] <= SLICE else x.iloc[:, np.linspace(0, x.shape[1] - 1, SLICE).round().astype(int)]

    def row(self, kind, n, other, size, strength, how=""):
        return kind, str(n), str(other), "|".join(other.things), size, strength, how

    def in_and_out(self, level):
        """Is each change in this number the sum of other numbers?"""
        have = self.some(level)
        grid, step = have.index, self.run.step(level)
        others = [n for n in self.run.flows(level, step) if (n.table, n.column) != (level.table, level.column)]
        best, seen = (0, [], None), {}

        def put(n, late):                                               # on the dates and for the things of this number
            if (n, late) not in seen:
                seen[n, late] = self.run.wide(n, grid, late).reindex(columns=have.columns).fillna(0).to_numpy()
            return seen[n, late]
        # Dates may mark the start or the end of a step. The first half may lack things that started before the files did.
        for skip, late, ahead in product((0, len(grid) // 2), (False, True), (False, True)):
            if skip and best[0] > SURE:
                break
            change = have.diff().shift(-1 if ahead else 0)
            use = change.notna().to_numpy() & (grid <= self.today)[:, None]
            use[-1] = use[:skip] = False
            if use.any(axis=1).sum() < 12 or not others:                # too few steps to be sure of anything
                continue
            y, x = change.to_numpy()[use], np.stack([put(n, late)[use] for n in others], axis=1)
            cut, keep = int(LEARN * len(y)), [i for i in range(len(others)) if x[:, i].any()]
            if not y[cut:].any():                                       # it never changes, so nothing can explain why it does
                continue
            fit = lambda k: explained(x[cut:, k] @ np.linalg.lstsq(x[:cut, k], y[:cut], rcond=None)[0], y[cut:]) if k else 0
            score = fit(keep)
            while len(keep) > 1:                                        # drop whatever is not needed
                trials = [fit([i for i in keep if i != j]) for j in keep]
                if max(trials) < score - .01:
                    break
                keep.pop(int(np.argmax(trials)))
                score = max(trials)
            if score > best[0] + 1e-6 and len(y) >= 10 * len(keep):     # with little to go on, enough numbers can explain anything
                best = score, list(zip([others[i] for i in keep], np.linalg.lstsq(x[:, keep], y, rcond=None)[0])), "opening" if ahead else "closing"
        return [self.row("in and out", level, n, size, best[0], best[2]) for n, size in best[1]] if best[0] > SURE else []

    def goes_into(self, link):
        """For one file of links: which amounts on one side are made up of which amounts on the other?"""
        t, found, run = self.run.table(link), [], self.run
        for a, b in ((a, b) for a in t.columns("thing") for b in t.columns("thing") if a != b):
            fa, fb = run.family(link, a), run.family(link, b)
            for target in [n for n in run.numbers("amount", "level") if not n.events and [run.family(n.table, c) for c in n.things] == [fb]]:
                y = run.wide(target)
                y = y[y.notna().any(axis=1)].fillna(0)
                for source in run.flows(type(target)(link, "", "", (a,)), run.step(target)):
                    x = run.wide(source, y.index).fillna(0)
                    cut = int(LEARN * len(y))
                    if fa == fb and source.table == target.table or cut < 8:
                        continue
                    mix = recipes(x[:cut], y[:cut], t.rows, a, b)
                    wrong, simple = miss(pd.DataFrame(x.to_numpy()[cut:] @ mix, y.index[cut:], y.columns), y[cut:]), miss(usual(y)[cut:], y[cut:])
                    if wrong < .6 * simple:
                        found.append((wrong, target, source, wrong / simple))
        if found:
            _, target, source, share = min(found, key=lambda f: f[0])
            return [self.row("goes into", target, source, 1, 1 - share, f"{link}|{source.things[0]}")]
        return []

    def plan_for(self, plan):
        """What really happened that this plan was about."""
        p, run, found = self.some(plan), self.run, []
        p = p[p.index <= self.today]
        for real in run.flows(plan, run.step(plan)) if len(p) >= 5 else []:                 # otherwise it only says what is still to come
            r = run.wide(real, p.index).reindex(columns=p.columns)
            r = r[r.notna().any(axis=1)].fillna(0)
            if len(r) < 5:
                continue
            q, half = p.reindex(r.index), len(r) // 2
            wrong, simple = miss(q[half:] * (r[:half].sum() / q[:half].sum().replace(0, np.nan)), r[half:]), miss(usual(r)[half:], r[half:])
            if .3 < r.sum().sum() / max(q.sum().sum(), 1e-9) < 3 and wrong < .8 * simple:
                found.append((wrong, real, r.sum().sum() / q.sum().sum(), 1 - wrong / simple))
        if not found:
            return []
        _, real, ratio, strength = min(found, key=lambda f: f[0])
        return [("plan for", str(real), str(plan), "|".join(plan.things), ratio, strength, "|".join(real.things))]

    def forecast_of(self, real):
        """Is there already a forecast of this number, in the same file? It has about the same size, is smoother, and does about as well as a recent average."""
        y = self.some(real).dropna(how="all")
        y, found = y[y.index <= self.today], []
        rough = lambda z: z.diff().abs().sum().sum() / max(z.sum().sum(), 1e-9)
        for n in self.run.numbers("amount", "level", "ahead") if len(y) >= 12 else []:
            if n.table != real.table or n.column == real.column or n.events:
                continue
            x = self.run.wide(n).reindex(index=y.index, columns=y.columns)
            ratio = y.sum() / x.sum().replace(0, np.nan)
            even = lambda z: (z / z.mean().replace(0, np.nan) - 1).to_numpy().ravel()
            both, called = np.isfinite(even(x) + even(y)), figure(n.column) == "forecast"               # if its name says so, it may be a bad one
            if both.sum() < 12 or not called and np.corrcoef(even(x)[both], even(y)[both])[0, 1] < max(.1, 3 / np.sqrt(len(y))):         # it has to go up and down with it
                continue
            if .4 < ratio.median() < 2.5 and rough(x) < .8 * rough(y) and (wrong := miss(x * ratio, y)) < (2 if called else 1.1) * miss(usual(y), y):
                found.append((wrong, n, ratio.median()))
        return [self.row("forecast of", real, best[1], best[2], 1 - best[0])] if (best := min(found, key=lambda f: f[0], default=None)) else []

    def moves(self, driver):
        """Everything that this outside influence moves. Such a thing either concerns everything or is known in advance."""
        run, out = self.run, []
        ahead = run.table(driver.table).kind[driver.column] == "ahead"
        for n in run.flows(driver) if ahead or not driver.things else []:
            if (n.table, n.column) == (driver.table, driver.column) or not (n.things or run.table(n.table).columns("thing")):
                continue
            strength, slope = self.together(driver, n)
            if strength:
                out.append(("moves", str(n), str(driver), "|".join(driver.things), slope, strength, "|".join(n.things)))
        return out

    def together(self, driver, n):
        """Are the two unusual at the same times? They must line up far better on the right dates than they do on wrong ones. Returns how well they do, and how much 1 more of the driver adds, as a share."""
        run = self.run
        steps = [max(run.table(k.table).step, 1) for k in (driver, n)]
        grid = pd.DatetimeIndex(np.unique(run.table((driver if steps[0] >= steps[1] else n).table).rows[(driver if steps[0] >= steps[1] else n).when].dropna()))
        grid = grid[grid <= self.today - pd.Timedelta(days=max(steps) - 1)]
        if len(grid) < 20:
            return 0., 0.
        x, y = run.wide(driver, grid, average=True), run.wide(n, grid).fillna(0)
        y = y / y.mean().replace(0, np.nan)
        if not driver.things:
            y.columns = x.columns
        both = x.columns.intersection(y.columns)
        both = both[np.linspace(0, len(both) - 1, min(len(both), SLICE)).round().astype(int)] if len(both) else both
        x, y = (np.ascontiguousarray(unusual(z[both], max(steps)), float) for z in (x, y))
        sides = [(np.nan_to_num(z), (~np.isnan(z)).astype(float), np.nan_to_num(z) ** 2) for z in (x, y)]           # for sums over what is known on both sides

        def link(late, other=1):
            a, on_a, square_a = (z[late:] if late > 0 else z[:len(z) + late] for z in sides[0])
            b, on_b, square_b = (z[:len(z) - late] if late > 0 else z[-late:] for z in sides[other])
            total = lambda p, q: np.dot(p.ravel(), q.ravel())
            if (many := total(on_a, on_b)) <= 5:
                return 0.
            mean_a, mean_b = total(a, on_b) / many, total(on_a, b) / many
            spread = np.sqrt(max(total(square_a, on_b) / many - mean_a ** 2, 0) * max(total(on_a, square_b) / many - mean_b ** 2, 0))
            return (total(a, b) / many - mean_a * mean_b) / spread if spread > 1e-12 else 0.
        strength, most = link(0), min(60, len(grid) // 2, round(300 / max(steps)))                 # less than a year, as some things come back every year
        # What happens every month lines up again a month later. That much is to be expected, and only the rest is luck.
        wrong_dates = [link(k) - strength * link(k, 0) for late in range(5, most + 1) for k in (late, -late)] if abs(strength) > .02 else []
        if len(wrong_dates) < 10 or abs(strength) < LUCK * np.std(wrong_dates):
            return 0., 0.
        use = ~np.isnan(x) & ~np.isnan(y)
        return strength, (x[use] * y[use]).sum() / max((x[use] ** 2).sum(), 1e-9)


def unusual(x, step):
    """How far each value is from its own surroundings, once the shape of the week and the year is taken out."""
    if step < 2:
        x = x / x.groupby(x.index.dayofweek).transform("mean").replace(0, np.nan) * x.mean()
    if (x.index[-1] - x.index[0]).days >= 540 and x.shape[1]:
        angle = 2 * np.pi * x.index.dayofyear.to_numpy() / 365.25
        wave = np.stack([np.ones(len(x)), np.sin(angle), np.cos(angle)], axis=1)
        x = x - wave[:, 1:] @ np.linalg.lstsq(wave, np.nan_to_num(np.where(x.isna(), x.mean(), x)), rcond=None)[0][1:]
    return x - x.rolling(9, center=True, min_periods=5).mean()
