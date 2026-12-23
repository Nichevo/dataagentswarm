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
| `decisions.py` | Tests the Decider, objections, a limited buying budget, sharing scarce stock between stores, and explaining a drop in sales |
| `job_order.py` | Replays the jobs with the most valuable first, and in random order |
| `results/` | Results for the five datasets used in the design (seeds 1, 2, 3, 4 and 7; only 7 includes AutoARIMA) |

## Does it need prices or costs?

No. Forecast errors are weighted by sales value, and `score.py` also reports them in units. Averaged over the five datasets, no method's error moved by as much as one point, and no conclusion changed.

When the warehouse has only 70% of what the stores need, this is what happens to the units sold:

| How the stock is shared | Units sold | Item and store pairs left with nothing, of 1,200 |
| --- | --- | --- |
| Every store gets 70% of its need | the baseline | 0 |
| Optimised to sell the most units | about the same | 0 to 2 |
| Biggest stores first | 7% fewer | 572 |

Costs do change the answer when a buying budget is short. Buying what earns most made 13% more profit than equal shares, but left 190 pairs with nothing.

## Limits

- The data is made up. All items share the same kinds of patterns, which suits one model for a whole family.
- The Decider test covers one decision only: family model or plain average.
- The explaining test is told which week to compare around. Finding that week is a separate job.
- Profit margins in the budget test are random numbers between 20% and 60%. No other test needs a cost.
