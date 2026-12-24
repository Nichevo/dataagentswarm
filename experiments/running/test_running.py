"""Does the runner keep to the rules, and does it say the right things about itself?

    python test_running.py --same           many brains side by side write the same files as one brain alone
    python test_running.py --rules          what is not allowed is not done, whatever the rules are
    python test_running.py --faults         brains that hang, crash, fail or eat all the memory
    python test_running.py --needed         the same, for work that everything else waits for
    python test_running.py --predict        what it says that a change would bring, against a real run with that change
    python test_running.py --slower         does it see what made a run slower, and is it quiet when nothing did?
    python test_running.py --planner        when there is little time, are the answers better with the Planner than without it?

The work is that of the made-up businesses of ../any-data.
"""
import argparse
import filecmp
import multiprocessing as mp
import os
import shutil
import sys
import tempfile
import time
import warnings
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import swarm                                                                                # noqa: E402  (this also finds ../any-data)
import numpy as np                                                                          # noqa: E402
import pandas as pd                                                                         # noqa: E402

import answering                                                                            # noqa: E402
from answering import Forecaster, skills                                                             # noqa: E402
from businesses import BUSINESSES, TODAY, shops                                             # noqa: E402
from remembering import Memory                                                              # noqa: E402
from rules import METHOD_COLUMNS, Rules                                                     # noqa: E402
from running import Runner                                                                  # noqa: E402
from show import run as alone                                                               # noqa: E402
from connecting import Data, connect                                                        # noqa: E402
from planning import Planner                                                                # noqa: E402
from reading import read                                                                    # noqa: E402
from test_brains import after_today                                                         # noqa: E402
from test_memory import on                                                                  # noqa: E402
from watching import replay, slower                                                         # noqa: E402

warnings.filterwarnings("ignore")
WRITTEN = ("numbers.csv", "totals.csv", "odd.csv", "waits.csv", "questions.csv", "memory.csv", "last-forecast.csv", "told.csv", "page.html")
CHECKERS = ("check every claim",)


def on_paper(name, seed, folder, day=TODAY):
    """The files of a made-up business, in a folder."""
    files = dict(sorted(on(BUSINESSES[name](np.random.default_rng(seed))[0], day)[0].items()))
    folder.mkdir(parents=True, exist_ok=True)
    for table, rows in files.items():
        rows.to_csv(folder / f"{table}.csv", index=False)
    return files


def same(job):
    """The same business, once by one brain that does everything, and once by several. With `quick`, it gets quick looks at that many things, although it is small."""
    name, seed, brains, quick = job
    answering.QUICK = quick or answering.QUICK
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        files = on_paper(name, seed, t / "files")
        began = time.time()
        alone(files, Memory(), t / "one", "What stands out")
        took = time.time() - began
        if quick:
            limited(t / "many", "Scout", "things to look at", quick)
        r = swarm.run(t / "files", t / "many", at_once=brains, first=True)
        return job, not_the_same(t / "one", t / "many"), len(r.jobs), took, r.runner.took, r.problem


def not_the_same(a, b):
    """The files of two runs that differ, with the files for each number in history and forecast."""
    names = {str(f.relative_to(x)) for x in (a, b) for name in ("history", "forecast") for f in (x / name).glob("*.csv")}
    return [f for f in (*WRITTEN, *sorted(names)) if not (a / f).exists() or not (b / f).exists() or not filecmp.cmp(a / f, b / f, shallow=False)]


def limited(folder, brain, column, value):
    """Changes one cell of brains.csv, as a person would."""
    Rules(swarm.BRAINS, swarm.METHODS, swarm.THINGS).load(folder)
    table = pd.read_csv(folder / "brains.csv", dtype=str, keep_default_na=False)
    table.loc[table.brain == brain, column] = str(value)
    table.to_csv(folder / "brains.csv", index=False)


def at_most(jobs):
    """The most of each kind of brain, and of all together, that were at work at the same moment."""
    jobs, out = jobs[jobs.took > 0], Counter()
    for t in jobs.started:
        now = jobs[(jobs.started <= t) & (jobs.ended > t + 1e-6)]
        for brain, n in [*now.brain.value_counts().items(), ("all", len(now))]:
            out[brain] = max(out[brain], n)
    return out


