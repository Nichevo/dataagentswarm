"""Forecasting raw materials from finished goods: how much of the recipe do you need?

A made-up factory makes 1,000 items from 200 raw materials, which takes about 8,000
recipe lines. The recipe file is not perfect: lines are missing, some quantities are out
of date, and it says nothing about what is lost while making.

Each raw material is forecast 12 weeks ahead in several ways, from three starting weeks.
Every way uses the same simple forecast: recent average x yearly pattern.

    python raw_materials.py --seeds 1 2 3 4 5
    python raw_materials.py --seeds 1 2 3 4 5 --churn 0         no item ever starts or ends
    python raw_materials.py --seeds 1 2 3 4 5 --noise .1        messier records of what was used
"""
import argparse
import json
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

ITEMS, FAMILIES, MATERIALS = 1000, 10, 200
INGREDIENTS = 150                       # the first 150 materials are weighed out, the last 50 are packs and cartons
STARTS, AHEAD = (132, 144, 156), 12     # weeks of history behind each forecast, and weeks forecast
SPAN = max(STARTS) + AHEAD + 12
NEW = 26                                # an item counts as new for this many weeks after its launch
SHARES = (0, .1, .2, .5, 1)
T = np.arange(SPAN)


def make_recipes(rng, family):
    """Quantity of each raw material in one unit of each item. A few flavours are in most items, most are in few."""
    recipe = np.zeros((ITEMS, MATERIALS))
    popular = lambda n: np.arange(1, n + 1) ** -1.5 / (np.arange(1, n + 1) ** -1.5).sum()
    pick = lambda n, few, many: rng.choice(n, rng.integers(few, many + 1), replace=False, p=popular(n))
    for i, f in enumerate(family):
        recipe[i, 3 * f + rng.integers(3)] = rng.uniform(.2, 1)                     # a base from its family
        for m in pick(10, 2, 4):
            recipe[i, 30 + 10 * f + m] = np.exp(rng.normal(-4, .8))                 # flavours from its family
        for m in pick(20, 1, 3):
            recipe[i, 130 + m] = np.exp(rng.normal(-3, .8))                         # ingredients any family can use
        recipe[i, 150 + 4 * f + rng.integers(4)] = 1                                # a pack
        recipe[i, 190 + rng.integers(10)] = 1 / rng.choice([6, 12, 24])             # a share of a carton
    return recipe


def batches(sales, makes, every):
    """Each batch is made two weeks before the sales it covers."""
    total = np.concatenate([np.zeros((ITEMS, 1)), np.cumsum(sales, axis=1)], axis=1)
    upto = lambda week: np.take_along_axis(total, np.minimum(week, SPAN), axis=1)
    return makes * (upto(T + 2 + every[:, None]) - upto(np.broadcast_to(T + 2, sales.shape)))


