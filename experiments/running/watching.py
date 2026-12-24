"""Looks at what the runner wrote down: where the time went, what would make it quicker, how many brains this PC can run, and what is
slower than it used to be.

Everything comes from one table with a line for every job (jobs.csv). Nothing here needs to know what the brains do.
"""
import heapq
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from running import MB, NEW_DESK, WHY, cores

BUSY, STARTING = "every brain that may run is at work", "brains are starting"
BEFORE = 8                                      # runs that say what is usual
MATTERS = .05                                   # a brain or a method is worth a word if it makes a run this much longer
SLOWER = 1.3                                    # and if it takes this many times as long as usual
LEFT_OUT = ["not allowed", "used up", "no time left"]                # jobs that a rule or the clock left out, which is not a problem


def parents(jobs):
    return {j.number: [int(n) for n in str(j.needs).split() if n not in ("", "nan")] for j in jobs.rename(columns=dict(job="number")).itertuples()}


def final(jobs):
    """One line for each job. A job that was tried twice has two, and only the last one had an answer."""
    return jobs.drop_duplicates("job", keep="last")


def still_to_go(jobs):
    """How long the longest way is from the start of each job to the end of the run."""
    needs, took = parents(jobs), jobs.groupby("job").took.sum().to_dict()
    after = defaultdict(list)
    for job, before in needs.items():
        for b in before:
            after[b].append(job)
    rest = {}
    for job in sorted(took, reverse=True):      # a job always has a higher number than the ones it needs
        rest[job] = took[job] + max((rest[a] for a in after[job]), default=0.)
    return rest


# What the runner knows from before

class Past:
    """How long jobs took last time, how much memory they needed, and how long the way behind them still was. The runner uses it to choose what goes first."""

    def __init__(self, jobs):
        self.took, self.rest, self.memory, self.kind = {}, {}, {}, {}
        if jobs is None or not len(jobs):
            return
        jobs = jobs[jobs.run == jobs.run.max()] if "run" in jobs else jobs
        jobs = jobs[jobs.how == "done"].fillna(dict(skill="", about=""))
        rest = still_to_go(jobs)
        for j in jobs.itertuples():
            key = j.brain, j.skill, j.about
            self.took[key], self.rest[key] = max(j.took, self.took.get(key, 0)), max(rest[j.job], self.rest.get(key, 0))
            self.memory[key], self.memory[j.brain] = max(j.memory, self.memory.get(key, 0)), max(j.memory, self.memory.get(j.brain, 0))
        self.kind = jobs.assign(rest=jobs.job.map(rest)).groupby("brain")[["took", "rest"]].median().to_dict("index")

    def expect(self, job):
        key, kind = (job.brain, job.skill, job.about), self.kind.get(job.brain, dict(took=0., rest=0.))
        return dict(took=self.took.get(key, kind["took"]), rest=self.rest.get(key, kind["rest"]), memory=self.memory.get(key, self.memory.get(job.brain, 0.)))


# What if? The same jobs again, with other rules or on another PC

def replay(jobs, at_once, limits=None, memory=None, on=None, faster=None, start=.5):
    """How long the run would have taken with other rules, without doing any of it again. Returns the seconds, and when each job would have started.

    `limits` is how many of each kind may work at once, `on` is the number of cores, and `faster` divides the time of some kinds of brain.
    More brains than cores have to share them.
    """
    jobs, needs, rest = final(jobs), parents(jobs), still_to_go(jobs)
    on, limits, memory = on or cores(), limits or {}, memory or np.inf
    todo = {j.job: j.took / (faster or {}).get(j.brain, 1) for j in jobs.itertuples()}
    brain, needed = dict(zip(jobs.job, jobs.brain)), dict(zip(jobs.job, jobs.memory.fillna(0)))
    waits, after = {j: sum(n in todo for n in needs[j]) for j in todo}, defaultdict(list)
    for j in todo:
        for n in needs[j]:
            after[n].append(j)
    ready, running, now, started = [j for j in todo if not waits[j]], {}, start, {}
    while ready or running:
        ready.sort(key=lambda j: (-rest[j], j))
        work = Counter(brain[j] for j in running)
        for j in list(ready):
            if len(running) >= at_once:
                break
            fits = not running or sum(needed[r] for r in running) + needed[j] <= memory
            if fits and work[brain[j]] < limits.get(brain[j], np.inf):
                ready.remove(j)
                running[j], started[j] = todo[j], now
                work[brain[j]] += 1
        speed = min(1., on / len(running))
        step = min(running.values()) / speed
        now += step
        for j in list(running):
            running[j] -= step * speed
            if running[j] <= 1e-9:
                del running[j]
                for a in after[j]:
                    waits[a] -= 1
                    if not waits[a]:
                        ready.append(a)
    return now, started


