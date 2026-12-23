# DataAgentSwarm

A swarm of small programs, called brains. They read a folder of data files, work out for themselves what is in them, and tell you what is going on and what comes next. They are ordinary code and not a language model, and they run on one normal PC without a graphics card.

Nobody tells them what the data is about, so they are not tied to any topic. Supply chain is one example. It is not built in.

**Status: a design, and experiments that work on made-up data. There is no tool to run on your own files yet.**

![Who passes what to whom](docs/images/parts.png)

## The idea

- **Simple, but adaptable.** The brains know a handful of basic kinds of data, such as "adds up over time" and "a reading at one moment". They work out the rest from the numbers.
- **They build their own understanding.** They guess how files fit together, test the guess, and keep it only if it holds up. When something surprises them, they look for the reason in the other files.
- **They remember, and mark themselves.** What they learned is in one small table. Every new file puts each line to the test. You can correct or delete any line, but you never have to.
- **No cheating.** Methods are chosen on days in the past with the rest hidden. A method that has the job keeps it until another one is clearly better.
- **Telling is separate from working out.** A storyteller writes a few plain sentences. A checker works out every number in them again from your files before you see them.
- **People decide.** The swarm explains and recommends. It never places an order.

## Read more

| | |
| --- | --- |
| [The plan](docs/plan.md) | Start here. Short, with seven pictures of how the parts work together |
| [Details](docs/details.md) | The reasons behind it, longer lists, and what could go wrong |
| [Supply chain example](docs/supply-chain.md) | How much to order, make, ship and hold, and what lead time to plan with |
| [An example of the page](docs/images/example-page.png) | What you would get to read |

## What the tests showed

Everything below is on made-up data. It is tidier than real data, so treat it as a check that the idea works, not as a promise.

**Any data** ([any-data](experiments/any-data)): eight made-up businesses, from shops to a farm and a gym, with every file and column name hidden

| Question | Result |
| --- | --- |
| Can they read files they know nothing about? | 1,317 of 1,325 columns were right. Of the other 8, they were not sure about 7 |
| Do they see how the files fit together? | They found 167 of 175 connections and asked about 6. Two were false |
| Can they forecast? | They missed by 10.3% on average, a simple average by 16.1% |
| Do they know how good they are? | They expected to miss by 10.4% |
| Can they find groups by themselves? | Yes. The forecast was as good as with the real product families |
| Does the memory help? | A number changes method 0.5 times a year instead of 4, and a run takes 1 second instead of 5. That cost 0.3 points of accuracy |
| Is the story true? | The checker caught 2,036 of 2,055 mistakes that were put in on purpose |

**Supply chain, finding and forecasting** ([first-test](experiments/first-test), 60 items in 20 stores)

| Question | Result |
| --- | --- |
| Is it quick enough for one PC? | 20 stores by 1,000 items took 71 seconds on 4 CPU cores with the quick methods |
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

## Data and privacy

This repository is public. Real data never belongs in it: `.gitignore` blocks CSV, Excel, Parquet and database files, and every example uses made-up numbers. The finished tool will read files on your own PC and send nothing anywhere.
