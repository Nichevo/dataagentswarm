# DataAgentSwarm

Many small brains that work through your supply chain data together. Each one wakes up, takes one job, does it with one well-understood method, posts what it found and shuts down. Others challenge and check the result, so the overall picture improves the longer it runs.

**Status: design and first tests. There is no tool to run on your own data yet.**

## The idea

- **Ordinary code, not a language model.** The brains use statistics, machine learning and optimisation methods, and run on a normal PC with no graphics card.
- **One shared board.** Brains never talk to each other. They take jobs from a board and post results to it, so any of them can stop or crash without harm.
- **Decide before computing.** A Decider brain chooses what each piece of data is for: explain it, forecast it, optimise with it, keep it simple, use it as context, or ask a person.
- **Disagreement is allowed.** Any brain can object to a decision if it brings evidence. A separate Reviewer settles it on data neither side has used.
- **People decide.** It recommends and explains. It never places an order.

Read the full [design](docs/design.md).

## The decisions it should help with

1. How much raw material to order
2. How much to make
3. How much to ship
4. How much safety stock to hold
5. What lead time to plan with

It reads sales, stock on hand at each place, stock in transit, lead time targets with real shipping and arrival dates, production plans and actuals, and raw materials, in weeks or months. It also helps choose which items to make to stock and which to make to order.

Costs and margins are optional. Everything works in units, weeks of stock and service without them.

## What the first tests showed

Each test used five made-up datasets.

**Finding, explaining and forecasting** ([first-test](experiments/first-test), 60 items in 20 stores)

| Question | Result |
| --- | --- |
| Is it quick enough for one PC? | 20 stores by 1,000 items took 71 seconds on 4 CPU cores with the quick methods |
| Can it find bad data? | It found 802 of 808 hidden stockouts and the store with the unit mix-up every time |
| Can it forecast? | 33.7% error after cleaning, against 49.9% for "same week last year". The best possible was 32.1% |
| Can it explain? | It found all 10 stores with a lasting drop and sized it at 34% to 36%. The truth was 35% |
| Do objections help? | The reviewer sorted good objections from bad ones, but the overall error did not improve in this first test |

**Making the five decisions**, all in units

| Decision | Result | Test |
| --- | --- | --- |
| Raw materials | Forecasting them from finished goods cut the error from 10.6% to 7.3%. It needed a list of which items use what, and quantities for new items only | [raw-materials](experiments/raw-materials) |
| Make and buy | One joined-up plan needed 9% less stock than each site planning alone, with 40% smaller swings in raw material orders | [supply-chain](experiments/supply-chain) |
| Make to order | Making the lumpiest fifth of units to order cut finished stock by 37% | [make-to-order](experiments/make-to-order) |
| Ship | Forgetting stock in transit more than doubled the stock. When stock was short, equal shares sold as much as an optimiser did | [stock-decisions](experiments/stock-decisions), [first-test](experiments/first-test) |
| Lead time | Planning with a 14-day target that was really 19 days, and the same weeks of cover for every item, needed 21% more stock | [stock-decisions](experiments/stock-decisions) |
| Late orders | Using the shipping date spotted 80% of late orders a week or two before they were due | [lead-times](experiments/lead-times) |
| Safety stock | A textbook formula using each item's own risk was best, about 2% better than a cleverer optimiser | [stock-decisions](experiments/stock-decisions) |

Made-up data is tidier than real data, so treat these as a check that the idea works, not as a promise.

## Data and privacy

This repository is public. Real data never belongs in it: `.gitignore` blocks CSV, Excel, Parquet and database files, and every example uses made-up numbers. The finished tool will read files on your own PC and send nothing anywhere.
