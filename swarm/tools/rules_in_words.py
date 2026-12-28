"""Says in plain words how a planning system works, from the rules that were learned from its plan."""
import numpy as np
import pandas as pd

from .chain import Places
from .words import a_list

GOES_INTO = "what goes into what"


def column(source):
    file, _, name = source.partition(".")
    return f"“{name}” in the file {file}"


def unit(plan):
    return "day" if plan.sheet.step < 2 else "week" if plan.sheet.step < 10 else "month" if plan.sheet.step < 40 else "period"


def many(value, step):
    return f"{value:.3g} {step}{'' if value == 1 else 's'}"


def level(x, step):
    """One setting of a line, such as "the forecast of the next 2 weeks"."""
    def says(value, short=False):
        if x.unit == "pieces":
            return f"{value:,.4g} pieces" if value else "nothing"
        if x.unit == "average":
            return many(value, step) if short else f"what goes out in {many(value, f'average {step}')}"
        return many(value, step) if short else "nothing" if value == 0 else f"what goes out in the next {many(value, step) if value != 1 else step}"
    if x.source:
        return column(x.source) if x.unit == "pieces" else f"what goes out in as many {step}s as {column(x.source)} says"
    known = ~np.isnan(x.value)
    values = np.unique(x.value[known])
    if len(values) == 1:
        return says(values[0])
    by = x.by.removeprefix("each ").partition(".")[2] or x.by.removeprefix("each ")
    if not len(values):
        return "a number that the plan does not show"
    return f"a number of pieces for each {by}" if x.unit == "pieces" else f"{says(values[0], True)} to {says(values[-1])}, for each {by}"


def describe(plan, tables):
    """Who, and a few short sentences about them, for each part of a plan."""
    step, b, out = unit(plan), plan.balance, []
    goes = b.goes_out[0] if len(b.goes_out) == 1 else f"the higher of {' and '.join(b.goes_out)}"
    out.append(("everything", f"“{b.left}” is what it was before, plus {' and '.join([*b.comes_in, *b.late[:1]])}, minus {goes}."))
    places = isinstance(plan, Places)
    for kind, (rows, rule, _) in plan.rules.items() if places else enumerate(plan.rules):
        names = plan.sheet.rows.iloc[rows, plan.place if places else 0].astype(str)
        feeds = places and kind == "feeds others"
        made = not places and plan.recipe[rows].any()
        who = a_list(sorted(names.unique())) if places else f"what is {'made' if made else 'bought'} ({a_list(sorted(names), 2)})"
        out.append((who, " ".join(sentences(plan, rows, rule, names, step, places, feeds, made))))
    if not places and plan.links and plan.recipe.any():
        out.append((GOES_INTO, f"That is in the file {plan.links}."))
    for rows, most in getattr(plan, "limits", ()):
        out.append((f"what is made on the same line ({a_list(plan.names[rows], 2)})", f"No more than {most:,.6g} in a {step} together. What does not fit is made earlier."))
    return out


def sentences(plan, rows, rule, names, step, places, feeds, made):
    line = " or ".join(level(x, step) for x in rule.line) + (", whichever is higher" if len(rule.line) > 1 else "")
    same = all(a.unit == b.unit and np.allclose(np.nan_to_num(a.value), np.nan_to_num(b.value)) for a, b in zip(rule.line, rule.full))
    size, takes, comes = np.unique(rule.size[rule.size > 0]), plan.takes[rows], "Shipments are" if places else "Batches are" if made else "Orders are"
    if feeds:
        yield "What goes out is what leaves for all the others."
    yield f"The stock may not fall under {line}."
    yield f"If it would, it is filled up to {'that line' if same else ' or '.join(level(x, step) for x in rule.full)}."
    yield (f"{comes} exactly what is needed" if not len(size) else f"{comes} a multiple of {column(rule.source['size'])}" if "size" in rule.source else f"{comes} a multiple of {size[0]:,.4g}" if len(size) == 1 else
           f"{comes} whole {'cases' if places else 'lots'}, of {size[0]:,.4g} to {size[-1]:,.4g}") + (", and there is a smallest one." if rule.least.any() else ".")
    yield f"It takes {many(takes.min(), step)}." if takes.min() == takes.max() else f"It takes {takes.min()} to {takes.max()} {step}s, " + (f"as {column(rule.source['takes'])} says." if "takes" in rule.source else "depending on the place." if places else "depending on the part.")
    for every in np.unique(rule.every[rule.every > 1]):
        mine = sorted(names[rule.every == every].unique())
        yield f"Something only goes every {'second' if every == 2 else 'third' if every == 3 else f'{every}th'} {step}{f' to {a_list(mine)}' if places else ''}."
    fixed = plan.fixed if places else plan.fixed[rows].max()
    if fixed and not feeds:
        yield f"What starts in the next {step if fixed == 1 else many(fixed, step)} can no longer change."


def not_as_listed(plan):
    """Where the plan does something else than a list says, as lines of the table `rules`."""
    out, rules = [], plan.rules.values() if isinstance(plan, Places) else plan.rules
    for rows, rule, _ in rules:
        for source, row, says, does in rule.other:
            who = " in ".join(map(str, plan.sheet.rows.iloc[rows[row]]))
            out.append(("not as listed", f"{column(source)} is {'empty' if pd.isna(says) else f'{says:,.4g}'} for {who}, and the plan does as if it were {does:,.4g}."))
    for source, into, part, says, does in getattr(plan, "told", ()):
        out.append(("not as listed", f"{f'The list {source} says that {into} takes {says:,.4g} of {part}' if says else f'The list {source} does not say that {into} takes {part}'}, and the plan counts on {does:,.4g}."
                    if does else f"The list {source} says that {into} takes {says:,.4g} of {part}, and the plan does not count on any."))
    return out
