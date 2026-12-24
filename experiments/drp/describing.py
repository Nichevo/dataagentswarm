"""Says in plain words how a planning system works, from the rules that the brains put together."""
import numpy as np

from planning import facts_about, place_of


def listed(names, most=5, last="and"):
    """ "S01, S04 and S07", or "S01, S02, S03 and 6 more"."""
    names = [str(n) for n in names]
    if len(names) > most:
        names, last = names[:most - 1] + [f"{len(names) - most + 1} more"], "and"
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {last} {names[-1]}"


def describe(learned, tables):
    """A few short sentences for each kind of place, as {kind of place: sentences}. `tables` are the files, for the names of groups."""
    s, steps = learned.sheet, "months" if learned.step > 20 else "weeks"
    step, column = steps[:-1], lambda source: "“{1}” in the file {0}".format(*source.split("."))
    out = {"stock": [f"{learned.balance.left} = {learned.balance.left} before + {' + '.join(learned.balance.comes_in)} - {learned.balance.goes_out[0] if len(learned.balance.goes_out) == 1 else 'the higher of ' + listed(learned.balance.goes_out)}"]}
    for kind, (rows, rule, _) in learned.rules.items():
        places = s.rows.iloc[rows, place_of(s.rows)].astype(str)
        _, labels = facts_about(s, tables, rows)

        def says(unit, value, short=False):
            many = f"{value:.3g} {steps if value != 1 else step}"
            if unit == "pieces":
                return f"{value:.3g} pieces"
            if unit == "average":
                return many if short else f"{value:.3g} average {steps if value != 1 else step} of forecast"
            return many if short else f"the forecast of the next {many if value != 1 else step}"

        def level(x):
            if x.source:
                return column(x.source) if x.unit == "pieces" else f"the forecast of as many {steps} as {column(x.source)} says"
            values, by = np.unique(x.value[~np.isnan(x.value)]), x.by.removeprefix("each ")
            if len(values) == 1:
                return says(x.unit, values[0])
            if by in labels and len(values) <= 5:
                return listed([f"{says(x.unit, v, short=k > 0)} for {listed(np.unique(labels[by][x.value == v]))}" for k, v in enumerate(values)], last="or")
            return f"a fixed number of pieces for each {by}" if x.unit == "pieces" else f"{says(x.unit, values[0], True)} to {says(x.unit, values[-1])}, for each {by}"

        line = listed([level(x) for x in rule.line], last="or") + (", whichever is higher" if len(rule.line) > 1 else "")
        same = all(a.unit == b.unit and np.allclose(np.nan_to_num(a.value), np.nan_to_num(b.value)) for a, b in zip(rule.line, rule.full))
        size, takes = np.unique(rule.size[rule.size > 0]), learned.weeks[rows]
        text = [f"The stock may not fall under {line}.", f"If it would, a shipment fills it up to {'that line again' if same else listed([level(x) for x in rule.full], last='or')}.",
                ("Shipments are exactly what is needed" if not len(size) else f"Shipments go in whole multiples of {column(rule.source['size'])}" if "size" in rule.source else f"Shipments go in whole multiples of {f'{size[0]:.3g}' if len(size) == 1 else f'a fixed size for each item, such as {np.median(size):.0f}'}")
                + (", and there is a smallest shipment." if rule.least.any() else "."),
                f"It takes {takes.min()} {step if takes.max() == 1 else steps}." if takes.min() == takes.max() else f"It takes {takes.min()} to {takes.max()} {steps}, depending on the place."]
        for e in np.unique(rule.every[rule.every > 1]):
            text.append(f"A truck only goes every {'second' if e == 2 else 'third' if e == 3 else f'{e}th'} {step} to {listed(sorted(places[rule.every == e].unique()))}.")
        if learned.fixed and kind == "sells":
            text.append(f"What leaves in the next {step if learned.fixed == 1 else f'{learned.fixed} {steps}'} can no longer change.")
        out["stores" if kind == "sells" else listed(places.unique())] = ([] if kind == "sells" else ["Its forecast is what leaves for all the others."]) + text
    return out
