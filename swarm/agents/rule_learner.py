"""Rule learner: how does the planning system work that made your own plan?

Reads   the files with dates to come, and every list that could hold a setting
Writes  rules: how it works in plain words, and which share of the plan those rules write again exactly. The rules themselves are kept in the run, for the Comparer
Cares   that the plan comes out the same, to the last digit. A rule that only sounds right is worth nothing

    a plan with items and places        often called DRP: what goes to every store and warehouse
    a plan with parts only              often called MRP: what is made, and what is bought for it

No name of a file or a column tells it anything. See tools/understand.py.
"""
import pandas as pd

from ..tools.rules_in_words import GOES_INTO, describe, not_as_listed
from ..tools.understand import understand
from ..tools.layouts import figure

FILE = "their-plan.quick"
KNOWN = .6                                      # with less of the plan written again, the rules are not known


def work(run):
    tables = [run.table(name) for name in run.names()]
    chain = understand(tables, run.today)
    if chain is None:
        for t in tables:                        # it is called a plan, but does not add up as one
            sorts = {figure(c) for c in t.columns("ahead")} if t.shape == "series" else set()
            if len(t.columns("ahead")) >= 3 and "stock" in sorts and sorts & {"supply", "sales", "forecast"}:
                run.ask("Rule learner", t.name, f"Is {t.name} a plan? The stock in it is not what it was before, plus what comes in, minus what goes out. Which column is missing?")
        return
    pd.to_pickle(chain, run.folder / FILE)
    right = chain.right()
    run.write("rules", [(plan.file, who, says, right[name], plan.links if who == GOES_INTO else "") for name, plan in chain.plans.items() for who, says in [*describe(plan, tables), *not_as_listed(plan)]])
    for name, plan in chain.plans.items():
        if right[name] < KNOWN:
            run.ask("Rule learner", plan.file, f"How does the system work that made {plan.file}? The rules that were found write only {right[name]:.0%} of it again.")
