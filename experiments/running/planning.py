"""Decides what has to be done, in which order, and what can wait. It hands out work, and never decides what is true.

At the start of a run it makes a work list: one line for each number, with what to do about it and why. You find it in work.csv.
Write `first`, `not now` or `look again` in the column `yours`, and the next run keeps to it.

If you have set how long a run may take (brains.csv, "all together"), it works out what everything would take. If that does not fit,
there are two rounds. In the first round every number gets the methods that help most for the time they take, and every connection
that was found between the files. What was left out comes in the second round, for as long as there is time. So there is always an answer, and it only gets better.

What helps most is learned from its own runs, and kept in what-helps.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from answering import EVERY_YEAR, YEAR_AGO, IN_ADVANCE, MODELS, READY, TOGETHER, TOLD, TOTALS, VOTE, HALFWAY, DOWN, score, skills

SAFE = "pattern of everything"                  # the one that every number gets first
ALONE, ON_TOP = "by itself", "on top"
FIRST_ROUND = .3                                # of all the work
LEANS = ("what comes in and goes out", "what it goes into or comes from")                # methods that use a connection, and start from the answer for another number
STAGES = 2                                      # on average, this many more things are taken into account one after the other
DETAILED = "a detailed look"                    # after a quick look at a part of the things: the best few methods, on everything
SHARED = *MODELS, TOTALS                        # one model for all things. It takes long, and is only tried after everything else
START, LOADING = .05, 3000                      # seconds for each try, and rows that take as long as getting ready does
WEIGHT, MOST = 50, 500                          # tries that the numbers below count for, and how many are remembered at most, so that new ones keep counting
WORDS = {"first": "first", "not now": "not now", "later": "not now", "look again": "look again", "again": "look again"}

# method, how: the share of the miss that it takes off when it is tried, from 24 made-up businesses, and seconds for a million rows, from 10 shops with 200 items
HELPS = {("recent average", ALONE): (.004, 2.5), ("stays as it is", ALONE): (.056, 1), (SAFE, ALONE): (.001, 1), ("pattern of each group", ALONE): (.001, 1),
         ("pattern of each group it found", ALONE): (.002, 2), ("pattern of each one", ALONE): (.001, 1.2), ("the plan, corrected", ALONE): (.297, 1),
         ("what it goes into or comes from", ALONE): (.144, 2), ("what comes in and goes out", ALONE): (.043, 6.5),
         (EVERY_YEAR, ON_TOP): (.015, 2), (YEAR_AGO, ON_TOP): (.01, 2), (VOTE, ON_TOP): (.024, 2.2), (IN_ADVANCE, ON_TOP): (.217, 1.2), (TOGETHER, ON_TOP): (.05, 100), (READY, ON_TOP): (.05, 30), (TOLD, ON_TOP): (.05, 60), (TOTALS, ON_TOP): (.02, 60), (HALFWAY, ON_TOP): (.006, 1.2), (DOWN, ON_TOP): (.006, 1.2), (DETAILED, ON_TOP): (.005, 2)}
COLUMNS = ["order", "about", "what to do", "why", "tries in the first round", "tries that can wait", "seconds expected", "seconds taken", "tries left out", "what came of it", "yours"]


def kind(tool):
    """The method that a tool is about, and whether it is used by itself or on top of another one."""
    method = skills(tool)[-1]
    return method, ON_TOP if ", with " in tool or method in MODELS else ALONE


class Planner:
    def __init__(self, folder, limit=None, brains=1, past=None):
        """`limit` is the number of seconds after which nothing new is tried. `past` knows how long jobs took last time."""
        self.folder, self.limit, self.brains, self.past = Path(folder), limit, brains, past
        self.numbers, self.lines, self.now, self.two, self.questions = {}, {}, set(), False, []
        self.helps = self.read_helps()
        self.yours = self.read_yours()

    # What a person wrote, and what it learned

    def read_yours(self):
        file = self.folder / "work.csv"
        if not file.exists():
            return {}
        table, out = pd.read_csv(file, dtype=str, keep_default_na=False, sep=None, engine="python", encoding="utf-8-sig"), {}
        for line in table.to_dict("records"):
            word = str(line.get("yours", "")).strip()
            if word and word.casefold() in WORDS:
                out[line.get("about", "")] = WORDS[word.casefold()]
            elif word:
                self.questions.append(f"work.csv says “{word}” for {line.get('about')}. The Planner knows “first”, “not now” and “look again”, so this does nothing.")
        return out

    def read_helps(self):
        helps, file = {key: [WEIGHT, *known] for key, known in HELPS.items()}, self.folder / "what-helps.csv"
        if file.exists():
            for line in pd.read_csv(file).to_dict("records"):
                helps[line["method"], line["used"]] = [line["tries"], line["takes off (%)"] / 100, line["seconds for a million rows"]]
        return helps

    # The work list

    def take_in(self, n, rows, leans, locked, look, why):
        """One number, and whether a better method has to be looked for."""
        yours = self.yours.get(str(n), "")
        if yours == "look again":
            look, why = True, "you asked for it"
        elif yours == "not now" and locked:
            look, why = False, "you said not now"
        self.numbers[n] = dict(rows=rows, leans=leans, yours=yours, look=bool(look or not locked), quick=0, job=None, seen=.4, tries=[], left=0, extra=0, took=0.)
        self.lines[n] = {"about": str(n), "what to do": "look for the best method" if look or not locked else "keep its method, and forecast", "why": why, "yours": yours}

    def possible(self, n, before):
        """The methods that could be tried for it. The ones with a model for all things together take long, and are only tried after everything else. So they always wait, and do not count here."""
        it = self.numbers[n]
        it["quick"], it["job"] = before["quick"], before["locked"]
        it["tries"] = [kind(tool) for tool in before["simple"] if tool not in MODELS]
        it["tries"] += [(k if k in (EVERY_YEAR, YEAR_AGO, VOTE) else IN_ADVANCE, ON_TOP) for k in before["could"] if k not in SHARED] * STAGES
        it["tries"] += [(DETAILED, ON_TOP)] * 3 if it["quick"] else []

    def seconds(self, n, method, how):
        """How long one try takes."""
        it, quick = self.numbers[n], self.numbers[n]["quick"] and method != DETAILED
        if self.past:
            known = [t for (brain, skill, about), t in self.past.took.items() if skill == method and about == str(n) and (brain == "Scout") == bool(quick)]
            if known:
                return max(known)
        return START + self.helps.get((method, how), (0, .02, 2))[2] * (it["rows"] * (quick or 1) + LOADING) / 1e6

    def must(self, n, method, how):
        """What it falls back on, and what has the job now. They always get their turn."""
        return (method, how) == (SAFE, ALONE) or self.numbers[n]["job"] and method in skills(self.numbers[n]["job"])

    def leaning(self, n):
        """How many others lean on this number."""
        return sum(n in other["leans"] for other in self.numbers.values())

    def worth(self, n, method, how):
        """What a try is likely to bring for each second that it takes. More if others lean on this number, and if there is much left to win."""
        it = self.numbers[n]
        gain = self.helps.get((method, how), (0, .02, 2))[1] + .002
        return gain * min(it["seen"], 1.) * (1 + self.leaning(n)) * {"first": 1e3, "not now": 1e-3}.get(it["yours"], 1.) / self.seconds(n, method, how)

    def place(self, n, method, how):
        """The smallest comes first."""
        return (0, self.numbers[n]["yours"] != "first", -self.leaning(n)) if self.must(n, method, how) else (1, -self.worth(n, method, how))

    def plan(self, spent=0.):
        """Does everything fit in the time that is left? If not, this decides what comes first."""
        todo = sorted(((n, m, how) for n, it in self.numbers.items() if it["look"] for m, how in it["tries"]), key=lambda t: self.place(*t))
        need, left = sum(self.seconds(*t) for t in todo) / self.brains, np.inf if self.limit is None else max(self.limit - spent, 0)
        self.two = need > left
        used, most = 0., min(FIRST_ROUND * need, left) * self.brains
        for n, m, how in todo:
            used += self.seconds(n, m, how)
            if not self.two or used <= most or m in LEANS or self.must(n, m, how):
                self.now.add((n, m, how))
        for n, it in self.numbers.items():
            mine = it["tries"] if it["look"] else []
            now = sum((n, *t) in self.now for t in mine)
            best = max((self.worth(n, *t) for t in mine if not self.must(n, *t)), default=0)
            self.lines[n] |= {"tries in the first round": now, "tries that can wait": len(mine) - now, "seconds expected": round(sum(self.seconds(n, *t) for t in mine), 2), "order": (it["look"], best)}
        for place, n in enumerate(sorted(self.lines, key=lambda n: self.lines[n]["order"], reverse=True), 1):
            self.lines[n]["order"] = place
        return self.two

    def about(self, n, tool, quick):
        return (DETAILED, ON_TOP) if self.numbers[n]["quick"] and not quick and not any(m in tool for m in MODELS) else kind(tool)

    def can_wait(self, n, tool, quick):
        return self.two and tool != self.numbers[n]["job"] and (n, *self.about(n, tool, quick)) not in self.now

    def rank(self, n, tool, quick, turn=1):
        """What goes first when a brain is free. Without a limit nothing is changed: the work with the longest way still to go comes first."""
        return (turn, *self.place(n, *self.about(n, tool, quick))) if self.two else ()

    # What came of it

    def saw(self, n, marks, best=None):
        """Takes in what was tried for a number in one go, and how much each method took off the miss. `best` is the best score before that. Returns the best one now."""
        good = {tool: m for tool, m in marks.items() if m}
        if not good:
            return best
        scores = {tool: score(m) for tool, m in good.items()}
        self.numbers[n]["seen"] = min(self.numbers[n]["seen"] if best is not None else 1., min(float(np.mean(m, axis=0)[0]) for m in good.values()))
        usual = next((s for tool, s in scores.items() if tool == "recent average"), max(scores.values()))
        for tool, s in scores.items():
            method, how = kind(tool)
            if how == ALONE and best is None:                   # what would be lost without it
                gain = max(min((o for t, o in scores.items() if t != tool), default=s) - s, 0) / max(usual, 1e-9)
            elif how == ON_TOP and best is not None:
                gain = max(best - s, 0) / max(best, 1e-9)
            else:
                continue
            known = self.helps.setdefault((method, how), [0, .02, 2])
            known[0] = min(known[0] + 1, MOST)
            known[1] += (gain - known[1]) / known[0]
        return min([*scores.values(), *([best] if best is not None else [])])

    def close(self, jobs, said):
        """Writes the work list with what came of it, and what helped."""
        tried = jobs[(jobs.how == "done") & jobs.brain.isin(("Scout", "Maker", "Challenger")) & (jobs.skill != "")] if len(jobs) else jobs
        for n, it in self.numbers.items():
            mine = tried[tried.about == str(n)] if len(jobs) else tried
            now = (said or {}).get(str(n))
            self.lines[n] |= {"seconds taken": round(float(mine.took.sum()), 2) if len(mine) else 0., "tries left out": it["left"], "what came of it": f"{now['method']}, misses by {100 * now['misses_by']:.1f}%" if now else "nothing"}
        for (skill, brain), some in tried.groupby(["skill", "brain"]) if len(tried) else ():
            for how in (ALONE, ON_TOP):
                if (skill, how) in self.helps and (how == ON_TOP) == (skill in (EVERY_YEAR, YEAR_AGO, VOTE, IN_ADVANCE, *SHARED)):
                    known, now = self.helps[skill, how], 1e6 * max(some.took.sum() - START * len(some), 0) / (some.rows + LOADING).sum()
                    known[2] += (now - known[2]) * len(some) / (len(some) + WEIGHT)
        table = pd.DataFrame(self.lines.values())
        if len(table):
            table.reindex(columns=COLUMNS).sort_values("order").to_csv(self.folder / "work.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame([[m, how, int(tries), round(100 * gain, 2), round(sec, 2)] for (m, how), (tries, gain, sec) in self.helps.items()],
                     columns=["method", "used", "tries", "takes off (%)", "seconds for a million rows"]).to_csv(self.folder / "what-helps.csv", index=False)
