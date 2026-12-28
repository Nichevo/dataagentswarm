"""Judge: which method gets the job for each number?

Reads   columns, connections, offers, beliefs, and what the Forecasters said about earlier days
Writes  numbers (what is worth a forecast), tries (what it wants to see), marks, chosen
Cares   that nothing gets the job by luck, and that no forecast has seen what it had to tell

A method is tried on a day a year ago and on three later ones, with everything after that day hidden, and marked on what really came. The simple methods go first.
Something more is only taken into account if that is clearly better. With thousands of things, every method first gets a quick look at a small part of them.
A method that already has the job keeps it, unless another one is much better, or it is suddenly much further off than it promised.
"""
import numpy as np
import pandas as pd

from ..tools.scores import ABOUT, CLEARLY, MUCH, PROVEN, better, fair, mark, mostly, pick, promise, score
from ..tools.tables import Number
from ..tools.wanted import went_short

SIMPLE = "recent average"
PATTERN = "pattern of "
STEPS = 8                                       # of history. With less there is nothing to go by
A_WEEK, WEEKS = 3, 26                           # rows with a date each: at least so many a week, for so long
A_THING = 12                                    # of those rows for each thing, on average. Otherwise it is forecast for fewer kinds of things
LEFT = .05                                      # a model that learns from all things only gets a turn if the best of the others misses by more than this. Half of it for a ready-made one
FEW = 100                                       # with no more things than this, a ready-made one answers in a second or two, so it always gets a turn
SURE = .01                                      # and a model of the totals only if the totals of the groups are off by more than this
CLOSE = 1.03                                    # what is no more than 3% worse than the best in a quick look, is worth a detailed one
BROKEN, SMALL = 2, .05                          # a method that misses by twice what it promised, and by more than a few points, has to win its job again
AGAIN = 91                                      # days after which every method gets a new chance, as there is more to learn from


# What is worth a forecast?

def begin(run):
    already = set(run.read("connections").query("kind == 'forecast of'").other)
    found = [n for n in run.numbers("amount", "level") if not n.events and str(n) not in already and len(run.history(n)) >= STEPS]
    for name in run.names():
        if run.table(name).shape == "events":
            found += rows_a_week(run, run.table(name))
    c, names, order = run.read("connections"), {str(n): n for n in found}, []
    leans = {name: [o for o in c.other[(c.number == name) & c.kind.isin(["goes into", "in and out"])] if o in names and o != name] for name in names}

    def add(name, above=()):                                    # what a number leans on goes first. In a circle, somebody has to
        for other in leans[name]:
            if other not in order and other not in above:
                add(other, (*above, name))
        if name not in order:
            order.append(name)
    for name in names:
        add(name)
    run.write("numbers", [(k, n.table, n.column, n.when, "|".join(n.things), "yes" if n.events else "no", "level" if run.is_level(n) else "amount", run.step(n), run.wide(n).shape[1],
                           "|".join(o for o in leans[k] if order.index(o) < order.index(k))) for k in order for n in [names[k]]])


def rows_a_week(run, t):
    """How many rows there are in each week, such as orders, and what they add up to."""
    if not t.stages():
        return []
    when = t.rows[t.stages()[0]].dropna()
    weeks = (run.today - when.min()).days / 7 if len(when) else 0
    if weeks < WEEKS or len(when) / weeks < A_WEEK:
        return []
    things = sorted(t.columns("thing"), key=lambda c: t.rows[c].nunique())
    while things and len(t.rows) < A_THING * len(t.rows[things].drop_duplicates()):
        things.pop()
    things = tuple(c for c in t.columns("thing") if c in things)
    varies = lambda c: pd.api.types.is_numeric_dtype(t.rows[c]) and t.rows[c].nunique() > 1 and not any((t.rows.groupby(k, observed=True)[c].nunique() <= 1).all() for k in t.columns("thing"))
    return [Number(t.name, c, t.stages()[0], things, True) for c in ["", *filter(varies, t.columns("fixed"))]]


# Which method gets the job?

