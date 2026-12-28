# Supply chain example

This is what the brains turn into when the files come from a supply chain. None of it is built in: they find these things in the files, and any file can be missing.

| In the files | What the brains see |
| --- | --- |
| Sales, units made, raw material used | **Amounts** |
| Stock on hand at each place | A **level**: last week, plus what arrived, minus what sold |
| Stock in transit | Orders with a start date and no arrival date yet |
| Lead time | **How long it takes**, in two stages: order to shipping, then shipping to arrival |
| Production plan, promotions, target dates | **Known ahead** |
| Raw materials | **Goes into** finished goods, through a list of which item uses what |
| Families, suppliers, regions | Groups that share a pattern |

## The five decisions

People who run a supply chain want help with five things, and each answer changes the others. Version 1 works out how much to buy, make and ship, each as a range. Weighing them against your goals and limits comes with version 2, and so do safety stock and the lead time to plan with.

![Five decisions along one chain, all driven by store sales](images/five-decisions.png)

*Where each decision sits in the chain*

| Decision | The sum it starts from | How often |
| --- | --- | --- |
| **1. How much raw material to order** | What the make plan will use over the supplier’s lead time, plus safety stock, minus what is on hand and on order | Monthly, checked weekly |
| **2. How much to make** | For items made to stock: what stores will sell, plus safety stock, minus all stock further down the chain, including in transit. For items made to order: what has been ordered. Both are then limited by raw material and capacity | Weekly |
| **3. How much to ship** | The store’s target, minus its stock on hand, minus what is already on its way. When there is not enough, every store gets the same share of its need | Weekly |
| **4. How much safety stock to hold** | How much each item’s sales and lead time really vary | Monthly |
| **5. What lead time to plan with** | The typical time deliveries really take, not the target | Quarterly, or when it drifts |

The sums are simple. The brains earn their keep by getting the inputs right, spotting when two decisions fight, and testing each setting on past months before you use it.

Six more decisions come on top: slow and excess stock, moving stock between stores, shelf life, items that affect each other, full loads, and returns. [The plan](plan.md) has them under “Better decisions, in version 2”.

### What tests on made-up data showed

Stock is compared at the same service: 98% of units met from stock. None of these tests uses a cost or a price.

| Decision | Finding |
| --- | --- |
| **Raw material** | Forecasting it from finished goods cut the error from 10.6% to 7.3%, and safety stock by about a third. It did not need the full recipe file |
| **Make and buy** | Planning the whole chain from store sales needed 9% less stock than each site reacting to orders from the next. Swings in raw material orders were 40% smaller |
| **Make to order** | Making the lumpiest fifth of units to order cut finished stock by 37% |
| **Ship** | Forgetting what was in transit more than doubled the stock. When stock was short, giving every store the same share of its need sold as much as an optimiser did |
| **Lead time** | A supplier quoted 14 days but averaged 19. Planning with the quote, and the same weeks of cover for every item, needed 21% more stock. Padding the lead time needed 6% more |
| **Safety stock** | Best was the textbook formula, using each item’s own risk. A cleverer optimiser needed about 2% more stock, because it trusted the past too closely |
| **A better deal** | Making that supplier half as erratic cut stock on the shelf by 17%. Making it five days faster cut it by only 5%, but also took 26% out of transit |

## Your DRP system

A DRP system takes a sales forecast and the stock you have, and works out what to send to each store, and when. The brains learn how yours does that from the files it writes. Nobody has to explain the settings to them.

![A sales forecast becomes shipments and stock levels](images/drp.png)

*How a DRP system works. Its settings are what the brains look for in your files*

Such systems are put together from the same building blocks. The brains try them on the numbers, and keep the simplest set that writes your plan again:

