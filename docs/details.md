# DataAgentSwarm: details

Start with [the plan](plan.md), which is short. This page has the reasons, the longer lists and the full results.

DataAgentSwarm is a program that runs many small brains over whatever data files you give it. They are not told what a product, a store or a lead time is. They know a few basic kinds of data, and they work the rest out from the numbers. Supply chain is the first example and has its own page, [supply chain example](supply-chain.md). None of it is built in.

![Different words, same few shapes](images/same-shapes.png)

*What the brains see behind the words*

The brains are ordinary code, not language models. They are smart in three ways: they pick the right method for the data in front of them, they test each other’s work, and they remember what worked.

## What they recognise

Every useful column is one of six kinds. The brains tell them apart by looking at the values, never at the heading. Order numbers and free text are set aside.

| Kind | How they can tell | Examples |
| --- | --- | --- |
| **Date** | It reads as a date | Week, order date, arrival date |
| **Thing** | The same names or codes keep coming back | Item, store, supplier, ward |
| **Amount** | It adds up, and each day starts again from nothing | Units sold, units made, visits |
| **Level** | It is a reading at one moment. If it was high yesterday, it is still high today | Stock on hand, beds in use, water in a tank |
| **Known ahead** | It goes past today, which things that really happened never do | Production plan, promised date, next month’s promotions |
| **How far** | Its words nearly always tell whether the last date of the row is there. Nothing is split up by it, because it will say something else tomorrow | New, shipped, delivered, cancelled |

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
| Clinic | 148 of 150 | 1 | 24 of 25 | 0 | 1 |
| Water supply | 154 of 155 | 1 | 20 of 20 | 0 | 0 |
| Help desk | 130 of 130 | 0 | 19 of 20 | 1 | 0 |
| Bike hire | 155 of 155 | 0 | 20 of 20 | 0 | 0 |
| Farm | 170 of 175 | 5 | 15 of 20 | 5 | 0 |
| Library | 198 of 200 | 2 | 25 of 25 | 0 | 0 |
| Gym | 195 of 195 | 0 | 25 of 25 | 0 | 0 |

This is part of what they worked out about the library, with the real names put back:

- Craft supplies follow from how many people come to each club.
- Booked places are a plan for who really comes, and planned hours are a plan for the hours worked.
- School holidays push visits and loans up.
- New books are best timed in two stages for each publisher: order to arrival, then arrival to shelf. In the last round that was 4.7 days off on average, against 6.9 for the publisher’s promised date.

### What else the tests showed

