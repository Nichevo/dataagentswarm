"""Adviser: what should somebody do first?

Reads   plan, runs_out, too_much, short, arrivals, ways, rehearsed, splits, split_links, causes, differs, stops, places
Writes  advice: a few lines, each with the reason behind it
Cares   about what cannot wait, and about not saying more than it knows

It works nothing out. Every number in its lines comes from the Stock watcher, the Excess finder, the Planner, the Splitter or the Comparer, and the reason says how sure they are. If ordering
the same again was better than the plan the last time that this was tried, it gives no advice about what to buy, and says so.
"""
import pandas as pd

from ..tools.dates import DAY
from ..theirs import found
from ..tools.words import a_list, date, one_of, percent, place, start

SOON, WEEKS = 56, 26                            # days ahead in which running out is something for today, and the weeks that are planned
MORE, LESS = 1.4, .6                            # a purchase is worth a line if it is this much more or less than usual
SHOULD = .5                                     # what is less likely than this gets no line
SHORT, OWN, BUY, MUCH = 4, 2, 3, 3              # lines of each kind


def amount(v):
    """Nobody can order half a piece."""
    return f"{v:,.0f}"


def share(v):
    return "less than 1%" if v < .01 else percent(v)


def work(run):
    out = [line for tell in ((run_out, own_plan, buy, too_much, split, stop) if len(run.read("plan")) else (run_out, own_plan, too_much)) for line in tell(run, Names(run))]
    run.write("advice", sorted(out, key=lambda line: -line[1]))


class Names:
    """How to call an item or a place."""

    def __init__(self, run):
        r, places = run.read("reading").set_index("what").column, run.read("places")
        self.of, self.about = {k: r.get(f"{k} column", "") if k == "item" else r.get("to", "") for k in ("item", "place")}, dict(zip(places.place, places.about))

    def item(self, x):
        return x if any(c.isalpha() for c in x) or not self.of["item"] else one_of(self.of["item"], x)

    def place(self, x):
        x_ = x if any(c.isalpha() for c in x) or not self.of["place"] else one_of(self.of["place"], x)
        return f"{x_} in {self.about[x]}" if self.about.get(x) and self.about[x] not in x else x_


def things_of(run, number):
    """The columns that name the things of a stock, also if there was too little of it for a forecast."""
    return next(n.things for n in run.numbers("level") if str(n) == number)


def run_out(run, name):
    """What customers will soon not get, and what could still be done about it. First what the Stock watcher has in its list for the next four weeks, and then what the Planner sees after that."""
    ways, links, comes, soon = run.read("ways"), run.read("links"), run.read("arrivals"), run.read("runs_out")
    soon = soon[~(soon.chance < SHOULD)].assign(lost=lambda x: x.chance.fillna(1) * x.pieces.fillna(x.pieces.median() if x.pieces.notna().any() else 1)).sort_values("lost", ascending=False)
    later = run.read("short")
    later = later[(later.week > run.today + 28 * DAY) & (later.week <= run.today + SOON * DAY) & (later.chance >= SHOULD)]
    later = later.assign(lost=later.chance * later.pieces, thing="", number="", day=later.week)
    later = later[~pd.MultiIndex.from_frame(later[["item", "place"]]).isin(list(zip(soon["item"], soon.place)))].sort_values("lost", ascending=False)
    for k, r in enumerate([*soon.head(SHORT).itertuples(), *later.head(max(SHORT - len(soon), 0)).itertuples()]):
        what, where = (name.item(r.item), "" if r.place in ("(here)", "") else f" in {name.place(r.place)}") if r.item else (place("|".join(things_of(run, r.number)), r.thing), "")
        mine = comes[(comes["item"] == r.item) & (comes.to == r.place)] if len(comes) else comes
        first = mine.sort_values("middle").iloc[0] if len(mine) else None
        text = f"{start(what)} {'should' if r.thing else 'may'} run out{where} {'around' if not r.item else 'in the week of'} {date(r.day)}."
        why = f"There {'is' if r.stock == 1 else 'are'} {amount(r.stock)} left" + ("" if not r.item else ", and nothing is on the way" if first is None else f", and {amount(r.coming)} on the way") + ". "
        if first is not None:
            why += f"The first {'of them ' if len(mine) > 1 else ''}should come around {date(first.middle)}, between {date(first.low)} and {date(first.high)}. "
        why += start(r.why.replace("; ", ", and ")) + "." if r.thing else f"It happens in {percent(r.chance)} of the futures that were played."
        why += f" Customers then miss about {amount(r.pieces)}." if r.pieces > 0 else ""
        sources = links[(links["item"] == r.item) & (links.to == r.place)]["from"]
        legs = ways[ways["from"].isin(sources) & (ways.to == r.place)].sort_values("days")
        if len(legs) > 1 and legs.days.iloc[0] < .6 * legs.days.iloc[-1]:
            quick = legs.iloc[0]
            text += f" Something that goes by {quick.by} now can be there in {quick.days:.0f} days."
        yield "short", 100 - k, text, why, r.item, r.place


