# What the experiments showed

These are the results of the experiments that came before version 1. Their code is in [experiments](../experiments). In them the agents are still called brains. Version 1 was put together from the parts that proved themselves here, and its own results are in the [README](../README.md).

Everything below is on made-up data, except for the competitions. Made-up data is tidier than real data, so treat it as a check that the idea works, not as a promise.

**Any data** ([any-data](../experiments/any-data)): eight made-up businesses, from shops to a farm and a gym, with every file and column name hidden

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

**Five years ahead** ([long-range](../experiments/long-range)): twelve made-up companies with only a yearly forecast for each product group. By the fifth year most items are new, and some groups and stores have grown. This is not a part of version 1

| Question | Result |
| --- | --- |
| Is the total right in the fifth year? | 6.9% off. The forecast as it was given would have been 14.6% off. The difference is what the brains learned from earlier forecasts |
| What does each store sell of a group in the fifth year? | 20.9% off, and 41.6% if everything is split like last year |
| How much has to be made in a quarter of the fifth year? | 7.3% off, and 10.7% if everything is split like last year |
| How much of one raw material? | 23.1% off in the fifth year. What was really needed was between low and high in 79% of all cases, and the aim was 80% |
| Do directions from a person help? | Four main materials for each new group do: without them one raw material is 30.0% off in the fifth year. “It is made like that group” does not |

**Counting, m³ and containers** ([counting](../experiments/counting)): twelve made-up companies. This is not a part of the brains yet

| Question | Result |
| --- | --- |
| How many items, how much stock, now, a year ago and five years ago? | 4,362 of 4,362 numbers were right |
| How many m³ is that? | 1.0% off on average, although a part of the sizes was missing or wrong |
| How many containers (TEU) in the next eight weeks, if not all of the plan is made? | 6.8% off, and 14.1% off if you count on all of the plan |
| How large will the backlog be? | 13.5% off. That is hardly better than saying that it stays as it is |

**Real data** ([competitions](../experiments/competitions)): files on which many teams have tried their best. Lower is better

| Competition | A simple method | First fair test | Latest, on the same weeks | The winner |
| --- | --- | --- | --- | --- |
| VN2, weekly orders | 4,334 | **3,633** | 3,739 | 3,763 |
| M3, series of all kinds | 15.83 | **13.34** | 12.67 | 13.35 |
| M4, series of all kinds | 14.00 | **12.37** | 12.35 | 11.76 |
| M5, daily sales of Walmart | 0.671 | **0.605** | 0.575 | 0.520 |
| VN1, weekly sales of 15,000 products | 50.7% | **54.0%** | 45.9% | 46.4% |

In the first test a separate program did a part of the work for VN1, VN2 and M5. The latest results of VN1 and M5 are from the brains alone, and in VN2 they make the forecast. Those weeks had been used by then, so the latest numbers are a hint and not a proof.

A number from above is harder to share out there than in made-up data. If the total of a region is right, each item in each shop is 8% to 39% off in six real files, and 32% to 134% if it is shared out evenly.

The model that learns from everything together got two new kinds of clues, such as how long it is until the next promotion ([features](../experiments/features)). On weeks that nothing was chosen on, its miss got 12% smaller for drug stores, 4% for an online grocer and 1.5% for supermarkets. Three other files stayed the same. Features made out of the dates and the past matter far more: together they took the supermarkets from 23.6% off to 12.7%, and the departments of Walmart from 14.1% to 8.5%. Three more kinds, for growth and season, brought nothing on top of that.

They can also learn over time which methods work ([evolving](../experiments/evolving)). In six real sales files a simple method got 10% better by starting with what worked on other files, and by swapping its worst versions for small changes of its best ones. This is not a part of the brains yet.

Then the brains got eight sales files that nobody here had looked at, and did everything by themselves. Next to 30 published methods they end up in the middle: better than 23 with drug stores and 22 with fashion, and better than only 4 with the orders of seven warehouses. In a second look at the same weeks they were closer, but those weeks had been used by then. [All 13 sets by name](competitions.md), next to the best.

