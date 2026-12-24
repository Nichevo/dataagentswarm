"""A made-up company with six years of files: a factory, containers, a warehouse and eight stores.

Stores open and close, and items come and go. The factory plans eight weeks ahead and hardly ever makes all of it, and what
it did not make stays open as an order. Some sizes are missing in the list of items, and a few have a zero too many.

`make` returns the files as anybody would find them, and `true` with what really happened, also in the weeks after today.
"""
from types import SimpleNamespace

import numpy as np
import pandas as pd

YEARS, AHEAD, FROZEN = 6, 8, 8                                  # weeks to look ahead, and weeks for which the production plan is fixed
W = YEARS * 52 + 1
LAST = pd.Timestamp("2026-06-22")                               # the Monday of the last week in the files
STORES = [f"Store {c}" for c in "ABCDEFGH"]
LONG = dict(mm=1000, cm=100, m=1)                               # how many go in a metre


def make(seed, back=0, items=160):
    """`back` weeks earlier than the last week, the same company: the files then end there."""
    rng, n, s, weeks = np.random.default_rng(seed), items, len(STORES), W + AHEAD
    week = pd.date_range(LAST - pd.Timedelta(weeks=W - 1), periods=weeks, freq="7D")
    today = W - 1 - back
    line, family = np.arange(n) % 4, rng.integers(0, 6, n)

    # who sells what, and when
    first = np.where(rng.random(n) < .45, 0, rng.integers(1, weeks + 16, n))
    last = np.where(rng.random(n) < .5, weeks + 100, first + rng.integers(60, 260, n))
    opened, closed = np.where(np.arange(s) < 5, 0, rng.integers(40, W - 60, s)), np.full(s, weeks)
    closed[rng.integers(0, 5)] = rng.integers(W // 2, W - 10)
    keeps = rng.random((s, n)) < rng.uniform(.6, .95, (s, 1))
    t = np.arange(weeks)
    on = keeps[None] & ((t[:, None] >= first) & (t[:, None] < last))[:, None] & ((t[:, None] >= opened) & (t[:, None] < closed))[:, :, None]
    level = np.exp(rng.normal(3.4, .8, n)) * rng.uniform(.5, 1.5, (s, 1))
    season = 1 + rng.uniform(.05, .3, 6)[family] * np.sin(2 * np.pi * (t[:, None] / 52.18 - rng.random(6)[family]))
    growth = np.exp(np.cumsum(rng.normal(rng.normal(0, .001), .012, (weeks, 1)), 0))
    want = rng.poisson(level * (season * growth)[:, None] * on)

    # sizes: a carton holds a few pieces
    heavy = bool(rng.random() < .35)
    size = np.stack([rng.uniform(25, 60, n), rng.uniform(18, 40, n), rng.uniform(10, 40, n)], 1).round(1) / 100
    each = rng.choice([1, 2, 4, 6, 12], n)
    kilos = size.prod(1) * np.exp(rng.normal(np.log(1150 if heavy else 210), .25, n))
    volume, weight = size.prod(1) / each, kilos / each
    by_piece = bool(rng.random() < .3)                          # the list gives the size of one piece, or that of a carton. It does not say which

    # the factory, the containers and the warehouse
    share = np.clip(rng.uniform(.78, 1, 4) + np.cumsum(rng.normal(0, .004, (weeks, 4)), 0), .6, 1.02)
    down = np.where(rng.random((weeks, 4)) < .03, rng.uniform(.2, .6, (weeks, 4)), 1)
    done = np.clip(share * down * np.exp(rng.normal(0, .05, (weeks, 4))), 0, 1.05)[:, line] * np.exp(rng.normal(0, .06, (weeks, n)))
    fill, spare = rng.uniform(.74, .86), rng.uniform(1.08, 1.25, 4)
    usual = lambda w: want[max(w - 12, 0):w + 1].sum(1).mean(0) if w else want[:4].sum(1).mean(0)
    weekly = want[:8].sum(1).mean(0)
    store, house, ready = np.ceil(4 * want[:8].mean(0)), np.ceil(8 * weekly), np.zeros(n)
    plan, made, orders, queue = np.zeros((weeks + FROZEN + 1, n)), np.zeros((weeks, n)), [], [[] for _ in range(n)]
    coming, sent, trip = np.zeros((weeks + 20, n)), np.zeros((weeks, n)), np.zeros(weeks, int)
    teu, open_, late, sold, held, stocked = np.zeros(weeks), np.zeros((weeks, n)), np.zeros((weeks, n)), np.zeros((weeks, s, n)), np.zeros((weeks, s, n)), np.zeros((weeks, n))
    for i in range(n):                                          # what was on order when the files began
        for k in range(FROZEN + 1):
            plan[k, i] = np.ceil(weekly[i])
            if weekly[i] > 0:
                orders.append([i, np.ceil(weekly[i]), k - FROZEN - 1, -1]); queue[i].append(len(orders) - 1)
        coming[:6, i] = np.ceil(weekly[i])
    open_now = np.array([sum(orders[o][1] for o in q) for q in queue], float)
    for w in range(weeks):
        house += coming[w]
        need = np.maximum(np.ceil(4 * want[max(w - 8, 0):w + 1].mean(0)) * on[w] - store, 0)
        give = np.floor(need * np.minimum(1, house / np.maximum(need.sum(0), 1)))
        store, house = store + give, house - give.sum(0)
        sold[w] = np.minimum(want[w], store)
        store = np.where(on[w], store - sold[w], 0)             # what is left when an item or a store stops is cleared
        held[w], stocked[w], u = store, house, usual(w) * ((t[w] < last - 16) & (t[w] >= first - 16))
        soon = (first - t[w] > 0) & (first - t[w] <= 16)
        u = np.where(soon, (level * (keeps & (opened <= w)[:, None] & (closed > w)[:, None])).sum(0) * .8, u)
        order = np.ceil(np.maximum(20 * u - house - ready - coming[w + 1:].sum(0) - open_now, 0))
        for i in np.flatnonzero(order > np.maximum(u, 10)):
            orders.append([i, order[i], w, -1]); queue[i].append(len(orders) - 1); open_now[i] += order[i]
        ahead = np.maximum(open_now - ready - plan[w:w + FROZEN].sum(0), 0)
        for k in range(4):                                      # a line can only make so much, and may work longer when it is far behind
            mine = line == k
            behind = open_now[mine].sum() / max(u[mine].sum(), 1)
            most = u[mine].sum() * (spare[k] + .1 * np.clip(behind - 10, 0, 4))
            plan[w + FROZEN, mine] = np.ceil(ahead[mine] * min(1, most / max(ahead[mine].sum(), 1)))
        made[w] = np.round(plan[w] * done[w])
        ready += made[w]
        for i in range(n):
            while queue[i] and orders[queue[i][0]][1] <= ready[i]:
                o = orders[queue[i].pop(0)]
                o[3] = w; ready[i] -= o[1]; open_now[i] -= o[1]; sent[w, i] += o[1]
            open_[w, i], late[w, i] = open_now[i], sum(orders[q][1] for q in queue[i] if orders[q][2] + 10 < w)
        trip[w] = rng.integers(5, 8)
        coming[w + trip[w]] += sent[w]
        room = 33 * (fill + rng.uniform(-.06, .06))
        teu[w] = np.ceil(max((sent[w] * volume).sum() / room, (sent[w] * weight).sum() / 26000))

    # the files, as they are on the last day of this week
    unit, says = rng.choice(list(LONG)), bool(rng.random() < .5)
    typed = size / (each[:, None] ** (1 / 3) if by_piece else 1) * LONG[unit]
    missing, wrong = rng.random(n) < .08, rng.random(n) < .02
    typed[wrong, 0] *= 10
    typed[missing] = np.nan
    names = [f"{c}_{unit}" if says else c for c in ("length", "width", "height")]
    T, sku, day = today + 1, np.array([f"P{4000 + 7 * i}" for i in range(n)]), lambda w, d: week[0] + pd.to_timedelta(7 * np.asarray(w) + d, unit="D")
    a, b, c = np.nonzero(on[:T])
    sales = pd.DataFrame(dict(week=week[a], store=np.array(STORES)[b], sku=sku[c], units=sold[a, b, c].astype(int)))
    places = np.concatenate([held, stocked[:, None]], 1)
    x, y, z = np.nonzero(np.concatenate([on, stocked[:, None] > 0], 1)[:T])
    stock = pd.DataFrame(dict(week=week[x], place=np.array(STORES + ["Warehouse"])[y], sku=sku[z], on_hand=places[x, y, z].astype(int)))
    p, q = np.nonzero(plan[:T + AHEAD] > 0)
    book = pd.DataFrame(orders, columns=["i", "units", "w", "out"])
    book = book[(book.w <= today) & ((book.out >= 0) | (book.w >= 0))]
    d1, d2 = rng.integers(0, 5, len(book)), rng.integers(5, 7, len(book))
    here = (book.out + trip[book.out.clip(0, weeks - 1)]).to_numpy()
    gone = ((book.out >= 0) & (book.out <= today)).to_numpy()
    files = dict(
        sales=sales, stock=stock,
        items=pd.DataFrame(dict(sku=sku, family=[f"family {f}" for f in family], line=[f"line {k + 1}" for k in line], **{h: typed[:, j].round(3) for j, h in enumerate(names)}, weight_kg=(weight if by_piece else kilos).round(3), per_carton=each)),
        production=pd.DataFrame(dict(week=week[p], sku=sku[q], planned=plan[p, q].astype(int), made=np.where(p < T, made[np.minimum(p, weeks - 1), q], np.nan))),
        orders=pd.DataFrame(dict(ref=[f"O{10000 + k}" for k in range(len(book))], sku=sku[book.i], units=book.units.astype(int), ordered=day(book.w, d1), promised=day(book.w + 10, 6),
                                 shipped=pd.Series(day(book.out.clip(lower=0), d2)).where(gone).to_numpy(), arrived=pd.Series(day(here, 0)).where(gone & (here <= today)).to_numpy())),
        containers=pd.DataFrame(dict(week=week[:T], teu=teu[:T].astype(int))))
    true = SimpleNamespace(today=today, week=week, sku=sku, sold=sold, held=places, on=on, open=open_, late=late, made=made, plan=plan, teu=teu, sent=sent, volume=volume, weight=weight, trip=trip, by_piece=by_piece,
                           share=share, missing=missing, wrong=wrong, heavy=heavy, unit=unit, line=line, orders=book)
    return files, true


if __name__ == "__main__":
    import time
    for seed in range(1, 4):
        began = time.time(); files, true = make(seed); T = true.today
        print(seed, f"{time.time() - began:.1f} s", {k: len(v) for k, v in files.items()}, "TEU a week", true.teu[T - 51:T + 1].mean().round(1), "ahead", true.teu[T + 1:].sum(), "heavy" if true.heavy else "",
              "\n   weeks open", (true.open[[60, 160, 260, T]].sum(1) / true.sold[[60, 160, 260, T]].sum((1, 2))).round(1), "late", (true.late[[60, 160, 260, T]].sum(1) / true.open[[60, 160, 260, T]].sum(1)).round(2),
              "made of plan", (true.made[T - 51:T + 1].sum() / true.plan[T - 51:T + 1].sum()).round(2), "stock in weeks", (true.held[[60, 160, 260, T]].sum((1, 2)) / true.sold[[60, 160, 260, T]].sum((1, 2))).round(1),
              "sold of wanted?", "items sold", [(true.sold[w - 3:w + 1].sum((0, 1)) > 0).sum() for w in (T - 260, T - 52, T)])
