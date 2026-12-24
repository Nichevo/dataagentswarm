"""Keeps every plan as a version: what was planned, what was proposed, who said yes, and what came of it.

The plan is yours. It comes out of your files, and the brains never change it. What they would do differently is a proposal next to
it, with who, why and what they expect of it. The Reviewer turns it down or lets it through, and then it waits for you. A change of
your own is written down in the same way. When the weeks have passed, each of them is held against what really happened, also the
ones that nobody said yes to.

There are two tables. `weeks` has the forecast and the shipments, for each item, store and week. `settings` has one line for each item
and store: the safety stock, how long a trip takes and how often there is a truck.
"""
import numpy as np
import pandas as pd

from advising import same_service
from comparing import BOTH
from replaying import replay

USES = {"given": "the forecast in the files", "corrected": "the forecast in the files, with what is always too high or too low taken out", "their own": "a forecast that the brains made themselves", BOTH: "halfway between the forecast in the files and one of the brains"}
EARLY = 4                                               # weeks that must have passed before anything is said about what came of a change


def names_of(f):
    return [str(c).split(".")[-1] for c in f.past.things]


def by_thing(f, x, column):
    """Numbers with one line for each thing, or for each thing and week, as a column with the right index."""
    things, x = [f.past.things[c].astype(str).to_numpy() for c in f.past.things], np.asarray(x, float)
    if x.ndim == 1:
        return pd.Series(x, pd.MultiIndex.from_arrays(things, names=names_of(f)), name=column)
    n = x.shape[1]
    dates = pd.DatetimeIndex((f.learned.sheet.dates if column != "wanted" else f.past.dates)[:n])
    return pd.Series(x.ravel(), pd.MultiIndex.from_arrays([*(np.repeat(t, n) for t in things), np.tile(dates, len(x))], names=[*names_of(f), f.week]), name=column)


def plan_of(f):
    """The plan as it is in the files."""
    s, n = f.learned.sheet, f.after.sent.shape[1]
    forecast, sent = (s.x[c][f.rows][:, :n] for c in (f.learned.expected, f.learned.ship))
    safety = np.max([x.level(forecast) for x in f.rule.line], axis=0).mean(axis=1)
    return dict(weeks=pd.concat([by_thing(f, forecast.round(2), "forecast"), by_thing(f, sent.round(2), "shipments")], axis=1),
                settings=pd.concat([by_thing(f, safety.round(1), "safety stock"), by_thing(f, f.learned.weeks[f.rows], f"{f.week}s on the road"), by_thing(f, f.rule.every, f"{f.week}s between trucks")], axis=1))


def with_advice(f, a):
    """What a piece of advice does to the plan, as a function from tables to tables."""
    size, mine = np.asarray(a.size(slice(None), {}), float), np.isin(np.arange(len(f.rows)), a.rows)

    def change(tables):
        weeks, settings = tables["weeks"].copy(), tables["settings"].copy()
        if a.kind == "forecast":
            weeks["forecast"] *= by_thing(f, np.where(mine, size, 1.), "x").reindex(weeks.index.droplevel(-1)).to_numpy()
        else:
            column = {"expect": f"{f.week}s on the road", "often": f"{f.week}s between trucks", "line": "safety stock"}[a.kind]
            old = settings[column]
            new = by_thing(f, {"expect": lambda: size, "often": lambda: size, "line": lambda: size * a.turn}[a.kind](), "x").reindex(settings.index)
            settings[column] = old.where(~by_thing(f, mine, "x").reindex(settings.index).astype(bool), {"expect": old + new, "often": (old * new).round(), "line": new.round(1)}[a.kind])
        return dict(weeks=weeks, settings=settings)
    return change