def make_factory(rng, churn=1., noise=.03):
    family = np.arange(ITEMS) % FAMILIES
    level = np.exp(rng.normal(5, 1.4, ITEMS))                                       # units a week, all stores together
    swing, peak = rng.uniform(.1, .5, FAMILIES), rng.uniform(0, 52, FAMILIES)
    season = 1 + swing[:, None] * np.sin(2 * np.pi * (T - peak[:, None]) / 52)
    drift = np.exp(np.cumsum(rng.normal(0, .03, (ITEMS, SPAN)), axis=1))            # each item's popularity wanders
    launch = np.where(rng.random(ITEMS) < .35 * churn, rng.integers(1, SPAN, ITEMS), 0)
    end = np.where(rng.random(ITEMS) < .25 * churn, rng.integers(1, SPAN, ITEMS), SPAN + 99)
    end = np.maximum(end, launch + 26)
    sold_now = (T >= launch[:, None]) & (T < end[:, None])
    sales = level[:, None] * season[family] * drift * sold_now * np.exp(rng.normal(-.02, .2, (ITEMS, SPAN)))
    every = np.array([1, 2, 4, 8])[np.argsort(np.argsort(-level)) * 4 // ITEMS]     # big sellers are made weekly
    makes = (T + rng.integers(0, 8, ITEMS)[:, None]) % every[:, None] == 0
    made = batches(sales, makes, every) * np.exp(rng.normal(0, .1, sales.shape))

    # Recipes change over time, and the file does not always keep up.
    first = make_recipes(rng, family)
    used = first > 0
    changes = used & (np.arange(MATERIALS) < INGREDIENTS) & (rng.random(used.shape) < .2)
    when = np.where(changes, rng.integers(10, SPAN - 24, used.shape), 10 ** 6)
    then = np.where(changes, first * rng.uniform(.6, 1.4, used.shape), first)
    lost = np.where(np.arange(MATERIALS) < INGREDIENTS, rng.uniform(.02, .12, MATERIALS), rng.uniform(.01, .04, MATERIALS))
    use = np.stack([made[:, w] @ np.where(w >= when, then, first) for w in range(SPAN)], axis=1)
    use = use * (1 + lost[:, None]) * np.exp(rng.normal(0, noise, use.shape))
    planned = level * drift[np.arange(ITEMS), np.minimum(launch, SPAN - 1)] * np.exp(rng.normal(-.08, .4, ITEMS))
    return dict(family=family, sales=sales, made=made, makes=makes, every=every, launch=launch, end=end, planned=planned,
                first=first, then=then, when=when, lost=lost, use=use, used=used,
                not_updated=rng.random(used.shape) < .5, missing=rng.random(used.shape) < .05)


def yearly_pattern(history):
    """One smooth wave per row, fitted to each week's ratio to its 52-week average."""
    run = np.concatenate([np.zeros((len(history), 1)), np.cumsum(history, axis=1)], axis=1)
    average = (run[:, 52:] - run[:, :-52]) / 52
    week = np.arange(average.shape[1]) + 26
    ratio = np.where(average > 0, history[:, week] / np.maximum(average, 1e-9), 1)
    wave = lambda w: np.stack([np.ones(len(w)), np.sin(2 * np.pi * w / 52), np.cos(2 * np.pi * w / 52)], axis=1)
    fit = np.linalg.lstsq(wave(week), ratio.T, rcond=None)[0]
    return np.maximum((wave(T) @ (fit / fit[:1])).T, .2)


def recent_times_pattern(history, pattern, window=8):
    """The simple forecast. Of 8, 16, 26 and 52 recent weeks, 8 was best for a material's own history."""
    now = history.shape[1]
    return (history[:, -window:] / pattern[:, now - window:now]).mean(axis=1)[:, None] * pattern[:, now:now + AHEAD]


def forecast_sales(f, now, knows_launches=True):
    sales, launched = f["sales"], f["launch"] < now
    pattern = yearly_pattern(np.stack([sales[f["family"] == k, :now].sum(axis=0) for k in range(FAMILIES)]))[f["family"]]
    weeks = np.arange(now - 13, now)
    on_sale = weeks >= f["launch"][:, None]
    level = (sales[:, weeks] / pattern[:, weeks] * on_sale).sum(axis=1) / np.maximum(on_sale.sum(axis=1), 1)
    ahead = np.where(launched, level, f["planned"])[:, None] * pattern
    if knows_launches:
        ahead = ahead * (T >= f["launch"][:, None]) * (T < f["end"][:, None])
    else:
        ahead = ahead * (launched & (f["end"] > now))[:, None]
    return np.where(T < now, sales, ahead)


def make_plan(f, now, knows_launches=True):
    """When each item will be made, and how much, to cover the sales forecast."""
    return batches(forecast_sales(f, now, knows_launches), f["makes"], f["every"])[:, now:now + AHEAD]


def error_by_month(forecast, real):
    """Total miss over 4-week blocks, as a percent of the real total. One number per row."""
    months = lambda x: x.reshape(len(x), -1, 4).sum(axis=2)
    return 100 * np.abs(months(forecast) - months(real)).sum(axis=1) / real.sum(axis=1)


def learn(made, use, allowed):
    """Work out quantities from what was made and what was used. No quantity can be negative."""
    recipe = np.zeros((made.shape[0], len(use)))
    for m in range(len(use)):
        recipe[allowed[:, m], m] = nnls(made[allowed[:, m]].T, use[m], maxiter=20000)[0]
    return recipe


def one_dataset(seed, churn=1., noise=.03):
    f = make_factory(np.random.default_rng(seed), churn, noise)
    errors, short, changing, items, told_lines = {}, {}, [], [], []
    biggest = {share: [] for share in SHARES}
    for now in STARTS:
        use, made, real = f["use"][:, :now], f["made"][:, :now], f["use"][:, now:now + AHEAD]
        true = np.where(now > f["when"], f["then"], f["first"])
        written = np.where(f["not_updated"], f["first"], true) * ~f["missing"]
        listed = written > 0                                    # which items use which material, and nothing else
        plan, blind = make_plan(f, now), make_plan(f, now, knows_launches=False)
        pattern = yearly_pattern(use)

        def corrected(recipe, plan=plan):
            """Scale each material by what was really used over the last 13 weeks, against what the recipe expected."""
            expected = (recipe.T @ made[:, -13:]).sum(axis=1)
            return np.where(expected > 0, use[:, -13:].sum(axis=1) / np.maximum(expected, 1e-9), 1)[:, None] * (recipe.T @ plan)

        def score(name, forecast):
            errors.setdefault(name, []).append(error_by_month(forecast, real))
            short.setdefault(name, []).append((real - forecast).sum(axis=1) / real.mean(axis=1))

        score("own history", recent_times_pattern(use, pattern))
        score("recipe file as it comes", written.T @ plan)
        score("recipe file, corrected by what was really used", corrected(written))
        score("same, but not told about launches and endings", corrected(written, blind))
        score("perfect recipe", (true.T @ plan) * (1 + f["lost"][:, None]))
        score("perfect recipe and perfect make plan", (true.T @ f["made"][:, now:now + AHEAD]) * (1 + f["lost"][:, None]))

        # Without the recipe file: learn quantities from the last two years.
        new = (f["launch"] > 0) & (f["launch"] >= now - NEW) & (f["launch"] < now + AHEAD)
        told = written * new[:, None]
        rest = np.maximum(use - told.T @ made, 0)
        anyone, families = np.ones_like(listed), np.eye(FAMILIES)[f["family"]]
        score("which items use it, quantities learned", corrected(learn(made[:, -104:], use[:, -104:], listed)))
        score("same, plus quantities for new items only",
              corrected(told + learn(made[:, -104:], rest[:, -104:], listed & ~new[:, None])))
        score("nothing given, everything learned", corrected(learn(made, use, anyone)))
        score("average recipe per family, learned", corrected(families @ learn(families.T @ made[:, -104:], use[:, -104:], anyone[:FAMILIES])))
        told_lines.append((told > 0).sum())

        # Quantities for the biggest items only. What they do not explain is forecast from its own history.
        rank = np.argsort(np.argsort(-made[:, -52:].sum(axis=1)))
        for share in SHARES:
            part = written * (rank < share * ITEMS)[:, None]
            leftover = recent_times_pattern(use - part.T @ made, pattern)
            score(f"biggest {share}", np.maximum(part.T @ plan + leftover, 0))
            biggest[share].append((part > 0).sum())

        # How hard are the finished goods themselves? Only items on sale throughout are counted.
        window, settled = slice(now, now + AHEAD), (f["launch"] < now - 13) & (f["end"] > now + AHEAD)
        items.append(error_by_month(forecast_sales(f, now)[settled, window], f["sales"][settled, window]).mean())
        # Which materials depend on items that are starting or ending? The plan and the list are enough to tell.
        near = lambda week: (week >= now - 13) & (week < now + AHEAD)
        units, moving = made[:, -13:].sum(axis=1) + plan.sum(axis=1), near(f["launch"]) | near(f["end"])
        changing.append((listed.T @ (units * moving)) / np.maximum(listed.T @ units, 1e-9))

    error, stock = lambda n: np.mean(errors[n]), lambda n: np.quantile(short[n], .98)
    names = [n for n in errors if not n.startswith("biggest")]
    changing = np.array(changing)
    compare = ("own history", "recipe file, corrected by what was really used", "same, plus quantities for new items only")
    group = {"under 2%": changing < .02, "2 to 10%": (changing >= .02) & (changing < .1), "10% or more": changing >= .1}
    return dict(recipe_lines=int(f["used"].sum()), quantities_for_new_items=np.mean(told_lines), finished_goods_error_percent=np.mean(items),
                error_percent={n: error(n) for n in names}, safety_stock_weeks={n: stock(n) for n in names},
                error_by_share_of_use_from_items_starting_or_ending={
                    g: dict(percent_of_materials=100 * k.mean()) | {n: np.array(errors[n])[k].mean() for n in compare}
                    for g, k in group.items() if k.any()},
                quantities_for_the_biggest_items=[
                    dict(percent_of_items=100 * s, quantities=np.mean(biggest[s]), error_percent=error(f"biggest {s}"),
                         safety_stock_weeks=stock(f"biggest {s}")) for s in SHARES])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--churn", type=float, default=1., help="how often items start and end: 1 means about 10%% start and 7%% end each year")
    parser.add_argument("--noise", type=float, default=.03, help="weekly error in the record of what was used")
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    with Pool(min(4, len(args.seeds))) as pool:
        results = {f"seed-{s}": r for s, r in zip(args.seeds, pool.map(partial(one_dataset, churn=args.churn, noise=args.noise), args.seeds))}
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 2)), indent=1)
    print(text)
    if args.save:
        args.save.write_text(text + "\n")


if __name__ == "__main__":
    main()
