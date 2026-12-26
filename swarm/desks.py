"""Desks: a few plain processes that do the work of all agents. An agent spins up when there is work for it, and is gone when the job is done.

A job can hang, crash, raise an error or eat all the memory. Then it is stopped and written down, and everything else goes on. This file and the Runner use
none of the shared tools, so that a mistake in those cannot stop them.
"""
import os

for threads in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(threads, "1")         # one core for each agent. Otherwise they get in each other's way

import importlib
import multiprocessing as mp
import threading
import time
import traceback
import warnings
from dataclasses import dataclass
from multiprocessing.connection import wait
from pathlib import Path

try:
    import psutil
    psutil.virtual_memory()
except Exception:                               # missing or damaged
    psutil = None

MB = 1 << 20
AT_ONCE = 2                                     # without psutil nobody can see how much memory is left, so no more than this many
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

    @property
    def module(self):
        return f"swarm.{self.agent}" if self.agent in ("page", "pages") else "swarm.agents." + self.agent.lower().replace(" ", "_")


def desk(pipe, folder, spare):
    """What runs in another process: take a job, do it, say how it went."""
    threading.Thread(target=lambda: (mp.parent_process().join(), os._exit(0)), daemon=True).start()     # if the Runner stops, nobody will ask for the answer
    warnings.filterwarnings("ignore")           # those are for whoever writes the libraries
    import swarm
    if spare:                                   # the last version of the shared tools that did well
        swarm.__path__.insert(0, spare)
    run, part = None, None
    pipe.send(None)
    while (asked := pipe.recv()) is not None:
        module, do, give, now = asked
        try:
            if part != now:                     # what an earlier agent had read may have changed
                run, part = importlib.import_module("swarm.tools.tables").Run(folder), now
            getattr(importlib.import_module(module), do)(run, *give)
            said = "done", ""
        except MemoryError:
            said = "too much memory", ""
        except BaseException as error:          # whatever goes wrong in one job must not stop the others
            said = "error", where(error)
        pipe.send(said)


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
        self.job, self.ready, self.began, self.most = None, False, time.perf_counter(), 0.

    def memory(self):
        try:
            now = psutil.Process(self.process.pid).memory_info().rss / MB if psutil else 0.
        except Exception:
            now = 0.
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
        self.at_once = min(at_once or max(cores - 1, 1), 99 if psutil else AT_ONCE)               # one core stays free for the person

    def do(self, jobs, then=None, skip=None):
        """Does all of these jobs, as many at a time as this PC can take. `then` gets every job that is done, and says what has to be done next because of it.
        `skip` says of a job that is about to begin if there is a reason not to do it any more."""
        self.part += 1                          # an agent that starts now reads everything from the folder again
        todo, at_once, self.then = list(jobs), self.at_once, then or (lambda job: [])
        while todo or any(d.job for d in self.desks):
            while todo and skip and (reason := skip(todo[0])):
                todo[0].how = reason
                self.record.append(todo[0])
                todo += self.then(todo.pop(0))
            idle = [d for d in self.desks if d.ready and not d.job]
            for d in idle[:len(todo)]:
                if sum(bool(o.job) for o in self.desks) < at_once and self.room(d, todo[0].agent):
                    d.job, d.began, d.most = todo.pop(0), time.perf_counter(), 0.
                    d.pipe.send((d.job.module, d.job.do, d.job.give, self.part))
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
        d.job.how, d.job.said, d.job.took, d.job.memory = how, said, time.perf_counter() - d.began, d.most
        self.record.append(d.job)
        self.needs[d.job.agent] = max(self.needs.get(d.job.agent, 0), d.most)
        job, d.job = d.job, None
        todo += self.then(job)

    def close(self):
        for d in self.desks:
            d.stop()
        self.desks = []
