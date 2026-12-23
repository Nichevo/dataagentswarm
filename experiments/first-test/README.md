# First test

A small swarm on made-up weekly sales: 60 items in 20 stores for three years, with stockouts, a store that recorded units instead of cases, two stores with a lasting drop, promotions and new items hidden inside.

```
pip install -r requirements.txt
python swarm.py --seed 1                # about a minute on 4 cores
python score.py --seed 1                # how good were the forecasts and repairs?
python decisions.py --seeds 1           # deciding, objecting, optimising, explaining
python job_order.py --seeds 1           # does it matter which job goes first?
```

For a full-size run of 20 stores by 1,000 items, use `python swarm.py --items 1000 --fast --no-crash`. It took 71 seconds on 4 cores and about 7 GB of memory.

Add `--arima` to `swarm.py` to include AutoARIMA, which takes most of the computing time.

| File | What it does |
| --- | --- |
| `swarm.py` | Makes the data, posts the jobs to a board and starts four workers. One is killed on purpose |
| `score.py` | Scores everything on the last 13 weeks, which no brain has seen |
| `decisions.py` | Tests the Decider, objections, a limited buying budget, and explaining a drop in sales |
| `job_order.py` | Replays the jobs with the most valuable first, and in random order |
| `results/` | Results for the five datasets used in the design (seeds 1, 2, 3, 4 and 7; only 7 includes AutoARIMA) |

## Limits

- The data is made up. All items share the same kinds of patterns, which suits one model for a whole family.
- The Decider test covers one decision only: family model or plain average.
- The explaining test is told which week to compare around. Finding that week is a separate job.
- Profit margins in the budget test are random numbers between 20% and 60%.