def some_rules(rng, folder, numbers):
    """Rules as a person might write them: some methods not allowed, some only for one number, some only a few times, and a limit for some kinds of brain."""
    Rules(swarm.BRAINS, swarm.METHODS, swarm.THINGS).load(folder)
    methods, brains = (pd.read_csv(folder / f"{f}.csv", dtype=str, keep_default_na=False) for f in ("methods", "brains"))
    for i in methods.index[~methods.method.isin(CHECKERS)]:
        what = rng.choice(["", "no", "not for", "only for", "few", "brain"], p=[.5, .2, .1, .05, .08, .07])
        if what == "no":
            methods.loc[i, "allowed"] = rng.choice(["no", "No", "n", "never"])
        elif what in ("not for", "only for"):
            methods.loc[i, what] = "; ".join(rng.choice(numbers, 2, replace=False))
        elif what == "few":
            methods.loc[i, METHOD_COLUMNS[5]] = str(rng.integers(0, 4))
        elif what == "brain" and ";" in methods.brains[i]:
            methods.loc[i, "brains"] = rng.choice(["Maker", "Challenger"])
    for i in brains.index:
        if rng.random() < .5:
            brains.loc[i, "at most at once"] = str(rng.integers(1, 3))
    methods.to_csv(folder / "methods.csv", index=False)
    brains.to_csv(folder / "brains.csv", index=False)
    return methods.set_index("method"), brains.set_index("brain")


def by_the_rules(job):
    """One run with rules drawn at random. Everything is checked against what was written in the two files, and not against what the runner made of it."""
    name, seed, k = job
    rng, wrong = np.random.default_rng([seed, k]), []
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        files = on_paper(name, seed, t / "files")
        numbers = [f"{f}.{c}" for f, rows in files.items() for c in rows]
        methods, brains = some_rules(rng, t / "out", numbers)
        r = swarm.run(t / "files", t / "out", at_once=int(rng.integers(1, 4)), first=True)
        jobs, most = r.jobs, at_most(r.jobs)
        done = jobs[jobs.took > 0]
        may = lambda m, about, brain=None: methods.allowed[m] in ("yes", "always") and (brain is None or brain in methods.brains[m].split("; ")) and (not methods["only for"][m] or about in methods["only for"][m].split("; ")) and about not in methods["not for"][m].split("; ")
        for j in done[done.skill.fillna("") != ""].itertuples():
            wrong += [f"{j.brain} used {j.skill} for {j.about}"] if not may(j.skill, j.about, j.brain) else []
        for m, times in done.skill.value_counts().items():
            limit = methods[METHOD_COLUMNS[5]].get(m, "")
            wrong += [f"{m} was used {times} times"] if limit and times > int(limit) else []
        for brain in brains.index:
            limit = brains["at most at once"][brain]
            wrong += [f"{most[brain]} {brain}s at once"] if limit and most["all" if brain == "all together" else brain] > int(limit) else []
        if not r.problem:
            for n in swarm.books(t / "out", "numbers").itertuples():
                wrong += [f"{n.about} is forecast with {m}" for m in skills(n.method) if not may(m, n.about)]
        ready = (t / "out" / "page.html").exists()
        return job, wrong, r.problem, len(done), int(jobs.how.isin(["not allowed", "used up"]).sum()), int((~jobs.how.isin(["done", "not allowed", "used up"])).sum()), ready, len(r.said or {})


# Brains that go wrong

FAULTS = {"hangs": "too long", "crashes": "crashed", "fails": "error", "eats memory": "too much memory"}       # what is done to a brain, and what the runner should call it