- **They know how good they are.** For all 280 forecasts together, the brains expected to miss by 10.9%. They really missed by 9.9%. A simple average missed by 17.7%.
- **The layout does not matter.** The same shops were written in 68 ways, such as months across the top, a pivot table, a file for each year, orders in two files, a “-” for every zero, other date styles and Excel. On four new sets of shops all 68 were read right.
- **Dates can be written in nearly any way.** The same files were written with 100 kinds of dates, and all of them are read right. Nobody can tell what 05/01/2026 is by itself. But if one date in the column is 25/01/2026, the day comes first. If the column does not show it, the other columns of the file do, or else the other files. If nothing does, the day comes first, because most people write it like that. You can change that in the settings.
- **A small mistake stays small.** One date in 2027 between 15,600 lines of sales was enough for the first version to take all of them for a plan. Now 122 such mistakes, one at a time, change nothing but their own line. What is surely wrong is put right, and the page says so. What may be right, such as a very large number, counts as empty until you say that it is right.
- **Everyday use does not trip it up.** A name may have a comma or a dot in it, a copy of a file may still be in the folder, a file may be missing one week, and an answer may be a whole sentence. Fifteen such things were tried. Twelve of them went wrong before, most of them without a word on the page, and now none does.
- **Too much stock is not “more than twelve weeks of sales”.** That rule was right for 68% of its lines in four sets of made-up shops, and 38 of the wrong ones were things bought in before their season. The Excess finder asks what is still there after the weeks that the forecast covers, even if sales come out at the high end. 99% of its 110 lines were right, and it had 89 of the 96 things that had gone wrong. It tries its own list on earlier days first, and says nothing if that list was mostly wrong.
- **It marks its own work.** Every run keeps what it told you, and a later run puts that next to what came: the total, thing by thing, next to the simplest rule, whether the range held, and what became of the lists of what runs out and what is too much. On a made-up chain of shops with runs on five days, every such line agreed with sums from files that the swarm never got. It is not kind to itself: in one set of shops, 10 of the 15 things that it said would run out did, and 8 more ran out without a warning.
- **A file can be missing.** With any one file taken away, 96% of the answers stayed exactly the same and no false connection appeared.
- **They notice what no file explains.** With the file about promotions, weather or holidays taken away, 300 of their 332 strongest surprises were still at the right time. By luck it would be 1 in 5.
- **They find groups by themselves.** The list of product families was taken away in ten made-up chains of shops. They found the three families exactly in four, and nearly in three more. In the other three they put two families together, and those two really did rise and fall together, never more than 7% apart.
- **Methods stay put, for a small price.** Over a year of runs, a number changed method 0.5 times with the memory and 5 times without it. The average miss was 9.6% with it and 9.4% without. When only the last six months of the files were left, the memory won: 10.8% against 14.6%.
- **The memory corrects itself.** Of 118 wrong beliefs put in on purpose, 21 were left after three months and 9 after a year. In another test, 45 right beliefs stopped being true. After seven months 4 of them were still used. When everything went back to how it was, 36 of the 45 came back.
- **Empty shelves are not lost customers.** A week in which the shelf was empty says little about what people wanted. With 9% of the shelves empty, the brains missed by 16.4% when they took that into account, and by 19.1% when they did not.
- **Short history is harder.** With six months instead of three years, the average miss was 13.9% instead of 9.9%, and a simple average missed by 17.8%. Two false connections appeared.
- **Made-up data is tidier than real data.** How the brains do on real sales is in [competitions and lessons](competitions.md).

## When they are not sure, they ask

A wrong guess about one column can spoil everything after it. So the brains ask a plain question instead, using the words in your files. These three came up in the tests:

- “Does **people** in **visits** add up over time, or is it a reading at one moment?”
- “Is the **promised** date in **feed orders** a promise, or did it really happen then?”
- “**Ration** says which **feed** and **herd** belong together. What goes into what?”

Nothing waits for your answer, and the run goes on. You answer once and they remember it. You can also correct anything they worked out. In the last round, they were not sure of 9 of the 1,325 columns, and got 1 wrong without noticing. They asked about 5 of the 9. The other 4 would not have changed a forecast, so they did not ask. They also asked about 6 connections.

## The brains

Version 1 has 38 agents in two swarms. Each has one job and is named after it, not after a topic. Each also has its own goal, so they see different problems in the same data. An agent is not a program that is always there. It exists for as long as there is work for it.

