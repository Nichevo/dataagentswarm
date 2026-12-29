# DataAgentSwarm: the plan

DataAgentSwarm is a group of small programs, called brains. They read a folder of data files, work out for themselves what is in them, and tell you what is going on and what comes next. None of them is a language model, and they run on one ordinary PC, which your files never leave. They are not told what the data is about, so they are not tied to any topic. Supply chain is one example, and it has [its own page](supply-chain.md).

This page is the short version. The reasons, the full results and the longer lists are in the [details](details.md).

## How the parts work together

![The storytellers only see what the analysts wrote down](images/parts.png)

*Who passes what to whom*

There are two swarms, with plain files between them. The analysis swarm never writes for people, and the story swarm never changes a number. So you can change how the page looks without running the analysis again, and the same results can feed a short page for one reader and a longer one for another.

The boxes show most of the 38 agents of version 1. What each of them does is under [Small agents, tied together](#small-agents-tied-together).

## What the brains say to each other

The brains do not really talk. They read from a shared board and write on it, so any of them can stop without harm. If they did talk, this is how it would have gone for the sales of a made-up chain of shops. The numbers come from a real test run.

![How the brains got a sales forecast from 25% off to 12% off](images/sales-talk.png)

*The sales of one made-up chain of shops, in a test run*

## What happens when new files arrive

![New files first test what the swarm already believes](images/new-files.png)

*One run, from new files to one page*

If nothing important changed, the page says so in one line. On a normal day most of this is quick, because the swarm starts from what it already knows. It only looks at everything again when there is a quarter more history, a new file or column, or a belief that has started to fail.

## How it links your files

The brains match files by what is in the columns, not by their names. That works well as long as every file writes a code in the same way. If one file writes SKU-1001 and the others 1001, that link is lost, and nobody notices. So another brain comes before the Connector, the Linker:

![Four ways to write one item, and one match that proves nothing](images/linking.png)

*What the Linker does with codes that look different, or that only look the same*

It tries a few simple ways to tidy up a code, and takes the simplest one that makes the files fit. The files themselves stay as they are, and the page shows each rule with an example. Then it checks if the files can be joined at all:

- **Rows that match nothing**, such as sales of an item that is not in the item list. It says how many, and which.
- **Things that are in a list twice**, so that everything about them would count twice. It uses the first line until you say which one is right.

It only asks you when it can’t know, and it asks once. Until you answer, the two columns are kept apart.

**Does it work?** In a test it got the files of 40 made-up businesses, with all headings hidden and one thing wrong each time:

| What was wrong | Cases | Links found before | With the Linker |
| --- | --- | --- | --- |
| A word in front of the code | 40 | none | all |
| A name behind the code | 40 | none | all |
| Both, in two different files | 35 | 16% | all |
| Spaces, dots and dashes in the code | 40 | 5% | 95% |
| Two codes in one column | 40 | none | all |
| Other codes, and a list that translates them | 35 | none | all |

It made no false links, and it left the files alone in all 40 cases where nothing was wrong. It also never changed an amount or a date. The two cases that it missed were codes such as 100.1, which look like a number with a decimal. In a first round it had taken an amount for a code twice, and that is repaired.

Everything after it profits. With other codes in one file, the brains found 51 of the 70 connections between the files. After the Linker it was 68, as many as with the original files. In version 1 these are two agents: the Linker finds the links, and the Join checker lists the rows that still match nothing, so that none of them drops out unseen.

## When something is too hard

The brains first try to work it out. If they can’t, they put it aside, write down a question for you, and go on with everything else.

| What was in the folder | What the brains did |
| --- | --- |
| Semicolons between the columns, a title above the table, or the letters of an old program | They worked it out |
| An empty file, headings with nothing below them, a picture named .csv, or rows of different lengths | They put it aside, asked about it, and went on without it |
| A sales file that was fine last time, and is empty, cut off or a picture today | They used the one of last time, and asked about it |

All 12 of these test runs ended with a page. Before this was added, one empty file was enough to stop a whole run.

The page shows at most three questions, and the rest are in a file. Nothing waits for your answer. If you give one, the next run uses it.

## How it learns, and what it remembers

The brains learn by guessing and checking. They guess what a column is and how two files fit together, test the guess against the numbers, and keep it only if it holds up. When something surprises them, they look for the cause in the other files. They ask you only when no file has the answer and it would change a forecast. Notes or a direction from you help, but they are never needed.

For example, in a made-up gym the visits jumped every August, and no file said why. The brains saw it come back a second year, wrote down “29 Jul to 12 Aug: +46%”, and used it in the next forecast.

![A belief is used only for as long as it keeps being right](images/life-of-a-belief.png)

*What happens to one belief over time (y is right, n is wrong, the newest is last)*

Everything they learn goes in one small table that you can open in Excel, with one belief on each line. These lines come from the test runs, word for word:

| About | Belief | Details | Score | Tests |
| --- | --- | --- | --- | --- |
| stock.on\_hand | in and out | in: deliveries.units at arrived; out: sales.units | 85% | yyyyyyyyyyyyyy |
| materials.kilos | follows | production.made, through recipes (item to material) | 85% | yyyyyyyyyyyyyy |
| deliveries | method | misses by 2.8 days, 0.3 days too late, using stage by stage, for each supplier of item | 85% | yyyyyyyyyyyyyy |
| sales.units | moved by | promotions.discount: 1 more is +3.09% | 71% | yyyyynnnnyyyyy |

In the last line, promotions stopped working for four months in the test. The brains stopped using the belief, and took it back when it was right again.

The memory is not a job for you. The brains keep the score themselves, and nobody has to open the table. If you do, change a line and your version is used from then on, or delete a line and it stays away.

### When there is new data

What was learned before is never taken for granted. How much is looked at again depends on what is new:

| What is new | What is looked at again |
| --- | --- |
| A few more weeks | Every belief is tested on the new rows alone. One that fails too often is no longer used, and comes back if it becomes true again |
| A quarter more history | On top of that, the brains look for connections from scratch, and every method gets another chance |
| A new file, or a new column in a file you had | The same, so everything that was concluded without it is looked at again with it |
| New rows that say something else than you wrote | What you wrote still counts. After three times in a row you get a question about it |

I tested the third line 38 times. A plan, the promotions, the weather or something else that matters was hidden for three runs, and then it came in. On the first run with it, the brains found just as much as brains that had it from the start. Their forecasts of what hangs on it missed by about 5%, instead of 7% without it.

### Learning which methods work

The brains already note after every run how much each method helped, and how long it took. When time is short, the most useful ones go first. But the list of methods never changes, so they can’t get better than what somebody once wrote down. The next step is to let that list evolve:

![Good ways get more chances, poor ones make room](images/evolving.png)

*How the brains get better at forecasting over time, on their own for each kind of item*

I tried this on six real sales files, with 150 versions of one simple method and a new forecast every four weeks. Now the brains pick from six fixed versions. Compared with that:

| What the brains do | Miss and lean together | Better on |
| --- | --- | --- |
| Let the six evolve | 3% lower | 4 of 6 files |
| Start with what worked on other files | 5% lower | 4 of 6 files |
| Do both | 9% lower | 5 of 6 files |
| **Do both, for each kind of item** | **10% lower** | 5 of 6 files, and the same on the sixth |

So a good start counts for more than evolving, and evolving on its own can go wrong. The kinds here are items that sell nearly always, often, or now and then. The brains have stronger methods than this simple one, so expect a smaller gain from the whole swarm.

**What keeps it safe.** A new version only gets the job after it was clearly better on forecasts whose outcome is known. A method that keeps losing is tried less often, but never thrown away, as things may change. Every change is a line in the same table, so you can undo it, or fix a method for good. And what goes from one set of files to another is only which settings worked, never your numbers.

The good start and a record for each kind of item fit in version 1. Evolving can wait for version 2, as it needs some months of forecasts to learn from.

## How you give directions

You never have to, because the brains work things out by themselves. But if you know something that no file says, you can write it down in a small file, directions.csv. One line is one wish:

| You write | What happens |
| --- | --- |
| **Focus on** North | The dashboard opens with it, and it gets lines of its own |
| **Leave out** store 7 | It is taken out of everything |
| **Stay quiet about** deliveries | No lines about it. The numbers stay on the dashboard |
| **Expect a change** in snacks of +10% in December | The forecast goes up by that much |
| **Keep a total** of 12,000 for North from January to March | The forecast adds up to it, shared out over stores and items |
| Item 2001 **sells like** 80% of item 1001 | Something new gets a part of the forecast of something else |
| Item 2002 **replaces** item 1002 | The old one ends, and the new one goes on where it was |
| Item 1003 **stops** on 31 January | Nothing after that day |
| **Tell me when** the stock of an item is below 20 | A line at the top if it gets there, now or in the forecast |

The page shows what each line did, and what the forecast was without it. A line that the brains cannot follow is never guessed: the page says what is wrong with it. In a test on eight new made-up businesses, all 134 checks were right.

There are other ways too:

| You want to | Do this |
| --- | --- |
| Look at one part, such as one family or region | Put only those files in a folder, and give it a private folder of its own |
| Tell what is coming | Add a file with dates in the future: planned promotions, holidays, or your own forecast. The brains check on the past how much it matters, and correct a forecast that is always too high or too low |
| Look further ahead, or rule out a method or an agent | Change `settings.csv` |
| Overrule what they learned | Write “no” or what is right in the column `yours` of `memory.csv`. That holds in later runs too |
| Answer a question | Fill in the last column of `questions.csv` |

**You can leave these files open.** The brains never wait for a file, and never write over what you typed. If Excel holds a file at the end of a run, the new version is put next to it, such as `memory-new.csv`. The next run puts the two together. In 1,000 test rounds a made-up person typed in the files before, during and after runs, and nothing that they typed was lost.

**The first run makes the file for you,** with an example of each kind of line in it. A line also holds in later runs, until you take it out.

## How it finds out what is really happening

Rules say how things should work. The files say what really happened. The brains keep comparing the two: what was forecast and what was sold, what was asked for and what was sent, what was promised and what arrived. Where there is a gap, they follow it back.

![The brains follow a gap back to where it started](images/follow-the-gap.png)

*One shortage in a made-up company, from a test run. The stronger the blue, the more*

- **Who, and when.** They compare every group and every stretch of weeks with the rest. A difference only counts if it shows up again in the half of the rows that they had not looked at.
- **What goes with it.** They try what the other files say about those rows, one reason at a time. A reason stays only if it also explains rows that it was not tried on.
- **How two numbers hang together.** The same search finds relationships. In this company, a forecast that was 10% higher went with 25% more stock on hand.

In 20 made-up companies they found all 20 shortages, all 32 stores with late trucks, and all 40 product families with a forecast that was always too high or too low. They named nothing that was not there.

## How it cuts the data

An item can be in a family, a class and a supplier, and a store in a region. The Slicer finds all these ways in the files, and which of them fit inside each other. When something is off, it looks for the group in which everything is off in the same way.

![Drinks look 10% off, and the north 16%. But it is only drinks in the north](images/where-it-is-off.png)

*How far the forecast is from what customers wanted, in a made-up company*

What the Slicer says about the forecast · 1 Soap is 38% too high, in every region · 2 Drinks are 40% too high, but only in the north · 3 Snacks are 15% too low, in every region

The same cuts are filters on the page, so you can look at any corner yourself.

## What changed since last time

Each run leaves a small folder with what the brains found, expected and advised. The next run compares itself with it, so the page can open with what is new. A change is news if a number moves at once, much further than it usually does. If all of a family moves, you hear about the family and not about each item in it.

![Each change is told once, one to four weeks after it began](images/told-once.png)

*One made-up company. The brains looked every week, and knew only what was known in that week*

The folders also show how good the forecast was 4 or 8 weeks ahead, what somebody changed in your lists, and if advice that you followed has worked.

## How many, how much, how large

Some questions only need counting. How many different items does each store sell now, and how many five years ago? How much stock is there, how many m³ is that, and how many containers are coming? Two small agents answer those:

- **The Counter** adds up and counts, for everything together and for each store, family or other group. It always shows now, a year ago and five years ago. It adds sales up over time, but never stock.
- **The Measurer** turns pieces into m³, kilos and containers (TEU). It works out which unit a list of sizes is in, if a size is that of a piece or a carton, which sizes are typing mistakes, and how much really goes into a container.

With those numbers the brains can also look ahead:

![How many containers are coming, and what that hangs on](images/containers.png)

*One made-up company, with a TEU as one 20-foot container*

**When less is made than planned.** The brains learn which share of the plan is really made, for each line or item. That share goes into everything that hangs on it: the containers, the open orders, and the stock on its way.

**Backlog and backorders.** The backlog is every order that has not left yet, on any day you like. The part that is past its promised date is counted apart. The brains also work out the least share of the plan that has to be made to keep the backlog from growing.

**What matters most?** For each answer they try every input low and high. For the containers it was mostly the share of the plan that is made, for the stock it was the sales, and for the backlog the new orders.

**Does it work?** I tried it at 48 moments in 12 made-up companies. All 4,362 counts and sums were exactly right, and the m³ of the stock were 1% off. This is how far off they were eight weeks ahead:

|  | The brains | If all of the plan were made | If nothing changes |
| --- | --- | --- | --- |
| **Containers (TEU)** | 6.8% | 14.1% | 14.8% |
| **m³ in stock** | 9.1% | 10.1% | 18.1% |
| **Open orders** | 13.5% | 14.6% | 14.1% |

So open orders stay hard to forecast, because new orders jump up and down. For those the brains show a wide range. The m³ are those of the goods. A building needs more, for aisles and racks.

## How it answers “what if”

![A “what if” only counts once the past comes out right](images/what-if.png)

*The numbers are from the same made-up company*

Every sum with something uncertain in it gets this treatment. Take the safety stock that keeps shelves from running out. It depends on the forecast, the length of a trip and the size of a case, and none of those is known for sure. So the brains change each of them and work out the answer again. You see which ones matter, and which you can leave alone.

### Your DRP plan with other choices

On the page you can pick another forecast, other lead times or other safety stocks. The brains then play the DRP system with your choice. In the weeks behind you it stands next to what really happened. For the weeks to come it stands next to what comes if nothing changes.

![With the best safety stocks, the stores need a third less stock](images/other-choices.png)

*The same made-up company, 40 items in 9 stores. After today, what happened after five earlier weeks happens again*

| What you pick | The choices |
| --- | --- |
| **Forecast** | The one in your files, the same without its usual lean, the average of the last weeks, what the brains expect, or one that is always right |
| **Trucks** | As now, always on time, a week longer or shorter, or a plan that counts on the ones that are always late |
| **Safety stock** | As now, half of it, half as much again, or the best ones |
| **Warehouse** | Short when it really was, or always enough |

**Your own safety stocks next to the best ones.** If your files have them, the brains use both. They show for each item and store which are too high and which are too low. Here 282 of 360 were higher than they had to be, and 44 were too low. The best one depends on how far off the forecast usually is, and on how late the trucks are.

**Less stock has a price.** If the warehouse always had enough, customers would have got 99.8% of what they wanted either way. But soap ran out there for weeks, and then the lower stock served 94.1% instead of 95.6%.

**Do the answers hold?** In a test, 15 made-up companies really made each change. The stock went the way that the brains had said in 378 of 379 cases.

## What it advises, and who checks that

For each thing that was found, the Recommender asks which setting would take it away. The Reviewer did not make the advice and does not trust it. It plays the past again as if the advice had been followed. All advice is measured in one way: how much less stock you need to give customers 98% of what they want. That works without prices. Both come with version 2. Version 1 has a first part of this, the Adviser. It puts what should run out and what to buy at the top of the first page, each with its reason.

![One brain gives advice, and another one tries to knock it down](images/advice.png)

*The numbers are from a made-up company. The last line of the examples is bad advice that we put in ourselves*

## Every plan is a version

The plan is yours and comes out of your files. What a brain or a person wants to change is a proposal next to it, with who wants it, why, and what they expect. The Reviewer tries it, and you say yes or no. Only a yes makes it part of the plan. When the weeks have passed, each change is scored by itself.

![Every change is scored later, also the ones nobody said yes to](images/changes-scored.png)

*The forecast of a made-up company. How far off it was in the weeks after each change*

It works in the style of git, but on numbers instead of lines of text:

| In git | Here |
| --- | --- |
| commit | A version of the plan. There is one for each run, and one for each change you said yes to |
| branch | A proposal, or a “what if” |
| pull request | The Reviewer’s check, and then your yes or no |
| merge | Number by number, so two changes only clash if they want something else for the same number |
| revert | Go back to an earlier plan, or take out one change and keep the rest |
| blame | Who changed this number last, and why |
| not in git | What came of it |

It is one file on your PC, and nothing is sent anywhere. A copy of that file is a backup of every version. In the tests, eight brains wrote in it at the same time and no change was lost. It also stays small: a year of weekly plans for 20 stores with 1,000 items each, half a year ahead, takes about 120 MB, and saving a plan takes 2 seconds at the end of the year as well as at the start. The scoring needs some weeks. Of 40 changes that were really right, 27 had shown it after four weeks and 36 after twelve. Of 40 that only seemed a good idea, 32 had turned out worse after four weeks, and 39 after twelve.

Version 1 has the simple half of this. Every run has a folder with the date and a page of its own, so you can look back at any earlier one. Proposals and their scores come with the decisions, in version 2.

To see it, run the example in [experiments/drp](../experiments/drp), open the page that it makes, and look for the line with the changes you said yes to. It opens the whole history, with what was expected of each change and what came of it.

## How it picks a method without cheating

![Every method is tried on days that already happened, with the rest hidden](images/choosing-a-method.png)

*How a method is tried out, and when it can lose its job*

**No peeking.** On each earlier day the brains learn everything again from the rows before that day. The hidden weeks are only used to mark them. The forecast for the weeks ahead is also written down before those weeks happen, and marked when the real numbers arrive.

**Two things are marked.** One is the miss: how far off the forecast is, in either direction. The other is the lean: whether it is always too high or always too low. A forecast that is 5% too high every week does more harm than one that is 5% off in both directions, because the extra stock piles up. So the score is the miss plus the lean, and lower is better. It also counts if the forecast has the right day, and the right totals for each group.

**Simple first.** The brains start with the simplest method. They add one thing at a time, such as a yearly pattern or a promotion, and keep it only if it makes the score clearly better.

**A group or one by one.** The same test decides how much things should share: one pattern for everything, one for each family, one for each group that the brains found to move alike, or one each. The page then tells you which numbers you can rely on for single items and which only for the group.

**What all of them teach together.** The winners of forecasting competitions let one model learn from thousands of products at once. That is now one of the methods. It takes the most time, so it only gets a turn if there is enough to learn from, such as 100 things with 40 weeks of history.

**What a ready-made model says.** A small model by Amazon, Chronos-3 tiny, comes with the swarm. It has already learned from thousands of series of all kinds, so it can also help when your own files say little. It runs on your PC, and nothing is sent anywhere. It has to win on earlier weeks, like every other method.

**The average of those three.** A pattern, a model that learned from your files and a ready-made one make different mistakes. So their averages are tried too, and the average often wins. The forecast that counts is also the average of three runs of the model that learned from your files.

**What the totals say.** Single products are hard to forecast, and the total of a department in a shop is much easier. So a model of its own can forecast the totals of each day, and the products are then put right so that they add up to it. This has to win on earlier weeks like any other method, because a total that is wrong pulls everything along.

**A forecast that you already have.** If there is a forecast in your files, it takes part in the same test. The brains can use it as it is, put its lean right, or make their own. In 20 made-up companies the forecast in the files was 21% off, and 13% after it was put right. Their own was 15% off.

### How sure is a forecast, and what could still change it?

Every chart has a shaded area around the forecast, and about 8 out of 10 weeks should end up in it. To find it, the brains add up a group first, on each of the earlier days that they try anyway, and see how far off that total was. What goes wrong everywhere at the same time, such as a warm week, makes the range of a whole shop wider. What cancels out does not.

**Does it hold?** In 16 made-up businesses that were new to the brains, 83% of the weeks ended up in the shaded area. A range as wide as the average miss would have held 38%.

**What another plan could change.** If your files say in advance when there are promotions, or anything like them, the brains make the same forecast again: once without them, and once with as many as in the busiest four weeks so far. How much something matters is not the same as what it does right now. Promotions can matter a lot in a month that has none. In 9 made-up businesses, where the truth is known, all 18 answers were right within 2.3 points. It says what the brains expect, and is no proof that one thing causes the other.

**Where these two ideas come from.** The first is in a study about [HCFM](https://arxiv.org/abs/2612.35874), a neural network that draws whole futures and is trained on a graphics card. The simpler way above does without. On five of the public files of that study it was closer than the network on three, and further off on road traffic and visits to Wikipedia. The second is in [Importance is not influence](https://arxiv.org/abs/2612.21883).

### Better clues for the model

A model such as LightGBM only knows what it is given. Those clues are called features, such as the average of the last four weeks, or if there is a promotion that day. The brains gave it seven kinds. I made nine more, and an agent tried each one on earlier weeks of six public files with real sales. Two of them helped the most, and they are in the forecast model of the brains now:

![The model now also sees what is near a day, and how this item reacts](images/features.png)

*An example: a Saturday, just after a promotion*

**Does it help?** That depends on the data. This is how far off the model was before and with the two new kinds, on weeks that nothing was chosen on:

| Sales file | Before | Now |
| --- | --- | --- |
| **Drug stores** | 9.7% | 8.5% |
| **Online grocer** | 20.5% | 19.6% |
| **Supermarkets** | 12.9% | 12.7% |
| **Departments of Walmart** | 8.5% | 8.4% |
| **One Walmart shop** | 70.3% | 70.3% |
| **Web shops** | 41.3% | 41.3% |

Files with promotions and holidays that are known in advance gain the most, and the web shops have none in their file. In the Walmart shop, 62% of the items sell less than one piece a day, and better clues don’t change that. For the whole swarm, the drug stores went from 15.2% off to 13.9% and the supermarkets from 14.8% to 14.3%. For the online grocer and the departments it made no real difference, because this model is only one of several methods.

**Dates and the past matter most.** A sales file only says what was sold, and perhaps which days have a promotion. The rest has to be made: the week of the year, the weekday, the averages of the last weeks, the same weekday of earlier weeks, and the same week a year ago. This is how far off the model was when it got them one after another:

| Sales file | Only what the file says | And the date | And the past | And what is near |
| --- | --- | --- | --- | --- |
| **Supermarkets** | 23.6% | 17.6% | 12.7% | 12.5% |
| **Drug stores** | 13.3% | 11.2% | 9.6% | 8.7% |
| **Departments of Walmart** | 14.1% | 13.8% | 8.5% | 8.5% |
| **Online grocer** | 24.9% | 23.2% | 20.7% | 19.7% |
| **Web shops** | 47.0% | 48.0% | 41.5% | 41.5% |
| **One Walmart shop** | 74.8% | 72.4% | 70.2% | 70.2% |

**Would a feature for growth help?** I tried three more kinds: how fast something grows, what the season will do between now and then, and the day of the year as a smooth line. They did not bring more, also not for a quarter or half a year ahead. What is there already holds the season and most of the growth, because the model sees last year at this time, and forecasts how many times the recent level it will be. So the brains did not get them.

**The model did not always get its turn.** Learning from everything takes time, so the brains only tried it if their other methods were more than 10% off. That rule cost more than any feature brought. In the drug stores, ten tests went from 11.2% to 9.5% off without it. Now the model gets a turn from 5% on.

**Can an agent find good clues by itself?** Yes, and it did about as well as the two that I picked from all six files. But it needs 5 to 12 minutes for a file, so it is something to do now and then, and it is not a part of the brains yet. It also learned to only add. When it took clues away that seemed useless on three earlier stretches, the supermarkets got 4% worse on the newest weeks.

## How it gets from a total to single items

A target for a region or a year is of little use in a store. So the brains share it out over the items and stores below it, and over the weeks in it.

![A total is shared out in the way that worked best on earlier weeks](images/from-a-total.png)

*Three kinds of totals, and what each item gets of them*

**Which way is best differs from file to file.** So they try several on earlier weeks. A region or family gets a way of its own if that was clearly closer. This is how far off each item or department in each shop was over four weeks, if the total of its region was right:

| Real sales files | With a total for every four weeks | With one total for a year | Shared out evenly |
| --- | --- | --- | --- |
| Food and household products in 10 supermarkets | 37% | 46% | 101% |
| Product families in 54 supermarkets | 8% | 11% | 134% |
| Departments in 45 large stores | 9% | 9% | 92% |
| Fashion styles in 5 countries | 9% | 10% | 99% |
| Whole drug stores | 10% | 17% | 32% |
| Products of many web shops | 39% | 64% | 132% |

**A season only shows after a year.** With one to two and a half years of files, the brains try the ways on shorter stretches that still have a year before them. For fashion, a yearly total was then 10% off. Without that it was 25%.

**Two targets that cannot both be true.** If the regions add up to something else than the families, the brains do not hide that. They use one, say which, and ask you.

**From the top down, or from the bottom up?** Without a target, the brains can forecast the total and share that out, or forecast each item and add those up. Purely from the top down was seldom best. On small files, halfway between the two was. On 35 parts of real sales files it was closer 13 times and further off 3 times, by 2% on average. So that is what they use, unless it did worse on earlier weeks. For large files, a model of the totals does this job.

## Five years ahead, down to raw materials

Some companies plan with one number for each product group and year, five years ahead, for all stores together. By then most of what is sold are items that do not exist yet, some groups have yet to start, and some stores have many more items.

![From one number a year to a range for each raw material](images/five-years.png)

*From a yearly forecast to raw materials*

This is a test on made-up companies, and it is not in version 1. In twelve companies that nothing was chosen on, this is how far off it was:

|  | Year 1 | Year 3 | Year 5 | Year 5, if split like last year |
| --- | --- | --- | --- | --- |
| Everything together | 2% | 5% | 7% | 15% |
| What to make in a quarter | 3% | 5% | 7% | 11% |
| A group in a month | 5% | 10% | 14% | 30% |
| A group in a store | 9% | 16% | 21% | 42% |
| One raw material | 7% | 17% | 23% | 31% |
| An item of today in a store | 28% | 88% | no use | no use |

**Single items are of use for a year or two.** After that, nobody knows which of them are still sold. So the brains keep a part of each group for new items, and that part grows with each year. Stores, months and materials still add up.

**Old forecasts are the most valuable file.** They show how far off the yearly numbers usually are, and in which direction. That took the total of the fifth year from 15% to 7% off.

**A direction is worth it if it says something no file knows.** Four main materials for each new group took one raw material in the fifth year from 30% to 23% off. Only saying that a new group is made like another one did not help. Everything you can add is optional.

**One raw material stays uncertain,** because nobody knows the recipes of future items. So each one gets a low, a likely and a high amount. The brains go back to earlier years to see how far apart these must be. What was really needed was in between in 79% of all cases, and the aim was 80%.

## From a forecast to what must be bought

A sales forecast is only the start. It has to become shipments between places, then production, and then orders for raw materials. Version 1 does this for a whole network: suppliers in many countries, several plants, warehouses and stores. Nobody has to tell it what the files mean.

![From your files to what must be bought, in three steps](images/from-forecast-to-purchases.png)

*What version 1 does if your files are about a supply chain*

**It draws the map itself.** It tries every way to read the files, and only the right one makes the stock add up. For each leg it finds the ways of shipping, such as sea, air, rail or road, and how long each one really takes.

**A range, and not one number.** The next half year is played 60 times, each time with other sales and other arrivals. What is needed in nearly all of them is safe to order. The rest may be needed, and the page says by when you have to decide on it.

**Choices.** If two plants can make the same thing and the files say what things cost, the Splitter works out who should make what, and which stores each plant should supply. The page also shows what customers would miss if a plant stood still for six weeks.

**Does it work?** It was tried on 32 made-up networks that nothing was chosen on:

| Question | What came out |
| --- | --- |
| **Does it find who sends what to whom?** | 99.7% of it, and nothing made up |
| **How far off is what to buy in the next half year?** | 27%, against 85% if you order the same as before |
| **Does the range hold?** It should in 80 of 100 cases | In 79 |
| **Does it see what will run out?** | Where it gave a chance of 46%, it happened in 50% |
| **Is a cheaper split really cheaper?** On twelve of them | It said 8.2%, and a year later 7.3% was saved |

**Are the arrival times right on real shipments?** They were tried on a public list of 99,000 real parcels in Brazil, on 19 days in two years, with everything after each day hidden.

| Question | What came out |
| --- | --- |
| **Does the range of one parcel hold?** It should in 80 of 100 cases | In 88 |
| **How far off is the likely day?** | 5.4 days. The day that was promised to the customer was 12.4 days off |
| **Does the range hold for how many arrive in the next week?** | Only on 8 of the 19 days. The way before it managed 4. Months differ more than the past shows, and a strike cannot be seen coming |

The real files also brought nine mistakes to light that no made-up file had shown. The worst was a long code such as 3e2147483648abc, which looks like a huge number and stopped the program before it had read anything. Orders that were cancelled long ago also counted as late. All nine are repaired, and a new test with made-up parcels watches over the worst ones.

**What it does not know yet.** All of these companies were made up, and all of them order by one kind of rule. The cheaper split leaves out what it costs to change a plant, contracts and taxes. No real list of shipments by air and by sea was tried.

To click through one yourself, run `python tests/made_up.py network ../try` and then `python -m swarm ../try/network ../try/swarm`. Its places and numbers are made up.

### If you already have a planning system

Put its plan in the folder as it comes out of the system: the one for the stores, the one for what is made and bought, or both. The swarm finds it by itself, because the stock in it adds up from week to week.

1. **It learns how your system thinks.** How much safety stock it keeps, by which cases it rounds, how long things take, which weeks can no longer change, and how one plan feeds the other. Then it writes your whole plan again with those rules, to check them.
2. **It looks at what went into the plan.** Is the forecast too high or too low for a group of items, and was it before? Do things take longer than the plan counts on?
3. **It lets your own system plan again with the right input.** You see only the lines that change, the reason, and both plans week by week.

| Question | What came out in 20 made-up companies that it had not seen before |
| --- | --- |
| **Does it understand the system?** | It wrote 99.9% of the plans for the stores again exactly, and 97.9% of the plans for making and buying |
| **Are the lines that it shows better?** | 87% were closer to what the system would have planned with the right input. Taken together, they were 80% less far off |
| **Does it show all of them?** | No, 67% of the lines that should change |
| **Does it see what is wrong in the input?** | It found 35 of 40 product families with a wrong forecast, and 160 of 176 late stores and parts. It never called anything late that was not |
| **Does it see what somebody changed by hand?** | In 9 of 18 lines. A change that the rules could have made as well does not stand out |

Two of the 20 got no lines at all. Their plans were by month, and the names of their columns said nothing, so the swarm could not tell the forecast from the sales. The page always says which number it compared your forecast with, so you can see if it took the wrong one.

## How it tells the story

The first page is a small one. It begins with what to do first, and then has a few short sentences about what stands out, the most important first. Each one opens to show a chart, the numbers behind it and what you could do about it. What you were told last time, and is still true, is not told again as news.

The other pages are a click away: a dashboard with a card for each number, a page for each family or store that holds nothing about the others, the network, what to buy and make, and how sure all of it is. All of it in one file is there too, for example to mail it.

![A sentence only reaches you if the checker gets the same answer](images/checking-a-sentence.png)

*How a sentence gets on the page*

The checker looks for two kinds of mistakes: numbers that do not match your files, and a story that does not make sense, such as a reason that is not there. It has already earned its place. On made-up data that nobody had looked at before, it turned down 67 sentences about a clinic, and it was right. The analysis had used the weekly flu numbers on Mondays only, so it saw surprises that were not there. That is now fixed.

**Several data sets in one graph.** When data sets tell a story together, they go on one graph. Stock, sales and the forecast are all pieces, so they share one scale and you can see how one follows the other. There are never two scales in one graph, because then the lines can be made to say anything.

![Once the forecast of paper was right, the stock came back and the shelves stayed full](images/one-graph.png)

*Paper in a made-up company, from the files of its planning system*

**Filters.** You can pick stores, items, families, or whatever names your files have. The cards, the chart, the table and the sentences are then only about those. A number that does not know about stores, such as what a factory makes, stays as it is, and its card says so. You can also put another number under the chart, split it by any kind of name, and save the rows of the table for Excel.

**The dashboard is checked too.** A second agent opens what the page will show, and works out the same numbers again from your files. A number that does not agree is left out, and the page says so. In a test on eight made-up businesses it agreed with all of the numbers, and it stopped 302 of 303 that were spoiled on purpose. A real browser with all kinds of filters then showed 1,330 of 1,330 numbers right.

This is the dashboard for a made-up chain of shops, with one store picked. To try the filters yourself, run `python tests/made_up.py shops ../try` and then `python -m swarm ../try/shops ../try/swarm`, and open the page that it makes.

![Pick a store, and the whole page is about that store](images/example-page.png)

*The most important parts of the page, drawn with the numbers of the example*

## What keeps it under control

The brains may settle small things that they are sure of. Anything large is told to you, and anything they are not sure of is asked first. Most care goes into the first gate, because one wrong line in a list can spoil everything that leans on it.

![Everything passes three gates, and your limits count at each of them](images/three-gates.png)

*What is checked, and what happens if something is not right*

How each check works, who decides what, and how well it did in the tests is in [controls](controls.md).

## Quick brains and detailed brains

Trying every method on everything took most of the time, and most methods come nowhere near the best. So a quick look comes first: all of them, on about 1,000 rows. That is every tenth item, for example, from the biggest seller to the smallest, with all of its stores. Only what comes out close goes to the detailed brains, and they decide with everything you have.

![Only the best few have to be tried on everything](images/quick-look.png)

*Sales of a made-up chain with 20 stores and 500 items. How far each method was off on earlier days*

On real sales this cost nothing. In eight tests with the data of two forecasting competitions, the forecasts were as good with the quick look as without it, never more than 0.2 points apart. Choosing a method took a little over a third of the time. Your rules say how much the quick look takes in, and you can also switch it off. In version 1 this is one agent, the Forecaster, with a quick and a detailed setting.

## Who decides what gets done

One of the brains is the Controller. It plans the work and hands it out. At the start of each run it makes a work list with one line for each number: what to do about it, and why.

![The Controller decides who does what, and never what is true](images/planner.png)

- **Only what is needed.** A number whose method does what it promised keeps that method, which takes hardly any time. A number that misses by more than twice what was promised gets a new look.
- **The most useful first.** You can say how long a run may take. If not everything fits, the Controller starts with what helps most for the time it takes, and with numbers that others depend on. It learns from its own runs what helps.
- **You stay in charge.** The work list opens in Excel. Write “first”, “not now” or “look again” next to a number, and the next run keeps to it.

We gave the brains too little time on purpose, with 22 made-up businesses that were new to them. This is how far off their forecasts were, with the work in the usual order and with the Controller:

| Time for trying methods | 10 shops with 200 items, usual order | With the Controller | Small businesses, usual order | With the Controller |
| --- | --- | --- | --- | --- |
| All that they need | 7.5% | 7.5% | 9.1% | 9.1% |
| Half of it | 12.6% | 7.5% | 11.3% | 9.8% |
| 30% of it | 13.7% | 10.2% | 13.4% | 10.5% |
| 10% of it | 17.6% | 17.7% | 15.3% | 14.7% |

So with half of the time, the larger files were forecast as well as with all of it. With a tenth of the time a plan makes hardly any difference, because there is only time for the simplest methods.

Version 1 starts without the Controller. A run of 500 items in 20 stores takes about two minutes the first time and one minute after that, so a fixed order and a time limit are enough. The Controller comes back when there is more to do than there is time for.

## How many brains run at once

The swarm does not start a new program for each brain. A few workers stay ready, and a free one takes the next job, whatever kind of brain that needs. So a brain is there the moment there is work for it, and gone when the job is done.

![Every job passes your rules before it starts](images/sharing-a-pc.png)

*How the brains share one PC*

Your rules are in two small files that open in Excel. They say which brain may use which method, for which numbers, how often and for how long, and how many of each kind may work at the same time. If you misspell a name, the rule counts for the name that looks most like it, and the swarm tells you.

Every job is written down: what it was about, how long it took, how much memory it needed and what it had to wait for. So the swarm can say what held a run up, and how much sooner it would be done with one more brain, a higher limit or a larger PC. In 84 checks against real runs, that was 9% off in the middle.

![The same run went from 12.4 minutes to one](images/faster.png)

*20 stores by 1,000 items, the same files on the same PC, with three brains*

The swarm’s own page showed where the time went, and that is what was repaired. The next runs with the same files take 52 seconds, because the swarm remembers what it found out.

**What each brain needs.** A brain works on one core. The tables that they all look at are in memory only once, and each brain needs some memory of its own for what it works out. With small files the cores are the limit, and with large files it is the memory.

![Testing methods takes the most time, telling the story the most memory](images/needs.png)

*20 stores by 1,000 items, the first run*

The methods differ much more in time than in memory, because they all look at the same rows. The vote on where a number is heading took 25 seconds in this run, and one pattern for everything together took 1. If a method costs you more than it brings, your rules can limit it or turn it off.

Twice as much data needs about twice the memory, and a little less than twice the time. This is how long a first run takes:

| Your files | Lines | 1 brain | 3 brains, 4 cores | 15 brains, 16 cores | Largest brain |
| --- | --- | --- | --- | --- | --- |
| 10 stores, 200 items | 0.8 million | 23 seconds | 11 seconds | 8 seconds | 0.3 GB |
| 20 stores, 500 items | 3.6 million | 1.3 minutes | 36 seconds | 23 seconds | 1.0 GB |
| 20 stores, 1,000 items | 7.3 million | 2.2 minutes | 1 minute | 46 seconds | 1.9 GB |

The newest methods came after these measurements. They cost another 5 to 10 seconds for each first run, whatever the size of the files. The test PC itself can also be much slower at one time than at another, so take these times as a rough guide.

**How many brains your PC can run.** The swarm measures this by itself, so you do not have to guess.

![More brains than cores get hardly more done](images/how-many-brains.png)

*The test PC has 4 cores and 16 GB of memory. The swarm gave the same small job to one brain, then to two, and so on*

Three things set the limit, and the lowest one counts:

| How many brains there is room for | 10 stores, 200 items | 20 stores, 500 items | 20 stores, 1,000 items |
| --- | --- | --- | --- |
| The cores | 4 | 4 | 4 |
| The memory | 36 | 11 | 5 |
| The work that can be done side by side | 3.0 | 3.6 | 2.9 |

So three brains are enough for one run here, and a core stays free for you.

**With 16 cores.** Then 15 brains could work at the same time, and a full-size run would take about 46 seconds instead of 62. We worked that out from the records of real runs, and did not measure it on such a PC. It is not five times as quick, because some jobs have to wait for others: a story can only be written when the forecasts are there. The other cores bring more if you have several sets of files, because each set can have a run of its own at the same time.

**Smaller agents in version 1.** Version 1 does much more than the test version that is measured above, and that made its agents heavy. One of them could take 4 GB, so a PC ran out of memory long before it ran out of cores. Two things changed that:

- **An agent only holds what it needs** for the job at hand, and lets go of the rest.
- **A long job is cut in parts.** If a job turns out to take more than a second or two, agents with nothing to do each take a part. The one that asked then puts the parts together. If a helper fails, it does that part itself.

What comes out is exactly the same, number for number. A first run now takes this long:

| Your files | Cores | Before | Now | Memory for all agents, before | Now |
| --- | --- | --- | --- | --- | --- |
| 20 stores, 500 items | 4 | 2.6 minutes | 2.2 minutes | 6.2 GB | 2.9 GB |
|  | 8 | 1.7 minutes | 1.6 minutes | 12 GB | 6 GB |
|  | 16 | 1.5 minutes | 1.3 minutes | More than 16 GB | 10 GB |
| 20 stores, 1,000 items, and two plans of their own | 4 | 5.7 minutes | 4.8 minutes | 7.5 GB | 3.5 GB |
|  | 8 | 4.4 minutes | 2.8 minutes | Not tried | 7 GB |
|  | 16 | 4.1 minutes | 2.5 minutes | Not tried | 12 GB |

The test PC has 4 cores, so only those times were measured. The times for 8 and 16 cores are worked out from how long each job took. The memory was measured with 7 and with 15 agents that took turns. After that, the slowest sums were written again, with the same results. On 4 cores the large files now take 4.1 minutes the first time and 3.7 minutes after that, and the shops 1.9 and 1.

**Over time.** After each run the swarm also writes a page about itself. It shows how long each run took and why some took longer, what held the last one up, which brains had a problem, and what your rules cost. There is an example in [experiments/running](../experiments/running), `python diary.py`: 14 weekly runs of made-up shops, in which we slowed things down and broke things on purpose. In 12 staged cases it named the right reason every time.

## What the tests showed

Most tests used made-up businesses, because then we know what is true: shops, a clinic, a farm, a gym, and companies with a planning system. Nothing had been tried on them before. For reading and forecasting, the names of all files and columns were hidden.

![In every test, at least 92 of 100 were right](images/tests.png)

*How often the brains were right. Each test used made-up businesses that were new to them*

| Question | What came out |
| --- | --- |
| **Can they forecast?** | They missed by 9.9% on average over the next 12 weeks. A simple average missed by 17.7% |
| **Do they know how good they are?** | Yes. They expected to miss by 10.9% |
| **Can they learn how a planning system works?** | In 20 made-up companies they worked its rules out from the files. On weeks that they had not learned from, at least 97.7% of the orders and shipments were right |
| **Do they see which things move alike?** | Without the list of product families, they found the families exactly in 4 of 10 shops and nearly in 3. In the other 3 they took two families together |
| **Do methods stay put?** | A number changed method 0.5 times a year instead of 5. That cost 0.2 points of accuracy |
| **Do many brains say the same as one?** | Yes, number for number, in all eight businesses |
| **Can they match codes that are written differently?** | Yes, in 228 of 230 cases, and without a false link |
| **Does a strange file stop a run?** | No. All 12 runs with one ended with a page, and with a question where one was needed |
| **Do they make use of a new file or column?** | Yes. In 38 cases they learned as much from it on the first run as brains that had it from the start |
| **Can they count, and turn pieces into m³ and containers?** | All 4,362 counts were right, and the m³ of the stock 1% off. The containers of the next eight weeks were 6.8% off, and 14.1% if all of the production plan were made |
| **Does a missing library stop a run?** | No. All 11 runs without one ended with a page. Without numpy or pandas it cannot start, and one sentence says what to type |

Short history is harder. With six months of it, the average miss went from 9.9% to 13.9%. The full results are in the [details](details.md).

## How it does against the best forecasters

Made-up data is tidier than real data. So the brains also played five forecasting competitions and nineteen public files with real numbers. This is where they stand in 13 of them on 26 December 2026, and the other eleven come after that.

![Better than the best or within 1% in 6 of 13, 2 to 8% behind in 5, further behind in 2](images/competitions.png)

*How far off each one was, compared with the best. That is the winner for M3, M4, M5, VN1 and VN2, and the best of 30 published methods for the others*

They are better than the best or within 1% of it in 6 of the 13, and 2 to 8% behind in 5 more. Further behind they are only in M5 (11%) and Rohlik sales (19%). The blue dots are on weeks that had been used before, so they are a hint and not a proof. The first fair test is the one that counts, and there VN1 and most of the large sales files were further behind. The reasons, the lessons from the winners and from Nicolas Vandeput, and what the brains took over from them are in [competitions and lessons](competitions.md).

**On files that nobody here had seen.** The newest version, with a small ready-made model in it, got eleven more public files that nobody had opened before, from hospitals to solar power. Over all eleven it came 8th, next to 30 well-known methods. The seven ahead of it are all large ready-made models. It was better than a naive forecast on every one of them.

**Version 1 on the same files.** It got them as a person would put them in a folder, and did as well as the test version: 5.6% off for the orders of warehouses, 10.0% for the departments of Walmart, 36.1% for the restaurants and 69.1% for the pasta. The first tries also brought ten mistakes to light that made-up files had never shown, such as a list in which the stores are simply numbered from 1. They are repaired.

## Small agents, tied together

Version 1 is built from small agents with one job each. None of them is clever by itself. What one agent writes down is what the next one starts from, and that makes them one brain.

![Thirty small agents that only share a folder](images/small-agents.png)

*The agents of version 1, by what they do*

- **One agent has one job**, in one file of at most about 300 lines.
- **Agents never call each other.** They read plain tables from the shared folder, and write plain tables to it.
- **Any agent can fail or be switched off**, and the run still ends with a page.
- **A new ability is a new agent, or replaces an old one.** It only stays if a test shows that it helps.

### What changes compared with the test version

The test version grew to about 12,000 lines in 39 files, and the biggest file has 1,173. That was fine for finding out what works. Version 1 began with less than half of that. With your directions, the separate pages and the supply chain it now has about 8,200 lines of Python, in small files.

|  | Agents |
| --- | --- |
| **Split** | The Reader: one opens files, one works out what each column is |
|  | The Maker, the biggest one: one makes forecasts, one works out how long things take, and one judges which method was best |
|  | The Memory: one keeps what was learned, one tests it again on new data |
| **Merge** | Scout, Maker and Challenger try methods in the same way. They become one Forecaster, with a quick and a detailed setting |
| **Simplify** | The Controller becomes a fixed order with a time limit, as a run takes a minute or two. The versions of a plan become dated folders |
| **Add** | A Counter and a Measurer, for simple questions: how many, how much and how large. A Successor, for items that take over from each other. Two agents that follow your directions, and seven for a supply chain |
| **Wait for version 2** | A plan for five years ahead, a second look at the advice, shelf life, moving stock between stores, and methods that evolve |

### Shared tools that can’t take everything down

Some code is needed by many agents, such as reading a table or working out a score. It is better to write that once. But then one mistake could stop all of them. I tried that on the test version: I broke 20 shared pieces of code on purpose, one at a time, and 14 of them stopped the whole run. So these are the rules for version 1:

- **Only dull tools are shared**: reading and writing tables, dates, scores, words and charts. Anything that decides is an agent. Nothing goes in until two agents need it.
- **A failure stays small.** If a tool fails on one number, only that number gets a very simple forecast that uses no shared tools, and the page says so.
- **Every change is tested before it is used.** The tools first have to get a small made-up business right. If they don’t, the swarm keeps using the last version that did.
- **The Story checker does its own sums** from your files, so a shared mistake is caught instead of confirmed.

**Does it hold?** In version 1, I let each of the 38 agents stop with an error, crash, hang or be switched off, and broke more than 200 shared functions one at a time. Every run ended with a page. Either the page said what went wrong, or it was as good as without the fault.

### Few libraries, and a way around each one

Python programs lean on libraries that other people wrote. One can be missing on a PC, or be there and not start. So the swarm uses only a few, and it can do without all of them except the first two:

| Library | What it is for | Without it |
| --- | --- | --- |
| **numpy and pandas** | Reading tables and doing sums | Nothing works. The swarm stops with one sentence that says what to type |
| **LightGBM** | The methods that learn from everything together | scikit-learn does the same work, if you have it. If not, the simpler methods do it alone |
| **onnxruntime** | The small ready-made model | The other methods do it alone |
| **psutil** | Seeing how much memory each agent takes | At most two agents work at once |

**Two went out, because they added too little.** SciPy did three sums that are now a few lines of our own code. It still comes along with LightGBM, and only the Splitter uses it. Without it, the page shows today’s split of the work and no cheaper one. A second one kept the history of your plans, and Python can do that by itself, just as fast. On Windows, setting up the swarm then took 37 packages and 83 MB, instead of 105 packages and 293 MB. With onnxruntime, which came later for the ready-made model, it is 45 packages and 102 MB.

**LightGBM stays, because it earns its place.** Without it, the forecast for the supermarkets was 17.7% off instead of 14.8%, for the online grocer 22.3% instead of 20.9%, and for the drug stores 15.8% instead of 15.2%. scikit-learn did about as well in its place, so one spare is enough.

**Does it work?** I took LightGBM, onnxruntime, scikit-learn, SciPy and psutil away, damaged them, and let them fail in the middle of their work. In the test version, four of eight such runs ended without a page. Now every run ends with one, and it says what is missing and what to type.

## What to build first

Version 1 is built. It was tested on made-up businesses and on public files with real sales. The parts for version 2 exist, but they still have to be put together in the same way.

1. **Version 1: see clearly.** The 38 small agents, on your own PC, for a folder of your own CSV and Excel files, as your systems export them. You set it up once with [conda](https://conda-forge.org/download), which takes two commands. It links the files, forecasts, remembers, shows what changed, and puts it on a few pages that begin with what to do first. If your files are about a supply chain, it also draws the network and works out what to buy and make. If they hold the plan of your planning system, it learns how that system works, and shows only the lines that it would plan differently. A file that is too hard gives a question, and the run goes on.
2. **Version 2: decide.** You add goals and limits. It weighs what to order, make, ship and hold against them, and says what lead time to plan with. This also brings “what if”, a second look at all advice, a plan for five years ahead, proposals for the plan, shelf life, and methods that evolve. The parts for this exist, and were tested on made-up companies or on public sales files.
3. **Version 3: more PCs.** Only if one is ever not enough.

## A trial, item changes and privacy

The last two are part of version 1. The trial is still a proposal.

### A trial next to your own plan

The brains first replay your last 12 weeks, so you see something on the first day. Then both plans are made for 8 weeks, from the same files on the same day. Yours runs the business. The plan of the brains is written down and locked, so nobody can change it afterwards.

| What is compared | The brains are better if |
| --- | --- |
| **Forecast**, for each item in each store, 4 weeks ahead | They are at least 10% less far off than your forecast, in at least 7 of the 8 weeks. If both were equally good, that would happen about once in 28 trials |
| **Lean** | The total is no further off than yours |
| **Empty shelves and stock** | They need less stock with no more empty shelves, or have fewer empty shelves with no more stock |
| **Calm** | Their orders jump up and down no more than yours |
| **Your time** | Checking them takes you less than half an hour a week |

The first one has to be won, and none of the others may be lost. If it is close, the trial goes on for 4 weeks. Eight weeks is too short to see all the orders arrive, so the stock part is played with your own planning rules and the sales that really came.

### Items that replace each other, and new items

- **One takes over from another.** If you have a list with the old item, the new one and the date, the brains use it. If not, they look for an item that fades out while another one starts, in the same family, in the same stores and at about the same level. If that is likely enough, the new item carries on with the history of the old one, and nothing more is expected of the old one. They also ask you once.
- **Brand-new items.** They start with the first weeks of earlier new items in their family, and with the season of the family. Their own sales take over week by week.

**How well does that work?** In ten made-up chains of shops they found 36 of the 40 items that took over from another, and none that was not there. The forecasts of brand-new items were 15.7% off, and 26.7% without this. An online grocer has 2,600 items that come and go all the time. There they saw that nearly all pairs were luck, because wrong dates gave almost as many.

### Your data stays apart from the code

The code is public. Your files, the memory, the plans and the record go in a private folder of their own, outside the folder with the code. The swarm refuses to start if the one is inside the other. After each run it can copy that folder to a second place that you choose, such as another disk. Once a month it tries whether the copy can really be read back.

**Nothing leaves your PC.** The swarm reads your files where they are, and no part of it uses the internet. Only the tests do that, to download the public files of the competitions. It was built with made-up and public files, and that stays so. Nobody else needs your files, the names of your columns or a picture of your page.

**If something goes wrong**, version 1 writes a small report without any name or value from your files, such as “The Reader could not finish a job: error in line 58 of cells.py”. You read it first, and then decide if you want to pass it on.

## Ten ideas for the pages

These are ideas, and not promises. Four of them have a first form in version 1.

| Idea | What you get | Now |
| --- | --- | --- |
| **1. What should I do first?** | A short list, with what is too late soonest at the top | A first form is in version 1. Ticking a line off, and looking back at what came of it, is not |
| **2. Where is it wrong?** | Every item in every store in one picture, by how long the stock lasts | Not built |
| **3. What must I buy, and how sure is that?** | What is surely needed, what may be, and by when to decide | In version 1 |
| **4. Why did it change?** | The time of year, promotions, empty shelves, and what is left that nothing explains | Not built |
| **5. What if things go differently?** | Move a slider, and see what it does to the stock and to empty shelves | Not built, except for a plant that stands still |
| **6. Can I just ask?** | Type a question in plain words. It knows the names in your files, and works without the internet | Not built |
| **7. What is coming, and when?** | The next six weeks side by side: what runs out, what comes in, and which promotions start | Not built |
| **8. Did it come true?** | What was said each month, next to what happened | Not built |
| **9. Who is going to read it?** | A short page for each reader | A page for each family or store is in version 1 |
| **10. How do I tell it what I want?** | Pick what you want, and it writes the line for you | The lines are in version 1. Picking them on a page is not |

## Better decisions, in version 2

Each of these works with a list from you if there is one. If not, the brains work the numbers out from the other files. They then say how sure they are, and you can correct them.

| What it adds | What it needs to know | How the brains find that out without a list |
| --- | --- | --- |
| **Slow and excess stock.** Says what will still be there when it should be gone, and what to stop ordering | How long is too long | From the shelf life. Without one, from how long the rest of the family usually lies in stock |
| **Moving stock between stores.** Only if one store runs out before its next truck, and another has more than it will sell | Do stores swap stock, and how long does it take? | One store goes down and another goes up by the same number, without a sale or a delivery |
| **Shelf life.** Nobody makes or orders more than what sells in time, counted from the day it was made | How long an item keeps, and how old each piece is already | They follow every batch through the files, and see at what age stock disappears without a sale. More below |
| **Items that affect each other.** If one is empty or on promotion, the other is planned higher or lower | Which ones | When one ran out, did the other sell more than expected? That has to fit far better on the right dates than on wrong ones |
| **Full loads.** Rounds to cases, pallets and trucks, and fills up with what is needed next | How many go in each | For cases and pallets, the largest number that all shipments are a multiple of. The brains do this already. For trucks, the most that ever left on one day, if many days stop there |
| **Returns.** Kept apart from sales, so that they do not lower the forecast | Which rows are returns | From numbers below zero, and from stock that comes in without a shipment. Also how many come back, and after how long |

### Shelf life starts when it is made

The clock mostly starts at the factory, and [planning systems count it that way too](https://learn.microsoft.com/en-us/dynamics365/supply-chain/master-planning/planning-optimization/shelf-life). So the brains look at the whole life of a product: the wait at the factory, the trip, the time in the warehouse, the truck, and only then the store.

![Only 3 of its 22 weeks are left when it reaches the store](images/shelf-life.png)

*A made-up item from the test below. The oldest pieces, as the brains worked them out*

**How old is everything?** If your files have batch numbers or expiry dates, the brains use those. If not, they follow what was made through the shipments, the stock and the sales, oldest first. In a test with five made-up companies that was 0.7 weeks off, for stock that was 18 weeks old on average.

**How long does it keep, and since when?** The brains guess, work out what should have gone out of date in which week, and hold that against the stock that really disappeared. For 55 of 120 items enough had gone out of date to tell. All 55 times they saw if the clock starts at the factory or in the store. The shelf life was exactly right 53 times, and a week off twice.

| The plan of the 41 items whose clock starts at the factory | Thrown away | Customers got what they wanted | Times it was made in three years |
| --- | --- | --- | --- |
| No limit | 18.6% | 97.7% | 17 |
| Counted from the day it arrived | 18.8% | 96.7% | 17 |
| **Counted from the day it was made** | **9.5%** | **99.8%** | 42 |

The price is that smaller amounts are made more often. If that is not possible, the brains show how much will be thrown away, and what a shorter trip would save. A customer who wants a certain time left on arrival is one more limit.
