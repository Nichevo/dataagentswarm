# DataAgentSwarm design

DataAgentSwarm is a program that runs many small, single-purpose workers over your supply chain data. Each one wakes up, takes one job, uses one of the methods explained in StatML Lab, posts what it found, and shuts down. Other workers then challenge and check that result, so the overall picture gets better the longer it runs.

The brains are ordinary code, not language models. They are smart in three ways: they pick the right method for the data in front of them, they test each other's work, and they remember what worked.

![Mini brains share one board instead of talking to each other](images/shared-board.png)

*How the swarm fits together*

No brain needs to know about any other brain. That is what lets them start, stop, crash or run on a second PC without breaking anything.

## The decisions it should help you make

The swarm exists to answer five questions, and each answer changes the others.

![Five decisions along one chain, all driven by store sales](images/five-decisions.png)

*Where each decision sits in the chain*

| Decision | The sum it starts from | How often |
| --- | --- | --- |
| **1. How much raw material to order** | What the make plan will use over the supplier's lead time, plus safety stock, minus what is on hand and on order | Monthly, checked weekly |
| **2. How much to make** | What stores will sell, plus safety stock, minus all stock further down the chain, including in transit. Then limited by raw material and capacity | Weekly |
| **3. How much to ship** | The store's target, minus its stock on hand, minus what is already on its way. Shared fairly when there is not enough | Weekly |
| **4. How much safety stock to hold** | How much each item's sales and lead time really vary | Monthly |
| **5. What lead time to plan with** | The typical time deliveries really take, not the time quoted | Quarterly, or when it drifts |

The sums are simple. The brains earn their keep by getting the inputs right, spotting when two decisions fight, and testing each setting on past months before you use it.

### What tests on made-up data showed

Every comparison below is at about the same service, 98% of demand met from stock.

| Decision | Finding |
| --- | --- |
| **Make and buy** | Planning the whole chain from store sales needed 9% less stock than each site reacting to orders from the next. Swings in raw material orders were 40% smaller |
| **Ship** | Forgetting what was in transit more than doubled the stock |
| **Lead time** | A supplier quoted 14 days but averaged 19. Planning with the quote, and the same weeks of cover for every item, needed 22% more stock. Padding the lead time needed 7% more |
| **Safety stock** | Best was the textbook formula, using each item's own risk. A cleverer optimiser needed about 2% more stock, because it trusted the past too closely |
| **A better deal** | Making that supplier half as erratic cut stock on the shelf by 16%. Making it five days faster cut it by only 5%, but also took 26% out of transit |

## The data it reads

Each file answers something on its own, but the big answers only appear when the files are joined by item, place and week.

| File | What each row holds | What it unlocks |
| --- | --- | --- |
| **Sales** | Item, store, week, units | Demand, seasons, and what drives them |
| **Stock on hand** | Item, place, week, units | Real stockouts instead of guesses: zero sales with zero stock is not zero demand |
| **In transit** | Item, from, to, units, due date | What is already coming, so nothing is ordered twice |
| **Lead times** | Order date, promised date, arrival date | What to plan with, and which suppliers drift |
| **Production plan** | Item, week or month, planned units | What should arrive in the warehouse, and when |
| **Production actual** | Item, week, units made | How much of the plan usually gets made |
| **Raw materials** | Material, stock on hand, on order | Whether the plan can be made at all |

Four more files would help, if they exist: **recipes** (how much raw material goes into each item), **costs and margins**, **factory capacity**, and **promotions**. Recipes matter most, because without them raw materials cannot be tied to products.

The Librarian also checks that the files agree. Last week's stock, plus what arrived, minus what sold or shipped, should equal this week's stock. A gap means a missing record, a loss or a wrong unit.

### A worked example: every file looks fine alone

This is one product with made-up numbers. Stores want 100 a week. The warehouse has 180 on hand and 120 arriving in week 2. The production plan says 100 every week, and each batch takes two weeks to arrive.

| Warehouse stock at the end of week | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- | --- |
| Using the production plan | 80 | 100 | 100 | 100 | 100 | 100 |
| Using what the factory really makes, 90% of plan | 80 | 100 | 90 | 80 | 70 | 60 |
| Also using raw material: 420 kg left at 2 kg each | 80 | 100 | 90 | 80 | **10** | **0**, and 90 short |

The raw material makes only 210 units, so it runs out in week 3, while the plan still says 100 a week. The swarm sees the empty shelf in week 1, five weeks before it happens. If the supplier needs three weeks or less, an order placed now fixes it.

### Weeks and months together

The swarm keeps one set of numbers in weeks and builds the months from it, so the two always agree.

