"""The parts of the page about the supply chain: what to do first, the map of the network, and what to buy. It is not an agent, and only shows what the agents wrote down.

Each part gives back nothing if the agents had nothing to say about it, such as for a company that only has sales.
"""
from html import escape
from pathlib import Path

import numpy as np

from . import theirs
from .tools.words import a_list, date, percent, start

NETWORK_SCRIPT, BUY_SCRIPT, SUPPLY_STYLE = (Path(__file__).with_name(name).read_text(encoding="utf-8") for name in ("network.js", "to_buy.js", "network.css"))
ROLES = ["supplier", "plant", "warehouse", "store"]
WEEKS, LINES = 26, 3000                         # weeks in the plan, and purchases on the page at most. All of them are in plan_weeks.csv
UNNAMED = {"(here)": "Here", "(the plant)": "The plant", "(outside)": "Elsewhere"}
FEW, SHOULD, MUCH = 4, .5, 3                    # lines of advice in sight, how likely something has to be before it is said to happen, and the lines about too much stock


def advice(run):
    """What to do first, as pairs of a line and the reason behind it."""
    return [(r.text, r.why) for r in run.read("advice").sort_values("weight", ascending=False, kind="stable").itertuples()]


def first(run, fold):
    lines, soon = [fold(*x) for x in advice(run)], run.read("runs_out")
    more, many = len(lines) - FEW, int((~(soon.chance < SHOULD)).sum())
    all_ = f"<p>{many} things should run out within 4 weeks. The first lines are about those that matter most, and all of them are on the dashboard and in runs_out.csv.</p>" if many > FEW and lines else ""
    much = run.read("too_much")
    all_ += f"<p>{len(much)} things have more stock than should be sold in {run.ahead / 7:.0f} weeks: {much.left.sum():,.0f} pieces too many together. The lines here are about the largest, and all of them are in too_much.csv.</p>" \
        if len(much) > MUCH and lines else ""
    return all_ + "".join(lines[:FEW]) + (f"<details><summary>{more} more</summary><div class=more>{''.join(lines[FEW:])}</div></details>" if more > 1 else "".join(lines[FEW:])) if lines else ""


# The map

def splits(run):
    """Who sends what to whom, today and in cheaper splits. If no file says what things cost there is only today, and the numbers come from the plan."""
    s, links = run.read("splits"), run.read("split_links").fillna({"from": ""})
    if len(s):
        return [(r.how, r.cost, r.saves, r.missed_in_a_day, r.missed_slowly) for r in s.itertuples()], links
    p = run.read("plan")
    p = p[(p.what != "make") | (p.to != "")].fillna({"from": "", "by": ""})
    return [("as it is today", 0, 0, 0, 0)], p.assign(how="as it is today", pieces=p.middle / WEEKS, share=1.)[["how", "item", "from", "to", "share", "by", "pieces"]]


def in_order(role, links):
    """The places from top to bottom. Each one goes near the ones that it has to do with, so that few lines cross."""
    n, flow = len(role), np.zeros((len(role), len(role)))
    for _, a, b, x, _ in links:
        flow[a, b] += x
    flow, at = flow + flow.T, np.zeros(n)
    flow = flow / np.maximum(flow.sum(axis=1, keepdims=True), 1e-9)
    columns = [[k for k in range(n) if role[k] == r] for r in ROLES]
    for _ in range(12):
        for column in columns:
            near = flow @ at
            column.sort(key=lambda k: near[k])
            for i, k in enumerate(column):
                at[k] = (i + .5) / len(column)
    return [k for column in columns for k in column]


