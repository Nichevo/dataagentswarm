"""Starts brains, gives them work, keeps to your rules, and writes down what every job did.

A brain is a role, and not a program of its own. The runner keeps a few plain processes alive, called desks: as many as this
PC can feed. A free desk takes the next job, whatever kind of brain it needs. So a brain "spins up" the moment there is work for
it, and is gone when the job is done. Starting a new process takes a second or two, and that only happens at the start.

What has to be done is written as a plan: a function that yields the jobs it wants done, gets the answers, and goes on from there.

    def one_number(n):
        marks = yield [Job("Forecaster", "swarm:try_out", (n, method), about=n, skill=method) for method in methods]
        best = min(marks)
        ...
        return best

Several plans run side by side, and one may wait for another by yielding it. A job can hang, crash, raise an error or eat all
the memory. Then it is stopped, the plan gets a safe answer instead, and everything else goes on.
"""
import os

for threads in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(threads, "1")         # a brain keeps to one core. Otherwise three brains on four cores start twelve threads, which get in each other's way

import importlib
import itertools
import multiprocessing as mp
import sys
import threading
import time
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from multiprocessing.connection import wait
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "any-data"))
import libraries                                                                                       # noqa: E402
from rules import EVERYONE                                                                             # noqa: E402

TICK = .05                                      # seconds between two looks at the clock and the memory
IDLE = 5                                        # a desk that has had nothing to do for this long is taken away
MB = 1 << 20
WHY = ("cores", "limit", "memory")              # what a job can be waiting for once it could start
NEW_DESK = 150                                  # MB that a desk needs before it has done anything
HANGS = 600, 20                                 # without a rule, a job is stopped after ten minutes, or 20 times what it took before if that is longer
KEEP_FREE = .05                                 # of all memory. If less is left, the largest brain is stopped, before the PC starts to swap


@dataclass
class Job:
    brain: str                                  # which kind of brain does it
    do: str                                     # what it does, as "module:function", so that another process can find it
    give: tuple = ()                            # what the function is given
    about: str = ""                             # the file or the number that it is about
    skill: str = ""                             # the method that it is about
    uses: tuple = ()                            # all methods that it uses, if there are more
    rows: int = 0                               # how much data it goes through
    otherwise: object = None                    # the answer if it cannot be done
    needed: bool = False                        # nothing can go on without it
    extra: bool = False                         # it can be left out if there is no time left
    piece_of: object = None                     # the first job of the same piece of work, if it was cut up. Together they count as one use of a method
    held: str = None                            # why it was held back
    number: int = 0
    needs: tuple = ()                           # the jobs whose answers were used to ask for this one
    asked: float = 0.
    clock: dict = field(default_factory=dict)   # what this kind of brain had been waiting for by then
    tries: int = 0
    alone: bool = False                         # it needs so much memory that nothing else may run next to it
    rank: tuple = ()                            # its place in the plan, if the Planner had to choose. The smallest comes first, and what has to be done anyway goes before that


class Plan:
    """A plan that is being carried out. Others can wait for it."""

    def __init__(self, steps, name=""):
        self.steps, self.name, self.waiting, self.done, self.answer = steps, name, [], False, None
        self.open, self.answers, self.needs, self.begun = 0, [], (), False


class CannotGoOn(Exception):
    pass


# At a desk

def pace():
    """How long the same small sum takes. If that goes up, the PC is slower, and not the brains."""
    began = time.perf_counter()
    x = np.sort(np.random.default_rng(0).random(60_000))
    sum(i * i for i in range(12_000))
    np.add.reduce(x * x)
    return time.perf_counter() - began


def go_home(runner):
    """If the runner is stopped from outside, nobody will ask for the answer any more."""
    runner.join()
    os._exit(0)


def desk(pipe, folders):
    """What runs in another process: take a job, do it, send the answer."""
    threading.Thread(target=go_home, args=(mp.parent_process(),), daemon=True).start()
    sys.path[:0] = [f for f in folders if f not in sys.path]
    known, speed, last = {}, pace(), time.perf_counter()
    pipe.send(None)
    while (job := pipe.recv()) is not None:
        do, give = job
        if time.perf_counter() - last > 1:
            speed = pace()
        began, busy = time.perf_counter(), time.process_time()
        try:
            if do not in known:
                module, name = do.split(":")
                known[do] = getattr(importlib.import_module(module), name)
            how, answer = "done", known[do](*give)
        except MemoryError:
            how, answer = "too much memory", None
        except Exception as error:                              # whatever goes wrong in one job must not stop the others
            how, answer = "error", f"{type(error).__name__}: {error} ({traceback.extract_tb(error.__traceback__)[-1].name})"
        last = time.perf_counter()
        pipe.send((how, answer, last - began, time.process_time() - busy, speed))


