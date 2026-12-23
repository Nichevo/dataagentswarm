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

## What the first tests showed

Tested on five made-up datasets of 1,200 item and store combinations each. See [experiments/first-test](experiments/first-test).

| Question | Result |
| --- | --- |
| Is it quick enough for one PC? | About a minute on 4 CPU cores, or 5.5 minutes with one very slow method included |
| Can it find bad data? | It found 802 of 808 hidden stockouts and the store with the unit mix-up every time |
| Can it forecast? | 33.7% error after cleaning, against 49.9% for "same week last year". The best possible was 32.1% |
| Can it explain? | It found all 10 stores with a lasting drop and sized it at 34% to 36%. The truth was 35% |
| Can it optimise? | 13% more profit from the same buying budget, though 190 of 1,200 item and store pairs were left with no stock. Giving everyone a minimum fixed that for about 2% less profit |
| Do objections help? | The reviewer sorted good objections from bad ones, but the overall error did not improve in this first test |

Made-up data is tidier than real data, so treat these as a check that the idea works, not as a promise.

## Data and privacy

This repository is public. Real data never belongs in it: `.gitignore` blocks CSV, Excel, Parquet and database files, and every example uses made-up numbers. The finished tool will read files on your own PC and send nothing anywhere.