def network(run):
    """What network.js needs, or nothing if there is no network to look at: it takes two kinds of places, and three places in all."""
    places, legs, recipes = run.read("places").fillna({"about": ""}), run.read("ways").fillna({"by": ""}), run.read("recipes")
    known, all_ = splits(run)
    used = set(all_["from"]) | set(all_["to"])
    places = places[places.place.isin(used) & places.role.isin(ROLES)].reset_index(drop=True)
    if len(places) < 3 or places.role.nunique() < 2:
        return None
    place, names = {p: k for k, p in enumerate(places.place)}, sorted({*all_["item"], *recipes["into"], *recipes.part})
    item, out = {x: k for k, x in enumerate(names)}, {}
    stops = run.read("stops").fillna({"store": ""})
    small = lambda x: float(f"{x:.7g}")                 # the page rounds it, and rounding twice can go the wrong way
    for how, cost, saves, day, slow in known:
        mine = all_[(all_.how == how) & all_["to"].isin(place)]
        moves = mine[mine["from"].isin(place)]
        out[how] = dict(cost=small(cost), saves=small(saves), day=small(day), slow=small(slow), stops={},
                        links=[[item[i], place[a], place[b], small(x), by] for i, a, b, x, by in zip(moves["item"], moves["from"], moves["to"], moves.pieces, moves.by.fillna(""))],
                        made=[[item[i], place[b], small(x)] for i, a, b, x in zip(mine["item"], mine["from"], mine["to"], mine.pieces) if not a])
        for r in stops[(stops.how == how) & stops.plant.isin(place)].itertuples():
            one = out[how]["stops"].setdefault(place[r.plant], dict(all=0, stores={}))
            if r.store:
                one["stores"][place[r.store]] = [small(r.missed), int(r.after)]
            else:
                one["all"] = small(r.missed)
    today = out[known[0][0]]
    legs = legs[legs["from"].isin(place) & legs.to.isin(place)]
    order = in_order(list(places.role), today["links"])
    return dict(places=[[UNNAMED.get(r.place, r.place), "" if r.about in r.place else r.about, r.role] for r in places.itertuples()], order=order, items=names, splits=out,
                recipe=[[item[a], item[b], small(x)] for a, b, x in zip(recipes["into"], recipes.part, recipes.much)],
                ways=list(dict.fromkeys([*legs.by, *(l[4] for l in today["links"])])),
                legs=[[place[a], place[b], r.by, *(int(np.ceil(x)) for x in (r.low, r.days, r.high)), None if np.isnan(r.freight) else round(r.freight, 2)] for r, a, b in zip(legs.itertuples(), legs["from"], legs.to)])


def network_body(run, data):
    how, words = [p[2] for p in data["places"]], {"supplier": "suppliers", "plant": "plants", "warehouse": "warehouses", "store": "places that sell or use it"}
    count = a_list([f"{how.count(r)} {words[r] if how.count(r) > 1 else 'place that sells or uses it' if r == 'store' else r}" for r in ROLES if r in how])
    stops = any(s["stops"] for s in data["splits"].values())
    box = lambda name, id_: f"<div><span class=t>{name}</span><div class=row id={id_} role=group aria-label='{name}'></div></div>"
    checked = run.read("map_checked")
    fine = f" The stock of {(checked.adds_up > .9).sum()} of {len(checked)} places adds up from week to week: what came in, minus what went out, is what the stock changed by." if len(checked) else ""
    costs = " What it costs to change a plant, contracts and taxes are not in a cheaper split." if len(data["splits"]) > 1 else ""
    return f"<p class=quiet>{escape(count)}. All of it was found in your files.</p><div class=set>{box('Which plant makes what', 'splits') if len(data['splits']) > 1 else ''}{box('What if a plant stands still for six weeks?', 'stopped') if stops else ''}" + \
        "<div><label class=t for=follow>Follow one item</label><select id=follow></select></div></div><p class=say id=say aria-live=polite></p>" + \
        f"<div class=two><div><div class=map id=map></div><div class=ways id=ways></div></div><section class=box id=one aria-live=polite></section></div><p class=quiet>{escape((fine + costs).strip())}</p>"


# What to buy

def to_buy(run):
    """What to_buy.js needs, or nothing if nothing is bought or made."""
    p, weeks, comes = run.read("plan").fillna({"from": "", "by": ""}), run.read("plan_weeks").fillna({"from": ""}), run.read("arrivals").fillna({"from": "", "by": ""})
    p = p[p.what.isin(["buy", "make"])].sort_values("middle", ascending=False)
    if not len(p) or not len(weeks):
        return None
    first, p, key = weeks.week.min(), p.head(LINES), ["what", "item", "from", "to"]
    weeks = weeks[weeks["item"].isin(p["item"])]
    each, lines, whole = dict(list(weeks.sort_values("week").groupby(key, sort=False))), [], lambda x: [round(float(v)) if v >= 10 else round(float(v), 1) for v in x]
    for r in p.to_dict("records"):
        if (w := each.get(tuple(r[k] for k in key))) is not None:
            lines.append([r["what"], r["item"], r["from"], r["to"], r["by"], whole(w.low), whole(w.middle), whole(w.high), float(f"{r['before']:.5g}"), round(float(r["fast"]), 3), whole(w.ago) if w.ago.notna().all() else None])
    wanted, coming, day = {(l[1], l[3]) for l in lines}, {}, lambda t: f"{t:%Y-%m-%d}"
    for r in comes.sort_values("middle").to_dict("records"):
        if (r["item"], r["to"]) in wanted:
            coming.setdefault(f"{r['item']}|{r['to']}", []).append([float(f"{r['pieces']:.5g}"), r["from"], r["by"], *(day(r[k]) for k in ("low", "middle", "high"))])
    return dict(begin=day(first), lines=lines, coming=coming) if lines else None