class Desk:
    def __init__(self, number, folders):
        self.number, (self.pipe, theirs) = number, mp.get_context("spawn").Pipe()
        self.process = mp.get_context("spawn").Process(target=desk, args=(theirs, folders), daemon=True)
        self.process.start()
        theirs.close()
        self.look, self.job, self.ready = libraries.looker(self.process.pid), None, False
        self.started = self.free_since = time.perf_counter()
        self.most = self.now = 0.

    def memory(self):
        """What it holds by itself. The tables that all brains look at together are there only once, so they do not count for each of them."""
        self.now = self.look() / MB
        self.most = max(self.most, self.now)
        return self.now

    def stop(self):
        self.process.kill()
        self.process.join()
        self.pipe.close()


# The runner

class Runner:
    def __init__(self, rules, past=None, folders=(), at_once=None, memory=None, tell=None):
        """`past` knows how long jobs took before, and how much memory they needed. `at_once` and `memory` (in MB) go before what this PC could do."""
        self.rules, self.past, self.folders, self.tell = rules, past, list(folders), tell or (lambda *_: None)
        left = libraries.memory_left()
        self.at_once = min(at_once or max(cores() - 1, 1), np.inf if left else libraries.AT_ONCE)       # one core stays free for the person
        self.memory = memory or (.7 * left[0] / MB if left else np.inf)
        self.desks, self.queue, self.used, self.record = [], defaultdict(list), Counter(), []
        self.clock, self.last = defaultdict(lambda: dict.fromkeys(WHY, 0.)), 0.
        self.numbers, self.began, self.plans, self.thinking = itertools.count(1), 0., [], 0.
        self.waking, self.peak = [], 0.                         # how long it took to start each desk, and the most memory of all of them together

    # Plans

    def run(self, steps):
        """Carries out one plan, and everything that it asks for."""
        self.began = self.last = time.perf_counter()
        try:
            top = self.begin(steps if isinstance(steps, Plan) else Plan(steps))
            while not top.done:
                self.hand_out()
                if not self.busy() and not any(self.queue.values()) and not top.done:
                    raise CannotGoOn("some plans wait for each other: " + ", ".join(p.name for p in self.plans if p.begun and not p.done))
                self.listen()
            return top.answer
        finally:
            self.took = time.perf_counter() - self.began
            for d in self.desks:
                d.stop()
            self.desks = []

    def begin(self, plan):
        if not plan.begun:
            plan.begun = True
            self.plans.append(plan)
            self.go_on(plan, None)
        return plan

    def go_on(self, plan, answers):
        """Hands a plan its answers, and takes in what it wants next."""
        while True:
            began = time.perf_counter()
            try:
                asks = plan.steps.send(answers)
            except StopIteration as end:
                self.thinking += time.perf_counter() - began
                plan.done, plan.answer = True, end.value
                for other, place in plan.waiting:
                    self.hand_in(other, place, end.value, plan.needs)
                return
            self.thinking += time.perf_counter() - began
            asks = list(asks)
            plan.answers, plan.open, before, plan.needs = [None] * len(asks), len(asks) + 1, plan.needs, ()
            for place, ask in enumerate(asks):
                if isinstance(ask, Job):
                    self.ask(ask, plan, place, before)
                else:
                    other = ask if isinstance(ask, Plan) else Plan(ask)
                    if not other.begun:
                        other.needs = before
                        self.begin(other)
                    if other.done:
                        self.hand_in(plan, place, other.answer, other.needs)
                    else:
                        other.waiting.append((plan, place))
            plan.open -= 1                                      # everything has been asked
            if plan.open:
                return
            plan.needs, answers = plan.needs or before, plan.answers

    def hand_in(self, plan, place, answer, needs):
        plan.answers[place], plan.open = answer, plan.open - 1
        plan.needs = tuple(dict.fromkeys(plan.needs + tuple(needs)))
        if not plan.open:
            self.go_on(plan, plan.answers)

    # Jobs

    def ask(self, job, plan, place, needs):
        """The one place where every job comes by before it can start. What is not allowed is not done, whoever asks for it."""
        job.number, job.needs, job.asked = next(self.numbers), tuple(needs), time.perf_counter()
        job.back = lambda answer: self.hand_in(plan, place, answer, (job.number,))
        if job.piece_of:
            job.held = job.piece_of.held
        else:
            job.held = next(filter(None, (self.rules.no(job.brain, method, job.about, self.used[method]) for method in job.uses or (job.skill,))), None)
        if not job.held and job.extra and self.rules.late:
            job.held = "no time left"
        if job.held:
            self.write(job, job.held)
            job.back(job.otherwise)
            return
        if not job.piece_of:
            self.used.update(job.uses or (job.skill,))
        job.clock = dict(self.count_waiting()[job.brain])
        job.expect = self.past.expect(job) if self.past else dict(took=0., memory=0., rest=0.)
        self.queue[job.brain].append(job)
        self.queue[job.brain].sort(key=self.turn)

    @staticmethod
    def turn(job):
        """What goes first: what the Planner says, and then the one with the longest way still to go."""
        return job.rank, -job.expect["rest"], job.number

    def out_of_time(self):
        """Once a run has taken as long as it may, no more tries are started. It finishes with the best that it has."""
        longest = self.rules.longest(EVERYONE)
        self.rules.late = longest is not None and time.perf_counter() - self.began > longest
        for jobs in list(self.queue.values()) if self.rules.late else ():
            for job in [j for j in jobs if j.extra]:
                jobs.remove(job)
                self.write(job, "no time left")
                job.back(job.otherwise)

    def busy(self):
        return [d for d in self.desks if d.job or not d.ready]

    def may_start(self, brain, job, at_work):
        """None if this job can start now, or else what it is waiting for."""
        most = self.rules.at_once(brain)
        if most is not None and sum(j.brain == brain for j in at_work) >= most:
            return "limit"
        if at_work and (job.alone or any(j.alone for j in at_work)):
            return "memory"
        taken = sum(max(d.now, d.job.expect["memory"] if d.job else 0) for d in self.desks)
        free = min((d.now for d in self.desks if d.ready and not d.job), default=0)                 # it takes over the memory of that desk
        if at_work and taken - free + max(job.expect["memory"], NEW_DESK) > self.memory:
            return "memory"
        return None if len(at_work) < self.at_once else "cores"

    def count_waiting(self):
        """Adds up, for each kind of brain, how long it has had to wait for what."""
        now = time.perf_counter()
        gone, self.last, at_work = now - self.last, now, [d.job for d in self.desks if d.job]
        for brain, jobs in self.queue.items():
            if jobs:
                self.clock[brain][self.may_start(brain, jobs[0], at_work) or "cores"] += gone
        return self.clock

    def hand_out(self):
        """Gives work to every desk that is free, and starts another one if that helps."""
        self.count_waiting()
        self.out_of_time()
        while True:
            at_work = [d.job for d in self.desks if d.job]
            can = [jobs[0] for brain, jobs in self.queue.items() if jobs and not self.may_start(brain, jobs[0], at_work)]
            if not can:
                break
            job = min(can, key=self.turn)
            free = [d for d in self.desks if d.ready and not d.job]
            if not free:
                if sum(not d.ready for d in self.desks) < len(can) and len(self.desks) < self.at_once:
                    self.desks.append(Desk(max((d.number for d in self.desks), default=0) + 1, self.folders))
                    continue
                break
            d = max(free, key=lambda d: d.now)
            self.queue[job.brain].remove(job)
            d.job, d.began, d.most = job, time.perf_counter(), d.memory()
            now = self.clock[job.brain]
            job.waited = {why: now[why] - job.clock.get(why, 0.) for why in WHY}
            d.pipe.send((job.do, job.give))

    def listen(self):
        """Waits for a moment, takes in the answers, and stops what goes on for too long or takes too much."""
        for pipe in wait([d.pipe for d in self.desks if d.job or not d.ready], TICK):
            d = next(d for d in self.desks if d.pipe is pipe)
            try:
                said = pipe.recv()
            except (EOFError, OSError):
                self.lost(d, "crashed")
                continue
            if not d.ready:
                d.ready, d.free_since = True, time.perf_counter()
                self.waking.append(d.free_since - d.started)
                continue
            how, answer, took, cpu, speed = said
            job, d.job, d.free_since = d.job, None, time.perf_counter()
            d.memory()
            self.finish(job, d, how, answer, took, cpu, speed)
        now, taken = time.perf_counter(), 0.
        for d in list(self.desks):
            taken += d.memory()
            if d.job:
                longest, most = self.rules.longest(d.job.brain, d.job.skill), self.rules.most_memory(d.job.brain)
                if now - d.began > (max(HANGS[0], HANGS[1] * d.job.expect["took"]) if longest is None else longest):
                    self.lost(d, "too long")
                elif most is not None and d.now > most:
                    self.lost(d, "too much memory")
            elif d.ready and now - d.free_since > IDLE:
                self.away(d)
        self.peak, at = max(self.peak, taken), [d for d in self.desks if d.job]
        if at and (left := libraries.memory_left()) and left[1] < KEEP_FREE:
            self.lost(max(at, key=lambda d: d.now), "too much memory")
        elif taken > self.memory and len(at) > 1:
            self.lost(max(at, key=lambda d: d.began), "made room")                              # the last one that started has the least to lose

    def away(self, d):
        d.stop()
        self.desks.remove(d)

    def lost(self, d, how):
        """A desk that has to be stopped, or has stopped by itself. Its job is tried once more if that could help."""
        job, took, most = d.job, time.perf_counter() - getattr(d, "began", d.started), d.most
        self.away(d)
        if job is None:
            return
        job.tries += 1
        if how == "made room" or how == "crashed" and job.tries < 2:
            self.write(job, how, d, took, memory=most)
            job.alone, job.asked, job.clock = how == "made room", time.perf_counter(), dict(self.clock[job.brain])
            self.queue[job.brain].insert(0, job)
        else:
            self.finish(job, d, how, None, took, np.nan, np.nan, most)

    def finish(self, job, d, how, answer, took, cpu, speed, memory=None):
        self.write(job, how, d, took, cpu, speed, memory or d.most, answer if how == "error" else "")
        if how != "done" and job.needed:
            raise CannotGoOn(f"The {job.brain} could not finish {job.about or 'its job'}: {how}{', ' + str(answer) if answer else ''}")
        job.back(answer if how == "done" else job.otherwise)

    def write(self, job, how, d=None, took=0., cpu=0., speed=np.nan, memory=0., said=""):
        """One line for every job."""
        now, waited = time.perf_counter() - self.began, getattr(job, "waited", None) or dict.fromkeys(WHY, 0.)
        self.record.append(dict(job=job.number, brain=job.brain, about=job.about, skill=job.skill, rows=job.rows, desk=d.number if d else 0, asked=job.asked - self.began,
                                started=(d.began - self.began if d else now), ended=now, took=took, cpu=cpu, memory=memory, pace=speed, how=how, said=said,
                                **{f"for_{why}": waited[why] for why in WHY}, needs=" ".join(map(str, job.needs))))
        self.tell(self.record[-1])

    def jobs(self):
        """What every job did, as a table."""
        return pd.DataFrame(self.record)


