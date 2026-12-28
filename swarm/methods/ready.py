"""A small model that others have already trained, on very many series of all kinds: Chronos-3 tiny, by Amazon, free to use (Apache 2.0).

Every other method here learns from your own files only. This one has seen how thousands of other series went on, so it needs no training, and it is good at things with little
history. It runs on this PC, on an ordinary processor. Nothing is sent anywhere, and nothing is downloaded: the file of the model is next to this one.

It needs the small library onnxruntime. Without it nothing is missing, except that this method cannot be chosen.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from ..tools.folder import alone
from .learn import find

FILE = Path(__file__).with_name("chronos-3-tiny.onnx")
PATCH = 16                                      # it reads and writes this many steps at a time
BACK = 768                                      # steps it looks back. With 1024 it is as good and takes half as long again, and with 512 it is up to 5% worse
ROWS = 128                                      # series at once. The ones that are read together help each other
HEAVY = 3000                                    # things. For more than that others should help
KNOWN = 3                                       # at most this many things that are known in advance, such as a price or a holiday. Each of them takes as long as one more item
BELOW = .02                                     # the share of all steps
LEAST = 8                                       # steps of history, or there is nothing to go by
FARTHEST = 64 * PATCH                           # steps ahead that it can say in one go
MIDDLE, AVERAGE = 4, 9                          # what comes out of the file: 10%, 20% and so on up to 90%, and then the average
KEPT = {}


def can_ask():
    return FILE.exists() and find("onnxruntime") is not None


def enough(y, step, ahead):
    return len(y) >= LEAST and ahead / step <= FARTHEST


def model():
    if not KEPT:
        onnxruntime = find("onnxruntime")
        onnxruntime.disable_telemetry_events()                                  # and the same once more, for builds that do not know the setting
        how = onnxruntime.SessionOptions()
        how.intra_op_num_threads = how.inter_op_num_threads = 1                 # there is already one agent for each core
        how.add_session_config_entry("session.intra_op.allow_spinning", "0")
        KEPT["model"] = onnxruntime.InferenceSession(str(FILE), how, providers=["CPUExecutionProvider"])
    return KEPT["model"]


def ahead(y, dates, influences=(), only_middle=False, share=alone):
    """What comes next for every thing, as dates x things. y is dates x things, with NaN where nothing is known. `influences` are tables for all steps of y and `dates`, known in advance, each with the column for each thing. It says what is halfway between the middle and the average of what could happen, or only the middle."""
    if (y.index[1:] - y.index[:-1]).days.to_numpy().min() < 2:                  # a day on which everything was closed may not be in the table. It counts days, so for it that day has to be there
        when, asked = y.index.append(dates), dates
        whole = pd.date_range(when[0], when[-1])
        at = np.minimum(when.searchsorted(whole), len(when) - 1)
        influences = [(np.where((when[at] == whole)[:, None], table[at], np.nan), column) for table, column in influences]
        y, dates = y.reindex(whole[whole <= y.index[-1]]), whole[whole > y.index[-1]]
        return ahead_of(y, dates, influences, only_middle, share).reindex(asked)
    return ahead_of(y, dates, influences, only_middle, share)


def ahead_of(y, dates, influences, only_middle, share):
    """The same, for steps that all follow each other."""
    many = len(dates)
    room = min(-(-len(y) // PATCH) * PATCH, BACK)
    wide, far = min(len(y), room), -(-many // PATCH) * PATCH
    past = np.full((y.shape[1], room), np.nan, np.float32)
    past[:, room - wide:] = y.to_numpy(np.float32)[-wide:].T
    known = []                                                                  # what is known in advance: series x steps, and which one belongs to each thing. -1 if it never changes, because that says nothing
    for table, column in influences:
        x = np.asarray(table, np.float32).T[:, -wide - many:]
        moves = np.nanmax(x, axis=1, initial=-np.inf) > np.nanmin(x, axis=1, initial=np.inf)
        known.append((x, np.where(moves[column], column, -1)))
    known = sorted(known, key=lambda k: -(k[1] >= 0).mean())[:KNOWN]
    awake = np.flatnonzero(np.nan_to_num(past).any(axis=1))                     # nothing comes of nothing
    sets, begin = [], 0
    while begin < len(awake):                                                   # as many things as fit, with everything that is known about them. What is the same for many of them is only there once
        rows, extra, end = 0, set(), begin
        while end < len(awake):
            more = {(k, c[awake[end]]) for k, (_, c) in enumerate(known) if c[awake[end]] >= 0} - extra
            if end > begin and rows + 1 + len(more) > ROWS:
                break
            rows, extra, end = rows + 1 + len(more), extra | more, end + 1
        sets.append((awake[begin:end], sorted(extra)))
        begin = end

    def ask(one):
        things, extra = one
        rows = len(things) + len(extra)
        context, future = np.full((rows, room), np.nan, np.float32), np.full((rows, far), np.nan, np.float32)
        context[:len(things)] = past[things]
        if extra:
            table = np.stack([known[k][0][c] for k, c in extra])
            context[len(things):, room - wide:], future[len(things):, :many] = table[:, :wide], table[:, wide:]
        said = model().run(None, dict(context=context, group=np.zeros(len(context), np.int64), future=future))[0]
        return (said[:, MIDDLE] if only_middle else (said[:, MIDDLE] + said[:, AVERAGE]) / 2)[:len(things), :many].T
    out = np.zeros((many, len(past)))
    for (things, _), said in zip(sets, share("ready-made", sets, ask, len(awake) > HEAVY)):
        out[:, things] = said
    floor = np.where(np.nanmean(past < 0, axis=1) > BELOW, -np.inf, 0)            # a temperature can be below zero, and sales can't, whatever was sent back once
    return pd.DataFrame(np.maximum(out, floor), dates, y.columns)