| Building block | What they try |
| --- | --- |
| **The line that stock may not fall under** | A number of pieces, so many weeks of the coming forecast, or so many average weeks. It can differ by item, family or store, and it can come from another file. It can also be the higher of two |
| **How far to fill up** | Back to the line, or up to a maximum |
| **The size of a shipment** | Exactly what is needed, whole cases, or at least a smallest amount |
| **The trip** | How many weeks it takes to each store, how often a truck goes, and which weeks can no longer change |
| **What goes out** | The forecast, or the orders in hand where those are higher |
| **The warehouse** | It needs what all the stores are sent |

They also tell you how much of your plan they can write again. If that is not nearly all of it, your system does something that they do not know yet.

**Version 1 does this now.** Its page “Next to your own plan” shows only the lines where your own system would have planned something else, if it had known what is in your files: a forecast that leans to one side, or deliveries that take longer than the plan says. In 20 made-up companies that it had not seen before, 87% of those lines were closer to what the system would have planned with the right input.

### What will really happen

The plan says how things should go. So the brains do the same sums a second time, with the way things usually go: trucks that come late, a forecast that is always too high or too low, and a warehouse that cannot always send everything.

![The plan counts on stock that will not be there](images/plan-and-reality.png)

*A made-up company, from a test run. The brains did not get to see what happened after today*

Your files may already hold a forecast. The brains score it like any other. In the test, the forecasts in the files were 21% off. With their usual lean taken out they were 13% off, which was better than the brains’ own forecast at 15%. So that is the one they used.

### What the answer depends on

Nobody knows the forecast, the trips and the shortages for sure. So the brains change them one at a time, play the past again, and show you which ones matter.

![Empty shelves depend most on the forecast, and least on how often trucks go](images/what-matters.png)

*The same made-up company. Each bar is the past played again with one thing changed*

The best safety stock is found in the same way. The brains try many settings, and three ways to divide the stock over the items. The best way goes by how far off each forecast usually is, and by how late the trucks are.

![Less than half the stock of today could still serve 98%](images/less-stock.png)

*The same company. The dots were set on the first part of the past, and this is how they did on the last part*

Two warnings go with that answer. It lands a little low: stock that was set for 98% really served 97.7% to 98.0%. And it needs a warehouse that has enough. With the soap shortage included, 1.2 weeks of stock served 92% here, and the 3.1 weeks of today served 95%.

If your files already hold safety stocks, the brains put them next to the best ones, and you see what each of them would give. They also show what your DRP plan would look like with another forecast or other lead times. [The plan](plan.md) has the numbers, under “Your DRP plan with other choices”.

### What the test showed

There were 20 made-up companies with five kinds of DRP systems, and the brains had not seen any of them before. Afterwards each company was run again with the change made for real, so every answer could be checked.

| Question | How the brains did |
| --- | --- |
| **What are the rules?** | On weeks that they had not learned from, they planned the same shipments every time for four of the systems, and 98% of the time for the fifth |
| **Can they play the past again?** | Shelves were empty 3.2% of the time, as they really were. The weeks of stock were right to within 1% |
| **What if there is half the safety stock?** | They said 1.9 points less served and 1.1 weeks less stock. Both were right |
| **What if the forecast is 10% lower?** | They said 0.7 points less served. It was 1.1. This was their largest miss |
| **Where will stock be in 8 weeks?** | They were 18% off for each item in each store. The plan was 32% off |
| **What safety stock serves 98%?** | One that needs 32% to 66% less stock than turning down the settings of today |
| **Why were shelves empty?** | They found all 20 shortages, all 32 stores with late trucks, and all 40 families with a forecast that leans. They named nothing that was not there |

These companies are made up, and they work in ways that the brains know. A real one will have habits that nobody thought of, so its own files are the real test.

The example in [experiments/drp](../experiments/drp) shows what the brains would tell you about one of these companies.

## Make to stock or make to order

Some items should sit ready on the shelf. Others are better made only when an order comes in. The brains can suggest which is which for every item, because the signs are in the data.