def what_if(jobs, at_once, limits=None, memory=None, on=None):
    """What would make this run quicker? Each change by itself, with the seconds that it would save, the best first."""
    limits, on = {k: v for k, v in (limits or {}).items() if v is not None}, on or cores()
    now, out = replay(jobs, at_once, limits, memory, on)[0], []
    again = lambda **other: replay(jobs, **{**dict(at_once=at_once, limits=limits, memory=memory, on=on), **other})[0]
    for brain, most in limits.items():
        for more in sorted({most + 1, 2 * most, np.inf}):
            out.append(("limit", brain, more, again(limits={**limits, brain: more})))
    if limits:
        out.append(("limits", "", np.inf, again(limits={})))
    out += [("brains", "", at_once + more, again(at_once=at_once + more)) for more in (1, 2)]
    out += [("cores", "", on + more, again(at_once=at_once + more, on=on + more)) for more in (1, 2, 4)]
    out += [("faster", brain, 2, again(faster={brain: 2})) for brain in jobs.brain.unique()]
    if memory and memory < jobs.memory.max() * at_once:
        out.append(("memory", "", 2 * memory, again(memory=2 * memory)))
    return now, pd.DataFrame(out, columns=["what", "brain", "to", "seconds"]).assign(saves=lambda t: now - t.seconds).sort_values("saves", ascending=False, ignore_index=True)


# Where did the time go?

def where(jobs, at_once, limits=None):
    """Cuts the run into pieces, and says for each piece what it was waiting for. Returns the seconds for each reason, the longest first.

    A piece is well spent if every brain that may run is at work. If not, either something else held a job back, or nothing else could be done yet.
    """
    limits, rest = limits or {}, still_to_go(jobs)
    times = np.unique(np.r_[0, jobs.asked, jobs.started, jobs.ended])
    first, out = jobs[jobs.took > 0].started.min(), Counter()
    for a, b in zip(times, times[1:]):
        middle = (a + b) / 2
        at_work, waiting = jobs[(jobs.started <= middle) & (jobs.ended > middle)], jobs[(jobs.asked <= middle) & (jobs.started > middle)]
        work = at_work.brain.value_counts()
        if len(at_work) >= at_once:
            why = BUSY, ""
        elif middle < first or len(waiting) and not len(at_work):
            why = STARTING, ""
        elif len(waiting):
            held = [brain for brain in waiting.brain.unique() if work.get(brain, 0) >= limits.get(brain, np.inf)]
            why = ("limit", held[0]) if held else ("memory", "") if waiting.for_memory.sum() > 0 else (STARTING, "")
        elif len(at_work):
            slowest = max(at_work.itertuples(), key=lambda j: rest[j.job])
            why = "waits for", slowest.brain
        else:
            continue
        out[why] += b - a
    return out.most_common()


