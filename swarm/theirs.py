"""The part of the page next to your own plan: how your planning system works, what goes into it that your files do not bear out, and only those lines of the plan that would be different.

It is not an agent, and only shows what the Rule learner and the Comparer wrote down.
"""
from html import escape
from pathlib import Path

import pandas as pd

from .tools.words import a_list, amount, date, named, one_of, percent, place, start

SCRIPT = Path(__file__).with_name("own_plan.js").read_text(encoding="utf-8")
LINES, FEW, CLOSE = 3000, 3, .9                 # lines on the page at most, late things that get a sentence each, and the share of a plan that has to be written again before the rules are trusted


def unit(run):
    """A week, or a month: how far apart the dates in the plan are."""
    steps = run.read("tables").set_index("file").step.reindex(run.read("rules").plan.unique()).dropna()
    step = steps.iloc[0] if len(steps) else 7
    return "day" if step < 2 else "week" if step < 10 else "month" if step < 40 else "period"


def many(value, step):
    return f"{value:.0f} {step}{'' if value == 1 else 's'}"


def who(r):
    return "everything" if not r.by or pd.isna(r.by) else place(r.by, r.group)


def found(run):
    """What goes into the plan that the files do not bear out, as pairs of a line and what is behind it, the ones that change most first."""
    c, step, out = run.read("causes"), unit(run), []
    for r in c[c.kind.isin(["forecast", "asks"])].sort_values("lines", ascending=False).itertuples():
        off = r.theirs / max(r.ours, 1e-9) - 1
        line = f"Your plan expects {percent(abs(off))} {'more' if off > 0 else 'less'} of {who(r)} than the swarm does."
        why = f"It counts on {amount(round(r.theirs))} from {date(r[5])} to {date(r.until)}, and the swarm on {amount(round(r.ours))}, between {amount(round(r.low))} and {amount(round(r.high))}."
        if r.kind == "asks":
            why += " Your earlier forecasts of it were not off like that. Do you know something that is not in the files? Until then this changes nothing here."
        elif pd.notna(r.lean):
            why += f" In the last half year your forecasts of it were {percent(abs(r.lean))} too {'high' if r.lean > 0 else 'low'} as well."
        out.append((line, why + (f" {start(some(r.lines))} because of it." if r.lines else "")))
    late = c[c.kind == "late"].assign(more=lambda x: x.ours - x.theirs)
    for by, mine in late.groupby("by", sort=False):
        if len(mine) <= FEW:
            for r in mine.itertuples():
                out.append((f"{start(who(r))} gets everything {many(r.more, step)} later than your plan says." if by in places(run) else f"{start(who(r))} comes {many(r.more, step)} later than your plan says.",
                            f"It takes {many(r.ours, step)}, and your plan counts on {many(r.theirs, step)}. That was so in {percent(r.lean)} of the last year's arrivals. "
                            f"{'One line has' if r.lines == 1 else f'{r.lines:.0f} lines have'} to start that much earlier."))
        else:
            out.append((f"{len(mine)} things take longer than your plan says.", f"{start(a_list([f'{one_of(by, r.group)} takes {many(r.ours, step)} and not {r.theirs:.0f}' for r in mine.sort_values('more', ascending=False).itertuples()], 12))}. "
                        "They have to start that much earlier."))
    return out


def compared_with(run):
    """What the forecast in the plan was compared with. If the swarm took the wrong number for it, a person sees it here."""
    c = run.read("causes")
    r = next(c[c.kind == "compared"].itertuples(), None)
    if r is None:
        return "The swarm has no forecast of its own for what your plan counts on, so it could not check the forecast in it. It only looked at how long things take, and at the rules."
    return f"The forecast in your plan was compared with what the swarm expects for {named(r.by)}: {amount(round(r.theirs))} against {amount(round(r.ours))} in all, from {date(r[5])} to {date(r.until)}."


def places(run):
    """The columns that hold the places of the plan."""
    d, columns = run.read("differs"), run.read("things")
    return set(columns.column[columns.file.isin(d.plan[d.place.fillna("") != ""])])


def some(lines):
    return "one line of your plan is different" if lines == 1 else f"{lines:,.0f} lines of your plan are different"


