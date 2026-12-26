"""From a sales forecast to what must be bought: do the brains learn the whole chain from the files, and is their range right?

    python test_materials.py --seeds 11 12 13

Five made-up companies for each seed, see factory.py. The brains get their files, with every file and every column renamed, and nothing else.

    the rules               lead times, recipes and what is lost, against the real ones
    another forecast        three forecasts that no file has go through the learned chain and through the company's own systems: are the same
                            orders placed, for the same amount in the same week? "Known" are the weeks that can be worked out from the plan alone
    the range               the company goes on. Is what it really buys inside the range that should hold it eight times out of ten?
    what matters most       in a company where usage and suppliers never surprise, they should not get the blame
    a wrong list            lines are missing in the list of recipes, and others are old. Are the right amounts found in the plan?
"""
import argparse
import json
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "any-data"), str(HERE.parent / "drp")]
from connecting import Data, connect                                                    # noqa: E402
from factory import LEVELS, STYLES, Factory                                             # noqa: E402
from futures import SURPRISES, blame, habits, play, ranges                              # noqa: E402
from planning import place_of                                                           # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import past_of                                                           # noqa: E402
from understanding import understand                                                    # noqa: E402

warnings.filterwarnings("ignore")


def handed_over(company):
    return read({k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in company.files().items()})


