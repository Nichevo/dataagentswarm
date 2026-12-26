"""The range of a forecast, all the way down to what is bought.

One plan says one number for each week. But sales will be higher or lower, more is used than the recipe says, batches fail in part, and
suppliers are late. So the brains look up how large each of those surprises was in the past, and play the next weeks many times:

    each week in each future     the company makes its forecast again from what was sold, makes the DRP, the production plan and the MRP
                                 again by the rules that were learned, and buys, makes and ships what they say
    each future                  another surprise from the past, for sales, for usage, for batches and for suppliers

What is bought in nearly every future is safe to order. What is only bought in some of them can wait until the week in which it has to
be decided. And with one kind of surprise at a time, it becomes clear which of them the range comes from.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from answering import pattern, shape_of_year, wave
from planning import earlier, facts_about, find_balance, place_of, sheet
from understanding import averaged, longer, some

SURPRISES = ("sales", "usage", "batches", "suppliers")
WINDOWS = (2, 4, 8, 13, 26)                             # weeks of sales that a company could take the average of, for its next forecast


@dataclass
class Habits:
    """How far things were from the plan."""
    sales: np.ndarray                                   # moments in the past x items and places x weeks: what customers wanted, against what the forecast of that moment said
    window: int                                         # the forecast follows the average of so many weeks
    recent: np.ndarray                                  # what was wanted in the last of those weeks, without the shape of the year
    shape: np.ndarray                                   # the shape of the year in the weeks to come, for each item and place
    trucks: list                                        # for each item and place, how many weeks longer its trucks took
    usage: np.ndarray                                   # for each part, how much is used for each one that the recipe says
    batches: np.ndarray                                 # for each part, how much comes out for each one that was expected
    spread: tuple                                       # how much usage and batches differ from week to week
    late: list                                          # for each part, how many weeks later than planned each order came


def go_on(x, shape, weeks):
    """A forecast that goes on after its last week: at the level of its last eight weeks, with the shape of the year."""
    n, last = x.shape[1], min(8, x.shape[1])
    level = x[:, -last:].sum(axis=1) / np.maximum(shape[:, n - last:n].sum(axis=1), 1e-9)
    return np.concatenate([x[:, :weeks], level[:, None] * shape[:, n:weeks]], axis=1)


def year_of(y, dates):
    """The shape of the year for each column of y, for y itself and for the dates to come. With less than three years of months, one smooth wave says more than a number for each month."""
    seen = pattern(y, dates)
    if all((x == 1).all() for x in seen) and (year := shape_of_year(y)) is not None:
        return tuple(np.clip(wave(d) @ year, .2, None) for d in (y.index, dates))
    return seen


def record_of(tables, m):
    """The file that says what really happened to the parts, as (stock, came in, was used, was started), or None."""
    for t in tables:
        if t.shape == "series" and len(t.columns("thing")) == 1 and len(t.columns("level", "amount", "ahead")) >= 4:
            s = sheet(t)
            if s.dates[-1] < m.sheet.dates[0] and (b := find_balance(s)):
                rest = [c for c in s.x if c not in (b.left, *b.comes_in, *b.goes_out)]
                at = pd.Series(range(len(s.rows)), s.rows.iloc[:, 0].astype(str)).reindex(m.names.astype(str))
                if len(rest) == 1 and at.notna().all():
                    return tuple(s.x[c][at.to_numpy(int)] for c in (b.left, b.comes_in[0], b.goes_out[0], rest[0])), s.dates
    return None


def lateness(tables, m, dates):
    """For each part, how many weeks later than the plan expects each order came."""
    names, late = pd.Series(range(len(m.names)), m.names.astype(str)), [np.zeros(1, int) for _ in m.names]
    bought = ~m.recipe.any(axis=1)
    for t in tables:
        key = next((c for c in t.columns("thing") if t.rows[c].astype(str).isin(names.index[bought]).mean() > .98), None) if t.shape == "events" else None
        days = sorted((c for c in t.rows if pd.api.types.is_datetime64_any_dtype(t.rows[c])), key=lambda c: t.rows[c].median())
        if key is None or len(days) < 2:
            continue
        done = t.rows.dropna(subset=days)                                       # what did not come yet would only pull the dates apart
        days = sorted(days, key=lambda c: done[c].median())
        week = lambda c: pd.Series(dates.searchsorted(t.rows[c], "right") - 1, t.rows.index).where(t.rows[c].notna() & (t.rows[c] >= dates[0]))
        rows = names[t.rows[key].astype(str)].to_numpy()
        longer_than = (week(days[-1]) - week(days[0])).to_numpy() - m.takes[rows]
        for p in np.unique(rows):
            mine = longer_than[(rows == p) & ~np.isnan(longer_than)]
            late[p] = np.maximum(mine, 0).astype(int) if len(mine) else late[p]
    return late


def habits(tables, chain, past, weeks):
    """Everything that was different from the plan in the past. `weeks` is how far the futures go."""
    drp, m, n = chain.drp, chain.parts, len(past.dates)
    # Sales: at many moments in the past, what if the forecast of that week had been kept? It knows the time of year, so that needs a shape for the right group of items
    rows, step = drp.rules["sells"][0], drp.sheet.dates[-1] - drp.sheet.dates[-2]
    ahead = drp.sheet.dates.append(pd.DatetimeIndex([drp.sheet.dates[-1] + (pd.DateOffset(months=k) if step.days > 27 else k * step) for k in range(1, 80)]))
    moments = np.arange(min(8, n // 4), n - weeks + 1) if n - weeks > 8 else np.arange(n // 4, max(n - weeks // 2, n // 4 + 1))
    best = np.inf
    for by, g in ({"everything": np.zeros(len(rows), int)} | {k: pd.factorize(v)[0] for k, v in facts_about(drp.sheet, tables, rows)[1].items()}).items():
        if g.min() < 0 or g.max() > len(rows) / 5:
            continue
        shapes = np.concatenate(year_of(pd.DataFrame(np.stack([past.wanted[g == k].sum(axis=0) for k in range(g.max() + 1)], axis=1), past.dates), ahead)).T[g]
        paths, off = np.ones((len(moments), len(rows), weeks)), 0
        for k, o in enumerate(moments):
            real, said = past.wanted[:, o:o + weeks], past.forecast[:, [o]] / shapes[:, [o]] * shapes[:, o:min(o + weeks, n)]
            paths[k, :, :real.shape[1]] = np.where(said > 0, real / np.maximum(said, 1e-9), 1)
            off += np.abs(real.sum(axis=1) - said.sum(axis=1)).sum() / real.sum() / len(moments)
        if off < best:
            best, shape, sales = off, shapes, paths
    level = past.forecast / shape[:, :n]
    flat = past.wanted / shape[:, :n]
    rolling = {k: pd.DataFrame(flat.T).rolling(k).mean().shift().to_numpy().T for k in WINDOWS if k < n // 2}
    follows = lambda k: np.nanmedian(np.abs((x := np.where(rolling[k] > 0, level / rolling[k], np.nan)) / np.nanmedian(x, axis=1, keepdims=True) - 1))
    window = min(rolling, key=follows)
    # Materials
    usage, batches, spread, late = np.ones(len(m.names)), np.ones(len(m.names)), (0., 0.), [np.zeros(1, int)] * len(m.names)
    if found := record_of(tables, m):
        (_, came, used, started), dates = found
        says, fed = m.recipe.T @ started, m.recipe.any(axis=0)
        made = m.recipe.any(axis=1)
        expected = np.stack([np.concatenate([np.zeros(k), x[:len(x) - k]]) for x, k in zip(started / m.more[:, None], m.takes)])
        usage[fed], batches[made] = (used.sum(axis=1) / np.maximum(says.sum(axis=1), 1e-9))[fed], (came[:, 10:].sum(axis=1) / np.maximum(expected[:, 10:].sum(axis=1), 1e-9))[made]
        differ = lambda x, y, on: 1.48 * float(np.nanmedian(np.abs(np.where(y[on] > 0, x[on] / np.maximum(y[on], 1e-9), np.nan) / np.maximum(x[on].sum(axis=1) / np.maximum(y[on].sum(axis=1), 1e-9), 1e-9)[:, None] - 1)))
        spread, late = (min(differ(used, says, fed), .3), min(differ(came[:, 10:], expected[:, 10:], made), .3)), lateness(tables, m, dates.append(m.sheet.dates))
    return Habits(sales, window, flat[:, -window:], shape[:, n:], past.longer, np.clip(usage, .5, 2), np.clip(batches, .5, 1.2), spread, late)


@dataclass
class Futures:
    """What happened in each future: futures x parts x weeks."""
    bought: np.ndarray                                  # what is ordered or started
    stock: np.ndarray
    short: np.ndarray                                   # was there too little of it for what production wanted to make?
    used: np.ndarray
    sales: np.ndarray                                   # futures x things that are sold (as parts) x weeks: what customers wanted
    served: np.ndarray                                  # futures: the share of it that they got


def play(chain, h, many=60, weeks=26, look=36, on=SURPRISES, seed=0):
    """Plays the next weeks many times. `on` says which surprises there are. The others are as they usually are on average."""
    rng, drp, m = np.random.default_rng(seed), chain.drp, chain.parts
    (rows, sells, _), (hub, feeds, _) = drp.rules["sells"], drp.rules["feeds others"]
    sells, feeds = (replace(rule, first=drp.weeks[r] + drp.closed(r)) for r, rule in ((rows, sells), (hub, feeds)))        # in another week, the first truck can come earlier than in the plan of today
    shown, parts, end = drp.demand().shape[1], len(m.names), weeks + look + 30
    # What customers want, and what the forecast makes of it
    base, wide = go_on(drp.sheet.x[drp.expected][rows], h.shape, weeks + look), lambda x: np.broadcast_to(x, (many, *x.shape)).reshape(-1, *x.shape[1:]).copy()
    higher = longer((drp.demand()[rows].sum(axis=0) / np.maximum(drp.sheet.x[drp.expected][rows].sum(axis=0), 1e-9))[None], look)[0]       # if orders in hand count as well
    pick = rng.integers(0, len(h.sales), many)
    paths = h.sales[pick] if "sales" in on else np.broadcast_to(h.sales.mean(axis=0), (many, *h.sales.shape[1:]))
    wanted = np.round(base[:, :weeks] * paths).reshape(-1, weeks)
    flat = np.concatenate([wide(h.recent), wanted / wide(h.shape[:, :weeks])], axis=1)
    follow = lambda t: np.where((now := flat[:, :h.window].mean(axis=1)) > 0, flat[:, t:t + h.window].mean(axis=1) / np.maximum(now, 1e-9), 1)
    # Where everything is
    item, to_hub = drp.sheet.rows.iloc[:, 1 - place_of(drp.sheet.rows)].to_numpy(), None
    to_hub = np.array([[a == b for b in item[rows]] for a in item[hub]], float)
    start_with = lambda x: np.concatenate([x, np.zeros((len(x), end - x.shape[1]))], axis=1)
    shelf, depot, have = wide(drp.stock[rows]), wide(drp.stock[hub]), np.repeat(m.stock[None], many, axis=0)
    road, road_real = (wide(start_with(drp.due[rows])) for _ in range(2))
    making = wide(start_with(drp.due[hub]))
    booked = np.repeat(start_with(m.due)[None], many, axis=0)
    coming, closed = np.zeros(booked.shape), drp.closed(rows)
    late = lambda: np.stack([rng.choice(x, many) if "suppliers" in on else np.full(many, round(np.mean(x))) for x in h.late], axis=1)
    f_at, p_at = np.arange(many)[:, None], np.arange(parts)[None]
    for w in range(shown):                                                                          # what is on order already can be late as well
        np.add.at(coming, (f_at, p_at, w + late()), booked[:, :, w])
    overdue, road_over, making_over = np.zeros((many, parts)), np.zeros(len(shelf)), 0
    out = wide(np.concatenate([drp.sheet.x[drp.ship][rows][:, :closed], np.zeros((len(rows), end))], axis=1))
    decided = np.repeat(np.concatenate([m.column(m.start)[:, :max(m.fixed.max(), 1)], np.zeros((parts, end))], axis=1)[None], many, axis=0)
    many_rows = lambda rule, size: averaged(some(rule, np.tile(np.arange(size), many)), shown)
    sells, feeds, made, bought = many_rows(sells, len(rows)), many_rows(feeds, len(hub)), m.recipe.any(axis=1), chain.bought
    use, get = (lambda: rng.normal(1, h.spread[0], (many, parts)) * h.usage if "usage" in on else np.repeat(h.usage[None], many, axis=0)), (lambda: rng.normal(1, h.spread[1], (many, parts)) * h.batches if "batches" in on else np.repeat(h.batches[None], many, axis=0))
    log, served = {k: np.zeros((many, parts, weeks)) for k in ("bought", "stock", "short", "used")}, np.zeros(len(shelf))
    trucks = [np.asarray(x) for x in h.trucks]
    asks = np.flatnonzero(m.asked >= 0)
    of_hub = np.array([list(hub).index(r) for r in m.asked[asks]])
    for t in range(weeks):
        # The plans of this week
        demand = np.round(wide(base[:, t:t + look]) * follow(t)[:, None] * higher, 1)
        due = road[:, t:t + look].copy()
        due[:, 0] += road_over
        ship = earlier(sells.run(demand, shelf, due, t)[0], np.tile(drp.weeks[rows], many))
        out[:, t + closed] = ship[:, closed]
        ship[:, :closed] = out[:, t:t + closed]
        need = np.einsum("ir,frw->fiw", to_hub, ship.reshape(many, len(rows), look)).reshape(-1, look)
        hub_ship = earlier(feeds.run(need, depot, making[:, t:t + look], t)[0], np.tile(drp.weeks[hub], many)).reshape(many, len(hub), look)
        needed, due = np.zeros((many, parts, look)), booked[:, :, t:t + look].copy()
        needed[:, asks] = hub_ship[:, of_hub]
        due[:, :, 0] += overdue
        start = chain.steps(needed, have, due, decided[:, :, t:t + max(m.fixed.max(), 1)], m.recipe, t)["start"]
        for p in range(parts):
            decided[:, p, t + m.fixed[p]] = start[:, p, m.fixed[p]]
        # What really happens
        have = have + coming[:, :, t]
        overdue = overdue + booked[:, :, t] - coming[:, :, t]
        begin, usage = decided[:, :, t].copy(), use()
        for level in m.levels:
            mine = level[made[level]]
            if len(mine):
                want = begin[:, mine] @ m.recipe[mine] * usage
                share = np.minimum(1, np.where(want > 0, have / np.maximum(want, 1e-9), 1))
                runs = np.stack([share[:, m.recipe[p] > 0].min(axis=1) for p in mine], axis=1)
                begin[:, mine] = np.floor(begin[:, mine] * runs * 10) / 10
                take = np.minimum(begin[:, mine] @ m.recipe[mine] * usage, have)
                have = have - take
                log["short"][:, :, t] += share < .98
                log["used"][:, :, t] += take
        log["bought"][:, :, t] = begin
        amount = np.round(begin / m.more, 1)
        np.add.at(booked, (f_at, p_at, t + np.maximum(m.takes, 1)[None]), amount)
        np.add.at(coming, (f_at, p_at, t + np.maximum(m.takes, 1)[None] + np.where(made, 0, late())), np.round(np.where(made, amount * get(), amount), 1))
        sent = np.minimum(np.floor(have[:, asks]), np.round(hub_ship[:, of_hub, 0]))
        have[:, asks] -= sent
        depot = depot + making[:, t]
        flat_hub = (np.arange(many)[:, None] * len(hub) + of_hub).ravel()
        making[flat_hub, t + np.tile(drp.weeks[hub][of_hub], many)] += sent.ravel()
        ask = out[:, t] if closed else ship[:, 0]
        total = np.einsum("ir,fr->fi", to_hub, ask.reshape(many, -1))
        share = np.minimum(1, depot.reshape(many, -1) / np.maximum(total, 1e-9)) @ to_hub
        go = np.floor(ask * share.ravel() + 1e-9)
        depot = depot - np.einsum("ir,fr->fi", to_hub, go.reshape(many, -1)).ravel()
        takes = np.tile(drp.weeks[rows], many)
        road[np.arange(len(go)), t + takes] += go
        road_real[np.arange(len(go)), t + takes + np.stack([rng.choice(x, many) for x in trucks], axis=1).ravel()] += go
        road_over = road_over + road[:, t] - road_real[:, t]
        shelf = shelf + road_real[:, t]
        sold = np.minimum(shelf, wanted[:, t])
        shelf, served = shelf - sold, served + sold
        log["stock"][:, :, t] = have
    customers = np.zeros((many, parts, weeks))
    customers[:, asks] = np.einsum("ir,frw->fiw", to_hub, wanted.reshape(many, len(rows), weeks))[:, of_hub]
    return Futures(log["bought"], log["stock"], log["short"], log["used"], customers, served.reshape(many, -1).sum(axis=1) / np.maximum(customers.sum(axis=(1, 2)), 1e-9))


# What it means for a person

LOW, HIGH = .1, .9                                      # the range holds eight of ten futures
WIDER = 1.6                                             # the past of one company only holds a few half years, and the rules are never learned perfectly. So the range is made wider, by a factor that was right for twenty practice companies


def ranges(x):
    """Low, middle and high of a total that builds up over the weeks: 3 x parts x weeks."""
    low, middle, high = np.quantile(x.cumsum(axis=2), [LOW, .5, HIGH], axis=0)
    low, high = middle - (middle - low) * WIDER, middle + (high - middle) * WIDER
    low = np.maximum.accumulate(np.maximum(low, 0), axis=1)                                             # what is ordered stays ordered, so neither end can fall
    return np.stack([low, middle, np.minimum.accumulate(high[:, ::-1], axis=1)[:, ::-1]])


def blame(chain, h, weeks=26, many=60, seed=0, **more):
    """How much of the range comes from each kind of surprise? Each is played on its own, and shares are of the squares, as these add up. Sources x parts."""
    alone = np.stack([play(chain, h, many, weeks, on=(source,), seed=seed, **more).bought.sum(axis=2).var(axis=0) for source in SURPRISES])
    return np.where(alone.sum(axis=0) > 0, alone / np.maximum(alone.sum(axis=0), 1e-9), np.nan)        # nothing to blame if it is the same in every future


def goes_into(m):
    """How much of each part one piece of each other part takes, with everything in between: part x part."""
    one = m.recipe * m.more[:, None]
    return np.linalg.inv(np.eye(len(one)) - one)


def driven_by(chain, futures):
    """Whose sales make the need for each part go up and down? Items x parts, as shares of the range."""
    each = futures.sales.sum(axis=2)[:, :, None] * goes_into(chain.parts)
    total = each.sum(axis=1)
    off = lambda x: x - x.mean(axis=0)
    return (off(each) * off(total)[:, None]).mean(axis=0) / np.maximum(total.var(axis=0), 1e-9)