| Agent | What it does | What it cares about |
| --- | --- | --- |
| **Opener** | Opens whatever is in the folder, also with other separators or a title above the table | No file stops the run |
| **Date reader** | Writes every date in one way, and finds out from all files together if 05/01/2026 is in January or in May | A day is never taken for a month, and a few odd dates do not spoil the others |
| **Arranger** | Turns every file into a plain table: a column for each week, two heading lines, stock below sales, or the heads and the lines of orders in two files | The same numbers, whatever they looked like |
| **Reader** | Works out what each column is | Nothing lost or counted twice |
| **Guard** | Puts each new file next to the last good one, before the others use it | No bad file gets in |
| **List checker** | Finds mistakes in lists, such as a case size that is ten times too large | One wrong line does not spoil the rest |
| **Linker** | Finds which codes in different files are the same thing, also if they are written differently | No link lost, and no false one |
| **Join checker** | Lists the rows that still match nothing in the other files | No row drops out unseen |
| **Measurer** | Turns pieces into m³, kilos and containers, and works out sizes that are missing or cannot be right | The right unit, and what really fits |
| **Counter** | Adds up and counts, for everything and for each group: now, a year ago and five years ago. Also what is still open, and what is late | Exactly right, or no number at all |
| **Connector** | Finds what moves with what, between files and columns | Links that really hold, not coincidences |
| **Forecaster** | Makes one forecast with one method. It has a quick setting for a part of the things, and a detailed one for all of them | Being close, without always being too high or too low |
| **Timer** | Works out how long things take | When it really comes, not when it was promised |
| **Successor** | Finds which new item took over from which old one, and how new items usually get going | The history goes on, and nothing is expected of what is gone |
| **Judge** | Tests the methods on days that none of them has seen, and says which one gets the job | Fairness. It never makes a forecast of its own |
| **Memory** | Keeps what was learned, with a score for each line | Nothing has to be found out twice |
| **Examiner** | Tests each line of the memory again on the new data | Only what is still true counts |
| **Tracker** | Compares with last week and last month | What is new, and told only once |
| **Scorekeeper** | Keeps what each run told you, and puts it next to what really came | Its own mistakes are on the page too |
| **Slicer** | Cuts the results by family, store, country and so on | The group that something is really about |
| **Prober** | Makes the same forecast again with other plans, such as no promotions | What a person can still decide |
| **Storyteller** (story swarm) | Picks what a person should see first, in the words of your files | Plain words |
| **Story checker** (story swarm) | Works out every number in the story again from your files, with its own code | A story that is true and makes sense |
| **Dashboard maker** (story swarm) | Packs every number, week by week and thing by thing, so that the page can add up any part of it that you pick | The same total, whichever way it is cut |
| **Dashboard checker** (story swarm) | Opens what the page will show, and does the same sums again from your files | What a person will see, not how anybody got to it |

All but the last four of these are the analysis swarm. Many Forecasters can work at the same time, each on its own slice of the data. A small Runner, which is not an agent, starts them all in a fixed order.

The other thirteen only work if there is something for them to do. Two of them listen to your directions, and the other eleven draw and plan a supply chain, or look at stock, if your files hold that:

| Agent | What it does | What it cares about |
| --- | --- | --- |
| **Listener** | Works out what each line of your directions means, and which part of the data it is about | You can see how it understood you |
| **Adjuster** | Changes a forecast where you want something different, and says what came of it | A total is really kept, and nothing changes that nobody asked for |
| **Mapper** | Finds who makes what, who sends what to whom, and by which ways | Everything adds up |
| **Map checker** | Follows the stock week by week in every place, with its own sums | What the Mapper would rather not hear |
| Rule learner | Works out from the plan of your planning system how that system thinks, and writes the plan again to check it | The rules explain the plan to the last piece, or it says that they do not |
| **Shipper** | Says when everything on its way should arrive: early, likely and late | A ship and a plane have nothing in common |
| **Planner** | Works back from what customers should want to what has to be made, sent and bought, in 60 futures | How sure it is |
| **Rehearser** | Makes the same plan for a day half a year ago, and looks at what was really ordered after it | Not being fooled: all that came later is hidden |
| **Stock watcher** | Says what runs out, where and in which week | One list that every page agrees with |
| **Excess finder** | Says what is still there after the weeks that the forecast covers, even if sales are at the high end, and what does not sell at all | Not one line about something that is only bought in early |
| **Splitter** | Looks for a cheaper split of the work between plants, and says what customers would miss | What a change does to customers |
| Comparer | Says which lines your own planning system would have made different, if it had known what is in your files | Not one line that would come out about the same |
| **Adviser** | Says what to do first, in a few lines with the reason behind each | What cannot wait, and not saying more than it knows |

The tests used some other roles, and a few of them still turn up on these pages. This is what becomes of them:

| Role in the tests | What becomes of it |
| --- | --- |
| **Scout, Maker and Challenger** | All three tried methods. Together they are the Forecaster |
| **Reviewer** | The part that marks the methods is the Judge. The part that tries to knock down advice comes back in version 2 |
| **Planner** | It made a work list for each run. Version 1 has a fixed order and a time limit instead. It comes back as the Controller when there is more to do than there is time for. The Planner of version 1 is another one: it plans what to make, send and buy |
| **Decider** | It chose what each piece of data is for. In version 1 a few fixed rules do that |
| **Recommender** | It turns what was found into advice. The Adviser of version 1 is a first form of it, and the rest comes with version 2 |

![The agents share one folder instead of talking to each other](images/shared-board.png)

