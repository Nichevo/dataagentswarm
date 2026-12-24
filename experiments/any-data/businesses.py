"""Eight made-up businesses, each a set of files with 3 years of history and 12 weeks of future.

    shops        sales, stock, deliveries, promotions, production and raw materials
    clinic       admissions, beds, waiting lists, operations and supplies
    water        pumping, tank levels, repairs, upkeep and chemicals
    help desk    tickets, open tickets, staff hours, logins and server requests
    bike hire    hires, bikes at each station, van moves, workshop repairs and parts
    farm         milk, animals, feed, feed orders, vet visits and harvest
    library      visits, loans, clubs, craft supplies, new books and staff hours. Closed on Sundays
    gym          members, visits, classes, kit, repairs and staff hours. Closed now and then, without a pattern

Each file comes with the truth about its columns, so the brains can be marked afterwards:

    when, start, stage, end     real dates          due     a promised date
    thing                       who, what or where  id      a different value on every row
    amount                      adds up over time   level   a reading at one moment
    ahead                       a plan, or anything else known in advance
    fixed, moved                belongs to one row, and adds up over rows

and about its connections, which the brains should find. Those marked "also" are true in a roundabout
way, such as promotions that move stock because they move sales. They are fine to find and fine to miss.

The brains were written against the first three. The others were new to them, and were tried in this order.
How they did the first time is kept in results/first-try.txt. What they showed up was then fixed, so the
last word is a run on versions of all eight that were never looked at before: see README.md.
"""
import numpy as np
import pandas as pd

TODAY = pd.Timestamp("2026-06-28")                      # a Sunday
BACK, AHEAD = 1092, 84                                  # days
DAY = pd.date_range(TODAY - pd.Timedelta(days=BACK - 1), TODAY + pd.Timedelta(days=AHEAD))
WEEK, D = DAY[::7], len(DAY)
W, TODAY_AT = len(WEEK), BACK - 1
MONTH = pd.date_range(DAY[0], DAY[-1], freq="MS")[:-1]  # full months only
YEAR = 2 * np.pi * np.arange(D) / 365.25


def yearly(rng, size):
    return 1 + size * np.sin(YEAR - rng.uniform(0, 2 * np.pi))