def keep(v, f):
    """Writes down one run: the plan in the files, and next to it what the brains would change, with the Reviewer's answer."""
    when, known = f.date, set(v.proposals())
    v.put(plan_of(f), "Planning system", f"the plan of {f.date.day} {f.date:%B}", when=when)

    def propose(name, change, who, did, why, expects):
        if name not in known:                                                               # the same thing is only proposed once. It waits, or it was turned down
            v.propose(name, change, who, did, why, expects, when=when)
            return True
    if f.best != "given" and f.off is not None:
        better = by_thing(f, f.guesses[f.best][:, :f.after.sent.shape[1]].round(2), "forecast")
        propose("another-forecast", lambda t: t | dict(weeks=t["weeks"].assign(forecast=better.reindex(t["weeks"].index))), "Forecaster", f"use {USES[f.best]}", "It was closer to what customers wanted on days that it had not seen.", dict(off=[float(f.off["given"]), float(f.off[f.best])]))
    for a in getattr(f, "advice", ()):
        name = f"{a.kind}-{a.about}".replace(", ", "-").replace(" ", "-").lower()
        before, after = a.gives
        if propose(name, with_advice(f, a), "Recommender", a.text, a.because, {k: [round(float(x[k]), 4) for x in (before, after)] for k in ("empty", "stock")}) and a.verdict == "no":
            v.turn_down(name, "Reviewer", next((words for _, fine, words in a.checks if not fine), ""), when=when)


def groups_of(f):
    """Which items belong together, and which stores, so that a change of all of them can be told in one word."""
    out = {}
    for name, things in zip(names_of(f), (f.past.things[c].astype(str).to_numpy() for c in f.past.things)):
        out[name] = {"all": dict.fromkeys(things, f"all {name}s")}
        for label, who in f.labels.items():
            one = pd.DataFrame(dict(thing=things, who=np.asarray(who).astype(str))).drop_duplicates()
            if one.thing.is_unique and one.who.nunique() < len(one):                        # each thing has one of these, and some share it
                out[name][label] = dict(zip(one.thing, one.who))
    return out


def look_back(v, f, goal=.98):
    """Holds every change against what really happened since then, and writes down what came of it, whether anybody said yes to it or not.

    A forecast is held against what customers wanted. For another setting, the weeks since then are played again, once with it and once without it.
    """
    wanted, main = by_thing(f, f.past.wanted, "wanted"), list(v.line())
    for s in [*main, *(v.find(name) for name in v.proposals())]:
        said = v.said(s)
        if said["did"] == "turned down":
            s = v.repo.object_store[s].parents[0]
            said = v.said(s)
        if said["who"] == "Planning system":
            continue
        got = v.outcome(s, wanted, "weeks", "forecast") or played(v, f, s, said["when"], goal)
        if got and got["weeks"] >= EARLY and got != said["came"]:
            v.write_outcome(s, got, when=f.date)


def played(v, f, s, since, goal):
    """The weeks since a change of the settings, as they would have gone with it and without it. The measure is the stock that it takes to serve the goal."""
    start = int(np.searchsorted(f.past.dates, since))
    weeks, before = f.count - start, v.repo.object_store[s].parents
    if weeks < EARLY or not before:
        return None
    order = pd.MultiIndex.from_arrays([f.past.things[c].astype(str) for c in f.past.things])
    old, new = (v.get(x)["settings"].reindex(order) for x in (before[0], s))
    column = next((c for c in new if not np.allclose(old[c], new[c])), None)
    if column is None:
        return None
    x, y = old[column].to_numpy(float), new[column].to_numpy(float)
    settings = {"safety stock": dict(line=y), f"{f.week}s on the road": dict(expect=(y - x).astype(int)), f"{f.week}s between trucks": dict(often=y / x)}[column]
    mine = ~np.isclose(x, y)
    runs = [replay(f.learned, f.past, start=start, **k).summary(mine) for k in ({}, settings)]
    needed = [float(same_service(f.learned, f.past, k, goal, start=start, short=0)[1]) for k in ({}, settings)]
    says = "helped" if needed[1] < .98 * needed[0] else "made it worse" if needed[1] > 1.02 * needed[0] else "no clear difference"
    return dict(weeks=int(weeks), says=says, needed=[round(x, 3) for x in needed], **{k: [round(float(r[k]), 4) for r in runs] for k in ("empty", "stock")})