def judge(run, number, slot, late=False):
    """Marks what was tried since the last time, and then either asks for more or decides. It starts from the first question every time, so nothing has to be remembered in between."""
    n = run.number(number)
    days, tries, marks = earlier_days(run, n), run.read("tries", slot), run.read("marks", slot)
    marks = pd.concat([marks, marked(run, n, tries, marks)], ignore_index=True)
    run.write("marks", marks, slot)
    known = {(r.method, r.day, r.quick): None if np.isnan(r.miss) else tuple(x for x in (r.miss, r.lean, r.typical, r.totals, r.steps) if not np.isnan(x)) for r in marks.itertuples()}
    had = next((b for b in run.read("beliefs").itertuples() if b.kind == "method" and b.about == number and b.yours != "no"), None)
    offers = run.read("offers", slot)
    kinds = dict(zip(offers.method, offers.kind)) or {SIMPLE: "simple"}
    locked = (had.yours or had.says) if had is not None else ""
    steps = decide(kinds, locked if locked and set(locked.split(", with ")) <= set(kinds) else None, lambda m: review(run, had, m), run.wide(n).shape[1] <= FEW)
    asked = None
    while True:
        try:
            wants = steps.send(asked)
        except StopIteration as end:
            method, why, all_marks = end.value
            break
        missing = [(method, day, "yes" if quick else "no") for method, quick in wants for day in days if (method, day, "yes" if quick else "no") not in known]
        if missing and not late:
            run.write("tries", [(number, *m) for m in missing], slot)
            return
        asked = [[m for day in days if (m := known.get((method, day, "yes" if quick else "no")))] for method, quick in wants]
    settle(run, number, slot, days, known, method, why, all_marks, late)


def settle(run, number, slot, days, known, method, why, marks, late):
    """The method that got the job says what comes next. If it cannot, the simplest one does."""
    if (method, run.today, "no") in known and not run.try_file(number, method, run.today).exists():
        method, why = SIMPLE, f"{method} could not say what comes next"
    wants = [(method, day, "no") for day in ([] if late else days) + [run.today] if (method, day, "no") not in known]
    if wants:
        run.write("tries", [(number, *w) for w in wants], slot)
        return
    mine = [m for day in days if (m := known.get((method, day, "no")))]
    miss, lean = (float(np.mean([m[k] for m in mine])) if mine else np.nan for k in (0, 1))
    run.write("tries", [], slot)
    run.write("chosen", [(number, method, promise(marks) if marks else miss, lean, why, len(mine), where(run, number, method, run.today))], slot)


def where(run, number, method, day, quick=False):
    """The file with this forecast, as seen from the folder of the run."""
    return run.try_file(number, method, day, quick).relative_to(run.folder).as_posix()


