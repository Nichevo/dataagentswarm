"""Shows what the brains work out for one of the made-up businesses.

    python show.py farm

They are given files with every name hidden. The real names are only put back to print the answer.
"""
import argparse
import re

import numpy as np

from answering import Forecaster, how_long
from businesses import BUSINESSES
from connecting import Data, connect
from reading import read, stages
from test_brains import disguise

KINDS = dict(when="date", thing="thing", amount="amount", level="level", ahead="known ahead", fixed="amount", ignore="ignored")


def show(name, seed):
    files, _ = BUSINESSES[name](np.random.default_rng(seed))
    shown, key = disguise(files, np.random.default_rng([seed, 1]), "plain")
    tables, today = read(shown)
    data = Data(tables, today)
    found = connect(data)

    names = {hidden: c.replace("_", " ") for _, columns, _ in key.values() for hidden, c in columns.items()} | {hidden: n for hidden, (n, *_) in key.items()}
    plain = lambda text: re.sub(r"\w+", lambda w: names.get(w[0], w[0]), text)
    several = lambda n: sum(m.table == n.table for m in data.numbers("amount", "level", "ahead")) > 1
    say = lambda n: names[n.table] + (f" ({names[n.column]})" if n.column and several(n) else "")
    flow = lambda n: say(n) + (f", by the {names[n.when]} date" if len(stages(data.tables[n.table])) > 1 else "")

    first = next(iter(shown))
    print(f"One of the {len(shown)} files, as the brains see it\n\n{shown[first].head(3).to_string(index=False)}\n\nWhat each column is\n")
    for t in tables:
        groups = {}
        for c in t.rows:
            groups.setdefault(KINDS[t.kind[c]], []).append(names[c])
        print(f"  {names[t.name]:15s}" + "   ".join(f"{kind}: {', '.join(groups[kind])}" for kind in dict.fromkeys(KINDS.values()) if kind in groups))

    print("\nHow the files connect\n")
    for level, (flows, _) in found["balance"].items():
        print(f"  {say(level)} = what it was" + "".join(f" {'+' if size > 0 else '-'} {flow(n)}" for n, size in sorted(flows, key=lambda f: -f[1])))
    for target, (source, (link, _, _)) in found["mix"].items():
        print(f"  {say(target)} follows from {say(source)}, through the list in {names[link]}")
    for real, plan in found["plan"].items():
        print(f"  {say(plan)} is a plan for {say(real)}")
    for line in dict.fromkeys(f"  {say(d)} pushes {say(n)} {'up' if strength > 0 else 'down'}" for n, drivers in found["driver"].items() for strength, _, d in drivers):
        print(line)

    questions = [f"Does {names[c]} in {names[t.name]} add up over time, or is it a reading at one moment?" for t in tables for c in t.unsure if t.shape == "series"]
    questions += [f"Is the {names[c]} date in {names[t.name]} a promise, or did it really happen then?" for t in tables for c in t.unsure if t.shape == "events"]
    questions += [f"{names[link]} says which {' and '.join(names[c] for c in data.tables[link].columns('thing'))} belong together. What goes into what?" for link in found["ask"]]
    if questions:
        print("\nWhat it would ask you\n\n  " + "\n  ".join(questions))

    print("\nWhat comes next: the tool that won the review\n")
    ask = Forecaster(data, found)
    for n in data.numbers("amount", "level"):
        print(f"  {say(n):28s}{plain(ask.pick(n))}")
    print("\nHow long it takes: the tool that won the review\n")
    for t in tables:
        if t.shape == "events" and len(stages(t)) > 1:
            print(f"  {names[t.name]:28s}{plain(how_long(data, t.name)[0])}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("business", choices=list(BUSINESSES), nargs="?", default="farm")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    show(args.business, args.seed)
