# DataAgentSwarm: details

Start with [the plan](plan.md), which is short. This page has the reasons, the longer lists and the full results.

DataAgentSwarm is a program that runs many small brains over whatever data files you give it. They are not told what a product, a store or a lead time is. They know a few basic kinds of data, and they work the rest out from the numbers. Supply chain is the first example and has its own page, [Supply chain example](supply-chain.md). None of it is built in.

![Different words, same few shapes](images/same-shapes.png)

*What the brains see behind the words*

The brains are ordinary code, not language models. They are smart in three ways: they pick the right method for the data in front of them, they test each other’s work, and they remember what worked.

## What they recognise

Every useful column is one of five kinds. The brains tell them apart by looking at the values, never at the heading. Order numbers and free text are set aside.

| Kind | How they can tell | Examples |
| --- | --- | --- |
| **Date** | It reads as a date | Week, order date, arrival date |
| **Thing** | The same names or codes keep coming back | Item, store, supplier, ward |
| **Amount** | It adds up, and each day starts again from nothing | Units sold, units made, visits |
| **Level** | It is a reading at one moment. If it was high yesterday, it is still high today | Stock on hand, beds in use, water in a tank |
| **Known ahead** | It goes past today, which things that really happened never do | Production plan, promised date, next month’s promotions |

Columns can then be connected in four ways.

| Connection | What it means | Examples |
| --- | --- | --- |
| **In and out** | A level changes only by what comes in and what goes out | Stock = last week + arrived − sold |
| **Goes into** | One thing uses up another, through a list of what belongs with what | Raw materials in finished goods, craft supplies in library clubs |
| **Plan for** | One column says in advance what another will be | Production plan and units made, rota and hours worked |
| **Moves** | One pushes the other up or down | Promotions and sales, school holidays and library visits |

That is all the brains are told. There is no required file, heading or layout.

### A worked example: three columns with no names

This is one branch of a made-up library over five days, as the brains see it. A is a column in one file. B and C are counted from another file: how many of its rows start on that day, and how many end.

| Day | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- |
| A | 129 | 130 | **137** | 134 | 135 |
| B | 3 | 4 | **9** | 2 | 4 |
| C | 2 | 3 | **2** | 5 | 3 |

1. **A stays close to the day before**, so it is a level.
2. **B and C jump about**, so they are amounts.
3. **Every day, A is the day before plus B minus C.** On day 3 that is 130 + 9 − 2 = 137. It holds on every single day in the file, so it is not a coincidence.

Put the names back and it says: books on loan = yesterday + borrowed − returned. Stock works in exactly the same way, with arrivals and sales.

## Two questions answer most of the rest

1. **What comes next?** A forecast for any amount or level.
2. **How long will it take?** An estimate for anything with a start date and an end date.

Decisions follow from those two, so they work the same way in any business.

| Decision | In a supply chain | Somewhere else |
| --- | --- | --- |
| **When does it run out, or fill up?** | Stock | Hospital beds, water tanks |
| **How much spare should we hold?** | Safety stock | Spare beds, staff on call |
| **How much to add, and when?** | Order, make, ship | Extra shifts, refilling a tank |
| **Who gets it when there is not enough?** | Stores | Bike stations |
| **Ready in advance, or only when asked?** | Make to stock or make to order | Cooked meals |
| **What wait should we plan with?** | Lead time | Repair time, waiting list |

You set the goals and limits, such as how often it is fine to run out. The brains do the sums. So far these decisions have only been tested on the supply chain.

## They worked on businesses they had never seen

The brains were tried on made-up versions of eight businesses, with every file and column name hidden. Five of the eight were new to them when they were first tried, to see whether they were tied to a topic. That first try got 839 of 855 columns right and found 105 of the 110 connections, with 6 false ones on the farm.

What went wrong was fixed. On the farm, for example, warm weather seemed to push the harvest, but both simply follow the seasons, so the brains now take the season out first. Then all eight were made again with new numbers that nothing had been tried on. These are the results of that last round.

![The brains missed by less in all eight businesses](images/new-businesses.png)

*Average of 5 made-up versions of each business*