| Looking ahead | Works in | Decisions |
| --- | --- | --- |
| Next 13 weeks | Weeks | How much to ship and make, and which orders to chase |
| 4 to 18 months | Months | Raw materials with long lead times, capacity, and safety stock settings |

- **A monthly plan is never divided by four.** An average month has 4.3 weeks, so that would overstate every week by about 8%. Each item's own [weekly pattern](https://nichevo.github.io/statml-lab/#monthly-to-weekly) is used instead.
- **A week that crosses a month end is split** by the selling days on each side.
- **The Adder-up keeps them tied.** If the weeks and the monthly plan disagree, it shows the gap instead of hiding it.

## A worked example: one product in Store 5

This item comes from the made-up test data described under the speed test. It normally sells about 24 a week, then three weeks jump out.

| Week | 128 | 129 | 130 | 131 | 132 | 133 | 134 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Recorded sales | 25 | 24 | **204** | **456** | **276** | 11 | 28 |
| First repair: draw a line across the gap | 25 | 24 | 21 | 18 | 14 | 11 | 28 |
| Challenger's repair: divide by 12 | 25 | 24 | 17 | 38 | 23 | 11 | 28 |

1. **Explorer.** It sees that nearly every item in Store 5 jumped in the same three weeks and no other store did. It posts: "Store 5, weeks 130 to 132, looks like a recording problem, not demand."
2. **Maker.** It repairs the weeks by drawing a line from week 129 to week 133.
3. **Challenger.** It suggests that someone recorded units where the file expects cases of 12, and divides by 12 instead.
4. **Reviewer.** It looks for proof. All 180 readings in those weeks divide evenly by 12, against 4% of readings elsewhere. The challenger wins, and the real week 131 (38 units, not 18) is recovered.
5. **Maker again.** The forecast is refitted on the repaired history: 64, 61 and 60 for the next three weeks.
6. **Supply planner.** With a three-week lead time and a 95% service target, it adds 64 units of safety stock to the 185 forecast and posts "reorder at 249".

The test swarm ran steps 1, 2 and 5. Steps 3, 4 and 6 were worked out by hand from the same data to show what the full version would do.

## Deciding what each piece of data is for

Not everything should be forecast. A Decider brain looks at each table, column and slice first, and chooses the kind of answer it deserves. A wrong choice here wastes more than a weak method later.

![The Decider asks five questions before any work starts](images/decider.png)

*How the Decider routes a piece of data*

### Each kind of answer is reviewed differently

| Answer | What comes out | How the Reviewer checks it | What the tests showed |
| --- | --- | --- | --- |
| **Explain** | Causes, with a size on each | Does it hold in both halves of the period? Is it bigger than ordinary differences? | Found all 10 stores with a lasting drop and no false ones. It sized the drop at 34% to 36%; the truth was 35% |
| **Forecast** | A number with a range | Weeks that neither side has seen | 33.7% error, against 49.9% for "same week last year" |
| **Optimise** | A plan, and what it gives up | Replay it against what really happened, and check every limit is kept | 13% more profit from the same buying budget |
| **Keep it simple** | An average and a buffer | Is it still small? Look again when new files arrive | The slowest quarter of item and store pairs made only 1.8% of sales |

The explaining test was told which week to compare around. Finding that week is a job for the Profiler.

### The 80/20 rule sets how much effort each item gets

A few items usually make most of the money. In the test data, the top 20% of item and store pairs made 73% of sales value. The Decider uses this **Pareto rule** (the same idea as ABC classes) to share out work:

- **Top items** get every method, a full review, and a story card of their own.
- **Middle items** share one model per family and are reviewed as a group.
- **The long tail** gets a plain average and a buffer, and is checked again when new files arrive.

## Disagreeing with the Decider

Any brain can object to a decision, but it has to bring evidence, and a third brain judges it.

1. **Decide.** The Decider posts its call, the reason, and how sure it is.
2. **Object.** Another brain posts a different call with a test result behind it. An opinion alone is not enough.
3. **Judge.** The Reviewer compares both on data neither side has used. It never makes answers of its own, so it has no side to take.
4. **Record.** The winner stands and the losing argument stays on the board. The same objection cannot come back without new data.
5. **Learn.** Every brain has a track record for each kind of data, including the Decider. Good judgement earns more computing time.
6. **Ask you.** If it is too close to call, or the two sides want different things, you get a split decision with both arguments.

### A worked example: when goals clash

The test had 1,200 item and store pairs that needed four weeks of stock, and money for only 70% of it. The Optimiser wants profit. The Supply planner wants customers to find stock.