**A range that holds at every level.** A new method, [HCFM](https://arxiv.org/abs/2612.35874), lets a neural network draw whole futures for all items at once, so that the range of a shop fits those of its items. The swarm now does the same in a simpler way: it adds up a group first, on each of the earlier days that it tries anyway, and sees how far off it was. This is what came out of both on real shop sales, 1,570 series of Favorita for 28 days and 2,842 of Walmart for 8 weeks, in four periods. A range should hold 8 times out of 10

| | Holds for one item group in one shop | For a shop | How wide it is for everything together |
| --- | --- | --- | --- |
| Whole earlier periods of misses, all shops at the same time | 77% | 85% | 7% of the sales |
| Each one by itself, as if the others had nothing to do with it | 78% | 59% | 1%, and it never held |
| Adding up the lows and the highs | 78% | 96% | 19% |

A small version of HCFM, made after the paper and trained on the same sales on a normal PC, was no better in the last of these periods. Its score for a whole period, over all levels (lower is better), was 0.039 against 0.023 for the simpler way at Favorita, after 13 minutes of training. At Walmart it was 0.031 against 0.020 after 13 minutes, and 0.021 after 50 minutes. The authors used a graphics card, so their own version may well do better

**A planning system** ([drp](../experiments/drp)): 20 made-up companies with a DRP system, with every name hidden

| Question | Result |
| --- | --- |
| Do they understand how the company plans? | Their rules give the same shipments in 98% to 100% of all cases, on weeks that they had not learned from |
| Can they say what another setting would bring? | Yes. With half the safety stock, 1.9 points more shelves would be empty, and it was really 1.9 |
| What if the forecast, the lead times or the safety stocks were different? | In 15 companies that really made the change, the stock went the way they had said in 378 of 379 cases |
| How much safety stock is needed? | With the best one for each item and store, half the stock serves customers as well as before, as long as the warehouse has enough |
| Do they see what is really happening? | 112 of 112 troubles were found, such as a forecast that is always too high, or trucks that are late. Nothing was found that was not there |
| Is their advice any good? | The stock went the promised way 80 out of 80 times. Bad advice that was mixed in was turned down 116 of 116 times |
| Do they catch mistakes in lists and files? | 310 of 320 mistakes in lists, and 575 of 580 damaged files |

**From a sales forecast to what must be bought** ([forecast-to-materials](../experiments/forecast-to-materials)): 20 made-up companies with stores, a warehouse, production, recipes and suppliers, with every name hidden. These companies plan in many different ways. Version 1 works with one rule for all of them, see the network below

| Question | Result |
| --- | --- |
| Do they learn the whole chain from the files? | Lead times and recipes were all right. With another forecast, 85% to 100% of the purchase orders were the same as the company's own, but only 62% where production lines run full |
| Is the range right? | It should hold what is really bought 80% of the time, and it held 86% |
| Is it better than the company's own plan? | After half a year the plan was 10.7% off, and the middle of the range 5.4% |
| Are they right when they say that a plan is too low or too high? | Yes, 93% of 310 times |

**Things on their way, by air and by sea** ([air-and-sea](../experiments/air-and-sea)): twelve made-up importers. In version 1 this is the Shipper

| Question | Result |
| --- | --- |
| When will something arrive? | 5.2 days off. The lead times in the company's own list were 8.3 days off |
| Is the range right? | It should hold 80%, and it held 82% |
| What to ship, and what to fly? | With learned lead times customers got 99.4% of what they wanted, with 1.1% flown. The company itself got 97.2%, with 2.7% flown |

**A whole network** ([network](../experiments/network)): twelve made-up companies with 25 places in eight countries, and files with names that say nothing. In version 1 these are the Mapper, the Planner and the Splitter

| Question | Result |
| --- | --- |
| Do they draw the right map? | 99.7% of the links were found, and none was made up. Every place and every recipe was right |
| Do they know what every supplier has to send in half a year? | 23% off, against 79% if you repeat the last half year |
| Is another split of the work really cheaper? | It was told to save 7.8%, and saved 7.2% a year later |
| Do they know what it does to customers? | Yes, never more than one point off: if everything changes in a day, slowly, or if the largest plant stops |

**Running the brains** ([running](../experiments/running)): on one PC with 4 cores

| Question | Result |
| --- | --- |
| How long does it take? | About a minute for 20 stores by 1,000 items with three years of history, with 3 brains at the same time |
| Do many brains say the same as one? | Yes, to the last letter |
| Do they keep to your rules? | No rule was broken in 1,610 jobs with rules drawn at random |
| Does a plan help when there is little time? | Yes, unless there is hardly any time. With half of the time for tries, larger files were forecast as well as with all of it: 7.5% off, and 12.6% in the usual order |

**Supply chain, finding and forecasting** ([first-test](../experiments/first-test), 60 items in 20 stores)

| Question | Result |
| --- | --- |
| Can it find bad data? | It found 802 of 808 hidden stockouts and the store with the unit mix-up every time |
| Can it forecast? | 33.7% error after cleaning, against 49.9% for "same week last year". The best possible was 32.1% |
| Can it explain? | It found all 10 stores with a lasting drop and sized it at 34% to 36%. The truth was 35% |
| Do objections help? | The reviewer sorted good objections from bad ones, but the overall error did not improve in this first test |

**Supply chain, making the five decisions**, all in units and with no need for costs

| Decision | Result | Test |
| --- | --- | --- |
| Raw materials | Forecasting them from finished goods cut the error from 10.6% to 7.3%. It needed a list of which items use what, and quantities for new items only | [raw-materials](../experiments/raw-materials) |
| Make and buy | One joined-up plan needed 9% less stock than each site planning alone, with 40% smaller swings in raw material orders | [supply-chain](../experiments/supply-chain) |
| Make to order | Making the lumpiest fifth of units to order cut finished stock by 37% | [make-to-order](../experiments/make-to-order) |
| Ship | Forgetting stock in transit more than doubled the stock. When stock was short, equal shares sold as much as an optimiser did | [stock-decisions](../experiments/stock-decisions), [first-test](../experiments/first-test) |
| Lead time | Planning with a 14-day target that was really 19 days, and the same weeks of cover for every item, needed 21% more stock | [stock-decisions](../experiments/stock-decisions) |
| Late orders | Using the shipping date spotted 80% of late orders a week or two before they were due | [lead-times](../experiments/lead-times) |
| Safety stock | A textbook formula using each item's own risk was best, about 2% better than a cleverer optimiser | [stock-decisions](../experiments/stock-decisions) |
| Shelf life | Counted from the day something was made, 9.5% was thrown away instead of 18.6%. Counted from the day it arrived, nothing got better. The brains worked out the age and the shelf life without batch numbers | [shelf-life](../experiments/shelf-life) |
