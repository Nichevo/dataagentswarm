"""Turns what was found into advice, and then tries to knock that advice down.

Two brains with different jobs. The Recommender looks at each thing that was found, and asks which setting would take it away.
What is wrong comes first, such as a forecast that is always too high. How things are set comes second, and what costs extra
comes last. Each piece of advice is worked out as if the ones before it are followed.

The Reviewer did not make the advice and does not trust it. It plays the past again to see if the advice

    is true                     a forecast or a lead time has to be closer to what really happened after it than before it
    helps on other weeks        its size is set on the first part of the past, and it has to help on the last part
    survives bad luck           with a forecast that is further off, trucks that are later, and another draw of which ones
    leaves nobody behind        no family, region, class or store may end up with much less than the rest
    survives a shortage         if the warehouse runs short once more, how much more is lost than with the stock of now?
    is still needed             if everything else on the list is done as well

All advice is measured in the same way: how much less stock is needed to serve 98% of what customers want, or whatever goal you
give. That needs no prices. More stock for more service is not better or worse, it is a choice, so that goes to a person.
"""
from dataclasses import dataclass, field, replace

import numpy as np

from planning import place_of
from replaying import WAYS, Played, lines_for, replay
from slicing import nests

LONG = 8                                                # weeks or months that something must have lasted before a setting is changed for it
SMALL = .02                                             # weeks of stock. Less than this is not worth anyone's time
CLOSER = .7                                             # what is put right has to be this much closer to real life than before
RISK = .01                                              # losing this share of sales in a shortage is for a person to decide
ORDER = ("forecast", "expect", "line", "often")         # first what is wrong, then how things are set, then what costs extra
FACTS, FACT = ORDER[:2], .15                            # what is wrong has to be put right, unless that takes more extra stock than this


@dataclass
class Advice:
    kind: str                                           # which setting it is about, one of ORDER
    about: str
    text: str
    who: str                                            # who can do it
    because: str
    rows: np.ndarray                                    # what it is for
    size: object                                        # a function that says how much, from the weeks that it may look at and the settings so far
    cost: str = ""                                      # what it takes that the files cannot say
    turn: float = 1.                                    # for safety stocks: how far they are all turned up or down to reach the goal
    gives: tuple = ()                                   # before and after, for its own rows, with nothing else changed
    worth: float = 0.                                   # weeks of stock less for the goal, if all the others are followed as well
    checks: list = field(default_factory=list)          # what the Reviewer tried: name, passed or not, in words
    verdict: str = ""                                   # "do it", "your choice" or "no"


def settings_of(advice, weeks=slice(None)):
    """What all of this advice means for the plan, if only these weeks are known."""
    out = {}
    for a in sorted(advice, key=lambda a: (a.kind == "line", ORDER.index(a.kind))):                   # the safety stock comes last, as it has to fit all the others
        new = a.size(weeks, out)
        out[a.kind] = new if a.kind not in out or a.kind == "line" else out[a.kind] + new if a.kind == "expect" else out[a.kind] * new
    return out


def same_service(learned, past, settings, goal, **more):
    """Turns all safety stocks up or down together until as much is served as before. Returns how far, and the stock that it takes."""
    tried = {}

    def run(dial):
        s = replay(learned, past, **settings | more, safety=dial).summary()
        tried[dial] = s["served"], s["stock"]
        return s["served"] - goal
    low, high, a = 0., 1., run(1.)
    if a < 0:
        low, high, b = 1., 1.5, run(1.5)
        while b < 0:
            if high > 5:
                return np.nan, np.nan
            low, high, a = high, high * 1.6, b
            b = run(high)
    else:
        b, a = a, run(0.)
        if a >= 0:
            return 0., tried[0.][1]
    for k in range(5):
        middle = low + (high - low) * np.clip(-a / (b - a), .15, .85) if k < 4 else (low + high) / 2                 # where the line between the two would cross
        c = run(middle)
        low, high, a, b = (low, middle, a, c) if c >= 0 else (middle, high, c, b)
    part = -a / max(b - a, 1e-12)
    return low + part * (high - low), tried[low][1] + part * (tried[high][1] - tried[low][1])