def too_much(run, name):
    """Stock that will not be sold: the things of which the most pieces are too many."""
    ahead = f"{run.ahead / 7:.0f} weeks"
    for k, r in enumerate(run.read("too_much").head(MUCH).itertuples()):
        what, where = (name.item(r.item), "" if r.place in ("(here)", "") else f" in {name.place(r.place)}") if r.item else (place(r.by, r.thing), "")
        more = f", and {amount(r.coming)} more {'is' if r.coming == 1 else 'are'} on the way" if r.coming > 0 else ""
        if r.kind == "not selling":
            text = f"{start(what)}{where} is not selling: there {'is' if r.stock == 1 else 'are'} {amount(r.stock)}, and none was sold {f'since {date(r.last)}' if pd.notna(r.last) else 'as far back as the files go'}."
            why = f"It was there to be sold all that time{more}. "
        else:
            lasts = f"{r.weeks:.0f} weeks" if r.weeks <= 52 else "more than a year"
            text = f"There is too much of {what}{where}: {amount(r.stock)}{more}, which is enough for {lasts}."
            why = f"About {amount(r.sells)} should be sold in the next {ahead}, and {amount(r.high)} at most. So at least {amount(r.left)} are still there after that, even if nothing else comes. "
        yield "too much", 45 - k, text, why + " ".join(f"{start(part)}." for part in r.why.split("; ")), r.item, r.place


def own_plan(run, name):
    """What goes into the plan of your own planning system that your files do not bear out."""
    lines = found(run)
    for k, (line, why) in enumerate(lines[:OWN]):
        yield "own plan", 60 - k, line, f"{why} {'The rest is' if len(lines) > OWN else 'All of it is'} on the page “Next to your own plan”.", "", ""