def chain(jobs):
    """The jobs that the run had to wait for, one after the other, from the first to the last. Any of these made quicker makes the run shorter, until another chain is the longest."""
    jobs, needs, out = final(jobs[jobs.took > 0]).set_index("job", drop=False), parents(jobs), []
    if not len(jobs):
        return out
    j = jobs.loc[jobs.ended.idxmax()]
    while True:
        out.append(int(j.job))
        before = jobs[(jobs.ended <= j.started + .02) & (jobs.started < j.started) & ~jobs.job.isin(out)]
        if not len(before):
            return out[::-1]
        asked_by = before[before.job.isin(needs[j.job])]
        waited = j.started - j.asked > .1                       # it could have started earlier, so it was a place that it waited for, and not an answer
        same = before[before.brain == j.brain] if j.for_limit > max(j.for_cores, j.for_memory) else before
        j = (same if waited and len(same) else asked_by if len(asked_by) else before).sort_values("ended").iloc[-1]


# How many brains could this PC run?

def room(jobs, memory, on=None):
    """How many brains could be at work at once, by what each of them needs, and by how much of the work can be done side by side."""
    on, rest = on or cores(), still_to_go(jobs)
    work, longest = jobs.took.sum(), max(rest.values())
    most = jobs.groupby("brain").memory.max()
    fit = lambda m: int(memory // m) if m > 0 and np.isfinite(memory) else np.inf         # if nobody saw how much memory they take, that sets no limit here
    return dict(cores=on, memory=fit(most.max()), by_brain={b: fit(m) for b, m in most.items()}, largest=float(most.max()), useful=work / longest, work=work, longest=longest)


# What does each brain need?

def needs(jobs, by="brain"):
    """The processor time and the memory that each kind of brain needed, or each method (by="skill"). The memory is that of the largest one, with the data that it holds."""
    done = final(jobs[jobs.took > 0]).fillna(dict(skill=""))
    done = done.assign(busy=done.cpu.where(done.cpu > 0, done.took))
    return done[done[by] != ""].groupby(by).agg(jobs=("took", "size"), work=("busy", "sum"), longest=("busy", "max"), memory=("memory", "max")).sort_values("work", ascending=False)


def grown(jobs, times, grows=None):
    """The same jobs, if there were so many times as much data. A worker needs `NEW_DESK` before it holds any data, and the rest grows with the rows."""
    grows = grows or growth(jobs)
    size = jobs.brain.map(lambda b: times ** grows.get(b, 1.))
    return jobs.assign(took=jobs.took * size, cpu=jobs.cpu * size, memory=np.maximum(jobs.memory, 0).where(jobs.memory <= NEW_DESK, NEW_DESK + (jobs.memory - NEW_DESK) * times), rows=jobs.rows * times)


def most_data(jobs, memory):
    """How many times as much data one brain could still hold on this PC."""
    return (memory - NEW_DESK) / max(jobs.memory.max() - NEW_DESK, 1.)


# Slower than it used to be?

def growth(jobs):
    """How much longer a job takes when it has twice the rows, for each kind of brain: 1 is twice as long, 0 is no longer.

    It is seen from the same job in runs with other amounts of data. Other jobs do other things, so they say nothing about it. Without such runs, twice the data is twice the work.
    """
    done = jobs[(jobs.how == "done") & (jobs.rows > 0) & (jobs.took > 0)].fillna(dict(skill="", about=""))
    done = done.assign(x=np.log(done.rows.astype(float)), y=np.log(done.cpu.where(done.cpu > 0, done.took).astype(float)))
    done[["x", "y"]] -= done.groupby(["brain", "skill", "about"])[["x", "y"]].transform("mean")
    return {brain: float(np.clip((j.x * j.y).sum() / (j.x ** 2).sum(), 0, 1.2)) if np.sqrt((j.x ** 2).mean()) > .05 else 1. for brain, j in done.groupby("brain")}


def slower(jobs, run=None):
    """What made this run take more or less work than usual, in seconds: more jobs, more data, other programs, the PC itself, or one brain or method.

    Returns the seconds of work in this run and usually, the reasons with their seconds, and the brains and methods that became slower by themselves.
    """
    run = jobs.run.max() if run is None else run
    before = sorted(jobs.run[jobs.run < run].unique())[-BEFORE:]
    if len(before) < 3:                                         # too little to know what is usual
        return None
    jobs = jobs[jobs.how == "done"].fillna(dict(skill="", about=""))
    grows = growth(jobs[jobs.run.isin(before)])
    per = jobs[jobs.run.isin([*before, run])].groupby(["run", "brain", "skill"]).agg(times=("took", "size"), took=("took", "sum"), cpu=("cpu", "sum"), rows=("rows", "mean")).reset_index()
    pace = jobs.groupby("run").pace.median()
    now, usual = per[per.run == run].set_index(["brain", "skill"]), per[per.run != run]
    reasons, own, known = Counter(), [], {}
    for key in sorted({*now.index, *map(tuple, usual[["brain", "skill"]].drop_duplicates().to_numpy())}):
        then = usual[(usual.brain == key[0]) & (usual.skill == key[1])].set_index("run").reindex(before)
        times0 = then.times.fillna(0).median()
        work0 = times0 * (then.cpu / then.times).median() * (then.took / then.cpu.clip(lower=1e-6)).median() if times0 else 0.
        if key not in now.index or not work0 > 0:               # it is gone, or it was never there before
            reasons["jobs"] += now.took.get(key, 0.) - work0
            continue
        n = now.loc[key]
        known[key] = n, times0, work0, (then.took / then.cpu.clip(lower=1e-6)).median(), (max(n.rows, 1) / max(then.rows.median(), 1)) ** grows.get(key[0], 1.)
    # The PC itself is only slow if its own small test says so, and most of the brains feel it
    felt = sorted((n.cpu / n.times * times0 * wait0 / (work0 * data), work0) for n, times0, work0, wait0, data in known.values())
    half = np.cumsum([w for _, w in felt]) if felt else np.zeros(1)
    test, most = pace[run] / pace[before].median(), felt[int(np.searchsorted(half, half[-1] / 2))][0] if felt else 1.
    slow_pc = min(test, most) if min(test, most) > 1 else max(test, most) if max(test, most) < 1 else 1.
    for key, (n, times0, work0, wait0, data) in known.items():
        why = {"other programs": n.took - n.cpu * wait0, "the PC": work0 * (slow_pc - 1), "data": work0 * slow_pc * (data - 1)}
        rest = n.took - work0 - sum(why.values())               # what is left is more jobs, as far as there are more, and then the brain itself
        why["jobs"] = float(np.clip((n.times / times0 - 1) * work0 * slow_pc * data, min(rest, 0), max(rest, 0)))
        why["brains"] = rest - why["jobs"]
        for k, v in why.items():
            reasons[k] += v
        own.append((*key, why["brains"], 1 + why["brains"] / max(n.took - why["brains"], 1e-6), n.times))
    took0 = usual.groupby("run").took.sum().median()
    own = [o for o in own if o[2] > MATTERS * took0 and o[3] > SLOWER]
    return dict(work=now.took.sum(), usual=took0, reasons=dict(reasons.most_common()), own=sorted(own, key=lambda o: -o[2]), pc=slow_pc)


def summary(jobs, took, at_once, limits=None, memory=None, peak=0., on=None):
    """One line about a run, for runs.csv."""
    done, spent = jobs[jobs.took > 0], where(jobs, at_once, limits)
    held = next(((why, brain) for (why, brain), _ in spent if why not in (BUSY, STARTING)), ("", ""))
    return dict(took=took, work=done.took.sum(), jobs=len(final(jobs)), rows=jobs.rows.max(), brains=at_once, busy=done.took.sum() / max(took * at_once, 1e-9), memory=jobs.memory.max(), peak=peak, memory_limit=memory if memory and np.isfinite(memory) else None, cores=on or cores(), pace=jobs.pace.median(),
                share=done.cpu.sum() / max(done[done.cpu.notna()].took.sum(), 1e-9), problems=int((~jobs.how.isin(["done", *LEFT_OUT])).sum()), not_done=int(jobs.how.isin(LEFT_OUT).sum()),
                held_up_by=" ".join(filter(None, held)), held_up=sum(s for (why, brain), s in spent if (why, brain) == held))