| Last round | Columns read correctly | Columns they were not sure of | Connections found | Connections they were not sure of | False connections |
| --- | --- | --- | --- | --- | --- |
| Shops | 165 of 165 | 0 | 20 of 20 | 0 | 0 |
| Clinic | 148 of 150 | 1 | 23 of 25 | 0 | 2 |
| Water supply | 152 of 155 | 3 | 20 of 20 | 0 | 0 |
| Help desk | 130 of 130 | 0 | 19 of 20 | 1 | 0 |
| Bike hire | 155 of 155 | 0 | 20 of 20 | 0 | 0 |
| Farm | 174 of 175 | 1 | 15 of 20 | 5 | 0 |
| Library | 198 of 200 | 2 | 25 of 25 | 0 | 0 |
| Gym | 195 of 195 | 0 | 25 of 25 | 0 | 0 |

This is part of what they worked out about the library, with the real names put back:

- Craft supplies follow from how many people come to each club.
- Booked places are a plan for who really comes, and planned hours are a plan for the hours worked.
- School holidays push visits and loans up.
- New books are best timed in two stages for each publisher: order to arrival, then arrival to shelf. In the last round that was 4.7 days off on average, against 6.9 for the publisher’s promised date.

### What else the tests showed

- **They know how good they are.** For all 280 forecasts together, the brains expected to miss by 10.4%. They really missed by 10.3%. A simple average missed by 16.1%.
- **The layout does not matter.** One file per year, months across the top, total rows, other date styles and dollar signs all gave the same answers.
- **A file can be missing.** With any one file taken away, 97% of the answers stayed exactly the same and no false connection appeared. Without the production file, for example, the brains forecast raw materials from sales instead. That took the average miss from 2.4% to 4.4%, and they said so in advance.
- **They notice what no file explains.** With the file about promotions, weather or holidays taken away, 291 of their 318 strongest surprises were still at the right time. By luck it would be 1 in 5.
- **They find groups by themselves.** With the list of product families taken away, the forecast was just as good: 11.7% both times. In ten made-up chains of shops they found the three families exactly in four and nearly in one more. In the other five they put two families together, and those two really did rise and fall together, never more than 5% apart.
- **Groups help a little.** Without any groups, the same forecast missed by 11.8%. So groups are more use for reading the page than for the forecast.
- **Methods stay put, for a small price.** Over a year of runs, a number changed method 0.5 times with the memory and 4 times without it. The average miss was 9.9% with it and 9.6% without. When only the last six months of the files were left, the memory won: 9.5% against 12.9%.
- **The memory corrects itself.** Of 119 wrong beliefs put in on purpose, 20 were left after three months and 11 after a year. In another test, 45 right beliefs stopped being true. After eight months 4 of them were still used. When everything went back to how it was, 36 of the 45 came back.
- **Short history is harder.** With six months instead of three years, the average miss was 14.0% instead of 10.3%, and 7 false connections appeared. For water, the farm and bike hire, the forecasts were then only about as good as a simple average.
- **Made-up data is tidier than real data.** Only your own files will show how well this holds up.

## When they are not sure, they ask

A wrong guess about one column can spoil everything after it. So the brains ask a plain question instead, using the words in your files. These three came up in the tests:

- “Does **people** in **visits** add up over time, or is it a reading at one moment?”
- “Is the **promised** date in **feed orders** a promise, or did it really happen then?”
- “**Ration** says which **feed** and **herd** belong together. What goes into what?”

You answer once and they remember it. You can also correct anything they worked out. In the last round, they were not sure of 7 of the 1,325 columns, and got 1 wrong without noticing. None of the 7 would have changed a forecast, so they did not ask. They did ask about 6 connections.

## The brains

There are eight roles in two swarms. Each is named after its job, not after a topic, and each has its own goal, so they see different problems in the same data.

| Brain | What it does | What it cares about |
| --- | --- | --- |
| **Reader** | Works out what each file and column is, and finds mistakes in the data | Nothing lost or counted twice |
| **Connector** | Finds how files and columns depend on each other | Links that really hold, not coincidences |
| **Decider** | Chooses what each piece of data is for, and how much work it gets | Effort where it pays |
| **Maker** | Makes one answer: a repair, a cause, a forecast or a plan | The goal it was given |
| **Challenger** | Tries to beat the current answer with another tool or another slice | Beating the current best |
| **Reviewer** | Tests both on days neither has seen | Fairness. It never makes answers of its own |
| **Storyteller** (story swarm) | Picks what a person should see first, in the words of your files | Plain words |
| **Story checker** (story swarm) | Works out every number in the story again from your files, with its own code | A story that is true and makes sense |

The first six are the analysis swarm. Many Makers and Challengers work at the same time, each on its own slice of the data.

![Mini brains share one board instead of talking to each other](images/shared-board.png)

*How the swarm fits together*

