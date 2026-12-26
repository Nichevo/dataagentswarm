"""Does the Story checker confirm what is true, and catch what is not?

    python tests/test_story.py --seed 343 --businesses shops clinic

The whole swarm runs on made-up businesses. Every line that it tells should be confirmed. Then the lines are spoiled, one claim at a time: another number, another direction,
another date or another group. All of those should be caught.
"""
import argparse
import re
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from made_up import ALL, as_known, business, put, whole
import numpy as np
import pandas as pd

from swarm.agents import story_checker


def spoil(words, rng):
    """The same words, with something wrong in them."""
    if words == "about the same":
        return "about 15% higher"
    if re.fullmatch(r"\d{1,2} [A-Z][a-z]{2} \d{4}", words):
        return f"{pd.Timestamp(words) + pd.Timedelta(days=int(rng.integers(15, 40))):%d %b %Y}".lstrip("0")
    if "higher" in words and rng.random() < .3:
        return words.replace("higher", "lower")
    if "lower" in words and rng.random() < .3:
        return words.replace("lower", "higher")
    first = re.search(r"\d[\d,]*\.?\d*", words)
    if first is None:
        return None
    value = float(first[0].replace(",", ""))
    other = value * rng.choice([.5, .75, 1.3, 2]) if value >= 8 or value % 1 else value + rng.integers(2, 5)
    text = f"{round(other):,}" if value >= 100 or not value % 1 else f"{other:.1f}"
    return None if text == first[0] or abs(float(text.replace(",", "")) - value) < max(.1 * value, 2 if value % 1 == 0 and value < 100 else 0) else words[:first.start()] + text + words[first.end():]


def one(job):
    name, seed = job
    rng, caught, missed = np.random.default_rng([seed, len(name)]), Counter(), []
    with tempfile.TemporaryDirectory() as folder:
        files = as_known(business(name, seed)[0])
        if name == "farm":                      # something that is weighed and not counted drops by half, because that is told in another way
            fed = files["fed"]
            fed.loc[(fed.feed == fed.feed[0]) & (fed.when > fed.when.max() - pd.Timedelta(days=21)), "kilos"] /= 2
        run = whole(put(files, Path(folder) / "files"), Path(folder) / "keep")
        story, claims, checked = run.read("story"), run.read("claims"), run.read("checked")
        wrong = checked[checked.fine.isin(["no", "first part"])].merge(story, on="line")
        own, lines = story_checker.Own(run), story.set_index("line")
        for c in claims.itertuples():
            bad = spoil(c.words, rng)
            if bad is None:
                continue
            try:
                said = story_checker.ASKS[c.asks](own, c._replace(words=bad))
            except Exception as error:
                said = type(error).__name__
            caught[bool(said)] += 1
            if not said:
                missed.append(f"{c.asks}: {c.words} became {bad}, in: {lines.text[c.line]}")
    return name, len(story), [f"{r.text} | {r.why}" for r in wrong.itertuples()], caught, missed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=343)
    parser.add_argument("--businesses", nargs="+", default=ALL)
    args = parser.parse_args()
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(one, [(n, args.seed) for n in args.businesses]))
    for name, many, wrong, caught, missed in results:
        print(f"{name}: {many} lines, {len(wrong)} of them stopped. Of {sum(caught.values())} spoiled claims {caught[True]} were caught")
        for x in wrong + missed:
            print("    ", x)
    print(f"\n{sum(len(r[2]) for r in results)} of {sum(r[1] for r in results)} lines were stopped, and {sum(r[3][True] for r in results)} of {sum(sum(r[3].values()) for r in results)} spoiled claims were caught")


if __name__ == "__main__":
    main()