| Plan | Profit against equal shares | Pairs left with no stock |
| --- | --- | --- |
| Everyone gets 70% | baseline | 0 |
| Optimiser, trusting the forecast | +11.8% | 268 |
| Optimiser, allowing for forecast error | **+13.1%** | 190 |
| After the Supply planner objects: at least 40% for everyone | +10.5% | **0** |

No method can say which of the last two is right. The objection turns a hidden side effect into a clear choice: about 2% less profit, and no empty shelves. That is the kind of split decision you would see.

This is a **Pareto front**: a curve of the best you can do on one goal for each level of the other. Any plan below the curve is simply worse, so the brains only argue about where to sit on it.

![Giving everyone the first 30% costs little, the last 20% costs most of the gain](images/trade-off.png)

*Average of 5 made-up datasets, four weeks of buying with 70% of the money needed*

### Do objections make the numbers better?

Not in this first test, but the reviewing worked. Across 300 decisions between the family model and a plain average, other brains objected 23 times and eight of them were right. The Reviewer upheld six of those eight and stopped 11 of the 15 wrong ones. The overall error stayed the same, because the Decider was already making good calls on tidy data.

## The mini brains

Thirteen small brains cover the path from raw files to an order plan. Each has its own role and its own goal, so they see different problems in the same data. Each uses methods StatML Lab already explains, so any result can link to the page that shows how it works.