def weekday(rng, size):
    return np.tile(rng.dirichlet(np.full(7, 1 / size)) * 7, D // 7)


def wander(rng, size, n=D):
    """A slow drift around 1."""
    return np.exp(np.cumsum(rng.normal(0, size, n)))


def table(when, things, **numbers):
    """One row per date and thing. Each number is an array of dates x things (x more things)."""
    axes = [when, *things.values()]
    grid = pd.MultiIndex.from_product(axes, names=["when", *things]).to_frame(index=False)
    return grid.assign(**{name: np.asarray(x).ravel() for name, x in numbers.items()})


def jobs(rng, a_day, waits, promise=None, **labels):
    """Events with a start and one or more later dates.

    `waits` holds a function per stage, which turns the labels into (average, spread) in days.
    """
    start = np.repeat(np.arange(D), rng.poisson(np.broadcast_to(a_day, D)))
    n = len(start)
    rows = pd.DataFrame({name: rng.choice(values, n) for name, values in labels.items()})
    at, dates = start.astype(float), {"started": start}
    for i, wait in enumerate(waits):
        average, spread = wait(rows)
        at = at + np.maximum(rng.gamma(1 / spread ** 2, average * spread ** 2), 0)
        dates[f"stage{i + 1}"] = np.floor(at)
    if promise is not None:
        dates["due"] = start + promise(rows)
    for name, x in dates.items():
        rows[name] = DAY[0] + pd.to_timedelta(x, unit="D")
    return rows.assign(ref=rng.permutation(np.arange(10 ** 5, 10 ** 5 + n)))


def used_up(rng, made, parts, few, many, loss=.05, noise=.03):
    """Which part goes into what (the link file has no quantities), and how much of each part was used."""
    n, m = made.shape[1], len(parts)
    recipe = np.zeros((n, m))
    for i in range(n):
        recipe[i, rng.choice(m, rng.integers(few, many + 1), replace=False)] = 1
    for j in np.flatnonzero(recipe.sum(0) == 0):
        recipe[rng.integers(n), j] = 1
    quantity = recipe * np.exp(rng.normal(-1, .8, recipe.shape))
    return recipe, made @ quantity * (1 + loss) * np.exp(rng.normal(0, noise, (len(made), m)))


def links(recipe, a, b, names):
    i, j = np.nonzero(recipe)
    return pd.DataFrame({names[0]: np.array(a)[i], names[1]: np.array(b)[j]})


def follow_plan(rng, want, bias):
    """A plan rounded to whole tens, and what really happened."""
    plan = np.maximum(np.round(want * np.exp(rng.normal(0, .1, want.shape)) / 10) * 10, 10)
    return plan, np.round(plan * bias * np.exp(rng.normal(0, .08, want.shape)))


def by_month(real, rng, noise):
    """A monthly plan for something recorded daily: right on average for some things, and too high or too low for others."""
    total = np.stack([real[(DAY >= m) & (DAY < m + pd.offsets.MonthBegin())].sum(0) for m in MONTH])
    return np.round(total / rng.uniform(.8, 1.2, real.shape[1]) * np.exp(rng.normal(0, noise, total.shape)) / 10) * 10


def shops(rng, stores=4, items=25, cover=3, keep=None):
    """Can be made as large as you like: `shops(rng, 20, 1000)`. With a lower `cover`, in weeks, shelves are empty more often. What was really wanted is only put in `keep`."""
    s, n = stores, items
    stores, items, materials = [f"S{k}" for k in range(1, s + 1)], np.arange(1001, 1001 + n), [f"M{i:02d}" for i in range(1, 16)]
    season = np.stack([yearly(rng, .3)[::7] for _ in range(3)])[np.arange(n) % 3]                  # items x weeks
    discount = np.where(rng.random((W, n)) < .1, rng.choice([10, 20, 30], (W, n)), 0)
    level = np.exp(rng.normal(3, .7, n)) * rng.uniform(.5, 1.5, (s, 1))
    drift = np.exp(np.cumsum(rng.normal(0, .02, (W, s, n)), axis=0))
    demand = rng.poisson(level * season.T[:, None] * (1 + .04 * discount[:, None]) * drift)
    (keep if keep is not None else {})["wanted"] = demand
    supplier = rng.permutation(np.arange(n) % 5)
    to_ship, trip = rng.uniform(4, 20, 5)[supplier], rng.uniform(4, 20, 5)[supplier]
    promised = np.round((to_ship + trip) * rng.uniform(.6, 1.05, n))
    stock, coming, sold, held, orders = np.floor(level * 7), np.zeros((W + 40, s, n)), [], [], []
    for w in range(W):
        stock = stock + coming[w]
        sale = np.minimum(demand[w], np.floor(stock))
        stock = stock - sale
        sold.append(sale)
        held.append(stock)
        position = stock + coming[w + 1:].sum(0)
        for k, i in zip(*np.nonzero(position < level * ((to_ship + trip) / 7 + cover))):
            day = 7 * w + rng.integers(7)
            left = day + np.ceil(rng.gamma(6, to_ship[i] / 6))
            here = left + np.ceil(rng.gamma(20, trip[i] / 20))
            here = max(here, 7 * w + 7)
            units = np.ceil(level[k, i] * 5)
            coming[min(int(here) // 7, W + 39), k, i] += units
            orders.append((stores[k], items[i], units, day, day + promised[i], left, here))
    orders = pd.DataFrame(orders, columns=["store", "item", "units", "ordered", "promised", "shipped", "arrived"])
    for c in ("ordered", "promised", "shipped", "arrived"):
        orders[c] = DAY[0] + pd.to_timedelta(orders[c], unit="D")
    orders["ref"] = [f"PO-{70000 + k}" for k in rng.permutation(len(orders))]
    plan, made = follow_plan(rng, demand.sum(1) * 1.05 + 5, rng.uniform(.75, 1.05, n))
    recipe, used = used_up(rng, made, materials, 3, 6)
    euro = 1.1 * wander(rng, .01, W)
    return {
        "sales": (table(WEEK, dict(store=stores, item=items), units=np.array(sold)), dict(when="when", store="thing", item="thing", units="amount")),
        "stock": (table(WEEK, dict(store=stores, item=items), on_hand=np.array(held)), dict(when="when", store="thing", item="thing", on_hand="level")),
        "deliveries": (orders, dict(ref="id", store="thing", item="thing", units="fixed", ordered="start", promised="due", shipped="stage", arrived="end")),
        "promotions": (table(WEEK, dict(item=items), discount=discount), dict(when="when", item="thing", discount="ahead")),
        "production": (table(WEEK, dict(item=items), planned=plan, made=made), dict(when="when", item="thing", planned="ahead", made="amount")),
        "recipes": (links(recipe, items, materials, ("item", "material")), dict(item="thing", material="thing")),
        "items": (pd.DataFrame(dict(item=items, family=[f"family {k}" for k in np.arange(n) % 3], supplier=[f"supplier {k}" for k in supplier])),
                  dict(item="thing", family="thing", supplier="thing")),
        "materials": (table(WEEK, dict(material=materials), kilos=used.round(1)), dict(when="when", material="thing", kilos="amount")),
        "exchange rate": (pd.DataFrame(dict(when=WEEK, euro=euro.round(4))), dict(when="when", euro="level")),
    }, [("in and out", "stock.on_hand", "sales.units", "deliveries.units at arrived"), ("goes into", "production.made", "materials.kilos"),
        ("plan for", "production.planned", "production.made"), ("moves", "promotions.discount", "sales.units"),
        ("also", "moves", "promotions.discount", "stock", "deliveries", "production", "materials"), ("also", "goes into", "sales.units", "materials")]


def clinic(rng):
    wards, clinics = [f"Ward {c}" for c in "ABCDEF"], ["Eyes", "Hearts", "Hips", "Skin", "Lungs"]
    kinds, supplies = [f"OP{i}" for i in range(10, 22)], [f"K-{i}" for i in range(300, 314)]
    flu = np.clip(40 * (1 + np.sin(YEAR - 4)) * wander(rng, .05), 1, None)[::7]
    flu = flu * np.exp(rng.normal(0, .1, W))
    level, stay = rng.uniform(4, 15, 6), rng.uniform(2, 8, 6)
    came = rng.poisson(level * weekday(rng, .05)[:, None] * (1 + .006 * (np.repeat(flu, 7)[:, None] - 40)).clip(.3))
    went, beds, inside = np.zeros((D + 200, 6)), [], np.round(level * stay)
    for w in range(6):
        for d in np.repeat(np.arange(D), came[:, w]):
            went[d + int(rng.gamma(2, stay[w] / 2)), w] += 1
        for d in range(int(inside[w])):
            went[int(rng.gamma(2, stay[w] / 2)), w] += 1
    went = went[:D]
    beds = inside + np.cumsum(came - went, axis=0)
    slow, urgent = dict(zip(clinics, rng.uniform(15, 60, 5))), dict(urgent=.3, soon=.7, routine=1.3)
    waiting = jobs(rng, 5, [lambda r: (r.clinic.map(slow) * r.urgency.map(urgent), .4), lambda r: (r.clinic.map(slow) * .5, .5)],
                   lambda r: r.urgency.map(dict(urgent=14, soon=42, routine=90)), clinic=clinics, urgency=list(urgent))
    want = np.exp(rng.normal(3.5, .6, 12)) * yearly(rng, .15)[::7, None]
    plan, done = follow_plan(rng, want, rng.uniform(.7, 1, 12))
    recipe, used = used_up(rng, done, supplies, 2, 5)
    parking = rng.poisson(300 * weekday(rng, .1) * yearly(rng, .1))
    return {
        "admissions": (table(DAY, dict(ward=wards), admitted=came, discharged=went), dict(when="when", ward="thing", admitted="amount", discharged="amount")),
        "yearly plan": (table(MONTH, dict(ward=wards), expected=by_month(came, rng, .06)), dict(when="when", ward="thing", expected="ahead")),
        "beds": (table(DAY, dict(ward=wards), occupied=beds), dict(when="when", ward="thing", occupied="level")),
        "waiting list": (waiting.rename(columns=dict(started="referred", stage1="seen", stage2="treated", due="target")),
                         dict(ref="id", clinic="thing", urgency="thing", referred="start", target="due", seen="stage", treated="end")),
        "operations": (table(WEEK, dict(kind=kinds), booked=plan, done=done), dict(when="when", kind="thing", booked="ahead", done="amount")),
        "kits": (links(recipe, kinds, supplies, ("kind", "supply")), dict(kind="thing", supply="thing")),
        "supplies": (table(WEEK, dict(supply=supplies), used=used.round(1)), dict(when="when", supply="thing", used="amount")),
        "flu": (pd.DataFrame(dict(when=WEEK, cases=flu.round(1))), dict(when="when", cases="level")),
        "car park": (pd.DataFrame(dict(when=DAY, cars=parking)), dict(when="when", cars="amount")),
    }, [("in and out", "beds.occupied", "admissions.admitted", "admissions.discharged"), ("goes into", "operations.done", "supplies.used"),
        ("plan for", "operations.booked", "operations.done"), ("plan for", "yearly plan.expected", "admissions.admitted"),
        ("moves", "flu.cases", "admissions.admitted"), ("also", "moves", "flu.cases", "admissions", "beds"), ("also", "moves", "yearly plan.expected", "beds", "admissions")]


def water(rng):
    zones, works, chemicals = ["North", "East", "South", "West", "Hill"], ["Works 1", "Works 2", "Works 3", "Works 4"], ["chlorine", "lime", "alum", "fluoride", "carbon"]
    warm = 15 + 9 * np.sin(YEAR - 1.8)
    daily = np.zeros(D)
    for d in range(1, D):
        daily[d] = .75 * daily[d - 1] + rng.normal(0, 2)
    warm = warm + daily
    rain = np.where(rng.random(D) < .3, rng.gamma(1, 6, D), 0)
    use = rng.uniform(20, 80, 5) * weekday(rng, .02)[:, None] * (1 + .02 * (warm - 15)[:, None]) * np.exp(rng.normal(0, .04, (D, 5)))
    size, tank = use.mean(0) * 3, use.mean(0) * 2
    pumped, levels = [], []
    for d in range(D):
        levels.append(tank)                                     # read in the morning
        into = np.clip(use.mean(0) + .4 * (size * .7 - tank) + rng.normal(0, .08, 5) * use.mean(0), 0, None)
        tank = tank + into - use[d]
        pumped.append(into)
    hard = dict(zip(["leak", "burst", "meter"], [1, .4, 2]))
    repairs = jobs(rng, 4, [lambda r: (9 * r.fault.map(hard), .7), lambda r: (4 * r.fault.map(hard), .6)],
                   lambda r: r.fault.map(dict(leak=10, burst=5, meter=21)), zone=zones, fault=list(hard))
    hours = rng.uniform(150, 600, 5) * np.exp(rng.normal(0, .1, (len(MONTH), 5)))
    plan, real = follow_plan(rng, hours, rng.uniform(.8, 1.3, 5))
    treated = np.stack([rng.uniform(100, 600) * yearly(rng, .3)[::7] * wander(rng, .02, W) * np.exp(rng.normal(0, .08, W)) for _ in works], axis=1)
    recipe, used = used_up(rng, treated, chemicals, 2, 4, loss=0)
    price = 50 * wander(rng, .01)
    return {
        "zones": (table(DAY, dict(zone=zones), pumped=np.round(pumped, 2), used=use.round(2)), dict(when="when", zone="thing", pumped="amount", used="amount")),
        "tanks": (table(DAY, dict(zone=zones), level=np.round(levels, 2)), dict(when="when", zone="thing", level="level")),
        "weather": (pd.DataFrame(dict(when=DAY, warm=warm.round(1), rain=rain.round(1))), dict(when="when", warm="level", rain="amount")),
        "repairs": (repairs.rename(columns=dict(started="reported", stage1="crew_sent", stage2="fixed")),
                    dict(ref="id", zone="thing", fault="thing", reported="start", due="due", crew_sent="stage", fixed="end")),
        "upkeep": (table(MONTH, dict(zone=zones), planned=plan, real=real), dict(when="when", zone="thing", planned="ahead", real="amount")),
        "treatment": (links(recipe, works, chemicals, ("works", "chemical")), dict(works="thing", chemical="thing")),
        "treated": (table(WEEK, dict(works=works), volume=treated.round(1)), dict(when="when", works="thing", volume="amount")),
        "chemicals": (table(WEEK, dict(chemical=chemicals), kilos=used.round(1)), dict(when="when", chemical="thing", kilos="amount")),
        "share price": (pd.DataFrame(dict(when=DAY, price=price.round(2))), dict(when="when", price="level")),
    }, [("in and out", "tanks.level", "zones.pumped", "zones.used"), ("goes into", "treated.volume", "chemicals.kilos"),
        ("plan for", "upkeep.planned", "upkeep.real"), ("moves", "weather.warm", "zones.used"), ("also", "moves", "weather.warm", "zones", "tanks")]


def help_desk(rng):
    teams, products, servers = ["Red", "Blue", "Green", "Gold"], [f"P{i}" for i in range(1, 11)], [f"srv-{c}" for c in "abcdefgh"]
    releases = rng.poisson(2, W) + 6 * (rng.random(W) < .1)
    rate = 14 * weekday(rng, .1) * (1 + .12 * (np.repeat(releases, 7) - 2.6)).clip(.4)
    effort = dict(zip(teams, rng.uniform(4, 14, 4)))
    tickets = jobs(rng, rate, [lambda r: (r.team.map(effort) * .4, .9), lambda r: (r.team.map(effort), .7)],
                   lambda r: np.full(len(r), 7), team=teams, product=products)
    count = lambda c: np.stack([np.bincount(((tickets[c] - DAY[0]).dt.days)[tickets.team == t].clip(upper=D), minlength=D + 1)[:D] for t in teams], axis=1)
    backlog = 30 + np.cumsum(count("started") - count("stage2"), axis=0)
    hours = rng.uniform(150, 500, 4) * yearly(rng, .1)[::7, None]
    plan, real = follow_plan(rng, hours, rng.uniform(.75, 1.1, 4))
    users = np.stack([np.exp(rng.normal(3, .8)) * wander(rng, .03, W) * np.exp(rng.normal(0, .05, W)) for _ in products], axis=1)
    recipe, load = used_up(rng, users, servers, 2, 4, loss=0)
    price = .2 * wander(rng, .01, W)
    return {
        "tickets": (tickets.rename(columns=dict(started="opened", stage1="first_reply", stage2="closed")),
                    dict(ref="id", team="thing", product="thing", opened="start", due="due", first_reply="stage", closed="end")),
        "open tickets": (table(DAY, dict(team=teams), still_open=backlog), dict(when="when", team="thing", still_open="level")),
        "rota": (table(WEEK, dict(team=teams), rostered=plan, worked=real), dict(when="when", team="thing", rostered="ahead", worked="amount")),
        "logins": (table(WEEK, dict(product=products), logins=users.round(2)), dict(when="when", product="thing", logins="amount")),
        "runs on": (links(recipe, products, servers, ("product", "server")), dict(product="thing", server="thing")),
        "requests": (table(WEEK, dict(server=servers), requests=load.round(2)), dict(when="when", server="thing", requests="amount")),
        "releases": (pd.DataFrame(dict(when=WEEK, releases=releases)), dict(when="when", releases="ahead")),
        "power price": (pd.DataFrame(dict(when=WEEK, price=price.round(4))), dict(when="when", price="level")),
    }, [("in and out", "open tickets.still_open", "tickets.count at opened", "tickets.count at closed"), ("goes into", "logins.logins", "requests.requests"),
        ("plan for", "rota.rostered", "rota.worked"), ("moves", "releases.releases", "tickets.count at opened"),
        ("also", "moves", "releases.releases", "tickets", "open tickets")]


def bike_hire(rng):
    stations, kinds, parts = np.arange(501, 509), ["city", "electric", "cargo", "child", "tandem"], [f"part {i}" for i in range(1, 11)]
    rain = np.where(rng.random(D) < .35, rng.gamma(1, 6, D), 0)
    level = rng.uniform(20, 60, 8)
    pull = rng.dirichlet(np.full(8, 20))
    taken = rng.poisson(level * weekday(rng, .05)[:, None] * yearly(rng, .4)[:, None] * np.exp(-.03 * rain)[:, None])
    back = np.stack([rng.multinomial(n, pull) for n in taken.sum(1)])
    bikes, held, vans = np.full(8, 60.), [], []
    for d in range(D):
        bikes = bikes + back[d] - taken[d]
        while bikes.max() - bikes.min() > 25:
            a, b = bikes.argmax(), bikes.argmin()
            move = np.floor((bikes[a] - bikes[b]) / 2)
            bikes[a], bikes[b] = bikes[a] - move, bikes[b] + move
            vans.append((DAY[d], stations[a], stations[b], move))
        held.append(bikes.copy())
    vans = pd.DataFrame(vans, columns=["day", "origin", "goes_to", "bikes"]).assign(ref=lambda t: [f"V{k}" for k in rng.permutation(len(t))])
    hard = dict(zip(kinds, rng.uniform(5, 20, 5)))
    workshop = jobs(rng, 3, [lambda r: (r.kind.map(hard), .8), lambda r: (3 + 0 * r.kind.map(hard), .5)], None, kind=kinds)
    serviced = rng.poisson(rng.uniform(10, 60, 5) * yearly(rng, .3)[::7, None])
    recipe, used = used_up(rng, serviced, parts, 3, 6)
    petrol = 1.8 * wander(rng, .005)
    return {
        "hires": (table(DAY, dict(station=stations), taken=taken, returned=back), dict(when="when", station="thing", taken="amount", returned="amount")),
        "bikes": (table(DAY, dict(station=stations), at_close=np.array(held)), dict(when="when", station="thing", at_close="level")),
        "van moves": (vans, dict(ref="id", day="start", origin="thing", goes_to="thing", bikes="moved")),
        "workshop": (workshop.rename(columns=dict(started="reported", stage1="parts_in", stage2="back_in_use")),
                     dict(ref="id", kind="thing", reported="start", parts_in="stage", back_in_use="end")),
        "budget": (table(MONTH, dict(station=stations), hires=by_month(taken, rng, .06)), dict(when="when", station="thing", hires="ahead")),
        "parts list": (links(recipe, kinds, parts, ("kind", "part")), dict(kind="thing", part="thing")),
        "services": (table(WEEK, dict(kind=kinds), serviced=serviced), dict(when="when", kind="thing", serviced="amount")),
        "parts": (table(WEEK, dict(part=parts), used=used.round(1)), dict(when="when", part="thing", used="amount")),
        "weather": (pd.DataFrame(dict(when=DAY, rain=rain.round(1), petrol=petrol.round(3))), dict(when="when", rain="amount", petrol="level")),
    }, [("in and out", "bikes.at_close", "hires.taken", "hires.returned", "van moves.bikes", "van moves.bikes"),
        ("goes into", "services.serviced", "parts.used"), ("plan for", "budget.hires", "hires.taken"), ("moves", "weather.rain", "hires.taken"),
        ("also", "moves", "weather.rain", "hires", "bikes", "van moves"), ("also", "moves", "budget.hires", "hires", "bikes", "van moves")]


def farm(rng):
    herds, feeds = [f"herd {k}" for k in range(1, 7)], ["hay", "barley", "silage", "beet", "minerals"]
    fields = [f"F{k}" for k in range(11, 19)]
    hot = 16 + 8 * np.sin(YEAR - 1.7)
    extra = np.zeros(D)
    for d in range(1, D):
        extra[d] = .8 * extra[d - 1] + rng.normal(0, 2)
    hot, rain = hot + extra, np.where(rng.random(D) < .3, rng.gamma(1, 7, D), 0)
    animals = np.round(np.stack([rng.uniform(40, 150) * wander(rng, .006) for _ in herds], axis=1))
    milk = animals * rng.uniform(18, 30, 6) * yearly(rng, .1)[:, None] * (1 - .012 * (hot - 16))[:, None] * np.exp(rng.normal(0, .04, (D, 6)))
    recipe, fed = used_up(rng, animals, feeds, 2, 4, loss=0, noise=.05)
    order, days = fed.mean(0) * 25, rng.uniform(5, 18, 5)
    silo, coming, left, orders = order * 1.5, np.zeros((D + 200, 5)), [], []
    for d in range(D):
        silo = np.maximum(silo + coming[d] - fed[d], 0)
        fed[d] = np.where(silo > 0, fed[d], 0)
        left.append(silo)
        for f in np.flatnonzero(silo + coming[d + 1:].sum(0) < fed.mean(0) * (days + 12)):
            waits = 1 + rng.gamma(4, days[f] / 4)
            kilos = np.round(order[f] * rng.uniform(.8, 1.2), 1)
            coming[min(d + int(waits), D + 199), f] += kilos
            orders.append((feeds[f], kilos, DAY[d], DAY[d] + pd.Timedelta(days=round(days[f] * .8)), DAY[d] + pd.Timedelta(days=int(waits))))
    orders = pd.DataFrame(orders, columns=["feed", "kilos", "ordered", "promised", "came"]).assign(ref=lambda t: [f"FO{k}" for k in rng.permutation(len(t))])
    why = dict(zip(["hoof", "udder", "calving"], [12, 7, 3]))
    vet = jobs(rng, 1.5, [lambda r: (2 + 0 * r.reason.map(why), .6), lambda r: (r.reason.map(why), .5)], None, herd=herds, reason=list(why))
    want = rng.uniform(100, 500, 8) * (1 + .6 * np.sin(2 * np.pi * (MONTH.month.to_numpy() - 4) / 12))[:, None]
    plan, cut = follow_plan(rng, want, rng.uniform(.7, 1.1, 8))
    price = .4 * wander(rng, .01, W)
    weeks = np.array(left)[6::7]
    return {
        "milk": (table(DAY, dict(herd=herds), litres=milk.round()), dict(when="when", herd="thing", litres="amount")),
        "animals": (table(DAY, dict(herd=herds), animals=animals), dict(when="when", herd="thing", animals="level")),
        "ration": (links(recipe, herds, feeds, ("herd", "feed")), dict(herd="thing", feed="thing")),
        "fed": (table(DAY, dict(feed=feeds), kilos=fed.round(2)), dict(when="when", feed="thing", kilos="amount")),
        "feed store": (table(WEEK, dict(feed=feeds), kilos_left=weeks.round(1)), dict(when="when", feed="thing", kilos_left="level")),
        "feed orders": (orders, dict(ref="id", feed="thing", kilos="fixed", ordered="start", promised="due", came="end")),
        "vet": (vet.rename(columns=dict(started="called", stage1="seen", stage2="well_again")), dict(ref="id", herd="thing", reason="thing", called="start", seen="stage", well_again="end")),
        "harvest": (table(MONTH, dict(field=fields), planned=plan, cut=cut), dict(when="when", field="thing", planned="ahead", cut="amount")),
        "weather": (pd.DataFrame(dict(when=DAY, hot=hot.round(1), rain=rain.round(1))), dict(when="when", hot="level", rain="amount")),
        "milk price": (pd.DataFrame(dict(when=WEEK, price=price.round(3))), dict(when="when", price="level")),
    }, [("in and out", "feed store.kilos_left", "fed.kilos", "feed orders.kilos at came"), ("goes into", "animals.animals", "fed.kilos"),
        ("plan for", "harvest.planned", "harvest.cut"), ("moves", "weather.hot", "milk.litres")]


def library(rng):
    branches, kinds, area = ["Central", "Harbour", "Hillside", "Park", "Station"], ["book", "film", "game"], ["town", "coast", "coast", "town", "town"]
    clubs, craft = [f"club {k}" for k in range(1, 10)], ["card", "clay", "glue", "paint", "paper", "wool"]
    open_ = np.flatnonzero(DAY.dayofweek < 6)                                   # closed on Sundays
    school_out = np.zeros(D)
    for start in range(int(rng.integers(20, 60)), D, 91):                       # two weeks off, four times a year
        school_out[start:start + 14] = 1
    busy = weekday(rng, .08) * yearly(rng, .15) * (1 + .5 * school_out)
    people = rng.poisson(rng.uniform(80, 400, 5) * busy[:, None] * np.exp(rng.normal(0, .06, (D, 5))))
    limit = dict(book=21, film=7, game=14)
    rate = 24 * weekday(rng, .1) * (1 + .3 * school_out) * (DAY.dayofweek < 6)
    loans = jobs(rng, rate, [lambda r: (r.kind.map(limit) * .85, .45)], lambda r: r.kind.map(limit).to_numpy(), branch=branches, kind=kinds)
    out = lambda c: np.stack([np.bincount(((loans[c] - DAY[0]).dt.days)[loans.branch == b].clip(upper=D), minlength=D + 1)[:D] for b in branches], axis=1)
    lent = 80 + np.cumsum(out("started") - out("stage1"), axis=0)
    want = np.exp(rng.normal(3.2, .5, 9)) * (1 + .3 * np.sin(YEAR - rng.uniform(0, 6, 9)[:, None]).T)[::7]
    plan, came = follow_plan(rng, want, rng.uniform(.6, 1.05, 9))
    recipe, used = used_up(rng, came, craft, 2, 4)
    firm = dict(zip(["Alder", "Birch", "Cedar"], rng.uniform(8, 30, 3)))
    new = jobs(rng, .9, [lambda r: (r.publisher.map(firm), .4), lambda r: (6 + 0 * r.publisher.map(firm), .5)],
               lambda r: np.round(r.publisher.map(firm) * .8).to_numpy(), publisher=list(firm))
    new.insert(1, "copies", rng.integers(1, 9, len(new)) * 5)
    hours = rng.uniform(150, 260, 5) * np.exp(rng.normal(0, .05, (len(MONTH), 5)))
    rota, worked = follow_plan(rng, hours, rng.uniform(.85, 1.1, 5))
    warmth = np.cumsum(rng.normal(0, .3, D))
    warmth = 19 + (warmth - warmth.mean()) / warmth.std()
    fare = 2.5 * wander(rng, .01, W)
    return {
        "visits": (table(DAY[open_], dict(branch=branches), people=people[open_]), dict(when="when", branch="thing", people="amount")),
        "holidays": (pd.DataFrame(dict(when=DAY, school_out=school_out.astype(int))), dict(when="when", school_out="ahead")),
        "loans": (loans.rename(columns=dict(started="borrowed", stage1="returned")),
                  dict(ref="id", branch="thing", kind="thing", borrowed="start", due="due", returned="end")),
        "on loan": (table(DAY[open_], dict(branch=branches), lent_out=lent[open_]), dict(when="when", branch="thing", lent_out="level")),
        "branches": (pd.DataFrame(dict(branch=branches, area=area)), dict(branch="thing", area="thing")),
        "clubs": (table(WEEK, dict(club=clubs), booked=plan, came=came), dict(when="when", club="thing", booked="ahead", came="amount")),
        "club kits": (links(recipe, clubs, craft, ("club", "craft")), dict(club="thing", craft="thing")),
        "craft store": (table(WEEK, dict(craft=craft), used=used.round(1)), dict(when="when", craft="thing", used="amount")),
        "new books": (new.rename(columns=dict(started="ordered", stage1="arrived", stage2="on_shelf", due="promised")),
                      dict(ref="id", publisher="thing", copies="fixed", ordered="start", promised="due", arrived="stage", on_shelf="end")),
        "staff": (table(MONTH, dict(branch=branches), planned=rota, worked=worked), dict(when="when", branch="thing", planned="ahead", worked="amount")),
        "building": (pd.DataFrame(dict(when=DAY, warmth=warmth.round(1))), dict(when="when", warmth="level")),
        "bus fare": (pd.DataFrame(dict(when=WEEK, fare=fare.round(2))), dict(when="when", fare="level")),
    }, [("in and out", "on loan.lent_out", "loans.count at borrowed", "loans.count at returned"), ("goes into", "clubs.came", "craft store.used"),
        ("plan for", "clubs.booked", "clubs.came"), ("plan for", "staff.planned", "staff.worked"), ("moves", "holidays.school_out", "visits.people"),
        ("also", "moves", "holidays.school_out", "visits", "loans", "on loan")]


def gym(rng):
    sites, area = ["Beach", "Bridge", "Mill", "Tower"], ["east", "west", "west", "east"]
    classes, kit = ["boxing", "cycling", "dance", "pilates", "rowing", "yoga"], ["gloves", "mats", "spray", "tape", "towels"]
    shut = np.isin(np.arange(D), rng.choice(D - 2 * AHEAD, 26, replace=False))              # closed now and then, with no row in the file
    half_price = np.zeros(D)
    for start in np.cumsum(rng.integers(45, 110, 25)):                          # a week at half price, whenever it suits
        half_price[start:start + 7] = 1
    camp = (DAY.month == 8) & (DAY.day <= 15)                                   # every August, and in no file
    member = jobs(rng, 7 * yearly(rng, .3), [lambda r: (330 + 0 * r.index, .9)], None, site=sites, paid_by=["card", "bank", "cash"])
    out = lambda c: np.stack([np.bincount((member[c] - DAY[0]).dt.days[member.site == b].clip(upper=D), minlength=D + 1)[:D] for b in sites], axis=1)
    members = 300 + np.cumsum(out("started") - out("stage1"), axis=0)
    visits = members * rng.uniform(.25, .4, 4) * (weekday(rng, .15) * yearly(rng, .1) * (1 + .4 * half_price) * (1 + .5 * camp))[:, None]
    visits = rng.poisson(visits * np.exp(rng.normal(0, .06, (D, 4))))
    want = np.exp(rng.normal(3.3, .4, 6)) * yearly(rng, .2)[:, None] * np.stack([weekday(rng, .2) for _ in classes], axis=1)
    booked = np.maximum(np.round(want * np.exp(rng.normal(0, .1, want.shape))), 1)
    came = np.round(booked * rng.uniform(.65, .95, 6) * np.exp(rng.normal(0, .08, want.shape)))
    booked[TODAY_AT + 22:] = np.nan                                             # booking opens three weeks ahead
    recipe, used = used_up(rng, came.reshape(-1, 7, 6).sum(1), kit, 1, 3)
    broken = dict(zip(["bike", "treadmill", "rower"], rng.uniform(5, 25, 3)))
    repair = jobs(rng, .7, [lambda r: (r.machine.map(broken), .5), lambda r: (4 + 0 * r.machine.map(broken), .7)],
                  lambda r: np.round(r.machine.map(broken) * .7 + 2).to_numpy(), site=sites, machine=list(broken))
    hours = rng.uniform(90, 200, 4) * np.exp(rng.normal(0, .06, (W, 4)))
    rota, worked = follow_plan(rng, hours, rng.uniform(.85, 1.1, 4))
    pool, fee = np.zeros(D), 3 * wander(rng, .008, W)
    for d in range(1, D):
        pool[d] = .85 * pool[d - 1] + rng.normal(0, .3)
    open_ = np.flatnonzero(~shut)
    return {
        "visits": (table(DAY[open_], dict(site=sites), visits=visits[open_]), dict(when="when", site="thing", visits="amount")),
        "offers": (pd.DataFrame(dict(when=DAY, half_price=half_price.astype(int))), dict(when="when", half_price="ahead")),
        "memberships": (member.rename(columns=dict(started="joined", stage1="left")), dict(ref="id", site="thing", paid_by="thing", joined="start", left="end")),
        "members": (table(WEEK, dict(site=sites), members=members[6::7]), dict(when="when", site="thing", members="level")),
        "sites": (pd.DataFrame(dict(site=sites, area=area)), dict(site="thing", area="thing")),
        "classes": (table(DAY, {"class": classes}, booked=booked, came=came), {"when": "when", "class": "thing", "booked": "ahead", "came": "amount"}),
        "class kit": (links(recipe, classes, kit, ("class", "kit")), {"class": "thing", "kit": "thing"}),
        "kit used": (table(WEEK, dict(kit=kit), used=used.round(1)), dict(when="when", kit="thing", used="amount")),
        "repairs": (repair.rename(columns=dict(started="reported", stage1="part_in", stage2="fixed")),
                    dict(ref="id", site="thing", machine="thing", reported="start", due="due", part_in="stage", fixed="end")),
        "rota": (table(WEEK, dict(site=sites), planned=rota, worked=worked), dict(when="when", site="thing", planned="ahead", worked="amount")),
        "pool": (pd.DataFrame(dict(when=DAY, warmth=(28 + pool).round(1))), dict(when="when", warmth="level")),
        "parking": (pd.DataFrame(dict(when=WEEK, fee=fee.round(2))), dict(when="when", fee="level")),
    }, [("in and out", "members.members", "memberships.count at joined", "memberships.count at left"), ("goes into", "classes.came", "kit used.used"),
        ("plan for", "classes.booked", "classes.came"), ("plan for", "rota.planned", "rota.worked"), ("moves", "offers.half_price", "visits.visits"),
        ("also", "moves", "offers.half_price", "visits")]


BUSINESSES = {"shops": shops, "clinic": clinic, "water": water, "help desk": help_desk, "bike hire": bike_hire, "farm": farm, "library": library, "gym": gym}
