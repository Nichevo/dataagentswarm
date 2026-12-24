# Understanding a planning system

Many companies plan with a DRP system (distribution requirements planning). Every week it takes the sales forecast and the stock of each store, works out what must arrive and when, and adds that up for the warehouse.

Here the brains get the files of such a system, with every name hidden. They work out how it plans, what is really happening, what they would change, and what would come of that. They use the general core in [any-data](../any-data). What is about planning is in this folder, so the core stays free of it.

```
conda env create -f ../../environment.yml       # once. Or without conda: pip install -r ../any-data/requirements.txt
conda activate dataagentswarm
python show_drp.py cover        # from files to page. Open out/cover/page.html
```

## How it works

1. **Learn the rules.** The brains know the usual building blocks of such systems, such as a safety stock, whole cases, or a truck every second week. They try them on the numbers, and keep the simplest combination that writes the same plan again.
2. **Play the past again.** From an earlier week on, with the forecast of that time, and trucks as late as they really were. If that does not give the stock that was really there, they do not understand enough yet.
3. **Look for what is really happening.** Rules do not say why a shelf was empty. For that they compare what was planned with what happened, for every item, store, family, region and week.
4. **Give advice, and try to knock it down.** One brain proposes. Another one plays the past again, on weeks that the advice was not based on, and with bad luck. What does not hold up is turned down.
5. **Keep every plan.** Each plan is a version, and each piece of advice a proposal next to it. When the weeks have passed, all of them are marked, also the ones that nobody said yes to.

| File | What it does |
| --- | --- |
| `systems.py` | Makes five companies, each with a planning system that is put together in its own way |
| `planning.py`, `describing.py` | Learn the rules from the plan, and say them in plain words |
| `replaying.py` | Plays the past again, as it was or with other settings |
| `scenarios.py` | "What if": the past and the coming weeks with another forecast, other lead times, other safety stocks, or a warehouse that has enough |
| `expecting.py` | From a sales forecast to shipments and stock levels |
| `explaining.py`, `findings.py` | What is really happening, and everything that was found in one run |
| `sensitivity.py` | What an answer hangs on, for any calculation |
| `advising.py` | Advice, and the review of it |
| `keeping.py` | The versions of the plan, as [versions.py](../any-data/versions.py) keeps them |
| `show_drp.py` | Puts it all on one page |
| `test_*.py` | The tests below |

## What the tests showed

All companies are made up. Every number is from companies that nothing had been tried on before.

### Do they understand how the company plans?

`python test_drp.py --seeds 6 7 8 9`, 20 companies.

| | Result |
| --- | --- |
| Shipments that the learned rules get exactly right, on weeks that they were not learned from | 100% for four of the systems, 97.7% for the one that also looks at the orders in hand |
| The past played again: share of shelves that were empty | 3.2%, and it was really 3.2% |
| Stock after eight weeks, how far off | the plan of the company 32%, the brains **18%** |
| Shipments over the next weeks, how far off | the plan of the company 18.1%, the brains **10.4%**. Better in 20 of 20 companies |

What would other settings do? The brains answered from the files. Then the company was really played again with that setting:

| Change | Empty shelves, points: brains, really | Weeks of stock: brains, really |
| --- | --- | --- |
| Half the safety stock | +1.9, +1.9 | -1.11, -1.12 |
| Half as much safety stock again | -0.7, -0.7 | +1.16, +1.16 |
| Trucks take a week longer, and the plan knows | +0.4, +0.3 | +0.06, +0.05 |
| Cases twice as large | -0.1, 0.0 | +0.28, +0.27 |
| Trucks half as often | +0.2, +0.3 | +0.58, +0.55 |
| A forecast that is 10% lower | +0.7, +1.1 | -0.47, -0.48 |
| A forecast that is 10% higher | -0.4, -0.6 | +0.49, +0.49 |

How much safety stock is needed to have 98% on the shelf? This is the average of the 16 companies that plan by the week:

| | Weeks of stock |
| --- | --- |
| As it is now | 3.06 |
| The same settings, turned down | 1.61 |
| The same number of weeks for every item | 1.31 |
| **Set by how far off the forecast of each item is, and how late its trucks are** | **0.84** |