def recommend(learned, past, different):
    """What could be done about each thing that was found. `different` comes from explaining.py."""
    rows, rule, _ = learned.rules["sells"]
    everyone, count = np.arange(len(rows)), len(rows)
    place, out = past.things.iloc[:, place_of(learned.sheet.rows)].to_numpy(), []
    lasts = lambda d: d.open and d.last - d.first >= LONG                                         # what only began lately is something to ask about, not to change a setting for
    leaning = {tuple(d.rows): d for d in reversed(different.get("forecast", ()))}                     # one for each group, whatever the weeks
    rest = np.setdiff1d(everyone, np.concatenate([np.array(r) for r in leaning])) if leaning else everyone

    def lean(r, on, since=0):
        weeks = np.arange(past.sold.shape[1])[on]
        weeks = weeks[weeks >= since] if (weeks >= since).any() else weeks
        return past.forecast[np.ix_(r, weeks)].sum() / max(past.wanted[np.ix_(r, weeks)].sum(), 1e-9)

    for mine, d in reversed(leaning.items()):
        if not lasts(d):
            continue
        mine = np.array(mine)
        factor = lambda on, so_far, mine=mine, d=d: np.where(np.isin(everyone, mine), lean(rest, on, d.first) / lean(mine, on, d.first), 1.)
        by = factor(slice(None), {})[mine[0]] - 1
        out.append(Advice("forecast", str(d.who), f"{'Take' if by < 0 else 'Add'} {100 * abs(by):.0f}% {'off' if by < 0 else 'to'} the forecast of {str(d.who).lower()}", "whoever makes the forecast",
                          f"It is always about {100 * abs(1 / (1 + by) - 1):.0f}% too {'high' if by < 0 else 'low'}.", mine, factor))
    if late := [d for d in different.get("late", ()) if lasts(d)]:
        longer = np.zeros(count, int)
        for d in late:
            longer[d.rows] = int(round(d.value))
        if longer.any():
            who = " and ".join(sorted({str(p) for p in place[longer > 0]}))
            out.append(Advice("expect", who, f"Plan the trucks to {who} with {'a week' if longer.max() == 1 else f'{longer.max()} weeks'} more", "whoever keeps the list of lead times", "They always arrive later than the plan says.",
                              np.flatnonzero(longer), lambda on, so_far: longer))
    every = lambda so_far: np.maximum(np.round(rule.every * so_far.get("often", 1)), 1).astype(int)
    out.append(Advice("line", "all", "Set each safety stock by how far off its forecast usually is, and how late its trucks are", "whoever sets the safety stocks", "Now it is about the same for what is easy and what is hard to forecast.", everyone,
                      lambda on, so_far: lines_for(learned, replace(past, forecast=past.forecast * np.reshape(so_far.get("forecast", 1.), (-1, 1))), on, every(so_far), expect=so_far.get("expect", 0))[WAYS[2]](2.)["line"]))
    if (rule.every > 1).any():
        slow = np.flatnonzero(rule.every > 1)
        out.append(Advice("often", ", ".join(sorted({str(p) for p in place[slow]})), f"Send a truck to {', '.join(sorted({str(p) for p in place[slow]}))} every week", "whoever plans the trucks",
                          f"They get one every {rule.every.max()} weeks, so each load has to last longer.", slow, lambda on, so_far: np.where(rule.every > 1, 1 / rule.every, 1.), cost=f"{ {2: 'twice', 3: 'three times'}.get(int(rule.every.max()), f'{rule.every.max()} times')} as many trips to them"))
    return out


def closer_to_life(a, past, middle):
    """How far a forecast or a lead time is from what really happened, before and after it is put right. Set on the first part of the past, and looked at on the last part."""
    size = np.asarray(a.size(slice(0, middle), {}))[a.rows]
    if a.kind == "forecast":
        lean = past.forecast[a.rows][:, middle:].sum() / max(past.wanted[a.rows][:, middle:].sum(), 1e-9)
        after = (past.forecast[a.rows][:, middle:] * size[:, None]).sum() / max(past.wanted[a.rows][:, middle:].sum(), 1e-9)
        say = lambda x: f"{100 * abs(x - 1):.0f}% too {'high' if x > 1 else 'low'}"
        return abs(lean - 1), abs(after - 1), f"On the last part of the past, the forecast would have been {say(after)} instead of {say(lean)}."
    longer = [past.longer[r] for r in a.rows]
    before, after = (np.concatenate([np.abs(x - k) for x, k in zip(longer, by)]).mean() for by in (0 * size, size))
    return before, after, f"The plan would be {after:.1f} weeks off for a trip, instead of {before:.1f}."


