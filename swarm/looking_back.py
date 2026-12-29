"""Did it come true? A part of the page that puts what earlier runs said next to what came. It is not an agent, and only shows what the Scorekeeper wrote down."""
import pandas as pd

from .tools.words import amount, date, named, percent, start

LINES = 60                                      # on the page. All of them are in came_true.csv


def span(days):
    return "week" if days <= 7 else f"{days / 7:.0f} weeks" if days % 7 == 0 else f"{days:.0f} days"


def apart(said, real):
    """ "3% more than was said", or "what was said". """
    size = real / said - 1 if said else 0
    return "what was said" if abs(size) < .005 else f"{percent(abs(size))} {'more' if size > 0 else 'less'} than was said"


def first(run, t):
    """The number to begin with: what the Mapper took for the sales, or else the amount with the most things."""
    numbers, sold = run.read("numbers"), {f"{r.file}.{r.column}" for r in run.read("reading").itertuples() if r.what == "sold"}
    order = sorted(numbers.itertuples(), key=lambda n: (n.number not in sold, n.kind != "amount", n.events == "yes", -n.many))
    return next((n.number for n in order if n.number in set(t.number)), None)


def short(run):
    """One line about the last time, for the place where a person opens this part."""
    t = run.read("came_true")
    t = t[(t.kind == "forecast") & (t.day == t.day.max())]
    r = t[t.number == first(run, t)]
    return f"On {date(r.day.iloc[0])} the swarm said {amount(r.said.iloc[0])} for {named(r.number.iloc[0])} in the {span(r.days.iloc[0])} after it, and it became {amount(r.real.iloc[0])}" if len(r) else ""


def things(many):
    return f"{many:.0f} thing{'' if many == 1 else 's'}"


def ran_out(t, done):
    """The lists of what should run out. Those of four weeks ago and longer together, or else the newest one so far."""
    of, right, missed = t.of.sum(), t.right.sum(), (t["all"] - t.right).sum()
    if not done:
        return f"<p>On {date(t.day.iloc[0])}, {things(of)} should run out within four weeks. {right:.0f} of them did so far.</p>"
    return f"<p>{things(of)} should run out within four weeks, in the {len(t)} {'list' if len(t) == 1 else 'lists'} that are that old by now. {right:.0f} of them did. " + \
        (f"{things(missed)} ran out that {'was' if missed == 1 else 'were'} not in a list.</p>" if missed > 0 else "Nothing ran out that was not in a list.</p>")


def too_much(t, done):
    """The lists of what there is too much of. They can only be looked back on when all weeks of the forecast have passed."""
    return f"<p>{things(t.of.sum())} {'was' if t.of.sum() == 1 else 'were'} called too much, in the {len(t)} {'list' if len(t) == 1 else 'lists'} of which all weeks have passed. Of {'all' if t.right.sum() == t.of.sum() else f'{t.right.sum():.0f}'} of them, " \
           f"less was sold in those weeks than there was. The lists said that at least {amount(t.said.sum())} pieces would be left, and {amount(t.real.sum())} were.</p>" if done else ""


def page(run, table):
    t = run.read("came_true")
    if not len(t):
        return ""
    f, lists, out = t[t.kind == "forecast"], t[t.kind != "forecast"], ""
    main = f[f.number == first(run, f)]
    for r in main.head(1).itertuples():
        out += f"<p>On {date(r.day)} the swarm said {amount(r.said)} for {named(r.number)} in the {span(r.days)} after it. It became {amount(r.real)}, which is {apart(r.said, r.real)}. " \
               f"Thing by thing it was {percent(r.off)} off. The average of the weeks before, which is the simplest rule there is, would have been {percent(r.simple)} off.</p>"
    whole = f[f.low.notna()]
    if len(whole):
        held = ((whole.real >= whole.low) & (whole.real <= whole.high)).sum()
        out += f"<p>{len(whole)} times all dates of a forecast have passed by now. The total fell within the range that was given {held} of those times. It should do so about 8 times out of 10.</p>"
    for kind, say in (("ran out", ran_out), ("too much", too_much)):
        some = lists[(lists.kind == kind) & (lists.of > 0)]
        done = some[some.whole == "yes"]
        out += say(done, True) if len(done) else say(some.head(1), False) if len(some) else ""
    within = lambda r: "" if pd.isna(r.low) else "yes" if r.low <= r.real <= r.high else "no"
    rows = [[date(r.day), start(named(r.number)), span(r.days), amount(r.said), amount(r.real), percent(r.off), percent(r.simple), within(r)] for r in f.head(LINES).itertuples()]
    out += table(["Said on", "", "About the next", "Said", "Became", "Off, thing by thing", "The simplest rule", "Within the range"], rows, (0, 1, 2, 7))
    return out + "<p class=quiet>What the swarm told you in earlier runs, with what you asked to change in it, next to what your files say now. The simplest rule is the average of the 13 weeks before, or for a level that it stays as it is. " \
                 "All of it is in came_true.csv.</p>"