def data(run):
    """What own_plan.js needs, or nothing if there is no plan of a planning system in the files."""
    if not len(run.read("rules")):
        return None
    d, steps, causes = run.read("differs").head(LINES).fillna({"place": ""}), run.read("differs_steps"), run.read("causes")
    each = {k: ([f"{x:%Y-%m-%d}" for x in g["from"]], [round(v, 1) for v in g.theirs], [round(v, 1) for v in g.ours]) for k, g in steps[steps.line.isin(d.line)].groupby("line")}
    dates = max((v[0] for v in each.values()), key=len, default=[])
    why = {int(r.cause): (f"The forecast of {who(r)}" if r.kind == "forecast" else f"{start(who(r))} takes longer") for r in causes.itertuples()}
    return dict(step=unit(run), dates=dates, why=why | {0: "More than one reason", -1: "It does not follow the rules of your own system"},
                lines=[[r.what, r.item, r.place, round(r.theirs, 1), round(r.ours, 1), int(r.cause), r.size, *each.get(r.line, ([], [], [])), round(r.hand, 1)] for r in d.itertuples()])


def body(run, held):
    rules, d = run.read("rules"), run.read("differs")
    reasons = found(run)
    out = [f"<p class=say>{escape(short(run))}</p>"]
    if reasons:
        out.append("<h2>Why</h2>" + "".join(f"<details><summary>{escape(line)}</summary><div class=more><p>{escape(why)}</p></div></details>" for line, why in reasons))
    if len(d):
        out.append("""<h2>The lines that would be different</h2><div class=set><div><span class=t>What</span><div class=row id=own-what role=group aria-label=What></div></div>
<div><label class=t for=own-why>Because of</label><select id=own-why></select></div><div><label class=t for=own-place>Place</label><select id=own-place></select></div>
<div><label class=t for=own-sort>Order</label><select id=own-sort><option value=much>The largest first<option value=change>The largest change first<option value=name>By name</select></div></div>
<div class=scroll id=own-lines></div><div class=set><button type=button id=own-save>Save these for Excel</button></div>
<p class=quiet>“Instead” is what your own planning system would have made of it, with the forecast put right where it is outside the range of the swarm, and with the time that things really take.
A line is only here if that changes it by more than one batch and by at least 15%.</p>""")
    out.append(f"<p class=quiet>{escape(compared_with(run))}</p>")
    how = []
    for plan, mine in rules.groupby("plan", sort=False):
        said = mine[mine.who != "not as listed"]
        how.append(f"<h3>{escape(plan)}</h3><p>{escape(sure(mine.right.iloc[0]))}</p>" + "".join(f"<p><b>{escape(start(r.who))}</b><br>{escape(r.says)}</p>" for r in said.itertuples()))
        if len(other := mine[mine.who == "not as listed"]):
            how.append(f"<details><summary>{'Once' if len(other) == 1 else f'{len(other)} times'} this plan does something else than a list says</summary><div class=more>{''.join(f'<p>{escape(r.says)}</p>' for r in other.itertuples())}</div></details>")
    return "".join(out) + f"<h2>How your planning system works</h2><p class=quiet>Nobody told the swarm this. It worked it out from the numbers in the plan.</p>{''.join(how)}"


def sure(right):
    return f"These rules write {'all' if right > .9995 else f'{100 * right:.1f}%'} of what starts in this plan again, to the last digit." if right >= CLOSE else \
        f"These rules write only {percent(right)} of what starts in this plan again. So there is something about it that the swarm does not know, and the lines here are less sure."


def short(run):
    """The whole of it in a few sentences."""
    d, right = run.read("differs"), run.read("rules").drop_duplicates("plan").right.min()
    by_hand, full = int((d.cause < 0).sum()), len(d) >= LINES                               # full: there are more, and only the largest ones were kept
    count = f"More than {LINES:,} lines of your plan are different" if full else start(some(len(d) - by_hand))
    said = ["Your own planning system would make about the same plan, if it had known what is in your files."] if len(d) == by_hand else \
        [f"{count} from what your own planning system would have made of it, if it had known what is in your files."]
    if by_hand:
        said.append(f"{'One more does' if by_hand == 1 else f'{by_hand} more do'} not follow its rules, so somebody may have changed {'it' if by_hand == 1 else 'them'} by hand.")
    if len(d):
        said.append("The largest ones are here." if full else "All others would come out about the same, so they are not here.")
    if right < CLOSE:
        said.append("But the rules of the system are not fully known, so look at it as a first idea.")
    return " ".join(said)
