"""Desks: a few plain processes that do the work of all agents. An agent spins up when there is work for it, and is gone when the job is done.

A job can hang, crash, raise an error or eat all the memory. Then it is stopped and written down, and everything else goes on. This file and the Runner use
none of the shared tools, so that a mistake in those cannot stop them.
"""
import os

for threads in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(threads, "1")         # one core for each agent. Otherwise they get in each other's way

import ctypes
import gc
import importlib
import multiprocessing as mp
import shutil
import signal
import threading
import time
import traceback
import warnings
from dataclasses import dataclass, field, replace
from multiprocessing.connection import wait
from pathlib import Path
from types import SimpleNamespace

try:
    import psutil
    psutil.virtual_memory()
except Exception:                               # missing or damaged
    psutil = None

MB = 1 << 20
AT_ONCE = 2                                     # without psutil nobody can see how much memory is left, so no more than this many
EACH = 800                                      # MB. With less than this for each of them, they keep reading the same tables again. Then fewer agents are quicker
HOLD = .7                                       # of its share of the memory. An agent that holds more than this lets go of everything before its next job, and reads what it needs again
FREE = .05                                      # of all memory. If less is left, the largest agent is stopped, before the PC starts to swap


@dataclass
class Job:
    agent: str                                  # such as "Join checker", in agents/join_checker.py
    do: str = "work"                            # the function in that file
    give: tuple = ()
    limit: float = 600.                         # seconds
    tries: int = 0
    how: str = ""                               # done, error, too long, crashed or too much memory
    said: str = ""                              # what went wrong, without anything out of your files
    took: float = 0.
    memory: float = 0.                          # MB
    whole: "Job" = None                         # a part of a large job, that several agents do together, knows which job that is,
    mine: tuple = None                          # and which part of what
    cut: dict = field(default_factory=dict)     # a large job knows what others have already done for it, and in how many parts,
    waits: int = 0                              # how many are still at it,
    parts: int = 0                              # and how many were done by others

    @property
    def module(self):
        return f"swarm.{self.agent}" if self.agent in ("page", "pages") else "swarm.agents." + self.agent.lower().replace(" ", "_")


def desk(pipe, folder, spare):
    """What runs in another process: take a job, do it, say how it went."""
    threading.Thread(target=lambda: (mp.parent_process().join(), os._exit(0)), daemon=True).start()     # if the Runner stops, nobody will ask for the answer
    warnings.filterwarnings("ignore")           # those are for whoever writes the libraries
    signal.signal(signal.SIGINT, signal.SIG_IGN)                # Ctrl+C is for the Runner, which then stops everybody
    import swarm
    if spare:                                   # the last version of the shared tools that did well
        swarm.__path__.insert(0, spare)
    run, part = None, None
    pipe.send(None)
    while (asked := pipe.recv()) is not None:
        module, do, give, now, share, job = asked
        try:
            if part != now or taken() > HOLD * share:           # what an earlier agent had read may have changed
                run = None
                let_go()
                run, part = importlib.import_module("swarm.tools.tables").Run(folder), now
            run.job = SimpleNamespace(**job, inside=False)
            getattr(importlib.import_module(module), do)(run, *give)
            said = "done", ""
        except MemoryError:
            said = "too much memory", ""
        except BaseException as error:          # whatever goes wrong in one job must not stop the others
            cut = type(error).__name__ == "Cut"                 # see `share` in tools/folder.py. Without anything in it, a helper is done
            said = ("cut", error.args) if cut and error.args else ("done", "") if cut else ("error", where(error))
        pipe.send(said)


def taken(process=None):
    """MB of memory that a process has, or 0 if nobody can see that."""
    try:
        return psutil.Process(process).memory_info().rss / MB if psutil else 0.
    except Exception:
        return 0.


def let_go():
    """Gives the memory of what is not needed any more back to the PC."""
    gc.collect()
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except Exception:                           # Windows does this by itself
        pass


def where(error):
    """What went wrong and where, but never the words of the error itself, as they can hold something out of a file."""
    steps = [s for s in traceback.extract_tb(error.__traceback__) if "swarm" in Path(s.filename).parts]
    return type(error).__name__ + "".join(f", in {s.name} of {Path(s.filename).name} line {s.lineno}" for s in steps[-2:])


class Desk:
    def __init__(self, folder, spare):
        self.pipe, theirs = mp.get_context("spawn").Pipe()
        self.process = mp.get_context("spawn").Process(target=desk, args=(theirs, str(folder), spare), daemon=True)
        self.process.start()
        theirs.close()
        self.job, self.about, self.ready, self.began, self.most = None, (), False, time.perf_counter(), 0.

    def memory(self):
        now = taken(self.process.pid)
        self.most = max(self.most, now)
        return now

    def stop(self):
        self.process.kill()
        self.process.join()
        self.pipe.close()