def measure(do, give, folders, counts=(1, 2, 3, 4, 6, 8), seconds=3, rounds=3):
    """How much work this PC gets done with more and more brains at once, all doing the same job again and again.

    Returns a table with, for each round and number of brains, the jobs per second, and the memory of the largest brain. The rounds go up and down in turn,
    so that a PC that is busy for a while does not count against one number of brains only.
    """
    desks, out = [Desk(k + 1, folders) for k in range(max(counts))], []
    try:
        for d in desks:
            d.pipe.recv()
            d.pipe.send((do, give))                             # everything it needs is loaded before the clock starts
        for d in desks:
            how, answer, *_ = d.pipe.recv()
            if how != "done":
                raise CannotGoOn(f"{how}: {answer}")
        for r in range(rounds):
            for k in counts if r % 2 == 0 else counts[::-1]:
                began, work, done, ended = time.perf_counter(), desks[:k], Counter(), {}
                for d in work:
                    d.pipe.send((do, give))
                while len(ended) < k:
                    for pipe in wait([d.pipe for d in work if d.number not in ended]):
                        d = next(d for d in work if d.pipe is pipe)
                        pipe.recv()
                        done[d.number] += 1
                        if time.perf_counter() - began < seconds:
                            pipe.send((do, give))
                        else:
                            ended[d.number] = time.perf_counter() - began
                out.append(dict(round=r, brains=k, speed=sum(done[n] / ended[n] for n in ended), memory=max(d.memory() for d in work)))
    finally:
        for d in desks:
            d.stop()
    return pd.DataFrame(out)


def cores():
    """The cores that this program may use."""
    return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