### What if the forecast, the trucks or the safety stocks were different?

`python test_scenarios.py --seeds 34 35 36`, 15 companies. On the page you pick a forecast, a lead time, a safety stock, and if the warehouse has enough. The brains play it in the weeks that are behind us, next to what really happened, and in the weeks to come. If a file with safety stocks is there, those are next to the best ones for each item and store.

To see if the answers hold, each company really made the change, with the same customers. The last two columns count how often it went the way that the brains had said, of the times that it really moved.

| | Stock, in weeks: how far off (middle one) | Stock: right direction | Empty shelves: right direction |
| --- | --- | --- | --- |
| The past, with the shortages that were there | 0.01 | 144 of 144 | 121 of 128 |
| The past, if the warehouse always had enough | 0.01 | 140 of 140 | 94 of 94 |
| The weeks to come | 0.01 | 94 of 95 | 73 of 73 |

Are the best safety stocks any better than those that the companies had? These are the real numbers, after the change:

| | Weeks of stock: now, best | What customers got: now, best | Empty shelves: now, best |
| --- | --- | --- | --- |
| If the warehouse always has enough | 2.73, **1.38** | 99.8%, 99.7% | 1.3%, 2.1% |
| With the shortages that were there | 2.66, **1.37** | 96.5%, 95.2% | 4.5%, 6.1% |
| The weeks to come | 2.71, **1.74** | 99.7%, 99.7% | 1.5%, 1.8% |

- **Half the stock does the same work**, because it lies where the forecast is often wrong or the trucks are late.
- **It has a price when the warehouse runs short.** Less stock in the stores is also less to live on in such a week.
- **A few more shelves are empty**, mostly of items that sell slowly. That hardly shows in what customers got, so look at both numbers.

### Do they see what is really happening?

In the same 20 companies, four kinds of trouble had been put in: a forecast that always leans one way, trucks to some stores that are late, a warehouse that ran short, and a week in which nothing came in.

| Trouble | Found |
| --- | --- |
| Forecasts that lean | 40 of 40 |
| Stores with late trucks | 32 of 32 |
| Shortages | 20 of 20 |
| Weeks in which nothing came in | 20 of 20 |
| Something that was not there | 0 |

### Is the advice any good?

`python test_advice.py --seeds 12 13 14 15`, 20 companies. Each one really followed the advice, with the same customers.

| Advice | Times | Empty shelves: before, promised, really | Weeks of stock: before, promised, really |
| --- | --- | --- | --- |
| Plan with more weeks for trucks that are late | 16 | 3.7%, 0.9%, 1.2% | 2.42, 3.42, 3.40 |
| Put the forecast of a family right | 40 | 2.4%, 0.4%, 0.5% | 2.88, 2.48, 2.47 |
| Set the safety stock by how far off the forecast is, and how late trucks are, "your choice" | 8 | 2.0%, 7.8%, 7.8% | 2.86, 0.95, 0.94 |
| The same, turned down by the Reviewer | 12 | 1.1%, 12.1%, 12.5% | 2.47, 0.74, 0.73 |
| Send trucks more often | 4 | 3.2%, 4.0%, 4.0% | 3.33, 2.80, 2.78 |

- **The promises hold.** The stock went the promised way 80 out of 80 times, and was 1.0% off (the middle one).
- **Less safety stock means more empty shelves.** So that advice is never given as something to simply do. Either the Reviewer turns it down, or the page shows both sides and leaves the choice to you.
- **Together it saves stock.** If the safety stock is always turned so that 98% is on the shelf, the companies needed 1.39 weeks of stock before the advice, 0.62 after all that says "do it", and 0.57 with the rest.
- **Bad advice is turned down.** 116 pieces of bad advice were mixed in, such as a correction that is twice too large. The Reviewer turned down all 116.

### Do they find mistakes in lists?

`python test_mistakes.py --seeds 20 21 22 23`, 20 companies with 16 kinds of mistakes, such as a case size that is ten times too large, a family that is misspelled, or a trip in weeks instead of days.