class Team:
    """Hands out jobs to the desks. `record` has every job that was done."""

    def __init__(self, folder, at_once=None, spare=None):
        cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
        self.folder, self.spare, self.desks, self.record, self.part, self.needs = folder, spare, [], [], 0, {}
        fit = max(int(psutil.virtual_memory().available / MB / EACH), 1) if psutil else AT_ONCE
        self.at_once = min(at_once or max(cores - 1, 1), fit)   # one core stays free for the person

    def do(self, jobs, then=None, skip=None):
        """Does all of these jobs, as many at a time as this PC can take. `then` gets every job that is done, and says what has to be done next because of it.
        `skip` says of a job that is about to begin if there is a reason not to do it any more. If few jobs are left, a large one is cut in parts, so that more agents can help."""
        self.part += 1                          # an agent that starts now reads everything from the folder again
        todo, at_once, self.then = list(jobs), self.at_once, then or (lambda job: [])
        while todo or any(d.job for d in self.desks):
            while todo and skip and (reason := skip(todo[0])):
                self.over(todo.pop(0), reason, "", todo)
            idle = [d for d in self.desks if d.ready and not d.job]
            while todo and idle and sum(bool(d.job) for d in self.desks) < at_once:
                about = todo[0].give[:1]        # such as a number. Whoever worked on it before still has it at hand
                d = next((d for d in idle if d.about == about), idle[0])
                if not self.room(d, todo[0].agent):
                    break
                idle.remove(d)
                d.job, d.about, d.began, d.most = todo.pop(0), about, time.perf_counter(), 0.
                whole = d.job.whole or d.job
                d.pipe.send((d.job.module, d.job.do, d.job.give, self.part, self.each_gets(at_once), dict(folder=self.pieces(whole), mine=d.job.mine, cut=whole.cut, hands=at_once, idle=len(todo) < at_once)))
            if todo and len(self.desks) < at_once and sum(not d.ready for d in self.desks) < len(todo):
                self.desks.append(Desk(self.folder, self.spare))
                continue
            for pipe in wait([d.pipe for d in self.desks if d.job or not d.ready], .1):
                d = next(d for d in self.desks if d.pipe is pipe)
                try:
                    said = pipe.recv()
                except (EOFError, OSError):
                    self.lost(d, "crashed", todo)
                    continue
                if d.ready:
                    d.memory()
                    self.write(d, *said, todo)
                d.ready = True
            for d in [d for d in self.desks if d.job]:
                d.memory()
                if time.perf_counter() - d.began > d.job.limit:
                    self.lost(d, "too long", todo)
            busy = [d for d in self.desks if d.job]
            if psutil and busy and (left := psutil.virtual_memory()).available < FREE * left.total:
                self.lost(max(busy, key=Desk.memory), "too much memory", todo)
                at_once = 1                     # and the rest goes one at a time

    def room(self, desk, agent):
        """Is there enough memory for one more, if everybody who is at work takes as much as such an agent took before? One can always work."""
        busy = [(d, d.job.agent) for d in self.desks if d.job]
        if not psutil or not busy:
            return True
        left, more = psutil.virtual_memory(), sum(max(self.needs.get(name, 0) - d.memory(), 0) for d, name in [*busy, (desk, agent)])
        return left.available - more * MB > FREE * left.total

    def each_gets(self, at_once):
        """The MB that each agent can have, if as many work as may work."""
        return (psutil.virtual_memory().available / MB + sum(d.memory() for d in self.desks)) / at_once if psutil else float("inf")

    def lost(self, d, how, todo):
        """A desk that has stopped, or has to be stopped. Its job is tried once more if that could help."""
        job = d.job
        self.desks.remove(d)
        d.stop()
        if job is None:
            raise RuntimeError("Python could not start a second program on this PC")
        job.tries += 1
        if how != "too long" and job.tries < 2:
            todo.append(job)
        else:
            self.write(d, how, "", todo)

    def write(self, d, how, said, todo):
        job, d.job = d.job, None
        job.took, job.memory = job.took + time.perf_counter() - d.began, max(job.memory, d.most)
        self.needs[job.agent] = max(self.needs.get(job.agent, 0), d.most)
        self.over(job, how, said, todo)

    def over(self, job, how, said, todo):
        """What has to be done next, now that this job is done, or cannot be done."""
        whole = job.whole
        if how == "cut":                        # too large for one, so others do parts of it. Then it goes on
            what, many = said
            job.cut, job.waits = {**job.cut, what: many}, many
            todo[:0] = [replace(job, whole=job, mine=(what, k), took=0., memory=0., tries=0) for k in range(many)]
        elif whole is None:
            job.how, job.said = how, said
            self.record.append(job)
            if job.cut:
                shutil.rmtree(self.pieces(job), ignore_errors=True)
            todo += self.then(job)
        else:                                   # what a helper could not do is tried again by the one who asked, unless it took too long
            whole.took, whole.memory, whole.waits, whole.parts = whole.took + job.took, max(whole.memory, job.memory), whole.waits - 1, whole.parts + (how == "done")
            if how == "too long":
                whole.how, left = how, [j for j in todo if j.whole is whole]                 # those would only do the same
                whole.waits -= len(left)
                todo[:] = [j for j in todo if j.whole is not whole]
            if not whole.waits:
                self.over(whole, whole.how, "", todo) if whole.how else todo.insert(0, whole)

    def pieces(self, job):
        return Path(self.folder) / "pieces" / str(id(job))

    def close(self):
        for d in self.desks:
            d.stop()
        self.desks = []