| Brain | Question it answers | What it cares about | Methods it can pick from |
| --- | --- | --- | --- |
| **Librarian** | What is in these files, how do they join, and what changed since last time? | Nothing lost or counted twice | [Fuzzy matching](https://nichevo.github.io/statml-lab/#fuzzy-matching), [cleaning recipes](https://nichevo.github.io/statml-lab/#cleaning-cookbook) |
| **Data doctor** | Which numbers are wrong, missing or hiding lost sales? | True history | [Outliers](https://nichevo.github.io/statml-lab/#outliers), [missing data](https://nichevo.github.io/statml-lab/#missing-data), [censored demand](https://nichevo.github.io/statml-lab/#censored-demand) |
| **Profiler** | What kind of item is this: steady, seasonal, lumpy, new, dying? | A fair description | [ABC/XYZ](https://nichevo.github.io/statml-lab/#abc-xyz), [decomposition](https://nichevo.github.io/statml-lab/#seasonal-decomposition), [change points](https://nichevo.github.io/statml-lab/#change-points) |
| **Decider** | What is this data for: explain, forecast, optimise, keep simple? | Effort where it pays | [Which method when](https://nichevo.github.io/statml-lab/#which-method), [value of information](https://nichevo.github.io/statml-lab/#value-of-information), its own track record |
| **Explainer** | Why did it change, and what moves demand? | Real causes, not coincidence | [Diff-in-diff](https://nichevo.github.io/statml-lab/#diff-in-diff), [promo regression](https://nichevo.github.io/statml-lab/#promo-regression), [market basket](https://nichevo.github.io/statml-lab/#market-basket) |
| **Forecaster** | What happens next for this slice? | Small errors | [Smoothing](https://nichevo.github.io/statml-lab/#exponential-smoothing), [Theta](https://nichevo.github.io/statml-lab/#theta), [Croston](https://nichevo.github.io/statml-lab/#croston), [one model for many items](https://nichevo.github.io/statml-lab/#global-forecasting) |
| **Optimiser** | What is the best plan within the limits? | Profit or cost | [Linear programming](https://nichevo.github.io/statml-lab/#linear-programming), [integer programming](https://nichevo.github.io/statml-lab/#integer-programming), [genetic search](https://nichevo.github.io/statml-lab/#genetic-algorithm), [routing](https://nichevo.github.io/statml-lab/#tsp), [network design](https://nichevo.github.io/statml-lab/#network-design) |
| **Supply planner** | How much to order, when, and where to hold it? | Customers find stock | [Reorder point](https://nichevo.github.io/statml-lab/#reorder-point), [lead-time error](https://nichevo.github.io/statml-lab/#lead-time-error), [MRP](https://nichevo.github.io/statml-lab/#mrp-bom), [network stock](https://nichevo.github.io/statml-lab/#supply-network) |
| **Risk checker** | What breaks the plan, and what would that cost? | Bad surprises | [Monte Carlo](https://nichevo.github.io/statml-lab/#monte-carlo-risk), [supplier disruption](https://nichevo.github.io/statml-lab/#supplier-disruption), [stress test](https://nichevo.github.io/statml-lab/#stress-test) |
| **Challenger** | Is there a better answer than the current one? | Beating the current best | Any of the above on another slice, [blends](https://nichevo.github.io/statml-lab/#ensemble-forecasts), [look-alike items](https://nichevo.github.io/statml-lab/#new-product) |
| **Reviewer** | Who is right, judged on evidence neither side has used? | Fairness. It never makes answers of its own | [Backtesting](https://nichevo.github.io/statml-lab/#backtesting), [forecast value added](https://nichevo.github.io/statml-lab/#forecast-value-added), [multiple testing](https://nichevo.github.io/statml-lab/#multiple-testing) |
| **Adder-up** | Do items, families, stores and the total agree, and how wide is the range? | One consistent set of numbers | [Reconciliation](https://nichevo.github.io/statml-lab/#reconciliation), [conformal ranges](https://nichevo.github.io/statml-lab/#conformal-prediction) |
| **Storyteller** | What should a person look at first, and why? | Plain words | [Explained forecast](https://nichevo.github.io/statml-lab/#explain-forecast), [SHAP](https://nichevo.github.io/statml-lab/#shap), sentence templates |

## How they iterate, and when they stop

The swarm improves one question at a time, always against the best answer it already has.

1. **Start with a safe answer.** Every item gets a quick, sensible forecast in the first minute, so there is always a complete picture to look at.
2. **Rank the open jobs.** Value of a job = money at stake × doubt left ÷ expected computing time. The biggest number goes next.
3. **Challenge.** A challenger tries a different method or a different slice.
4. **Review on unseen weeks.** The challenger must win by a clear margin on weeks that were not used to pick it. A tie keeps the current answer.
5. **Post and move on.** An accepted result can raise new jobs. A repaired store, for example, reopens every forecast that used it.
6. **Stop.** A question closes after two failed challenges in a row, when the likely gain is worth less than the computing time, or when the time you set runs out.

The final 13 weeks stay locked away as an exam that no brain can use. It tells you how good the finished picture really is.

### How it grows over time

- **New files.** The Librarian compares them with what it has and reopens only the affected slices.
- **Real sales.** Each new week of sales scores last week's forecasts, which is the fairest review there is.
- **A league table.** The board records which method won on which kind of item. Next time, the swarm tries likely winners first.
- **Your knowledge.** You can pin a note such as "Store 5 closes in March", and the brains treat it as a fact to plan around.

## Telling the story

A finding only helps if someone understands it. The Storyteller starts from the question a person would ask and picks the picture that answers it.

![Six ways to show a finding, chosen by the question](images/story-forms.png)

*Sketches of six story forms, not real data*

Other forms suit other questions:

| Question | Story form |
| --- | --- |
| What matters most? | Ranked bars in money, with the long tail folded into one bar |
| What if we did something else? | Two plans side by side, with sliders that move the headline figures |
| How did we get here? | A timeline of events, repairs and decisions |
| What is this item like? | The item next to its closest look-alike |
| How often would this go wrong? | "3 of 10 futures run out", drawn as ten small boxes |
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

## Speed and accuracy on an ordinary CPU

A small test swarm shows the idea runs comfortably on one PC. It used 4 CPU cores and no graphics card, on made-up weekly sales for 60 items in 20 stores over three years, with stockouts, a recording error, promotions and new items hidden inside.

- **It is fast.** All 11 statistical methods plus two machine learning set-ups, each tested four times, took 5.5 minutes for 1,200 series.
- **One slow method can eat everything.** AutoARIMA used 81% of the computing time, and the one-model-per-family forecast still beat it (35.6% error against 42.7%). Without it the work takes about a minute.
- **It survives a crash.** One of the four workers was killed mid-job. The others picked up its job and all 1,148 jobs finished.

![Doing the most valuable jobs first reaches the best forecast within a minute](images/job-order.png)

*Test swarm, average of 4 made-up datasets of 1,200 series each. Job costs were known in advance here; a real swarm would estimate them from past runs.*

A full-size run is practical too. 20 stores by 1,000 items, with three years of weekly sales, took 71 seconds on the same 4 cores and about 7 GB of memory. That covered repairing the data, five quick methods and one model per family, each tested on four periods.

### What helped the forecast, and what did not

Cleaning the data and choosing the right slice helped most. Letting every item pick its own favourite method did not.

| Approach (average of 5 datasets) | Error on the exam weeks |
| --- | --- |
| Same week last year, raw data | 49.9% |
| One model per product family, raw data | 36.6% |
| Every item picks its own best method, no review | 35.7% |
| **One model per product family, cleaned data** | **33.7%** |
| Best possible, given the randomness built in | 32.1% |

- **The Data doctor earned its place.** It found 802 of 808 hidden stockouts, and 92% of the weeks it flagged were real ones. In the store with the recording error, repair cut the error from 104% to 35%.
- **Picks without a review were overconfident.** They promised 32.7% error and gave 37.3% on the next unseen weeks. The one-model-per-family forecast held steady over the same weeks, so the weeks were not simply harder.
- **The Reviewer mostly said no.** It accepted 3 of 28 proposed exceptions to the best overall model. That avoided extra complexity but did not lower the error.

Made-up data flatters the one-model-per-family approach, because every item shares the same patterns. Real data should give challengers more room to win, and only a run on real files will show how much.

### Choosing how much data each brain gets

| What the swarm sees | Slice it picks |
| --- | --- |
| Short history or a new item | The whole family, across all stores |
| Lumpy, occasional sales | The item across all stores, or months instead of weeks |
| High value and steady | The single item and store, with full history |
| A sudden lasting change | Only the weeks since the change, plus similar stores |
| Not enough memory | One family or one store at a time |
| A slow method | Only the slices with the most money at stake |

Jobs should be small, about 10 to 60 seconds each, so a crash loses little and a slow PC can still help.

## What already exists

The forecasting engines are free and fast. The parts worth building are the board, the reviewing, and the supply chain planning on top.

| Existing work | What it offers | What it leaves for DataAgentSwarm |
| --- | --- | --- |
| [StatsForecast](https://pypi.org/project/statsforecast/1.7.5/) | Free library of fast classic forecasting methods, including ones for lumpy demand | Use it inside the Forecaster. It has no cleaning, reviewing or planning |
| [TimeCopilot](https://arxiv.org/html/2509.00616v2) | Open-source forecasting agent that compares many models | Its agent needs a language model, and it stops at the forecast |
| [TimeSeriesScientist](https://arxiv.org/html/2510.01538v2) | Four agents: curator, planner, forecaster, reporter | Every agent relies on a language model |
| [Blackboard agents for data science](https://arxiv.org/abs/2510.01285v2) | Agents volunteer for jobs on a shared board. Reports 13% to 57% better end-to-end success than the best alternative | Supports the board idea, but its agents are language models |

The [M5 competition](https://statmodeling.stat.columbia.edu/wp-content/uploads/2021/10/M5_accuracy_competition.pdf) on Walmart sales points the same way as the test above. Only 7.5% of teams beat the best simple benchmark, all of the top 50 methods learned across many items at once, and misleading test scores led many teams to submit the wrong model.

## What to build first

Start with one PC, a folder of CSV files, and the path from messy sales to explanations and forecasts you can trust. The order plan comes next, once those have earned it.

1. **Version 1: see clearly.** Librarian, Data doctor, Profiler, Decider, Explainer, Forecaster, Reviewer and Storyteller. Point it at a folder, set a time limit, and open a page of story cards: what changed, what comes next, what was repaired, and **what will run out and when**. The run-out list joins stock, in transit, production and raw materials, as in the worked example.
2. **Version 2: the five decisions.** Supply planner, Optimiser, Risk checker and Adder-up. It suggests what to buy, make and ship, how much safety stock to hold, and which lead times to plan with.
3. **Version 3: it keeps learning.** Challenger, league table, weekly file updates and your pinned notes.
4. **Version 4: several PCs.** One PC keeps the board and the others ask it for jobs over the home or office network. A full-size run already fits on one PC, so this comes last.

### How it would be built

- **Python** for the brains, with StatsForecast and LightGBM doing the forecasting.
- **DuckDB** to read folders of CSV files. It can [work with data larger than memory](https://duckdb.org/docs/1.4/guides/performance/how_to_tune_workloads) by using the disk.
- **SQLite** for the board on one PC. Its makers [advise against sharing the file over a network](https://www.sqlite.org/useovernet.html), which is why version 4 has one PC in charge.
- **A web page on your own PC** for the living picture. It could reuse the forecast explainer that already exists.
- **Its own public repo for the code.** Your real data stays on your PC and is never uploaded.

### What could go wrong

| Risk | Guard |
| --- | --- |
| With thousands of tries, something wins by luck | Unseen weeks for every review, a clear winning margin, and a locked exam |
| A bad repair spreads through everything | Original data is never changed, and every repair is listed and can be undone |
| It runs all night for nothing | A time limit, and jobs ranked by value |
| The picture looks surer than it is | Every number shows its range and its review status |
| It acts on a mistake | It recommends and never places an order |

### Open questions

- Is there a file of recipes that says how much raw material goes into each item?
- Do the lead time files hold real arrival dates, or only the quoted lead time?
- Are costs and margins available? Without them the swarm can aim for service, but not for profit.
- What share of demand should be met from stock? The tests used 98%.