Of 320 mistakes they found 310, and knew the right value for 286. There were 4 false alarms, and none on 32 businesses that have nothing to do with supply.

**How much do they hurt?** `python test_mistakes.py --harm --seeds 12` puts up to three mistakes of one kind in the lists of a company, and lets them go through everything. Eleven of the 16 kinds do no harm, even if nobody looks, because the brains go by what really happens. For the items and stores that the mistakes are about, the stock in 8 weeks is off by:

| Mistake | Without it | If nobody looks | After the check |
| --- | --- | --- | --- |
| An item that is missing from its list | 19% | 30% | 20% |
| A family that is blank | 23% | 33% | 23% |
| Cells that moved one column | 23% | 33% | 23% |
| A safety stock that is ten times too large | 9% | 172% | 9% |
| A safety stock that is blank | 9% | 28% | 9% |

The first try found two weak points. Three mistakes of the same kind in one list hid each other, and a blank stayed blank although there was a good guess. Now the best guess is used until a person has answered (it was right 64 of 67 times), and a number that the planning system itself uses is read from its plan.

### Is a bad file stopped?

`python test_guard.py --seeds 12 13 14 15`, 48 sets of files, of which 32 have nothing to do with supply. Of 580 damaged files 469 were held and 106 were put right, so 5 got through. Four of those were ten times as much rain as usual, which does happen. Of 384 normal weeks, 3 were stopped.

`python test_guard.py --harm --seeds 12` lets them all through, on five companies with a planning system. A file that is cut off, or that has the newest week in there twice, gives no result at all. Ten times as much in the newest week makes the sales forecast 36.1% off in place of 7.5%, and a past that was rewritten 14.1%. The file of last week again makes the stock 32% off in place of 18%. The other eight kinds do little harm or none. With the guard, which goes on with the files of last week, it is 8.5% for sales and 21% for stock.

The record of all decisions was changed 300 times afterwards, and that was noticed 300 times.

### Is a forecast stopped that goes wrong while the files are fine?

`python test_guard.py --second --seeds 12 13`. A method was made to go wrong for one family or region, 178 times. In 176 of them the old number stayed until a person has looked. If there was real news about that group in the same week, nothing waited, 14 out of 14 times.

In 12 of 48 normal weeks something had to wait too. Five of them were looked into, and it was right each time: somebody had just put a forecast in the files right, and the brains still took off their own correction as well. Their new number was 26 to 31% too low, and the one that was used in its place at most 6% off.

### Do they see what changed since last week?

`python test_tracker.py --seeds 16 17 18 19`, 16 companies that plan by the week, for half a year.

| What changed | Weeks until it was noticed: in the middle, at most |
| --- | --- |
| An item sells twice as much | 1, 2 |
| An item sells half as much | 2, 2 |
| A family sells 30% more | 2, 2 |
| A forecast was put right | 3, 3 |
| Trucks to one store become late | 3, 5 |

They noticed 78 of 80 changes, never told the same news twice, and were wrong 8 times in 832 weekly looks.

### Do they find the right slice?

`python test_slicer.py --seeds 12 13 14 15`. A forecast that was wrong for one family in one region only was found in 20 of 20 companies, together with 40 of 40 other problems. When one number had moved and there was a group behind it, they named the right group 671 of 800 times, gave no answer 111 times, and were wrong 18 times.

### Is it still so after a change?

The forecasts of the brains were changed on 24 December 2026, after the tests above. So the tests were done again, on five companies that are not in the tests above (`--seeds 24`). The rules and the shipments came out as well as in the first table. The stock went the promised way 20 out of 20 times, no bad advice got through, 20 of 20 changes were noticed, and the right group was named 169 out of 200 times, with no answer 29 times. The forecast that the brains make themselves was better than with the version before in all five companies, by 0.1 to 1.9 points.

## Limits

- **The companies are made up.** Real systems have exceptions, changes by hand and items that were set up wrong. How well this does on real files is not known yet.
- **Five ways to put a system together** is a start. A block that the brains do not know would show, because the plan would not come out the same.
- **They never place an order**, and never change your files.
