"""Scores a finished test swarm on the locked exam weeks.

    python score.py --seed 1

Every error is the total miss as a share of total sales, weighted by price. The last part
of the output repeats the forecast errors in plain units.
"""
import argparse
import json
import pickle
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from swarm import CHOOSE, FAMILIES, REVIEW, WEEKS, forecast_together


def load(folder):
    """Every forecast next to what was recorded, repaired and really sold."""
    d = pd.read_pickle(folder / "sales.pkl")
    jobs = pd.read_sql("select method, data, slice, start, cpu, result from jobs",
                       sqlite3.connect(folder / "board.db"))
    jobs["name"] = jobs.method + np.where(jobs.data == "y", " (raw)", "")
    f = pd.concat([pickle.loads(j.result).assign(name=j.name_, start=j.start)
                   for j in jobs.rename(columns={"name": "name_"}).itertuples()])
    f["f"] = f.f.clip(lower=0).fillna(0)
    wide = f.pivot_table(index=["uid", "t", "start"], columns="name", values="f").reset_index()
    keep = ["uid", "t", "clean", "true", "expected", "flag", "price", "store", "fam", "chunk"]
    return d, jobs, wide.merge(d[keep], on=["uid", "t"]).sort_values(["uid", "t"])


def miss(forecast, rows):
    return 100 * (rows.price * (rows.true - forecast).abs()).sum() / (rows.price * rows.true).sum()


def use(choice, rows, methods):
    """The forecast each row gets when `choice` names one method per item."""
    column = [methods.index(m) for m in choice.reindex(rows.uid)]
    return pd.Series(rows[methods].to_numpy()[np.arange(len(rows)), column], index=rows.index)


def score_accuracy(d, wide):
    exam = wide[wide.start == WEEKS]
    past = wide[(wide.start < WEEKS) & (wide.flag == "")]
    names = [c for c in wide.columns if c.endswith("(raw)")]
    methods = sorted(set(wide.columns) - set(names) - {
        "uid", "t", "start", "clean", "true", "expected", "flag", "price", "store", "fam", "chunk"})
    alone = {m: miss(exam[m], exam) for m in methods + names}

    wrong = past[methods].sub(past.clean, axis=0).abs().mul(past.price, axis=0)
    uids = exam.uid.unique()
    choosing = wrong[past.start.isin(CHOOSE)].groupby(past.uid).sum().reindex(uids)
    unseen = wrong[past.start == REVIEW].groupby(past.uid).sum().reindex(uids)
    favourite = choosing.fillna(np.inf).idxmin(axis=1)

    # The safe answer is the best single method overall. A group of similar items may leave it
    # only if its own favourite also wins by 2% on weeks that were not used to pick it.
    facts = d.drop_duplicates("uid").set_index("uid").reindex(uids)
    group = facts.fam.astype(str) + "-" + pd.cut(facts.chunk, [-1, 2, 9, 99], labels=["high", "mid", "low"]).astype(str)
    by_group, by_group_unseen = choosing.groupby(group).sum(), unseen.groupby(group).sum()
    safe = by_group.sum().idxmin()
    verdict, tried, kept = {}, 0, 0
    for g in by_group.index:
        rival = by_group.loc[g].idxmin()
        wins = rival != safe and by_group_unseen.loc[g, rival] < .98 * by_group_unseen.loc[g, safe]
        tried, kept = tried + (rival != safe), kept + wins
        verdict[g] = rival if wins else safe

    def on_past(choice, start_weeks):
        rows = past[past.start.isin(start_weeks)]
        return 100 * (rows.price * (rows.clean - use(choice, rows, methods)).abs()).sum() / (rows.price * rows.clean).sum()

    fixed = pd.Series(safe, index=uids)
    raw = pd.concat([forecast_together(d[d.fam == k], "y", WEEKS) for k in range(FAMILIES)])
    raw = exam[["uid", "t"]].merge(raw, on=["uid", "t"], how="left").f.set_axis(exam.index)
    return dict(
        each_method_alone=alone,
        same_week_last_year_raw_data=alone["SeasonalNaive (raw)"],
        one_model_per_family_raw_data=miss(raw, exam),
        every_item_picks_its_own=miss(use(favourite, exam, methods), exam),
        one_model_per_family_clean_data=alone["GBM_fam"],
        safe_answer_with_reviewed_exceptions=miss(use(group.map(verdict), exam, methods), exam),
        best_possible=miss(exam.expected, exam),
        exceptions_tried=int(tried), exceptions_kept=int(kept),
        own_picks_promised=on_past(favourite, CHOOSE), own_picks_delivered=on_past(favourite, [REVIEW]),
        safe_answer_promised=on_past(fixed, CHOOSE), safe_answer_delivered=on_past(fixed, [REVIEW]))


def score_repairs(d, wide, truth):
    hidden = {r.uid: range(r.stockout[0], sum(r.stockout)) for r in truth.itertuples() if r.stockout}
    flagged = d[d.flag == "stockout"]
    right = [t in hidden.get(uid, ()) for uid, t in zip(flagged.uid, flagged.t)]
    mixup = int(truth[truth.mixup].uid.iloc[0][1:3])
    exam = wide[(wide.start == WEEKS) & (wide.store == mixup)]
    raw = pd.concat([forecast_together(d[d.fam == k], "y", WEEKS) for k in range(FAMILIES)])
    return dict(stockouts_hidden=len(hidden), stockouts_found=int(flagged[right].uid.nunique()),
                weeks_flagged=len(flagged), weeks_flagged_right=int(sum(right)),
                mixup_store_found=bool(set(d[d.flag == "jump"].store) == {mixup}),
                mixup_store_error_raw=miss(exam[["uid", "t"]].merge(raw, on=["uid", "t"]).f.set_axis(exam.index), exam),
                mixup_store_error_clean=miss(exam.GBM_fam, exam))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--save", type=Path, help="folder to write the scores to")
    args = parser.parse_args()
    folder = args.runs / f"seed-{args.seed}"
    d, jobs, wide = load(folder)
    scores = {**score_accuracy(d, wide), **score_repairs(d, wide, pd.read_pickle(folder / "truth.pkl")),
              "cpu_seconds": jobs.groupby("method").cpu.sum().round(1).to_dict(),
              "in_units": score_accuracy(d.assign(price=1.), wide.assign(price=1.))}
    text = json.dumps(scores, indent=1, default=lambda v: v.item())
    text = json.dumps(json.loads(text, parse_float=lambda v: round(float(v), 1)), indent=1)
    print(text)
    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)
        (args.save / f"seed-{args.seed}.json").write_text(text + "\n")


if __name__ == "__main__":
    main()