*How the swarm fits together*

No brain needs to know about any other brain. That is what lets them start, stop, crash or run on a second PC without breaking anything.

### The methods they can pick from

A new method does not need a new agent. Each method has a page in StatML Lab that shows how it works.

| Question | Methods |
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

Not everything should be forecast. The Decider looks at each file, column and slice first, and chooses the kind of answer it deserves. A wrong choice here wastes more than a weak method later. In version 1 these questions are fixed rules, and in version 2 the Decider becomes an agent of its own.

![The Decider asks five questions before any work starts](images/decider.png)

*How the Decider routes a piece of data*

### Each kind of answer is reviewed differently

| Answer | What comes out | How it is checked | In the supply chain tests |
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

That was the plan for the first test. The brains have become fast enough since then to test the methods for every number. So in version 1 the rule only decides what you read first.

## Disagreeing with the Decider

Any brain can object to a decision, but it has to bring evidence, and a third brain judges it. In version 1 the only thing to disagree about is which method is best, and the Judge settles that. The rest comes with the Decider, in version 2.

1. **Decide.** The Decider posts its call, the reason, and how sure it is.
2. **Object.** Another brain posts a different call with a test result behind it. An opinion alone is not enough.
3. **Judge.** The Judge compares both on data neither side has used. It never makes answers of its own, so it has no side to take.
4. **Record.** The winner stands and the losing argument is kept. The same objection cannot come back without new data.
5. **Learn.** Every brain has a track record for each kind of data, including the Decider. Good judgement earns more computing time.
6. **Ask you.** If it is too close to call, or the two sides want different things, you get a split decision with both arguments.

When two goals clash, no test can settle it. The [supply chain example](supply-chain.md) has a worked example: less stock against shorter waits.

### Do objections make the numbers better?

Not in the first forecasting test, but the reviewing worked. Across 300 decisions between one model per family and a plain average, other brains objected 23 times and eight of them were right. The Reviewer, now the Judge, upheld six of those eight and stopped 11 of the 15 wrong ones. The overall error stayed the same, because the Decider was already making good calls on tidy data.

## How they iterate, and when they stop

The swarm improves one question at a time, always against the best answer it already has.

1. **Start with a safe answer.** Everything gets a quick, sensible answer in the first minute, so there is always a complete picture to look at.
2. **Rank the open jobs.** Value of a job = what is at stake × doubt left ÷ expected computing time. What is at stake is the size of the amounts in your files, or money if you add it. The biggest number goes next. In version 1 there is mostly time for everything, so a fixed order will do.
3. **Challenge.** Another method is tried, or another slice.
4. **Review on hidden days.** While the brains look for a method, each thing they add must make the score at least 2% better, or the simpler answer stays. Once a method has the job, a new one must do much more: at least 10% better, and closer on three of the four hidden days. That protection ends when a method misses by more than twice what it promised. Then it has to win the job again.
5. **Post and move on.** An accepted result can raise new jobs. A repaired store, for example, reopens every forecast that used it.
6. **Stop.** A question closes after two failed challenges in a row, when the likely gain is worth less than the computing time, or when the time you set runs out.

The final exam is the future itself. Every forecast is written down with the miss that the brains expect, and it is marked when the real numbers arrive. So you can see whether they know how good they are.

### How it grows over time

- **New rows.** Each new week marks the last forecasts and tests every belief again.
- **New files and new columns.** The brains work out what they are and what they belong to. Then everything that was concluded without them is looked at again.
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

- **A small company:** 10 stores by 200 items, with three years of sales, stock and deliveries, take 11 seconds the first time and 6 seconds after that.
- **A full-size one:** 20 stores by 1,000 items take about a minute, with 3 brains at the same time and 3.5 GB of memory for all of them together.

Both were measured on a PC with 4 cores. [The plan](plan.md) has the rest: what each brain and method needs, and what a larger PC would bring.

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

Start with one PC and one folder of CSV and Excel files. Decisions come next, once the picture has earned your trust.