def bad(what, do, give, extra=0):
    """In place of a job: something that goes wrong in the way that is asked for, or takes longer than it should."""
    if what == "hangs":
        time.sleep(10 ** 6)
    elif what == "crashes":
        os._exit(1)
    elif what == "fails":
        raise ValueError("this is not a number")
    elif what == "eats memory":
        eaten = []
        while True:
            eaten.append(np.ones(5_000_000))
            time.sleep(.01)
    answer = getattr(swarm, do.split(":")[1])(*give)
    if extra:                                                   # it does its job, and then it goes on calculating for some time
        until = time.process_time() + extra
        while time.process_time() < until:
            np.sort(np.random.default_rng(0).random(60_000))
    return answer


class Spoiled(Runner):
    """A runner in which some jobs go wrong. `plan` maps (brain, method, what it is about) to what goes wrong. None in it stands for all."""
    plan, extra = {}, 0

    def ask(self, job, *more):
        what = next((self.plan[key] for key in ((job.brain, job.skill, job.about), (job.brain, job.skill, None), (job.brain, None, None)) if key in self.plan), None)
        if what:
            job.do, job.give = "test_running:bad", (what, job.do, job.give, self.extra)
        super().ask(job, *more)


def spoiled(plan, extra=0):
    return type("Spoiled", (Spoiled,), dict(plan=plan, extra=extra))


def short(folder, seconds="6", memory="700"):
    """Rules that stop a brain soon, so that the test does not take all day."""
    Rules(swarm.BRAINS, swarm.METHODS, swarm.THINGS).load(folder)
    brains = pd.read_csv(folder / "brains.csv", dtype=str, keep_default_na=False)
    brains.loc[brains.brain != "all together", ["longest (seconds)", "most memory (MB)"]] = seconds, memory
    brains.to_csv(folder / "brains.csv", index=False)


def leaning_on(out, hit):
    """All numbers that lean on one of these, straight or through others."""
    ask = swarm.at_desk(str(out)).ask
    leans, found = {str(n): {str(m) for m in ask.leans_on(n)[0]} for n in ask.data.numbers("amount", "level")}, set(hit)
    while new := {n for n, on in leans.items() if on & found} - found:
        found |= new
    return found - set(hit)


def go_wrong(job):
    """The same business with and without brains that go wrong. What they were not working on has to stay the same."""
    name, seed, k = job
    rng = np.random.default_rng([seed, k, 1])
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        on_paper(name, seed, t / "files")
        good = swarm.run(t / "files", t / "good", at_once=2, first=True)
        could = good.jobs[good.jobs.brain.isin(["Maker", "Challenger", "Reviewer"] if k % 2 == 0 else ["Connector", "Story checker"]) & ~good.jobs.about.str.startswith("all")]
        one_each = could.sample(frac=1, random_state=int(rng.integers(10 ** 6))).drop_duplicates("about").head(len(FAULTS))
        plan = {(j.brain, j.skill, j.about): what for j, what in zip(one_each.itertuples(), FAULTS)}
        short(t / "out")
        r = swarm.run(t / "files", t / "out", at_once=2, first=True, kind=spoiled(plan))
        seen = {(j.brain, j.skill, j.about): j.how for j in r.jobs.itertuples() if j.how != "done"}
        plan = {j: what for j, what in plan.items() if j in set(zip(r.jobs.brain, r.jobs.skill, r.jobs.about))}      # one brain that goes wrong can leave less to do for another, and then that job is not there
        a, b = ({x["about"]: x for x in (s.said or {}).values()} for s in (good, r))
        hit = {about for brain, _, about in plan if brain in ("Maker", "Challenger", "Reviewer")}
        others = set(a) - hit - leaning_on(t / "good", hit) if k % 2 == 0 else set()             # without a connection, every number may come out differently
        return dict(job=job, plan=plan, seen=seen, problem=r.problem, others=len(others), changed=sorted(n for n in others if a[n] != b.get(n)), missing=sorted(set(a) - set(b)), page=(t / "out" / "page.html").exists(), took=(good.runner.took, r.runner.took))