No brain needs to know about any other brain. That is what lets them start, stop, crash or run on a second PC without breaking anything.

### They all share one toolbox

A new method is a new tool, not a new brain. Each tool has a page in StatML Lab that shows how it works.

| Question | Tools they can pick from |
| --- | --- |
| **What is this?** | [Outliers](https://nichevo.github.io/statml-lab/#outliers), [missing data](https://nichevo.github.io/statml-lab/#missing-data), [change points](https://nichevo.github.io/statml-lab/#change-points), [decomposition](https://nichevo.github.io/statml-lab/#seasonal-decomposition) |
| **What goes with what?** | [Fuzzy matching](https://nichevo.github.io/statml-lab/#fuzzy-matching), [correlation traps](https://nichevo.github.io/statml-lab/#correlation-traps), [recipes](https://nichevo.github.io/statml-lab/#mrp-bom) |
| **Why did it change?** | [Diff-in-diff](https://nichevo.github.io/statml-lab/#diff-in-diff), [promo regression](https://nichevo.github.io/statml-lab/#promo-regression), [SHAP](https://nichevo.github.io/statml-lab/#shap) |
| **What comes next?** | [Smoothing](https://nichevo.github.io/statml-lab/#exponential-smoothing), [Theta](https://nichevo.github.io/statml-lab/#theta), [Croston](https://nichevo.github.io/statml-lab/#croston), [one model for many series](https://nichevo.github.io/statml-lab/#global-forecasting), [outside influences](https://nichevo.github.io/statml-lab/#dynamic-regression), [blends](https://nichevo.github.io/statml-lab/#ensemble-forecasts) |
| **How long will it take?** | [Survival analysis](https://nichevo.github.io/statml-lab/#survival-analysis), [queues](https://nichevo.github.io/statml-lab/#queues-littles-law) |
| **What is the best plan?** | [Reorder point](https://nichevo.github.io/statml-lab/#reorder-point), [sharing what is short](https://nichevo.github.io/statml-lab/#shortage-allocation), [linear programming](https://nichevo.github.io/statml-lab/#linear-programming), [integer programming](https://nichevo.github.io/statml-lab/#integer-programming), [genetic search](https://nichevo.github.io/statml-lab/#genetic-algorithm) |
| **What could go wrong?** | [Monte Carlo](https://nichevo.github.io/statml-lab/#monte-carlo-risk), [stress test](https://nichevo.github.io/statml-lab/#stress-test) |
| **Is it really better?** | [Backtesting](https://nichevo.github.io/statml-lab/#backtesting), [forecast value added](https://nichevo.github.io/statml-lab/#forecast-value-added), [multiple testing](https://nichevo.github.io/statml-lab/#multiple-testing) |

## Deciding what each piece of data is for

Not everything should be forecast. The Decider looks at each file, column and slice first, and chooses the kind of answer it deserves. A wrong choice here wastes more than a weak method later.

![The Decider asks five questions before any work starts](images/decider.png)

*How the Decider routes a piece of data*

### Each kind of answer is reviewed differently

| Answer | What comes out | How the Reviewer checks it | In the supply chain tests |
| --- | --- | --- | --- |
| **Explain** | Causes, with a size on each | Does it hold in both halves of the period? Is it bigger than ordinary differences? | Found all 10 stores with a lasting drop and no false ones. It sized the drop at 34% to 36%; the truth was 35% |
| **Forecast** | A number with a range | Days or weeks that neither side has seen | 33.7% error, against 49.9% for “same week last year” |
| **Optimise** | A plan, and what it gives up | Replay it against what really happened, and check every limit is kept | 37% less finished stock when a fifth of units can wait |
| **Keep it simple** | An average and a buffer | Is it still small? Look again when new files arrive | The slowest quarter of item and store pairs made only 2% of the units sold |

The explaining test was told which week to compare around. Finding that week by itself still has to be built.

### The 80/20 rule sets how much work each thing gets

A few things usually make up most of the total. In the supply chain test, the top 20% of item and store pairs made 71% of the units sold. The Decider uses this **Pareto rule** (the same idea as ABC classes) to share out work:

- **The top** gets every method, a full review and a story card of its own.
- **The middle** shares one model per group and is reviewed as a group.
- **The long tail** gets a plain average and a buffer, and is checked again when new files arrive.

## Disagreeing with the Decider

Any brain can object to a decision, but it has to bring evidence, and a third brain judges it.

1. **Decide.** The Decider posts its call, the reason, and how sure it is.
2. **Object.** Another brain posts a different call with a test result behind it. An opinion alone is not enough.
3. **Judge.** The Reviewer compares both on data neither side has used. It never makes answers of its own, so it has no side to take.
4. **Record.** The winner stands and the losing argument stays on the board. The same objection cannot come back without new data.
5. **Learn.** Every brain has a track record for each kind of data, including the Decider. Good judgement earns more computing time.
6. **Ask you.** If it is too close to call, or the two sides want different things, you get a split decision with both arguments.

When two goals clash, no test can settle it. [Supply chain example](supply-chain.md) has a worked example: less stock against shorter waits.

### Do objections make the numbers better?

Not in the first forecasting test, but the reviewing worked. Across 300 decisions between one model per family and a plain average, other brains objected 23 times and eight of them were right. The Reviewer upheld six of those eight and stopped 11 of the 15 wrong ones. The overall error stayed the same, because the Decider was already making good calls on tidy data.

## How they iterate, and when they stop

The swarm improves one question at a time, always against the best answer it already has.

1. **Start with a safe answer.** Everything gets a quick, sensible answer in the first minute, so there is always a complete picture to look at.
2. **Rank the open jobs.** Value of a job = what is at stake × doubt left ÷ expected computing time. What is at stake is the size of the amounts in your files, or money if you add it. The biggest number goes next.
3. **Challenge.** A Challenger tries a different tool or a different slice.
4. **Review on hidden days.** While the brains look for a method, each thing they add must make the score at least 2% better, or the simpler answer stays. Once a method has the job, a new one must do much more: at least 10% better, and closer on three of the four hidden days. That protection ends when a method misses by more than twice what it promised. Then it has to win the job again.
5. **Post and move on.** An accepted result can raise new jobs. A repaired store, for example, reopens every forecast that used it.
6. **Stop.** A question closes after two failed challenges in a row, when the likely gain is worth less than the computing time, or when the time you set runs out.

The final exam is the future itself. Every forecast is written down with the miss that the brains expect, and it is marked when the real numbers arrive. So you can see whether they know how good they are.

### How it grows over time

- **New rows.** Each new week marks the last forecasts and tests every belief again.
- **New files.** The Reader works out what a new file is and what it connects to, then reopens only the answers it could change.
- **The memory.** What they learned and which method has the job is written down, so the next run starts from there. [The plan](plan.md) shows how a belief is tested, set aside and taken back.
- **Your knowledge.** You can add a note such as “Store 5 closes in March”, and the brains treat it as a fact to plan around. You never have to.

## Telling the story

A finding only helps if someone understands it. Telling it is the job of a separate swarm, with a Storyteller that writes and a Story checker that tests every line. [The plan](plan.md) shows how they work together. This section is about how a finding can be shown. The Storyteller starts from the question a person would ask and picks the picture that answers it.

![Six ways to show a finding, chosen by the question](images/story-forms.png)

*Sketches of six story forms, not real data*

Other forms suit other questions:

| Question | Story form |
| --- | --- |
| What matters most? | Ranked bars, with the long tail folded into one bar |
| What if we did something else? | Two plans side by side, with sliders that move the headline figures |
| How did we get here? | A timeline of events, repairs and decisions |
| What is this one like? | Shown next to its closest look-alike |
| How often would this go wrong? | “3 of 10 futures run out”, drawn as ten small boxes |
| What should I do on Monday? | A short action list, each with its value and a deadline |

### Every story card has the same five parts

This example uses real output from the explaining test.

| Part | Example: Store 6 in the made-up data |
| --- | --- |
| **Headline** | Store 6 lost about a third of its sales in week 112 and has not recovered |
| **Evidence** | Down 36% on last year once the usual change in other stores is taken out |
| **How sure** | Very. The drop is 36% in both halves of the period, and ordinary stores differ by only about 4% |
| **Cause** | Not in the data. It says so instead of guessing, and asks you what changed nearby |
| **What to do** | Plan the store at its new level, and stop comparing it with last year |

### The same story at three depths

1. **Ten seconds.** One headline and one picture, with the most valuable stories first.
2. **One minute.** The five-part card, including any brain that disagreed.
3. **As deep as you like.** The numbers behind it, the method used with a link to its StatML Lab page, and a file to open in Excel.

## Speed on an ordinary PC

There is no need for a graphics card or a big server.

- **One made-up business:** about 10 files and 19,000 to 46,000 rows took 3 to 11 seconds to read, connect and answer the first time. After that it took 1 to 2 seconds, because of the memory. Writing the results and making a checked page took another 2 to 12 seconds. All of this was on one CPU core.
- **A full-size supply chain:** 20 stores by 1,000 items, with three years of weekly sales, took 71 seconds on 4 cores and about 7 GB of memory.

Jobs should be small, about 10 to 60 seconds each, so a crash loses little and a slow PC can still help. The brains choose how much data each job gets:

| What they see | Slice they pick |
| --- | --- |
| Short history, or something new | The whole group it belongs to |
| Lumpy, only now and then | All places together, or months instead of weeks |
| Steady and important | That one thing alone, with its full history |
| A sudden lasting change | Only the time since the change, plus similar things |
| Not enough memory | One group or one place at a time |
| A slow method | Only the slices with the most at stake |

## What to build first

Start with one PC and one folder of CSV files. Decisions come next, once the picture has earned your trust.

1. **Version 1: see clearly.** Point it at a folder and set a time limit. It shows what it thinks every column is and how the files connect, and asks only where it matters. Then it makes one page: what changed, what comes next, how long things take, and **what will run out or fill up, and when**. The memory and the story checker are part of it from the start.
2. **Version 2: decide.** You add goals and limits. It suggests how much spare to hold, how much to add and when, and how to share what is short. The five supply chain decisions are the first test.
3. **Version 3: several PCs.** One PC keeps the board and the others ask it for jobs over the home or office network. A full-size run already fits on one PC, so this comes last.

### How it would be built

- **Python** for the brains, with StatsForecast and LightGBM for the heavier forecasting.
- **DuckDB** to read folders of CSV files. It can [work with data larger than memory](https://duckdb.org/docs/1.4/guides/performance/how_to_tune_workloads) by using the disk.
- **SQLite** for the board on one PC. Its makers [advise against sharing the file over a network](https://www.sqlite.org/useovernet.html), which is why version 3 has one PC in charge.
- **A web page on your own PC** for the living picture. It is one file that needs no internet, and the test version already makes it.
- **Its own public repo for the code.** Your real data stays on your PC and is never uploaded.

### What could go wrong

| Risk | Guard |
| --- | --- |
| It misreads a column, and everything after it is wrong | It shows what it thinks each column is before it starts, and asks when it is not sure |
| Two things move together by coincidence | The season is taken out first, and the link must improve the forecast of days it has not seen |
| It remembers something that is no longer true | Every belief is tested on new rows, and is no longer used when it keeps failing. You can change or delete any line |
| With thousands of tries, something wins by luck | Hidden days for every review, a clear winning margin, and forecasts that are marked again when the real numbers arrive |
| A bad repair spreads through everything | Original data is never changed, and every repair is listed and can be undone |
| It runs all night for nothing | A time limit, and jobs ranked by value |
| The picture looks surer than it is | Every number shows its range and its review status |
| The story says something that the data does not | A separate checker works out every claim again from your files, and leaves out what does not hold up |
| It acts on a mistake | It only recommends. It never places an order or changes anything |

## What already exists

The forecasting engines are free and fast. The parts worth building are the reading of unknown files, the board, the reviewing, and the decisions on top.

| Existing work | What it offers | What it leaves for DataAgentSwarm |
| --- | --- | --- |
| [StatsForecast](https://pypi.org/project/statsforecast/1.7.5/) | Free library of fast classic forecasting methods, including ones for lumpy data | A tool for the Makers. It does not read, connect, review or decide |
| [Featuretools](https://featuretools.alteryx.com/en/v1.9.2/getting_started/using_entitysets.html) | Free library that joins many tables for machine learning | You have to tell it how the tables connect and which column holds the time |
| [Sherlock](https://arxiv.org/pdf/1905.10688.pdf) | Recognises 78 kinds of column from their values, after learning from about 687,000 examples | A fixed list of topics, such as city. It does not say what adds up, what is a reading or what connects |
| [TimeCopilot](https://arxiv.org/html/2509.00616v2) | Open-source forecasting agent that compares many models | Its agent needs a language model, and it stops at the forecast |
| [TimeSeriesScientist](https://arxiv.org/html/2510.01538v2) | Four agents: curator, planner, forecaster, reporter | Every agent relies on a language model |
| [Blackboard agents for data science](https://arxiv.org/abs/2510.01285v2) | Agents volunteer for jobs on a shared board. Reports 13% to 57% better end-to-end success than the best alternative | Supports the board idea, but its agents are language models |