| Sign in the data | Make to stock | Make to order |
| --- | --- | --- |
| **Sales** | Steady, most weeks | Lumpy, now and then |
| **The wait** | Customers want it now | They can wait longer than it takes to make |
| **Smallest batch** | Sells through quickly | Close to the size of one order |
| **Busy season** | Can be made ahead | Cannot be made ahead |

![Making the lumpiest fifth to order cuts finished stock by 37%](images/stock-against-waiting.png)

*Average of 5 made-up factories with 1,000 items each*

- **Choose lumpy items, not big ones.** The lumpiest 709 of the 1,000 items made up only 20% of units, but moving them cut finished stock by 37%. Moving the same share from the biggest sellers cut it by 6%.
- **Keep some items to make ahead.** With everything made to order, only 70% of orders were on time, because the factory could not get ahead of its busy season.
- **Small batches matter.** When the smallest batch was seven weeks of a typical item’s sales, the saving fell from 37% to 17%.

Making to order moves the risk back to raw materials, which must be there when the order arrives. That is a good trade, because raw materials are easier to forecast: about 7% error in the test below, against 12% for the items made from them.

## What each file adds

Each file answers something on its own, but the big answers only appear when the files are joined by item, place and week.

| File | What each row holds | What it unlocks |
| --- | --- | --- |
| **Sales** | Item, store, week, units | Demand, seasons, and what drives them |
| **Stock on hand** | Item, place, week, units | Real stockouts instead of guesses: zero sales with zero stock is not zero demand |
| **In transit** | Item, from, to, units, due date | What is already coming, so nothing is ordered twice |
| **Lead times** | Order date, target, shipping date, arrival date | What to plan with, which half is late, and when late goods will arrive |
| **Production plan** | Item, week or month, planned units | What should arrive in the warehouse, and when |
| **Production actual** | Item, week, units made | How much of the plan usually gets made |
| **Raw materials** | Material, week, stock on hand, deliveries, on order | What was really used each week, and whether the plan can be made at all |

Four more files would help, if they exist: a **list of which items use which raw material**, **factory capacity** and smallest batches, **promotions**, and **costs and margins**. The list matters most, because without it raw materials cannot be tied to products. Costs are optional.

The Connector also checks that the files agree. Last week’s stock, plus what arrived, minus what sold or shipped, should equal this week’s stock. A gap means a missing record, a loss or a wrong unit.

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