def cannot_go_on(job):
    """Something without which there is no answer goes wrong. Then the run has to stop, say where, and leave the last page as it was."""
    name, seed, what, do = job
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        on_paper(name, seed, t / "files")
        good = swarm.run(t / "files", t / "out", at_once=2, first=True)
        page, key = (t / "out" / "page.html").read_bytes(), next((j.brain, j.skill, j.about) for j in good.jobs.itertuples() if j.about == do)
        short(t / "out")
        began = time.time()
        r = swarm.run(t / "files", t / "out", at_once=2, kind=spoiled({key: what}))
        return job, r.problem, time.time() - began, (t / "out" / "page.html").read_bytes() == page and key[0] in r.problem and FAULTS[what] in r.problem


# Does it know itself?

def as_big(folder, stores, items, seed=81):
    """Shops of any size, on paper."""
    files = dict(sorted(on(shops(np.random.default_rng(seed), stores, items)[0], TODAY)[0].items()))
    folder.mkdir(parents=True, exist_ok=True)
    for table, rows in files.items():
        rows.to_csv(folder / f"{table}.csv", index=False)


SETTINGS = {"2 brains": (2, {}), "1 brain": (1, {}), "3 brains": (3, {}), "4 brains": (4, {}), "1 Reviewer": (3, dict(Reviewer=1)), "1 Challenger": (3, dict(Challenger=1)), "1 of each": (3, dict.fromkeys(swarm.BRAINS, 1))}


def predict(rounds, stores=10, items=40):
    """Every setting is run for real, and also worked out from the jobs of each other run of the same round. A round is short, as the speed of a PC goes up and down."""
    out = []
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        as_big(t / "files", stores, items)
        for r in range(rounds):
            real = {}
            for name, (brains, limits) in list(SETTINGS.items())[::1 if r % 2 == 0 else -1]:
                shutil.rmtree(t / "out", ignore_errors=True)
                Rules(swarm.BRAINS, swarm.METHODS, swarm.THINGS).load(t / "out")
                table = pd.read_csv(t / "out" / "brains.csv", dtype=str, keep_default_na=False)
                table["at most at once"] = table.brain.map(lambda b: str(limits.get(b, "")))
                table.to_csv(t / "out" / "brains.csv", index=False)
                run = swarm.run(t / "files", t / "out", at_once=brains, first=True)
                real[name] = run.jobs, run.runner.took
            for a, (jobs, took) in real.items():
                for b, (brains, limits) in SETTINGS.items():
                    if a != b:
                        out.append(dict(round=r, known=a, asked=b, was=took, says=replay(jobs, brains, limits)[0] * took / replay(jobs, *SETTINGS[a])[0], real=real[b][1]))
            print(f"round {r + 1}: " + ", ".join(f"{name} {took:.1f} s" for name, (_, took) in real.items()), flush=True)
    return pd.DataFrame(out)


def busy_pc():
    """Another program, that keeps a core busy."""
    x = np.random.default_rng(0).random(400_000)
    while True:
        np.sort(x)


STAGED = ("nothing", "other programs", "data", "one brain", "one method", "jobs")
MEANT = {"nothing": None, "one brain": "brains", "one method": "brains"}


def staged(what, t, out):
    """One run after five usual ones, in which one thing is different."""
    shutil.copytree(t / "usual", out)
    files, kind, others = t / "files", Runner, []
    if what == "other programs":
        others = [mp.get_context("spawn").Process(target=busy_pc, daemon=True) for _ in range(6)]
        for p in others:
            p.start()
        time.sleep(1.5)
    elif what == "data":
        files = t / "twice"
    elif what == "jobs":
        files = t / "more"
    elif what == "one brain":
        kind = spoiled({("Reviewer", None, None): "slow"}, 1.)
    elif what == "one method":
        kind = spoiled({("Challenger", swarm.VOTE, None): "slow"}, .8)
    r = swarm.run(files, out, at_once=2, first=True, kind=kind)
    for p in others:
        p.kill()
    return r, slower(pd.read_csv(out / "jobs.csv", keep_default_na=False, na_values=dict.fromkeys(("took", "cpu", "pace", "rows"), [""])))


class NoPlan(Planner):
    """Everything is asked in the usual order, until the time is over."""
    def __init__(self, folder, limit=None, brains=1, past=None):
        super().__init__(folder, None, brains, past)