1. **Version 1: see clearly.** Point it at a folder and set a time limit. It shows what it thinks every column is and how the files connect, and asks only where it matters. Then it makes one page: what changed, what comes next, how long things take, and **what will run out or fill up, and when**. The memory and the story checker are part of it from the start.
2. **Version 2: decide.** You add goals and limits. It suggests how much spare to hold, how much to add and when, and how to share what is short. The five supply chain decisions are the first test.
3. **Version 3: several PCs.** One PC keeps the shared folder and the others ask it for jobs over the home or office network. A full-size run already fits on one PC, so this comes last.

### How it would be built

- **Python** for the agents, with LightGBM and a small ready-made model for the heavier forecasting. The simpler methods are a few lines of our own code each. Only numpy and pandas are really needed, and there is a way around every other library.
- **Plain tables in one folder**, instead of a database. That is enough for 20 stores by 1,000 items, and you can open every one of them. If your files ever get too big for that, DuckDB can [work with data larger than memory](https://duckdb.org/docs/1.4/guides/performance/how_to_tune_workloads) by using the disk.
- **Small shared tools** that decide nothing, such as reading a table or working out a score. [The plan](plan.md) says how a mistake in one of them can’t take everything down.
- **conda** to set it up, with two commands. On Windows that takes 102 MB. It was tried on Linux. For Windows and the Mac, we checked that all parts are there and fit together.
- **A web page on your own PC** for the living picture. It is one file that needs no internet, and the test version already makes it.
- **Its own public repo for the code.** Your real data stays on your PC and is never uploaded. The code is built and tested with made-up and public files only, and nobody has to see yours.

### What could go wrong

| Risk | Guard |
| --- | --- |
| It misreads a column, and everything after it is wrong | It shows what it thinks each column is before it starts, and asks when it is not sure |
| Two files write the same codes in different ways, and the link between them is lost | The Linker looks for the way to translate them, and the Join checker lists what still matches nothing |
| A file is broken, or in a form that nobody thought of | It is put aside with a question. The run goes on with the file of last time, or without it |
| Two things move together by coincidence | The season is taken out first, and the link must improve the forecast of days it has not seen |
| It remembers something that is no longer true | Every belief is tested on new rows, and is no longer used when it keeps failing. You can change or delete any line |
| With thousands of tries, something wins by luck | Hidden days for every review, a clear winning margin, and forecasts that are marked again when the real numbers arrive |
| A bad repair spreads through everything | Original data is never changed, and every repair is listed and can be undone |
| It runs all night for nothing | A time limit, and jobs ranked by value |
| The picture looks surer than it is | Every number shows its range and its review status |
| There is a mistake in code that many agents share | Only simple tools are shared, and after each change they first have to get a small made-up business right |
| The story says something that the data does not | A separate checker works out every claim again from your files, and leaves out what does not hold up |
| It acts on a mistake | It only recommends. It never places an order or changes anything |

## What already exists

The forecasting engines are free and fast. The parts worth building are the reading and linking of unknown files, the memory, the reviewing, and the decisions on top.

| Existing work | What it offers | What it leaves for DataAgentSwarm |
| --- | --- | --- |
| [StatsForecast](https://pypi.org/project/statsforecast/1.7.5/) | Free library of fast classic forecasting methods, including ones for lumpy data | A tool for the Forecaster. It does not read, connect, review or decide |
| [Featuretools](https://featuretools.alteryx.com/en/v1.9.2/getting_started/using_entitysets.html) | Free library that joins many tables for machine learning | You have to tell it how the tables connect and which column holds the time |
| [Sherlock](https://arxiv.org/pdf/1905.10688.pdf) | Recognises 78 kinds of column from their values, after learning from about 687,000 examples | A fixed list of topics, such as city. It does not say what adds up, what is a reading or what connects |
| [TimeCopilot](https://arxiv.org/html/2509.00616v2) | Open-source forecasting agent that compares many models | Its agent needs a language model, and it stops at the forecast |
| [TimeSeriesScientist](https://arxiv.org/html/2510.01538v2) | Four agents: curator, planner, forecaster, reporter | Every agent relies on a language model |
| [Blackboard agents for data science](https://arxiv.org/abs/2510.01285v2) | Agents volunteer for jobs on a shared board. Reports 13% to 57% better end-to-end success than the best alternative | Supports the board idea, but its agents are language models |