def earlier_days(run, n):
    """This day a year ago and three later days, or as many of them as the history allows. What only happens in August can only be tested in August. That is what the first day is for."""
    dates, ahead, day = run.history(n).index, run.ahead, pd.Timedelta(days=1)
    far = (dates <= run.today - 3 * ahead * day).sum() >= STEPS
    backs = [364] * (ahead < 364) + ([3 * ahead, 2 * ahead, ahead] if far else [5 * ahead // 3, 4 * ahead // 3, ahead])
    days = [(back, run.today - back * day) for back in backs]
    return [d for back, d in days if (dates <= d).sum() >= STEPS and not (back == 364 and (d - dates[0]).days < 350)]              # otherwise there is too little history to go back this far


def marked(run, n, tries, marks):
    """The marks for everything that was tried. If there is no forecast, the method failed, and that is written down too."""
    done = set(zip(marks.method, marks.day, marks.quick))
    todo = [(r.method, r.day, r.quick) for r in tries.itertuples() if (r.method, r.day, r.quick) not in done]
    if not todo:
        return None
    real, level, step, out = run.history(n), run.is_level(n), run.step(n), []
    short = went_short(run, n, real)
    groups = pd.DataFrame({name: pd.factorize(g)[0] for name, g in run.groups(n).items() if len(set(g)) <= 200}, index=run.wide(n).columns)
    for method, day, quick in todo:
        said = run.at(day).tried(str(n), method, quick == "yes")
        if said is None or day == run.today:
            out.append((str(n), method, day, quick, *[np.nan] * 5, ""))
            continue
        came = run.wide(n, said.index).reindex(columns=said.columns).fillna(0) if n.events else run.wide(n).reindex(index=said.index, columns=said.columns)
        if short is not None:                                   # where less went out than usual because nothing was left, nobody knows what was wanted
            held = short.reindex(index=said.index, columns=said.columns, fill_value=False)
            said, came = said.mask(held), came.mask(held)
        views = [g.to_numpy(int) for _, g in groups.reindex(said.columns).fillna(0).items()]
        views = [np.zeros(said.shape[1], int), *views] if views else []
        out.append((str(n), method, day, quick, *mark(said, came, level, step, views, run.each_step), where(run, str(n), method, day, quick == "yes")))
    return pd.DataFrame(out, columns=marks.columns)


def review(run, had, marks):
    """Does the method that has the job keep it without a new search? Not if it broke its promise, or if that search was long ago."""
    missed = np.mean([m[0] for m in marks]) if marks else np.inf
    if had.yours:                                               # a person chose it
        return True
    if had.score < .5 or missed > max(BROKEN * had.expects, had.expects + SMALL):
        return False
    return pd.isna(had.checked) or (run.today - had.checked).days < AGAIN


def decide(kinds, locked, fine, few=False):
    """The search for the best method, as a list of questions. It yields what it wants to see tried, as (method, whether a quick look will do), and gets the marks of each.

    `kinds` says what is on offer. Returns the method, why, and all marks.
    """
    look, extra = {}, [k for k, kind in kinds.items() if kind == "total"]
    if locked:
        look[locked], = yield [(locked, False)]
        if look[locked] and fine(look[locked]):
            return locked, "it already had the job", look
    quick = "quick" in kinds.values()
    best, marks = yield from search(kinds, quick, few)
    if quick and marks:
        close = worth_a_look(marks, best, [k for k in kinds if kinds[k] in ("all together", "ready-made")])
        first, marks = [m for m in kinds if kinds[m] in ("all together", "ready-made") and any(m in tool for tool in close)], {}
        for some in filter(None, (first, [tool for tool in close if tool not in first])):         # what takes long to learn is learned once, and the others use it
            marks |= dict(zip(some, (yield [(tool, False) for tool in some])))
        marks = fair(marks)
        ahead = min(marks, key=lambda tool: score(marks[tool]), default=best)
        best = ahead if best not in marks or ahead.count(", with ") < best.count(", with ") or better(marks[ahead], marks[best]) else best
    for k in [k for k, kind in kinds.items() if kind == "totals"]:
        if marks and best.startswith(PATTERN) and np.mean(marks[best], axis=0)[3] > SURE:         # late in the search, so that it is about everything that was taken into account
            m, = yield [(f"{best}, with {k}", False)]
            if m and len(m) == len(marks[best]):
                marks[f"{best}, with {k}"] = m
                best = f"{best}, with {k}" if better(m, marks[best]) else best
    if extra and marks:
        ways = [f"{best}, with {k}" for k in extra]
        marks |= {tool: m for tool, m in zip(ways, (yield [(tool, False) for tool in ways])) if m and len(m) == len(marks[best])}
        by_a_model = any(kinds.get(k) in ("all together", "ready-made") for k in best.split(", with "))              # those know enough about the total
        for tool, by in zip(ways, (CLEARLY if by_a_model else ABOUT, MUCH)):               # half of the way, and then all of it
            if tool in marks and better(marks[tool], marks[best], by):
                best = tool
    if locked and look[locked] and marks and locked != best:
        marks = fair(marks | look)
        if locked in marks and best in marks and pick({best: marks[best], locked: marks[locked]}, locked) == locked:
            return locked, "nothing was much better", marks
    return best, "it did best on earlier days" if marks else "nothing could be tried", marks


def search(kinds, quick, few):
    """Starts with the simple methods. Then takes one more thing into account at a time, for as long as that clearly helps."""
    of = lambda *kind: [k for k in kinds if kinds[k] in kind]
    simple = of("simple") or [SIMPLE]
    marks = fair(dict(zip(simple, (yield [(tool, quick) for tool in simple]))))
    best = pick({tool: m[-3:] for tool, m in marks.items()}) or simple[0]
    if not marks and of("ready-made"):                         # with too little history to try anything, one that has seen thousands of others is the best guess
        return of("ready-made")[0], marks
    could, shape = of("extra", "known") if marks else [], pick({tool: m for tool, m in marks.items() if tool.startswith(PATTERN)})
    takes, going, named = [], True, lambda shape, takes: ", with ".join([shape, *takes])
    while going and shape:
        going, trials, more = False, {}, [k for k in could if k not in takes]
        for one_more, m in zip(more, (yield [(named(shape, [*takes, k]), quick) for k in more])):
            if m and len(m) == len(marks[shape]):
                tool = named(shape, [*takes, one_more])
                marks[tool] = m
                if better(m, marks[best], PROVEN if kinds[one_more] == "known" else CLEARLY):
                    trials[tool] = one_more
        if trials:                                              # take the one that helps most, and see what else still helps after that
            best = min(trials, key=lambda tool: score(marks[tool]))
            takes.append(trials[best])
            going = True
    if takes:                                                   # shapes that were almost as good get another chance with all of this
        close = [tool for tool, m in marks.items() if tool.startswith(PATTERN) and ", with " not in tool and tool != shape and score(m) < score(marks[shape]) / CLEARLY ** 2]
        tried = {named(other, takes): m for other, m in zip(close, (yield [(named(other, takes), quick) for other in close])) if m and len(m) == len(marks[shape])}
        marks |= tried
        best = min((best, *tried), key=lambda tool: score(marks[tool]))
    left = max(np.mean(marks[best], axis=0)[[0, -1]]) if marks else 0
    models = [k for k in of("all together", "ready-made") if left > (LEFT if kinds[k] == "all together" else 0 if few else LEFT / 2)]
    alone = {}
    for k in models:                                            # they take long, so they come last, and only if there is much left to win. One after the other, because each takes a lot of memory
        m, = yield [(k, quick)]
        alone |= {k: m} if m and len(m) == len(marks[best]) else {}
    twins = [k for k in alone if kinds[k] == "ready-made"]      # the same model, with and without what is known in advance. Only the better one goes on
    worse = max(twins, key=lambda k: score(alone[k])) if len(twins) > 1 else None
    alone = {k: m for k, m in alone.items() if k != worse}
    if alone:                                                   # each one averaged with the best of the others, all of them averaged, and that with the models only
        some = [[k] for k in alone] + [list(alone)] * (len(alone) > 1)
        ways = ([named(best, takes) for takes in some] if best.startswith(PATTERN) else []) + ([named(some[-1][0], some[-1][1:])] if len(alone) > 1 else [])
        tried = alone | {tool: m for tool, m in zip(ways, (yield [(tool, quick) for tool in ways])) if m and len(m) == len(marks[best])}
        marks |= tried
        ahead = min(tried, key=lambda tool: score(tried[tool]))
        best = ahead if better(tried[ahead], marks[best]) and mostly(tried[ahead], marks[best]) else best
    return best, marks


def worth_a_look(marks, best, models, most=3):
    """After a quick look: the methods that deserve a detailed one. The best few, and the ones that did best for the things one by one, and for the totals of groups. A part of the things says less about those."""
    different = {best: marks[best]}                             # one more thing to take into account that changed nothing makes no other method
    for tool, m in marks.items():
        if tool != best and not any(np.allclose(m, other) for other in different.values()):
            different[tool] = m
    close = sorted((tool for tool, m in different.items() if score(m) <= CLOSE * score(marks[best])), key=lambda tool: score(marks[tool]))[:most]
    different = {tool: m for tool, m in different.items() if all(k in best for k in models if k in tool)}          # these take long, so one only gets a detailed look if it did best in the quick one
    close = [tool for tool in close if tool in different]
    parts = {tool: np.mean(m, axis=0) for tool, m in different.items()}
    leaders = [min(parts, key=lambda tool: parts[tool][k] + (abs(parts[tool][1]) if k == 0 else 0)) for k in range(len(parts[best])) if k != 1]
    return [tool for tool in marks if tool in {best, *close, *leaders}]
