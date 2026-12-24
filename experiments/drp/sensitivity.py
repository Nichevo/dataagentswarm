"""What does an answer hang on? Three questions for any calculation, whatever it is about.

    one at a time    change one input, keep the rest, and see how far the answer moves. The largest comes first
    how far          how much can one input change before the answer is no longer good enough?
    all at once      change everything together, and see how much of the spread each input is responsible for. If the
                     shares of the inputs alone do not add up to 1, some of them only matter together

A calculation is any function that takes its inputs by name and returns one number.
"""
import numpy as np
import pandas as pd


def one_at_a_time(calculate, inputs):
    """`inputs` maps each name to its lowest, usual and highest value. Returns a table with the answer at both ends, the largest effect first."""
    usual = {name: now for name, (_, now, _) in inputs.items()}
    middle, rows = calculate(**usual), []
    for name, (low, now, high) in inputs.items():
        ends = [calculate(**usual | {name: x}) if x != now else middle for x in (low, high)]
        rows.append(dict(input=name, low=low, high=high, at_low=ends[0], at_high=ends[1], moves=max(ends + [middle]) - min(ends + [middle])))
    return pd.DataFrame(rows).sort_values("moves", ascending=False, ignore_index=True), middle


def how_far(calculate, name, low, high, goal, usual, steps=12):
    """The value of one input at which the answer just reaches the goal, if it goes one way between `low` and `high`. None if it does not reach it."""
    at = lambda x: calculate(**usual | {name: x}) - goal
    a, b = at(low), at(high)
    if a * b > 0:
        return None
    for _ in range(steps):
        middle = (low + high) / 2
        low, high = (low, middle) if at(middle) * a <= 0 else (middle, high)
    return (low + high) / 2


def all_at_once(calculate, inputs, runs=160, seed=0):
    """The share of the spread that each input causes alone, and with everything it works together with.

    The calculation runs `runs` times, with values spread evenly over all the ranges. A smooth surface through the answers stands in for it after that.
    Also returns how well that surface does on runs it was not fitted to. Below 0.8, do not trust the shares.
    """
    rng, names = np.random.default_rng(seed), list(inputs)
    low, high = np.array([[inputs[n][0], inputs[n][2]] for n in names], float).T
    even = lambda count: (np.stack([rng.permutation(count) for _ in names], axis=1) + rng.uniform(size=(count, len(names)))) / count        # every part of every range gets its turn
    points = even(runs)
    answers = np.array([calculate(**dict(zip(names, low + p * (high - low)))) for p in points])
    pairs = [(i, j) for i in range(len(names)) for j in range(i, len(names))]
    bend = lambda p: np.column_stack([np.ones(len(p)), 2 * p - 1, *[(2 * p[:, i] - 1) * (2 * p[:, j] - 1) for i, j in pairs]])
    keep = rng.permutation(runs) % 4 > 0
    fit = lambda use: np.linalg.solve(bend(points[use]).T @ bend(points[use]) + 1e-3 * np.eye(1 + len(names) + len(pairs)), bend(points[use]).T @ answers[use])
    sure = 1 - ((bend(points[~keep]) @ fit(keep) - answers[~keep]) ** 2).sum() / max(((answers[~keep] - answers[keep].mean()) ** 2).sum(), 1e-12)
    surface, a, b = fit(np.ones(runs, bool)), rng.uniform(size=(4000, len(names))), rng.uniform(size=(4000, len(names)))
    ya, yb = bend(a) @ surface, bend(b) @ surface
    rows, spread = [], np.concatenate([ya, yb]).var()
    for i, name in enumerate(names):
        mixed = a.copy()
        mixed[:, i] = b[:, i]
        y = bend(mixed) @ surface
        rows.append(dict(input=name, alone=float(np.mean(yb * (y - ya)) / spread), together=float(np.mean((ya - y) ** 2) / 2 / spread)))
    return pd.DataFrame(rows).sort_values("together", ascending=False, ignore_index=True), sure