def review(learned, past, advice, labels, goal=.98):
    """Tries everything that could be wrong with each piece of advice, and gives a verdict. `goal` is the share of what customers want that they should get.

    Returns the advice, and what all that is left does together: the stock for the goal now and then, and how far the safety stocks have to be turned for that.
    """
    weeks, item = past.sold.shape[1], past.things.iloc[:, 1 - place_of(learned.sheet.rows)].to_numpy() if past.things.shape[1] > 1 else np.arange(len(past.things))
    middle = (max(int(learned.weeks.max()) + 1, weeks // 3) + weeks) // 2
    normal = dict(short=0)                                                          # a shortage is rare, so it is looked at on its own
    worlds = {"": normal, "last": normal | dict(start=middle - int(learned.weeks.max()) - 2), "a forecast that is further off": normal | dict(error=1.25), "later trucks": normal | dict(late=2.), "other trucks late": normal | dict(seed=1)}
    groups = {n: labels[n] for n in nests(labels) if len(np.unique(labels[n])) < len(np.unique(item)) / 2}
    known, unknown = {}, lambda x: np.nan_to_num(x, nan=-9)

    def needs(some, world="", weeks=slice(None)):
        """How far to turn the safety stocks, and the stock that it takes to reach the goal, if all of these are followed."""
        key = tuple(sorted(id(a) for a in some)), world, weeks.stop
        if key not in known:
            known[key] = same_service(learned, past, settings_of(some, weeks), goal, **worlds[world])
        return known[key]

    def saves(a, others, world="", weeks=slice(None)):
        return float(needs(others, world, weeks)[1] - needs(others + [a], world, weeks)[1])

    now, true = replay(learned, past, **normal), {id(a): closer_to_life(a, past, middle) for a in advice if a.kind in FACTS}
    left = [a for a in advice if a.kind not in FACTS or true[id(a)][1] < CLOSER * true[id(a)][0]]
    for a in [a for a in left if a.kind in FACTS]:                                  # of two that put the same thing right, the one that comes closest
        if any(b is not a and b.kind == a.kind and set(b.rows) & set(a.rows) and true[id(b)][1] < true[id(a)][1] for b in left):
            left.remove(a)
    for a in advice:
        a.turn = needs([a])[0] if a.kind == "line" else 1.
        a.gives = now.summary(a.rows), replay(learned, past, **settings_of([a]) | (dict(safety=a.turn) if a.kind == "line" else {}), **normal).summary(a.rows)
    while left:                                                                     # what adds least goes first, until all that is left adds something
        for a in left:
            a.worth = saves(a, [b for b in left if b is not a])
        worst = min(left, key=lambda a: unknown(a.worth) + FACT * (a.kind in FACTS))
        if unknown(worst.worth) > (-FACT if worst.kind in FACTS else SMALL):
            break
        left.remove(worst)
    for a in advice:
        others, fact = [b for b in left if b is not a], a.kind in FACTS
        a.worth = saves(a, others)
        enough = -FACT if fact else max(.3 * a.worth, SMALL)                        # what is wrong has to be put right, as long as it does no harm
        a.checks = [("true", true[id(a)][1] < CLOSER * true[id(a)][0], true[id(a)][2])] if fact else []
        a.checks += [("adds something", a in left, f"If the rest of the list is followed as well, it saves {a.worth:.2f} weeks of stock.")]
        other, bad = saves(a, others, "last", slice(0, middle)), {w: saves(a, others, w) for w in list(worlds)[2:]}
        worst = min(bad, key=lambda w: unknown(bad[w]))
        a.checks += [("other weeks", unknown(other) > enough, f"Set on the first part of the past, it saves {other:.2f} weeks on the last part."), ("bad luck", unknown(bad[worst]) > enough, f"With {worst}, it saves {bad[worst]:.2f} weeks.")]
        with_, without = (replay(learned, past, **settings_of(some) | dict(safety=needs(some)[0]), **normal) for some in (others + [a], others))
        behind = [(with_.summary(g == who)["served"] - max(goal, 0), str(who)) for g in groups.values() for who in np.unique(g) if with_.summary(g == who)["served"] < min(goal - .02, without.summary(g == who)["served"] - .005)]
        a.checks.append(("nobody left behind", not behind, "Every group gets about its share." if not behind else f"{min(behind)[1]} would only get {100 * (goal + min(behind)[0]):.1f}% of what customers want."))
        again = [replay(learned, past, **settings_of([a]) | (dict(safety=needs([a])[0]) if a.kind == "line" else {}) if x else {}).summary()["served"] for x in (0, 1)]
        a.checks.append(("a shortage", again[1] > again[0] - RISK, f"With the shortage of last time in it, {100 * again[1]:.1f}% is served instead of {100 * again[0]:.1f}%."))
        failed = {name for name, fine, _ in a.checks if not fine}
        a.verdict = "no" if failed & {"true", "adds something", "other weeks", "bad luck"} else "your choice" if failed or a.cost else "do it"
    good, order = [a for a in advice if a.verdict == "do it"], {"do it": 0, "your choice": 1, "no": 2}
    return sorted(advice, key=lambda a: (order[a.verdict], ORDER.index(a.kind), -unknown(a.worth))), dict(goal=goal, now=needs([])[1], then=needs(good)[1], all=needs(left)[1], dial=needs(good)[0])


def did_it_work(learned, past, rows, since, undo):
    """Compares what happened after advice was followed with what would have happened without it. `undo` are the settings that take it back.

    Both have the same customers, so a good or a bad season does not count. Returns what really happened, the same played by the brains, and without the advice.
    """
    kept, without = replay(learned, past, start=since), replay(learned, past, start=since, **undo)
    return really(past, kept).summary(rows), kept.summary(rows), without.summary(rows)


def really(past, played):
    n = played.stock.shape[1]
    return Played(past.stock[:, -n:], past.sold[:, -n:], past.wanted[:, -n:], None)