SHARES = .1, .3, .5                             # of the time that all tries need


def in_little_time(name, seed, shares, brains, size=()):
    """How far off the answers really are when only a part of the tries fits in the time, with the Planner and without it. `shares` are parts of the time that all tries need. `size` is for the shops."""
    out, decisions, one_choice = [], {}, swarm.one_choice

    def heard(*given):                                          # the same, and it keeps what was decided
        decisions[given[1]] = yield from one_choice(*given)
        return decisions[given[1]]

    def once(files, folder, planner, limit):
        shutil.rmtree(folder, ignore_errors=True)
        limited(folder, swarm.EVERYONE, "longest (seconds)", limit)
        decisions.clear()
        swarm.Planner, swarm.one_choice = planner, heard
        try:
            r = swarm.run(files, folder, at_once=brains, first=True)
        finally:
            swarm.Planner, swarm.one_choice = Planner, one_choice
        return r

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        files = BUSINESSES[name](np.random.default_rng(seed), *size)[0]
        shown, key = on(files, TODAY)
        (t / "files").mkdir()
        for table, rows in shown.items():
            rows.to_csv(t / "files" / f"{table}.csv", index=False)
        tables, today = read(shown)
        data = Data(tables, today)
        ask, full = Forecaster(data, connect(data)), after_today(files, key, data)

        def really():
            for n, decision in decisions.items():
                if isinstance(decision, tuple):
                    ask.settle(n, decision[0])
            ask.said = {}
            return {str(n): float(ask.mark(full, n, ask.answer(data, n))[0]) for n, decision in decisions.items() if isinstance(decision, tuple)}

        r = once(t / "files", t / "out", NoPlan, "")
        tries = r.jobs[r.jobs.brain.isin(swarm.TRY) & (r.jobs.how == "done")]
        began, ended = tries.started.min(), (tries.started + tries.took).max()
        out.append(dict(name=name, seed=seed, share=9., way="everything", miss=really(), took=r.runner.took, tries=len(tries)))
        for share in shares:
            for way, planner in (("in the usual order", NoPlan), ("with the Planner", Planner)):
                r = once(t / "files", t / "out", planner, f"{began + share * (ended - began):.2f}")
                out.append(dict(name=name, seed=seed, share=share, way=way, miss=really(), took=r.runner.took, tries=int((r.jobs.brain.isin(swarm.TRY) & (r.jobs.how == "done")).sum()), problem=r.problem))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for what in ("same", "rules", "faults", "needed", "predict", "slower", "planner"):
        parser.add_argument(f"--{what}", action="store_true")
    parser.add_argument("--seeds", type=int, nargs="+", default=[81])
    parser.add_argument("--businesses", nargs="+", default=list(BUSINESSES))
    parser.add_argument("--times", type=int, default=3, help="sets of rules for each business")
    parser.add_argument("--quick", type=int, default=0, help="with --same: how many things a quick look is at, so that these small businesses get quick looks too")
    parser.add_argument("--processes", type=int, default=2)
    parser.add_argument("--size", type=int, nargs=2, default=(), help="with --planner --businesses shops: how many shops and items")
    parser.add_argument("--keep", help="with --planner: a file for all results")
    parser.add_argument("--brains", type=int, default=3, help="with --planner: how many brains work side by side")
    args = parser.parse_args()
    jobs = [(name, seed) for seed in args.seeds for name in args.businesses]

    with ProcessPoolExecutor(args.processes) as pool:
        if args.same:
            print("business     brains   jobs   one brain   many   files that are not the same")
            for (name, _, brains, _), other, many, one, took, problem in pool.map(same, [(*j, 2 + k % 3, args.quick) for k, j in enumerate(jobs)]):
                print(f"{name:12} {brains:6} {many:6} {one:9.1f} s {took:5.1f} s   {', '.join(other) or 'none'} {problem}", flush=True)
        if args.rules:
            total = Counter()
            for (name, seed, k), wrong, problem, done, held, failed, page, numbers in pool.map(by_the_rules, [(*j, k) for j in jobs for k in range(args.times)]):
                total.update(runs=1, jobs=done, held=held, broken=len(wrong), failed=failed, pages=page, numbers=numbers)
                if wrong or problem or failed or not page:
                    print(f"{name}, seed {seed}, rules {k}: {wrong[:3]} {problem} {failed} failed, page: {page}", flush=True)
            print(dict(total))
        if args.faults:
            total = Counter()
            for r in pool.map(go_wrong, [(*j, k) for j in jobs for k in range(args.times)]):
                right = {key: r["seen"].get(key) == FAULTS[what] for key, what in r["plan"].items()}
                total.update(runs=1, faults=len(right), right=sum(right.values()), pages=r["page"], other_numbers=r["others"], changed=len(r["changed"]), missing=len(r["missing"]), stopped=bool(r["problem"]))
                odd = {k: (what, r["seen"].get(k)) for k, what in r["plan"].items() if not right[k]}
                print(f"{r['job'][0]:12} {sum(right.values())} of {len(right)} seen as what they were, {r['took'][0]:.0f} s without them, {r['took'][1]:.0f} s with. Others changed: {r['changed'] or 'none'}. Not on the page: {r['missing'] or 'none'} {odd or ''} {r['problem']}", flush=True)
            print(dict(total))
        if args.needed:
            needed = ("all files", "everything it knows", "all numbers", "all lines", "the page")
            for job, problem, took, fine in pool.map(cannot_go_on, [(name, seed, what, do) for (name, seed), what in zip(jobs * 9, list(FAULTS) * 9) for do in needed][:args.times * len(needed)]):
                print(f"{'fine ' if fine else 'WRONG'} {job[2]:12} {job[3]:20} {took:4.0f} s   {problem}", flush=True)

    if args.predict:                                            # these two are about time, so nothing else may run next to them
        p = predict(args.times)
        p = p.assign(off=(p.says / p.real - 1).abs())
        print(p.groupby("asked")[["was", "says", "real", "off"]].agg(dict(says="median", real="median", off="median")).round(2).to_string())
        turned = p[(p.real / p.was - 1).abs() > .1]
        print(f"{len(p)} times worked out, {100 * p.off.median():.0f}% off in the middle, {100 * p.off.quantile(.9):.0f}% or less in nine of ten. "
              f"Where the change was more than 10%, it said quicker or slower rightly in {((turned.says > turned.was) == (turned.real > turned.was)).sum()} of {len(turned)}.")
    if args.planner:
        out = []
        for name, seed in jobs:
            some = in_little_time(name, seed, SHARES, args.brains, args.size)
            out += some
            print(f"{name:12} {seed}   " + "   ".join(f"{100 * np.mean(list(r['miss'].values())):.1f}% ({r['tries']}, {r['took']:.1f} s)" for r in some), flush=True)
        table = pd.DataFrame([dict(r, about=n, miss=m) for r in out for n, m in r["miss"].items()])
        print((100 * table.groupby(["share", "way"]).miss.mean()).unstack().round(1).to_string())
        table.to_csv(args.keep, index=False) if args.keep else None
    if args.slower:
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            as_big(t / "files", 4, 25)
            as_big(t / "twice", 8, 25)
            shutil.copytree(t / "files", t / "more")
            shutil.copy(t / "files" / "sales.csv", t / "more" / "returns.csv")
            print("usual runs: " + ", ".join(f"{swarm.run(t / 'files', t / 'usual', at_once=2, first=True).runner.took:.1f} s" for _ in range(5)), flush=True)
            for k in range(args.times):
                for what in STAGED:
                    r, s = staged(what, t, t / f"{what}-{k}")
                    most = max(s["reasons"], key=lambda name: s["reasons"][name])
                    print(f"{what:15} {r.runner.took:5.1f} s   {'fine ' if MEANT.get(what, what) in (None, most) else 'WRONG'} {({k: round(v, 1) for k, v in s['reasons'].items() if abs(v) > .3})}   {r.line['said'][0]}", flush=True)


if __name__ == "__main__":
    main()
