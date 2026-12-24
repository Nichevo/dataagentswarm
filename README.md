# DataAgentSwarm

A swarm of small programs, called brains. They read a folder of data files, work out for themselves what is in them, and tell you what is going on and what comes next. They are ordinary code and not a language model, and they run on one normal PC without a graphics card.

Nobody tells them what the data is about, so they are not tied to any topic. Supply chain is one example. It is not built in.

**Status: a design, and experiments that work on made-up data. There is no tool to run on your own files yet.**

![Who passes what to whom](docs/images/parts.png)

## The idea

- **Simple, but adaptable.** The brains know a handful of basic kinds of data, such as "adds up over time" and "a reading at one moment". They work out the rest from the numbers.
- **They build their own understanding.** They guess how files fit together, test the guess, and keep it only if it holds up. When something surprises them, they look for the reason in the other files.
- **They remember, and mark themselves.** What they learned is in one small table. Every new file puts each line to the test. You can correct or delete any line, but you never have to.
- **Small agents with one job each.** They read plain tables from a shared folder and write to it, and never call each other. So any of them can fail, and there is still a page at the end. [The first version](docs/plan.md#small-agents-tied-together) will have eighteen.
- **They ask, and carry on.** What is too hard becomes a question for you, and the rest of the run goes on.
- **Few libraries.** Only numpy and pandas are needed. If another one is missing or does not start, the brains go around it and say so.
- **No cheating.** Methods are chosen on days in the past with the rest hidden. A method that has the job keeps it until another one is clearly better.
- **Telling is separate from working out.** A storyteller writes a few plain sentences. A checker works out every number in them again from your files before you see them.
- **People decide.** The swarm explains and recommends. It never places an order. You can also say which methods the brains may use, how many may work at once, and for how long.

## Try it

You need conda. If you don't have it yet, [Miniforge](https://conda-forge.org/download) is a small and free one. Open its prompt in the folder of this repository, and type:

```
conda env create
conda activate dataagentswarm
cd experiments/any-data
python show.py shops
```

The first line only has to be done once. It reads [environment.yml](environment.yml) and downloads about 85 MB on Windows, 90 MB on a Mac and 130 MB on Linux. The last one makes the files of a chain of shops up, and turns them into a page in about 20 seconds. Open `out/shops/page.html`.

## Read more

| | |
| --- | --- |
| [The plan](docs/plan.md) | Start here. Short, with a picture for each part |
| [Details](docs/details.md) | The reasons behind it, longer lists, and what could go wrong |
| [Controls](docs/controls.md) | Who decides, what is checked at each gate, and what is written down |
| [Competitions and lessons](docs/competitions.md) | How the brains do against the best forecasters, and what holds them back |
| [Supply chain example](docs/supply-chain.md) | How much to order, make, ship and hold, and what lead time to plan with |
| [An example of the page](docs/images/example-page.png) | What you would get to read |

## What the tests showed

Everything below is on made-up data, except for the competitions. Made-up data is tidier than real data, so treat it as a check that the idea works, not as a promise.

**Any data** ([any-data](experiments/any-data)): eight made-up businesses, from shops to a farm and a gym, with every file and column name hidden

| Question | Result |
| --- | --- |
| Can they read files they know nothing about? | 1,313 of 1,325 columns were right. Of the other 12, they were not sure about 11 |
| Do they see how the files fit together? | They found 168 of 175 connections and asked about 6. One was false |
| And if one file writes its codes in its own way? | The Linker finds SKU-1001, “1001 blue 500 ml” or a supplier’s own code in 228 of 230 cases. Before it, nearly all of those links were lost. It made no false links |
| And if a file is empty, broken or not a table at all? | All 12 runs with a strange file ended with a page. What the brains cannot work out is a question on it, and until you answer they use the file of last time, or go on without it |
| And if a library is missing or damaged? | All 8 runs without one ended with a page that says what is missing. Before, 4 of them had no page |
| And if a new file or column comes in later? | They look at everything they concluded again. In 38 cases they learned just as much from it on the first run as brains that had it from the start |
| Can they forecast? | They missed by 9.9% on average, a simple average by 17.7% |
| Do they know how good they are? | They expected to miss by 10.9% |
| Can they find groups by themselves? | In four of ten tries exactly, in three nearly, and in three they put two groups together that really were alike |
| Can they break a target for a region or a year down to each item in each store? | Ten of ten kinds of target files were understood, and it always adds up. If the total is right, each item in each store is 10% to 11% off per four weeks, and 62% to 68% if it is shared out evenly |
| Does the memory help? | A number changes method 0.5 times a year instead of 5, and a run takes 2 seconds instead of 8. That cost 0.2 points of accuracy |
| Is the story true? | The checker caught 1,958 of 1,985 mistakes that were put in on purpose |

**Counting, m³ and containers** ([counting](experiments/counting)): twelve made-up companies. This is not a part of the brains yet

| Question | Result |
| --- | --- |
| How many items, how much stock, now, a year ago and five years ago? | 4,362 of 4,362 numbers were right |
| How many m³ is that? | 1.0% off on average, although a part of the sizes was missing or wrong |
| How many containers (TEU) in the next eight weeks, if not all of the plan is made? | 6.8% off, and 14.1% off if you count on all of the plan |
| How large will the backlog be? | 13.5% off. That is hardly better than saying that it stays as it is |

**Real data** ([competitions](experiments/competitions)): files on which many teams have tried their best. Lower is better

| Competition | A simple method | The brains | The winner |
| --- | --- | --- | --- |
| VN2, weekly orders | 4,334 | **3,633** | 3,763 |
| M3, series of all kinds | 15.83 | **13.34** | 13.35 |
| M4, series of all kinds | 14.00 | **12.37** | 11.76 |
| M5, daily sales of Walmart | 0.671 | **0.605** | 0.520 |
| VN1, weekly sales of 15,000 products | 50.7% | **54.0%** | 46.4% |

For VN1, VN2 and M5 a separate program does a part of the work. The page also says what went wrong in VN1.

A number from above is harder to share out there than in made-up data. If the total of a region is right, each item in each shop is 8% to 39% off in six real files, and 32% to 134% if it is shared out evenly.

The model that learns from everything together got two new kinds of clues, such as how long it is until the next promotion ([features](experiments/features)). On weeks that nothing was chosen on, its miss got 12% smaller for drug stores, 4% for an online grocer and 1.5% for supermarkets. Three other files stayed the same.

They can also learn over time which methods work ([evolving](experiments/evolving)). In six real sales files a simple method got 10% better by starting with what worked on other files, and by swapping its worst versions for small changes of its best ones. This is not a part of the brains yet.

Then the brains got eight sales files that nobody here had looked at, and did everything by themselves. Next to 30 published methods they end up in the middle: better than 23 with drug stores and 22 with fashion, and better than only 4 with the orders of seven warehouses.

**A planning system** ([drp](experiments/drp)): 20 made-up companies with a DRP system, with every name hidden

| Question | Result |
| --- | --- |
| Do they understand how the company plans? | Their rules give the same shipments in 98% to 100% of all cases, on weeks that they had not learned from |
| Can they say what another setting would bring? | Yes. With half the safety stock, 1.9 points more shelves would be empty, and it was really 1.9 |
| What if the forecast, the lead times or the safety stocks were different? | In 15 companies that really made the change, the stock went the way they had said in 378 of 379 cases |
| How much safety stock is needed? | With the best one for each item and store, half the stock serves customers as well as before, as long as the warehouse has enough |
| Do they see what is really happening? | 112 of 112 troubles were found, such as a forecast that is always too high, or trucks that are late. Nothing was found that was not there |
| Is their advice any good? | The stock went the promised way 80 out of 80 times. Bad advice that was mixed in was turned down 116 of 116 times |
| Do they catch mistakes in lists and files? | 310 of 320 mistakes in lists, and 575 of 580 damaged files |

**Running the brains** ([running](experiments/running)): on one PC with 4 cores

| Question | Result |
| --- | --- |
| How long does it take? | About a minute for 20 stores by 1,000 items with three years of history, with 3 brains at the same time |
| Do many brains say the same as one? | Yes, to the last letter |
| Do they keep to your rules? | No rule was broken in 1,610 jobs with rules drawn at random |
| Does a plan help when there is little time? | Yes, unless there is hardly any time. With half of the time for tries, larger files were forecast as well as with all of it: 7.5% off, and 12.6% in the usual order |

**Supply chain, finding and forecasting** ([first-test](experiments/first-test), 60 items in 20 stores)

| Question | Result |
| --- | --- |
| Can it find bad data? | It found 802 of 808 hidden stockouts and the store with the unit mix-up every time |
| Can it forecast? | 33.7% error after cleaning, against 49.9% for "same week last year". The best possible was 32.1% |
| Can it explain? | It found all 10 stores with a lasting drop and sized it at 34% to 36%. The truth was 35% |
| Do objections help? | The reviewer sorted good objections from bad ones, but the overall error did not improve in this first test |

**Supply chain, making the five decisions**, all in units and with no need for costs

| Decision | Result | Test |
| --- | --- | --- |
| Raw materials | Forecasting them from finished goods cut the error from 10.6% to 7.3%. It needed a list of which items use what, and quantities for new items only | [raw-materials](experiments/raw-materials) |
| Make and buy | One joined-up plan needed 9% less stock than each site planning alone, with 40% smaller swings in raw material orders | [supply-chain](experiments/supply-chain) |
| Make to order | Making the lumpiest fifth of units to order cut finished stock by 37% | [make-to-order](experiments/make-to-order) |
| Ship | Forgetting stock in transit more than doubled the stock. When stock was short, equal shares sold as much as an optimiser did | [stock-decisions](experiments/stock-decisions), [first-test](experiments/first-test) |
| Lead time | Planning with a 14-day target that was really 19 days, and the same weeks of cover for every item, needed 21% more stock | [stock-decisions](experiments/stock-decisions) |
| Late orders | Using the shipping date spotted 80% of late orders a week or two before they were due | [lead-times](experiments/lead-times) |
| Safety stock | A textbook formula using each item's own risk was best, about 2% better than a cleverer optimiser | [stock-decisions](experiments/stock-decisions) |
| Shelf life | Counted from the day something was made, 9.5% was thrown away instead of 18.6%. Counted from the day it arrived, nothing got better. The brains worked out the age and the shelf life without batch numbers | [shelf-life](experiments/shelf-life) |

## Data and privacy

This repository is public. Real data never belongs in it: `.gitignore` blocks CSV, Excel, Parquet and database files, and every example uses made-up numbers. The finished tool will read files on your own PC and send nothing anywhere. Nobody has to share a file, a column name or a screenshot to use it or to get it repaired.