- **A monthly plan is never divided by four.** An average month has 4.3 weeks, so that would overstate every week by about 8%. Each item’s own [weekly pattern](https://nichevo.github.io/statml-lab/#monthly-to-weekly) is used instead.
- **A week that crosses a month end is split** by the selling days on each side.
- **The two are kept tied.** If the weeks and the monthly plan disagree, the swarm shows the gap instead of hiding it.

## Raw materials from finished goods

The swarm forecasts a raw material from the make plan: what will be made, times what each unit uses. That needs recipes, but far less of them than you might expect.

![A list plus quantities for new items works as well as the full recipe file](images/recipe-effort.png)

*Average of 5 made-up factories. Safety stock is what covers 98% of cases over 12 weeks*

- **Start with a list of two columns: item and raw material.** The swarm works out the quantities by comparing what was made with what was used.
- **Add quantities for new items only.** They have no history to learn from. In the test that was about 590 quantities instead of 7,600.
- **Never use a recipe file uncorrected.** Missing lines, old quantities and unlisted losses made it worse than no recipe at all. Comparing what it expected with what was really used fixed almost all of that.

### Which raw materials need it

It matters most for raw materials whose items are changing, so the brains check that first.

| Share of its use from items starting or ending | Raw materials | Error from its own past use | Error with the list, plus quantities for new items |
| --- | --- | --- | --- |
| Under 2% | 40% | 9.3% | 7.7% |
| 2% to 10% | 39% | 9.1% | 6.5% |
| 10% or more | 21% | **16.1%** | **7.7%** |

In a second test no item ever started or ended. Both ways then had about 6% error, so recipes added almost nothing.

### A worked example: one raw material, three items

| Each week | Units made | Kilos in each | Kilos used |
| --- | --- | --- | --- |
| Item A | 1,000 | 0.20 | 200 |
| Item B | 600 | 0.10 | 60 |
| What the recipe expected last quarter |  |  | 260 |
| What was really used |  |  | 286, so correct by × 1.10 |
| Item C, launching next week | 400 | 0.25 | 100 |
| **Forecast: (260 + 100) × 1.10** |  |  | **396** |

Past use alone says 286 kilos a week. With a six-week lead time, that order would be 660 kilos short, which is about 12 days of production.

## Room, containers and backlog

Pieces do not say how much room something takes, and a plan does not say what will really be made. These sums put both right, for the next eight weeks:

|  | The sum | What is learned from your files |
| --- | --- | --- |
| **Containers (TEU)** | Plan × share made × size ÷ what goes into a container | The share made, missing sizes, how full containers really are |
| **Backlog** | Open orders + new orders − plan × share made | How many new orders usually come in |
| **m³ in stock** | Stock + what arrives − what is sold | How long the trip really takes |

- **Room or weight?** A 20-foot container has [about 33 m³ and may carry about 28 tonnes](https://www.dhl.com/au-en/home/global-forwarding/freight-forwarding-education-center/cargo-container-sizes-and-types.html). In practice [about 80% of the room](https://hz-containers.com/en/technical-information/what-is-the-actual-usable-volume-in-a-shipping-container) can be used, and heavy goods reach the weight limit first. The brains see which of the two fills your containers.
- **If the plan is not made,** three things move at the same time: fewer containers come, the backlog grows, and later on there is less stock.
- **What helps most** is a list with the sizes of the items, the number of containers per week, and a plan with what was really made next to it. If there are no sizes, the brains still count pieces.

[The plan](plan.md) shows an example, and how far off these sums were in a test.

## Lead times: target, shipping and arrival

The target is a promise, so the swarm plans with what really happens. The shipping date splits every lead time in two: the wait, which is the supplier’s, and the trip, which is the carrier’s.

![All 11 late days come before shipping](images/late-before-shipping.png)

*One of the 40 made-up suppliers in the test*

The fix here is a talk with the supplier, not a faster carrier.

In a test with 40 made-up suppliers, just over half of all orders missed their target. The shipping date gave the best view of when goods would arrive:

|  | Target date | Usual lead time | Using the shipping date |
| --- | --- | --- | --- |
| Expected arrival is off by, on average | 9.2 days | 7.3 days | **5.7 days** |
| The same, once the goods have shipped | 7.7 days | 6.2 days | **4.4 days** |
| Late orders spotted 1 to 2 weeks before they were due | none | 69% | **80%** |
| Late warnings that came true | none given | 68% | **81%** |

- **What lead time to plan with.** The middle of recent arrivals was 3.2 days off, against 6.1 for the target. Safety stock then covers the slow ones.
- **What to watch for.** When a supplier slowed down for good, plans stayed about 10 days too short over the next ten weeks. An alarm for this still has to be built.

## Costs are optional

Everything works in units, weeks of stock and service. A file of costs and margins adds a second view in money, and nothing depends on it.

| Question | Without costs | With costs |
| --- | --- | --- |
| **What comes first?** | Units at stake | Money at stake |
| **Who gets stock when there is not enough?** | Every store gets the same share of its need. An optimiser sold no more than this. Filling the biggest stores first sold 7% less, and left nearly half of the item and store pairs empty | The items that earn most. With money for 70% of the need, profit was 13% higher than with equal shares, but 190 of 1,200 item and store pairs got nothing |
| **How much safety stock?** | The least that meets the service you choose | Until one more unit stops paying for itself |

The forecasting test was scored both ways. Counting units instead of sales value moved every method’s average error by less than one point, and changed no conclusion.

## A worked example: one product in Store 5

This item comes from the made-up test data described under the speed test. It normally sells about 24 a week, then three weeks jump out.

| Week | 128 | 129 | 130 | 131 | 132 | 133 | 134 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Recorded sales | 25 | 24 | **204** | **456** | **276** | 11 | 28 |
| First repair: draw a line across the gap | 25 | 24 | 21 | 18 | 14 | 11 | 28 |
| Challenger’s repair: divide by 12 | 25 | 24 | 17 | 38 | 23 | 11 | 28 |

1. **Reader.** It sees that nearly every item in Store 5 jumped in the same three weeks and no other store did. It posts: “Store 5, weeks 130 to 132, looks like a recording problem, not demand.”
2. **Maker.** It repairs the weeks by drawing a line from week 129 to week 133.
3. **Challenger.** It suggests that someone recorded units where the file expects cases of 12, and divides by 12 instead.
4. **Reviewer.** It looks for proof. All 180 readings in those weeks divide evenly by 12, against 4% of readings elsewhere. The challenger wins, and the real week 131 (38 units, not 18) is recovered.
5. **Maker.** The forecast is refitted on the repaired history: 64, 61 and 60 for the next three weeks.
6. **Maker.** With a three-week lead time and a 95% service target, it adds 64 units of safety stock to the 185 forecast and posts “reorder at 249”.

The test swarm ran steps 1, 2 and 5. Steps 3, 4 and 6 were worked out by hand from the same data to show what the full version would do. The names are those of that test. In version 1 the Forecaster does the work of the Maker and the Challenger, and the Judge that of the Reviewer.

## When goals clash

In the factory test above, one maker is told to aim for the least stock. Another is told that nobody should wait.

| Plan | Weeks of finished stock | Units that wait, for up to 3 weeks |
| --- | --- | --- |
| Everything made to stock | 3.7 | none |
| Least stock: make the lumpiest half of units to order | **1.6** | 50% |
| After the other maker objects: only the lumpiest fifth | 2.3 | **20%** |

No method can say which of the last two is right. The objection turns a hidden side effect into a clear choice: 0.8 weeks more stock, so that another 30% of units do not have to wait. That is the kind of split decision you would see.

This is a **Pareto front**: a curve of the best you can do on one goal for each level of the other. The chart of stock against waiting, further up, is one. Any plan above that curve is simply worse, so the brains only argue about where to sit on it.

## Speed and accuracy in the first forecasting test

This test used 4 CPU cores and no graphics card, on made-up weekly sales for 60 items in 20 stores over three years, with stockouts, a recording error, promotions and new items hidden inside.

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

- **Cleaning earned its place.** It found 802 of 808 hidden stockouts, and 92% of the weeks it flagged were real ones. In the store with the recording error, repair cut the error from 104% to 35%.
- **Picks without a review were overconfident.** They promised 32.7% error and gave 37.3% on the next unseen weeks. The one-model-per-family forecast held steady over the same weeks, so the weeks were not simply harder.
- **The Reviewer mostly said no.** It accepted 3 of 28 proposed exceptions to the best overall model. That avoided extra complexity but did not lower the error.

Made-up data flatters the one-model-per-family approach, because every item shares the same patterns. Real data should give challengers more room to win, and only a run on real files will show how much.

The [M5 competition](https://statmodeling.stat.columbia.edu/wp-content/uploads/2021/10/M5_accuracy_competition.pdf) on Walmart sales points the same way. Only 7.5% of teams beat the best simple benchmark, all of the top 50 methods learned across many items at once, and misleading test scores led many teams to submit the wrong model.

## Open questions about the supply chain

- Who places the orders for items made to order: stores, or other customers? How long can they wait?
- What is the smallest batch the factory can make of one item?
- Do the lead time files hold the order date, as well as the shipping and arrival dates? Without it, only the trip can be measured.
- What share of demand should be met from stock? The tests used 98%.