def tried(run):
    """Can anybody follow this plan? What came of it on an earlier day, and if it was no better than ordering the same again."""
    back = run.read("rehearsed")
    if not len(back):
        return "Nobody knows yet how good this plan is. The files do not go back far enough to try it on earlier weeks.", True
    r = back.iloc[0]
    said = f"On {date(r.day)}, with everything after it hidden, the same plan was {percent(r.off)} off over {r.weeks:.0f} weeks. Ordering the same again was {percent(r.repeat_off)} off."
    return (f"Do not follow this plan of the swarm yet. {said}", True) if r.off >= r.repeat_off else (f"{said} {percent(r.holds)} of what really was needed was inside the range.", False)


def buy_body(run, data):
    trust, careful = tried(run)
    warning, trust = (f"<p class=careful>{escape(trust)}</p>", "") if careful else ("", trust)
    few = " Only the largest are here. All of them are in plan_weeks.csv." if len(data["lines"]) == LINES else ""
    lists = "".join(f"<div><label class=t for={id_}>{name}</label><select id={id_}>{options}</select></div>" for id_, name, options in (
        ("from", "Place", ""), ("sort", "Order", "<option value=much>The most pieces first<option value=change>The largest change first<option value=name>By name")))
    return warning + f"<p class=quiet>Worked back from what customers should want, through the stock, what is on the way, and how long everything takes. It was played many times, each time with other sales and other arrivals.</p>" + \
        "<div class=set><div><span class=t>What</span><div class=row id=kind role=group aria-label=What></div></div><div><span class=t>To order in the next</span><div class=row id=span role=group aria-label='To order in the next'></div></div>" + lists + "</div>" + \
        "<div class=ways><span><i class=band style='background:var(--blue)'></i>Needed in nearly every future</span><span><i class=band style='background:var(--wash);box-shadow:inset 0 0 0 1px var(--blue)'></i>May be needed</span><span><i class=line></i>Likely</span><span><i class=dot></i><span id=last></span></span></div>" + \
        f"<div class=scroll id=lines></div><div class=set><button type=button id=save>Save these for Excel</button></div><p class=quiet>{escape((trust + few).strip())}</p>"


def trust(run):
    """How sure the map and the plan are."""
    gaps, back, checked = run.read("gaps"), run.read("rehearsed"), run.read("map_checked")
    if not len(checked):
        return ""
    bad = checked[checked.adds_up <= .9]
    out = [f"The stock of {len(checked) - len(bad)} of {len(checked)} places adds up from week to week: what came in, minus what went out, is what it changed by."]
    if len(bad):
        out.append(f"It does not for {a_list([f'{UNNAMED.get(r.place, r.place)} ({percent(r.adds_up)} of the weeks)' for r in bad.head(5).itertuples()])}, so something that comes or goes there may not be in the files.")
    if len(gaps):
        out.append(f"{len(gaps):,} {'time' if len(gaps) == 1 else 'times'} stock was gone, or there, for no reason in the files. They are in gaps.csv.")
    out += [f"{start(date(r.day))}: with everything after it hidden, the plan for the {r.weeks:.0f} weeks that followed was {percent(r.off)} off, and ordering the same again {percent(r.repeat_off)}. {percent(r.holds)} of what really was needed was inside the range, which should hold 80%." for r in back.itertuples()]
    return "".join(f"<p>{escape(x)}</p>" for x in out)


PARTS = {"network": ("The network", network, network_body, NETWORK_SCRIPT), "tobuy": ("What to buy and make", to_buy, buy_body, BUY_SCRIPT),
         "theirs": ("Next to your own plan", theirs.data, theirs.body, theirs.SCRIPT)}