def lined_up(company, chain):
    """Which part of the company each learned part is, and which item and store each learned row is."""
    codes, names = list(company.codes), chain.drp.sheet.rows.iloc[chain.drp.rules["sells"][0]]
    place = place_of(chain.drp.sheet.rows)
    rows = [(int(i) - 1000) // 7 * len(company.region) + int(p[1:]) - 1 for i, p in zip(names.iloc[:, 1 - place], names.iloc[:, place])]
    return np.array([codes.index(x) for x in chain.parts.names]), np.array(rows)


def right_rules(company, chain, true):
    m, recipe = chain.parts, company.recipe[np.ix_(true, true)]
    return dict(days=float(np.mean(m.takes == company.lead_time[true])), lost=float(np.mean(np.abs(m.more - 1 - company.loss[true]) < .003)),
                recipes=float(np.mean((np.abs(m.recipe - recipe) < .002)[(m.recipe > 0) | (recipe > 0)])), limits=[len(m.limits), int((company.limit > 0).sum())])


def other_forecasts(company, chain, true, rows):
    """The share of orders that are the same, and how far the total is off over time: {forecast: {level: ...}}."""
    shown, out, rng = company.system.times[1], {}, np.random.default_rng(99)
    stores = company.plan["stores"]
    now = np.maximum(stores["forecast"], stores["orders"])
    known = np.arange(shown) < chain.until()[:, None]
    slope = np.linspace(.8, 1.4, now.shape[1])
    for name, new in {"20% higher": now * 1.2, "growing": now * slope, "all different": stores["forecast"] * rng.lognormal(0, .3, now.shape) * rng.lognormal(0, .3, (len(now), 1))}.items():
        new = np.round(new, 1)
        real, mine = company.with_forecast(new)["start"][true][:, :shown], chain.play(new[rows])["start"]
        same, there = np.abs(real - mine) <= .5 + .002 * real, (real > 0) | (mine > 0)
        out[name] = {}
        for k, level in enumerate(LEVELS):
            on = company.level[true] == k
            a, b, total = mine[on].cumsum(axis=1), real[on].cumsum(axis=1), np.maximum(real[on].sum(axis=1), 1e-9)
            out[name][level] = dict(known=float(same[on][(there & known)[on]].mean()), all=float(same[on][there[on]].mean()), off=float((np.abs(a - b).mean(axis=1) / total)[real[on].any(axis=1)].mean()))
    return out


def what_happened(company, true):
    first = len(company.weeks) - company.system.times[1]
    return (np.array([w[k] for w in company.weeks[first:]]).T[true] for k in ("started", "short"))


def one(job):
    name, seed = job
    company, out = Factory(name, seed), {}
    tables, today = handed_over(company)
    clock = time.time()
    chain = understand(tables)
    if chain is None:
        return name, seed, None
    out["seconds"] = [time.time() - clock]
    true, rows = lined_up(company, chain)
    out["rules"], out["forecasts"] = right_rules(company, chain, true), other_forecasts(company, chain, true, rows)
    # The range
    weeks, data = company.system.times[1], Data(tables, today)
    past = past_of(data, connect(data), chain.drp)
    clock = time.time()
    h = habits(tables, chain, past, weeks)
    futures = play(chain, h, 60, weeks)
    out["seconds"].append(time.time() - clock)
    (real, short), bought, plan = what_happened(company, true), chain.bought, chain.parts.column(chain.parts.start)
    total, marks = np.maximum(real[bought].sum(axis=1), 1e-9), [weeks // 6 - 1, weeks // 3 - 1, weeks // 2 - 1, weeks - 1]
    low, middle, high = ranges(futures.bought)[:, bought][:, :, marks]
    happened, planned = (x[bought].cumsum(axis=1)[:, marks] for x in (real, plan))
    out["range"] = dict(marks=[k + 1 for k in marks], inside=((happened >= low - .5) & (happened <= high + .5)).mean(axis=0).tolist(), served=float(futures.served.mean()),
                        plan=(np.abs(planned - happened) / total[:, None]).mean(axis=0).tolist(), middle=(np.abs(middle - happened) / total[:, None]).mean(axis=0).tolist(), width=((high - low) / total[:, None]).mean(axis=0).tolist(),
                        raw=[x.tolist() for x in ((happened - middle) / total[:, None], (low - middle) / total[:, None], (high - middle) / total[:, None])])
    # Is the plan really too low or too high when it is outside the range (in whole batches)? And is production short of a part as often as it is said?
    which, rule, _ = chain.parts.rules[-1]
    size = np.maximum(rule.size, 1)[np.argsort(which)][:, None]
    outside = [(planned < np.floor(low / size) * size - .5)[:, 2:], (planned > np.ceil(high / size) * size + .5)[:, 2:]]
    better, right = np.abs(middle - happened) < np.abs(planned - happened), [happened > planned, happened < planned]
    out["alarms"] = [int(np.sum(outside)), int(sum((x & r[:, 2:]).sum() for x, r in zip(outside, right))), int(sum((x & better[:, 2:]).sum() for x in outside))]
    told, short = (futures.short[:, bought] > 0).mean(axis=0), short[bought][:, :weeks] > 0
    out["short"] = [[int(x.sum()), float(told[x].sum()), int(short[x].sum())] for x in (told < .05, (told >= .05) & (told < .3), told >= .3)]
    out["blame"] = dict(zip(SURPRISES, np.nanmean(blame(chain, h, weeks, 30)[:, bought], axis=1).tolist()))
    # The same company without two of the surprises, and with a list of recipes that is wrong
    calm = Factory(name, seed, usage=False, late=False)
    tables, today = handed_over(calm)
    chain, data = understand(tables), Data(tables, today)
    out["blame when calm"] = dict(zip(SURPRISES, np.nanmean(blame(chain, habits(tables, chain, past_of(data, connect(data), chain.drp), weeks), weeks, 20)[:, chain.bought], axis=1).tolist()))
    company = Factory(name, seed, wrong_lines=4)
    chain = understand(handed_over(company)[0])
    true, _ = lined_up(company, chain)
    out["wrong list"] = dict(recipes=right_rules(company, chain, true)["recipes"], told=len(chain.parts.told))
    return name, seed, out


def show(results):
    mean = lambda f, rs: np.mean([f(r) for r in rs], axis=0)
    names = list(dict.fromkeys(n for n, _, _ in results))
    print("\nThe rules, learned from the files: share that is right")
    print(f"{'':9}{'lead times':>11}{'lost':>7}{'recipes':>9}{'  limits found':>15}{'  with 8 wrong lines':>21}")
    for n in names:
        rs = [r for m, _, r in results if m == n]
        print(f"{n:9}{mean(lambda r: r['rules']['days'], rs):11.1%}{mean(lambda r: r['rules']['lost'], rs):7.0%}{mean(lambda r: r['rules']['recipes'], rs):9.1%}{sum(r['rules']['limits'][0] for r in rs):8} of {sum(r['rules']['limits'][1] for r in rs):<4}{mean(lambda r: r['wrong list']['recipes'], rs):18.1%}")
    print("\nForecasts that no file has: share of orders for the same amount in the same week, and how far the total is off over time")
    print(f"{'':9}" + "".join(f"{level:>30}" for level in LEVELS) + "\n" + " " * 9 + f"{'known':>12}{'all':>9}{'off':>9}" * 3)
    for n in names:
        rs = [r for m, _, r in results if m == n]
        print(f"{n:9}" + "".join(f"{mean(lambda r: np.mean([f[level][k] for f in r['forecasts'].values()]), rs):{w}.1%}" for level in LEVELS for k, w in (("known", 12), ("all", 9), ("off", 9))))
    print("\nThe next half year (months: the next year): what is really bought. Marks are after a sixth, a third, half and all of it")
    print(f"{'':9}{'inside the range':>26}{'the plan is off':>28}{'the middle is off':>28}{'how wide':>28}{'served':>9}")
    for n in names:
        rs = [r for m, _, r in results if m == n]
        print(f"{n:9}" + "".join("  " + " ".join(f"{x:5.0%}" if k == "inside" else f"{x:5.1%}" for x in mean(lambda r: r["range"][k], rs)).rjust(26) for k in ("inside", "plan", "middle", "width")) + f"{mean(lambda r: r['range']['served'], rs):8.1%}")
    flagged, right, closer = np.sum([r["alarms"] for _, _, r in results], axis=0)
    print(f"\nThe plan is outside the range after half or all of the time: {flagged} times. It really was too low or too high {right / max(flagged, 1):.0%} of these times, and the middle of the range was closer {closer / max(flagged, 1):.0%} of them")
    print("Weeks in which production is short of a material, told and real: " + ", ".join(f"{name} {told / max(n, 1):.1%} and {real / max(n, 1):.1%} of {n:.0f}" for name, (n, told, real) in zip(("hardly any risk", "some risk", "high risk"), np.sum([r["short"] for _, _, r in results], axis=0))))
    print("\nWhere the range comes from, and in a company without surprises in usage and suppliers")
    print(f"{'':9}" + "".join(f"{s:>11}" for s in SURPRISES) + "   |" + "".join(f"{s:>11}" for s in SURPRISES))
    for n in names:
        rs = [r for m, _, r in results if m == n]
        print(f"{n:9}" + "".join(f"{mean(lambda r: r['blame'][s], rs):11.0%}" for s in SURPRISES) + "   |" + "".join(f"{mean(lambda r: r['blame when calm'][s], rs):11.0%}" for s in SURPRISES))
    print("\nSeconds to learn the rules, and to play 60 futures:", " ".join(f"{n} {a:.1f} and {b:.1f}." for n in names for a, b in [mean(lambda r: r["seconds"], [r for m, _, r in results if m == n])]))


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--seeds", type=int, nargs="+", default=[11, 12, 13])
    ask.add_argument("--companies", nargs="+", default=list(STYLES))
    ask.add_argument("--processes", type=int, default=4)
    ask.add_argument("--save")
    a = ask.parse_args()
    with ProcessPoolExecutor(a.processes) as pool:
        results = list(pool.map(one, [(n, s) for s in a.seeds for n in a.companies]))
    failed = [(n, s) for n, s, r in results if r is None]
    if failed:
        print("Nothing learned:", failed)
    results = [r for r in results if r[2]]
    results.sort(key=lambda r: a.companies.index(r[0]))
    show(results)
    if a.save:
        Path(a.save).write_text(json.dumps(results))


if __name__ == "__main__":
    main()