def buy(run, name):
    """What has to be bought that is much more or less than usual."""
    p, back, weeks = run.read("plan"), run.read("rehearsed"), run.read("plan_weeks")
    if len(back) and back.off.iloc[0] >= back.repeat_off.iloc[0]:
        yield "careful", 50, "Do not follow the swarm's own plan for what to buy yet. Ordering the same again came closer the last time.", \
            f"On {date(back.day.iloc[0])}, with everything after it hidden, the plan for the next {back.weeks.iloc[0]:.0f} weeks was {percent(back.off.iloc[0])} off, and ordering the same again {percent(back.repeat_off.iloc[0])}. So here is no advice on what to buy.", "", ""
        return
    p = p[(p.what == "buy") & (p.before > 0)]
    usual = p.before * 4 / WEEKS
    p = p.assign(usual=usual, ratio=p.soon / usual.where(usual > 0), size=(p.soon - usual).abs() / max(usual.sum(), 1e-9))
    much = p[((p.ratio > MORE) & (p.soon_low > usual)) | ((p.ratio < LESS) & (p.soon_high < usual))]
    trust = f" On {date(back.day.iloc[0])}, with everything after it hidden, the same plan was {percent(back.off.iloc[0])} off over {back.weeks.iloc[0]:.0f} weeks. Ordering the same again was {percent(back.repeat_off.iloc[0])} off." if len(back) else ""
    for r in much.sort_values("size", ascending=False).head(BUY).itertuples():
        mine = weeks[(weeks.what == "buy") & (weeks["item"] == r.item) & (weeks["from"] == p.loc[r.Index, "from"]) & (weeks.to == r.to)].sort_values("week").ago
        ago = f" In the same {WEEKS} weeks a year ago it was {amount(mine.iloc[-1])}." if len(mine) and mine.iloc[-1] > 0 else ""
        source, to = p.loc[r.Index, "from"], "" if r.to.startswith("(") else f" for {name.place(r.to)}"
        yield "buy", 50 + r.size, f"Buy {'more' if r.ratio > 1 else 'less'} of {name.item(r.item)}{to} than usual: about {amount(r.soon)} in the next 4 weeks.", \
            f"It can be between {amount(r.soon_low)} and {amount(r.soon_high)}. In the last {WEEKS} weeks it was {amount(r.usual)} in 4 weeks{'' if source.startswith('(') else f', from {name.place(source)}'}. " + \
            f"For the next {WEEKS} weeks together it is about {amount(r.middle)}, between {amount(r.low)} and {amount(r.high)}.{ago}{trust}", r.item, r.to


def split(run, name):
    """A cheaper split of the work, and the largest steps towards it."""
    s = run.read("splits")
    if len(s) < 2:
        return
    best, links = s.iloc[1:].sort_values("saves").iloc[-1], run.read("split_links")
    calm = s.iloc[1:][lambda x: x.saves > best.saves - .005].iloc[-1]                                       # if it is as cheap without anybody making more, that is the better one
    made = links[links["from"].fillna("") == ""].pivot_table(index=["item", "to"], columns="how", values="pieces", aggfunc="sum").fillna(0)
    steps = []
    if {calm.how, s.how.iloc[0]} <= set(made):
        change = (made[calm.how] - made[s.how.iloc[0]]).sort_values()
        for (item, plant), d in change[::-1].head(3).items():
            other = change[item].idxmin()
            if d > 0 and change[item, other] < 0:
                steps.append(f"{name.place(plant)} makes about {amount(d)} a week more of {name.item(item)}, and {name.place(other)} less")
    yield "split", 30 + calm.saves, f"The same things could reach the same places for {percent(calm.saves)} less, with another split of the work.", \
        (f"The largest steps: {'. '.join(start(x) for x in steps)}. " if steps else "") + f"If it changes in a day, customers miss {share(calm.missed_in_a_day)} in the first half year. Over 13 weeks it is {share(calm.missed_slowly)}." + \
        " What it costs to change a plant, contracts and taxes are not in it.", "", ""


def stop(run, name):
    """The plant that customers would miss most."""
    s = run.read("stops")
    s = s[s.how == run.read("splits").how.iloc[0]] if len(s) else s
    all_ = s[s.store.fillna("") == ""].sort_values("missed") if len(s) else s
    if len(all_) and all_.missed.iloc[-1] > .005:
        worst = all_.iloc[-1]
        stores = s[(s.plant == worst.plant) & (s.store.fillna("") != "")].sort_values("missed", ascending=False)
        yield "stop", 20 + worst.missed, f"{start(name.place(worst.plant))} is the plant that matters most. If it stood still for six weeks, customers would miss {percent(worst.missed)}.", \
            f"Hit first and most: {a_list([f'{name.place(r.store)} ({percent(r.missed)}, from week {r.after + 1:.0f})' for r in stores.head(5).itertuples()])}." if len(stores) else "", "", worst.plant
