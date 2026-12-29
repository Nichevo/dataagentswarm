# DataAgentSwarm

A swarm of small programs, called brains. They read a folder of data files, work out for themselves what is in them, and tell you what is going on and what comes next. They are ordinary code and not a language model, and they run on one normal PC without a graphics card.

Nobody tells them what the data is about, so they are not tied to any topic. Supply chain is one example. It is not built in.

**Status: version 1 works on a folder of your own CSV and Excel files, on one PC.** So far it was only tested on made-up businesses and on public files with real sales. It shows what is going on and what comes next. If your files are about a supply chain, it also draws the network, and says what to buy and make, how sure that is, and what to do first. Deciding stays with you.

![Who passes what to whom](docs/images/parts.png)

## Use it on your own files

You need conda. If you don't have it yet, [Miniforge](https://conda-forge.org/download) is a small and free one. Open its prompt in the folder of this repository, and type:

```
conda env create
conda activate dataagentswarm
python -m swarm FILES KEEP
```

- The first line only has to be done once. It reads [environment.yml](environment.yml) and downloads about 100 MB on Windows or a Mac, and 150 MB on Linux. The small ready-made model (22 MB) is already in this repository.
- `FILES` is the folder with your CSV and Excel files, such as `C:\data\files`. Folders inside it count too. The files are only read, and never changed.
- `KEEP` is a private folder for everything that the swarm makes and remembers, such as `C:\data\swarm`. It is made if it is not there, and it cannot be the folder with your files itself. This code is public, so the swarm refuses to start if one of the two folders is inside this one. Use a private folder of its own for each set of files: if it finds other files than last time, it begins again.

Then open `page.html` in your private folder. Nothing leaves your PC. If you put newer files in the folder, start it again in the same way.

![The first page for a made-up chain of shops: what to do first, what stands out, links to the dashboard, to the network, to what to buy and to how sure it is, and a table with a page for each family of items](docs/images/start.png)

This first page is a small one, with what to look at first. Tap a line for its chart and numbers. The rest is a click away, in the folder `pages` next to it:

- **The dashboard**, with every number and every line about it.
- **A page for each family**, or whatever other names your numbers have, such as each store or each ward. It holds nothing about the others, so you can give it to whoever needs it.
- **The network** and **What to buy and make**, if your files are about a supply chain. See [below](#if-your-files-are-about-a-supply-chain).
- **How your files were read.** The first lines of each file, what every column was taken for, and what was left out and why. Look at this page first: half a minute is enough to see if something was read in the wrong way. If so, the first page says it too.
- **How sure is it?** How far off the forecasts usually are, what the swarm believes about your files, and how all of it was checked.

![The dashboard for the same shops: a row of filters, a card for each number, a large chart, and the lines that stand out next to it](docs/images/page.png)

On the dashboard there is a card for each number, with how it is now, how it was before, and what comes next. Pick stores, items or whatever names your files have, and the cards, the chart, the table and the lines that stand out all follow. Tap a card for a closer look, put another number next to it, or split it by any kind of name. The rows of the table can be saved for Excel. What you picked is also in the address of the page, so a bookmark brings it back.

### Which files it can read

You can take them as your systems export them. The swarm turns them around by itself:

| | |
| --- | --- |
| Kinds of files | CSV and text with any sign between the columns, and Excel, where every sheet with a table counts. Two heading lines, a title above the table and totals in between are fine |
| One line for | a day, a week, a month, a quarter or a year, or for an order. A column for each week or month works as well, and so does a line for each kind of number, such as sales, stock and forecast |
| Dates | `2026-01-31`, `31/01/2026`, `31 Jan 2026`, `20260131`, `Jan-26`, `W05 2026`, `2026-W05`, `01.2026`, `Q1 2026`, a year and a week in two columns, and more |
| Numbers | `1,234.5`, `1.234,5`, `1 234,5`, `12-`, `(12)` and `25 PCS` |
| Parts of one table | A file for each year or each store is put together. The heads and the lines of orders, in two files, are too |
| Without a date | A list of what is in stock now counts as today |

What it cannot make sense of becomes a question, and the rest goes on.

To try it first, let it make up the files of a chain of shops. The other businesses are network, clinic, water, help desk, bike hire, farm, library and gym:

```
python tests/made_up.py shops ../try
python -m swarm ../try/shops ../try/swarm
```

### If your files are about a supply chain

Nobody has to say so. The swarm tries every way to read the files, and a supply chain is the only one in which the stock adds up: what came in, minus what went out, is what it changed by. It takes files with stock, with sales or production, and with what was sent, all of them with dates. Recipes, countries, freight, prices and costs are used if they are there. Then the first page begins with what to do first, and there are two more pages:

![The network of a made-up company: suppliers, plants, warehouses and stores with lines between them, and next to it what one plant makes](docs/images/network.png)

- **The network.** Who makes what, who sends what to whom, by sea, air, rail or road, and how long each way takes. Tap a place to see everything before and after it. If the files say what things cost, you can look at a cheaper split of the work, and see what customers would miss if a plant stood still for six weeks.
- **What to buy and make.** For each thing: what is needed in nearly every future, what may be needed on top of that, and by when to decide. It is worked back from what customers should want, through the stock, what is on the way, recipes and lead times. The next half year is played 60 times, each time with other sales and other arrivals. That gives the range.

![A table of materials to buy, each with a bar for what is surely needed and what may be needed, and a chart that adds it up from week to week](docs/images/to-buy.png)

`python tests/made_up.py network ../try` makes up a company with 25 places in eight countries.

### If you already have a planning system

Put its plan in the folder too, as it comes out of the system: the DRP plan for what goes to each store, the MRP plan for what is made and bought, or one of the two. The swarm finds the plan by itself, because its stock adds up from week to week. Then it works out how your system thinks: how much safety stock it keeps, how many weeks one order covers, by which cases it rounds, how long things take, which weeks can no longer change, and how one plan feeds the other. It checks that by writing your whole plan again with those rules.

![Next to your own plan: why some lines would come out differently, and a table of only those lines](docs/images/own-plan.png)

The page **Next to your own plan** then shows only the lines where your own system would have made something else, if it had known what is in your files:

- **The forecast in it leans.** For example, it is a third too high for all drinks, and it was so before. The new amounts are what your system would make of the forecast put right. If the earlier forecasts were not wrong in the same way, somebody may know more than the files, so it is only a question.
- **Things take longer than it says.** For example, the plan counts on three weeks to a store, and it was four for all of the last year.
- **Somebody changed a line by hand**, so that it no longer follows the rules of the rest. It cannot see that everywhere: a change that the rules could have made as well does not stand out.

Tap a line to see both plans week by week, or save the lines for Excel. The swarm changes nothing in your system. The page also says how it thinks your system works, and which number it compared your forecast with, so you can see if it got something wrong. If the rules cannot be found, the page and the questions say so.

### Too much stock, and what came of earlier runs

Two things come with every run in which they can be worked out.

- **Too much stock.** The usual rule is “more than twelve weeks of what was sold lately”. That rule names everything that is bought in before its season, and misses what is about to stop selling. The swarm asks something else: what is still there after the weeks that the forecast covers, even if sales come out at the high end? How high that end is, it takes from how far its own forecasts were off on earlier days. It also names what did not sell for a quarter of a year while it was in stock all that time. The largest ones are under **What to do first**, each with how often such a line was right on earlier days, and all of them are in `too_much.csv`. A list that was mostly wrong on earlier days is not shown. A delivery that is many times the usual size first gets a question, like any file that looks wrong, and counts once you say that it is right.
- **Did it come true?** Every run keeps what it told you. A later run puts that next to what really came: the total, thing by thing, and next to the simplest rule, which is “the same as the last quarter”. It says how often the range held, how many of the things that it said would run out did, how many ran out without a warning, and how much of what it called too much was really left. It is on the page **How sure is it?**, and in `came_true.csv`. It needs nothing from you, except that the folder of earlier runs stays where it is.

### What is in your private folder

| | |
| --- | --- |
| `page.html`, `pages` | The first page, and the pages that it leads to. They work without the internet. The dashboard holds every number for every store and item, so only give it to people who may see all of that |
| `questions.csv` | What the swarm could not find out. Write your answer in the last column if you like, such as “yes”, “no” or “Yes, we stopped that export”. The run never waits for it |
| `directions.csv` | What you want, line by line. See [below](#give-it-directions) |
| `memory.csv` | What it learned, with a score for each line. Write “no” in the column `yours` if a line is wrong, or what is right. You can also take a line out |
| `settings.csv` | How far to look ahead, how long a run may take, how many agents may work at the same time, which agents or methods are not allowed, `dates` (`day first`, or `month first` if you write 5 January as 01/05), `year begins` (the month in which your financial year starts, such as `July`, or `FY2026 = July 2025`), `pages` (`separate`, `one file`, or the names that should get a page each, such as `store`), and `copy to`: a second place, such as another disk, where a copy of all this goes after each run |
| `runs` | A folder for each run, with every table that the agents wrote, such as `too_much.csv` and `came_true.csv`. The `page.html` in it holds everything in one file, so that is the one to mail. `report.txt` in it says how the run went, without a single name or value out of your files |
| `last-seen`, `good-tools` | For the swarm itself |

You can have all of these files open during a run. The swarm never waits for them and never writes over what you typed. If Excel holds a file at the end of a run, the new version is put next to it, such as `memory-new.csv`, the page says so, and the next run puts the two together. What you type during a run counts from the next run on.

### Dates, and small mistakes in your files

Nearly every file has a few things in it that are not right. One of them should not spoil the rest, and you should be able to see what was done about it. That is on the page **How your files were read**.

- **Dates can be written in nearly any way**, such as 05/01/2026, 20260105, 5-Jan-26 or 2026-01-05 14:30, also more than one way in a file. 05/01/2026 is 5 January, unless other dates show that the month comes first: 01/25/2026 can only be January. If a column does not show it, the other columns count, then the other files, and then `dates` in `settings.csv`.
- **A date that cannot be right**, such as 31/02/2026, or 2027 on a single line while all others end last week, counts as empty, and you get a question. So does a number that is a thousand times as large as nearly all others.
- **5-Jan without a year**, as Excel often saves it, gets the year that fits best, and you get a question. For more than eleven months nobody can tell, so then it only asks.
- **Lines that are there twice** count once, empty lines do not count, and a word between numbers, such as “TBC”, is an empty cell.
- **A whole file that looks wrong** waits for your answer, and until then the last good one is used. The other files with dates wait with it, because they belong together, and the top of the page says so.
- **A file that is not there this time** does not hold the others up. The one of last time is used until you say that it is gone for good.
- **A copy of a file**, or an older export of it in a folder such as `old`, is left out if every line of it is in the newer one.
- **A zip or gz file** is opened, and the CSV, text and Excel files in it are read like any other. One that does not open, or a kind that the swarm cannot read, gets a question. It is never passed over without a word.
- **Numbers can be written as 1,234.50, 1.234,50, 1 234,50 or 1'234.50.**
- **Periods of a financial year**, such as FY2026 P03, P3 FY26, FY2025/26-P03 or FY26 Q2, become the first day of that period. A year starts in January unless `year begins` in `settings.csv` says otherwise, and the swarm asks once if it does not.
- **Names stay as they are**, also with a comma, a quote or other signs in them.

### Give it directions

The swarm works things out by itself, so all of this is optional.

**Say it in a line.** `directions.csv` in your private folder is made by the first run, with an example of each kind. One line is one wish:

| do | number | who | value | from | until | What happens |
| --- | --- | --- | --- | --- | --- | --- |
| focus on | | North | | | | The dashboard opens with it, and it gets lines of its own |
| leave out | | store 7 | | | | It is taken out of everything |
| stay quiet about | deliveries | | | | | No lines about it. The numbers stay on the dashboard |
| expect a change | sales | snacks | +10% | 1 Dec 2026 | 31 Dec 2026 | The forecast goes up by that much |
| keep a total | sales | North | 12000 | Jan 2027 | Mar 2027 | The forecast for those months adds up to it, shared out over stores and items |
| sells like | sales | item 2001 | item 1001, 80% | 1 Feb 2027 | | Something new gets the forecast of something else, or a part of it |
| replaces | sales | item 2002 | item 1002 | 1 Feb 2027 | | The old one ends, and the new one goes on where it was |
| stops | sales | item 1003 | | 31 Jan 2027 | | Nothing after that day |
| tell me when | stock | each item | below 20 | | | A line at the top if it gets there, now or in the forecast |

Use the names in your own files. Everything but `do` can stay empty if it does not matter: no `who` is everything, and no dates is from now on. If a day can be read in two ways, the day comes before the month. After the run, the column `understood` next to your line says what the swarm made of it, and the page has a part called “Your directions”. A line that it cannot follow is never guessed: it says what is wrong, and often what you may have meant. It also says what the forecast was without your line. Numbers that follow another one go along, such as the stock with the sales.

**Or in one of these other ways:**

| You want to | Do this |
| --- | --- |
| Look at one part, such as one family or region | Put only those files in a folder, and give it a private folder of its own |
| Tell it what is coming | Add a file with dates in the future, such as planned promotions, holidays or your own forecast. It checks on the past how much each one matters, and corrects a forecast that is always too high or too low |
| Look further ahead or less far | `days ahead` in `settings.csv` |
| Rule out a method or an agent | `not allowed` and `switched off` in `settings.csv`, separated by commas. `memory.csv` and the tables in `runs` have the names |
| Say what counts | `what counts` in `settings.csv`. Normally it is `the total of four weeks`: those have to be right, and a forecast may not lean to one side, because stock needs that. With `every single number` it only counts how far off each day or week is, as in most competitions. It is best to say this before the first run, because a method that has the job keeps it until another one is much better |
| Say that something is wrong | “no” in the column `yours` of that line in `memory.csv` |
| Choose the method yourself | Its name in the column `yours` of a line that starts with `method` |
| Say what kind of column it is | `amount` (adds up), `level` (a reading) or `ahead` (known in advance) in the column `yours` of a line that starts with `column`. If the swarm was not sure there is no line yet, so add one with `kind`, `about` and `yours` |
| Answer a question | The last column of `questions.csv` |

What you change in the memory, and your lines in `directions.csv`, also hold in later runs until you take them out.

### How it is put together

Every agent is one file in [swarm/agents](swarm/agents) with one job. The first lines of the file say what it reads, what it writes and what it cares about. Agents never call each other. They read plain tables from the folder of the run and write their own, and [folder.py](swarm/tools/folder.py) has a list of all those tables.

| | |
| --- | --- |
| Reading | Opener, Date reader, Arranger, Linker, Reader, Guard, List checker, Join checker, Listener |
| Finding out | Connector, Timer, Successor, Counter, Measurer, Rule learner |
| Drawing the network | Mapper, Map checker |
| Looking ahead | Judge, Forecaster, Adjuster, Prober, Shipper, Planner, Rehearser, Stock watcher, Excess finder |
| Advising | Splitter, Comparer, Adviser |
| Learning | Examiner, Tracker, Memory, Scorekeeper |
| Telling | Slicer, Storyteller, Story checker, Dashboard maker, Dashboard checker |

The [Runner](swarm/runner.py) starts them in a fixed order with a time limit. As many work at the same time as your PC has cores, less one, as long as there is enough memory. What several agents need is in [swarm/tools](swarm/tools), and the forecast methods are in [swarm/methods](swarm/methods). To change the swarm, change one agent, or add one and put its name in the Runner.

## The idea

- **Simple, but adaptable.** The agents know a handful of basic kinds of data, such as "adds up over time" and "a reading at one moment". They work out the rest from the numbers.
- **They build their own understanding.** They guess how files fit together, test the guess, and keep it only if it holds up. When something surprises them, they look for the reason in the other files.
- **They remember, and mark themselves.** What they learned is in one small table. Every new file puts each line to the test. You can correct or delete any line, but you never have to.
- **Any agent can fail.** Then the others work with what there is, and the page says what is missing.
- **Small jobs.** An agent only holds what it needs for the job at hand, so more of them fit in your PC. A job that turns out to take long is cut in parts. Agents with nothing to do each take one, and the result is exactly the same as if one agent had done it all.
- **They ask, and carry on.** What is too hard becomes a question for you, and the rest of the run goes on.
- **Few libraries.** Only numpy and pandas are needed. If another one is missing or does not start, the agents go around it.
- **They average.** Different methods make different mistakes. So the average of a pattern, a model that learned from all of your numbers, and a [ready-made model](swarm/methods/ready.py) that has seen thousands of other series is tried too, and the forecast that counts averages several runs.
- **No cheating.** Methods are chosen on days in the past with the rest hidden. A method that has the job keeps it until another one is clearly better.
- **Telling is separate from working out.** A storyteller writes a few plain sentences. Checkers work out every number in them, and those on the dashboard, again from your files before you see them.
- **People decide.** The swarm explains. It never places an order.

## Read more

| | |
| --- | --- |
| [The plan](docs/plan.md) | Start here. Short, with a picture for each part |
| [Details](docs/details.md) | The reasons behind it, longer lists, and what could go wrong |
| [Controls](docs/controls.md) | Who decides, what is checked at each gate, and what is written down |
| [Competitions and lessons](docs/competitions.md) | How the brains do against the best forecasters, and what holds them back |
| [What the experiments showed](docs/experiments.md) | The results of all the tests that came before each part |
| [Supply chain example](docs/supply-chain.md) | How much to order, make, ship and hold, and what lead time to plan with |

## What the tests of version 1 showed

Made-up businesses are tidier than real data. So it was also tested on eight public files with real sales, which brought ten mistakes to light that the made-up ones had never shown. They are repaired, but files of your own may well show the next one. Its forecast methods then got eleven more public files that nobody here had opened before, and came [8th among 31 methods](docs/competitions.md#eleven-files-the-swarm-had-never-seen).

| Question | Result |
| --- | --- |
| How close are the forecasts? | In eight made-up businesses with new numbers, 7.9% off. On real files, 5.6% off for the orders of warehouses, 10.0% for the departments of Walmart, 36.1% for the visitors of restaurants and 69.1% for single kinds of pasta in a shop. The best of 30 published methods had 5.5%, 9.3%, 35.4% and 68.9%. All results are in [Competitions and lessons](docs/competitions.md) |
| Does it read files as other systems write them? | The same shops were written in 68 layouts, such as an Excel report with a column for each week, a pivot table, orders in two files, or a “-” or NULL in every cell without a number. On four new sets of shops all 68 were read right. With one line a month in place of a week, what has to be bought in a network was 32% off, against 104% if you order the same again |
| Does it read every date right? | The files of made-up shops were written with 100 kinds of dates: many ways to write a day, two ways in one column, days and months changed over by Excel, no year, and places in a warehouse such as 04-11-02 that only look like dates. The first version read 58 of the first 96 right. Now all 100 are read right, also on new shops, and four of them are periods of a financial year such as FY2026 P03 |
| Does everyday use trip it up? | Fifteen things that happen when somebody simply uses it, such as a name with a comma in it, a copy of a file in the folder, a file that is missing one week, or “Yes, that is right” as an answer. Before this review 12 of them went wrong, most of them without a word on the page. Now none does |
| Does a small mistake do harm? | One at a time, 122 small mistakes were put in good files, such as a date in the wrong year, a line that is there twice, a loose quote or empty lines at the bottom. The rest of the numbers has to stay as it was. In the version before, 24 of them did harm, and now none does. Of 96 more in the files of eight other kinds of businesses it was 17, and now none |
| How sure is a forecast? | Every chart has a shaded area that should hold 8 out of 10 weeks. On 16 new made-up businesses it held 83%, and on real sales 82% for each department in each shop of Walmart. A range as wide as the average miss would have held 38% and 62% |
| What if there were no promotions, or many? | The page says what the same forecast would be then. On 9 new made-up businesses, where the truth is known, all 18 answers were right within 2.3 points |
| Does every run end with a page? | Yes. Each of the 38 agents was made to stop with an error, to crash and to hang, and was switched off. The shared functions were broken one at a time, in two ways. All 23 folders with strange files, such as an empty one or one with no dates at all, had a page too. So did all 16 runs with an extra library missing, damaged or failing halfway. Without numpy or pandas it cannot start, and one sentence says what to type |
| Is the story true? | The Story checker confirmed all 359 lines that were true, and caught 716 of 717 that were spoiled on purpose |
| Are the numbers on the dashboard right? | In a real browser, with all kinds of filters, all 2,980 numbers for eight made-up businesses agreed with sums in Python, on one page and on 36 separate ones, and so did all 1,065 for three public files. The Dashboard checker stopped 302 of 303 numbers that were spoiled on purpose |
| Does it do what a person asks? | On eight new businesses all 134 checks were right: each kind of line was followed, the forecast added up to what was asked, and 16 lines that made no sense were explained and not guessed |
| Does it understand a supply chain? | In 32 new made-up networks it found 99.7% of who sends what to whom, and made nothing up. What has to be bought in the next half year was 27% off, against 85% if you order the same again. The range that should hold 80% held 79%. When it gave a chance of 46% that something runs out, it ran out in 50% |
| Does it understand your planning system? | In 20 made-up companies that it had not seen before, it wrote 99.9% of the plans for the stores again exactly, and 97.9% of the plans for making and buying. Of the lines that it would change, 87% were closer to what the system would have planned with the right input. It showed 67% of the lines that should change. It found 35 of 40 product families with a wrong forecast, 160 of 176 late stores and parts, and 9 of 18 lines that somebody had changed by hand. Two of the 20 got no lines, because their plans were by month and their columns had names that said nothing |
| Is a cheaper split of the work really cheaper? | On twelve of those networks it said 8.2%, and a year later 7.3% was saved. It also said that customers would miss 3.5% if everything changes in a day, and they missed 3.4%. These networks were drawn at random, so a real company should expect to save less |
| Can a file stay open in Excel? | Yes. In 1,000 rounds a made-up person typed in the memory, the questions and the settings before, during and after runs. Nothing they typed was lost, and no run stopped |
| Does it notice a damaged file? | 264 of 270 were stopped or put right. Of 144 normal weeks, 6 were held back without need, with a question: hardly any repairs in a workshop, and one kind missing in a short list |
| When does what is on its way arrive? | On 99,000 real parcels in Brazil, the range that should hold 80% of the arrivals held 88%. The likely day was 5.4 days off, and the day promised to the customer 12.4. How many come in one week is still too sure of itself: that range held 8 times out of 19 |
| Does it see too much stock? | On four new sets of made-up shops, in which 96 things went wrong (sales fell, something was no longer wanted, a delivery was far too large), 99% of its 110 lines were right, and it had 89 of the 96. The usual rule of twelve weeks had 159 lines, of which 68% were right, and 38 of the wrong ones were about things that are bought in before their season. In ordinary shops it named 4 of 100 things, all four rightly, and in seven other kinds of businesses nothing |
| Does it say honestly what came of earlier runs? | On a made-up chain of shops with runs on five days, all 8 checks were right. Every line about an earlier run agreed with sums from files that the swarm never got: what it had said, what came, how far off it was thing by thing, whether the range held, and how many of the things on its list really ran out. In all four looks back its forecast of the sales was closer than the simplest rule |
| Does it notice that a new item replaced an old one? | 36 of 40 were found, and none that was not there. Forecasts of brand-new items were 15.7% off instead of 26.7% |
| How long does it take? | For 500 items in 20 stores with three years of days, 1.9 minutes the first time and 1 minute after that, with 2.9 GB of memory for all agents together. That is on a PC with 4 cores. A supply chain with 1,000 items, 20 stores, two plans and 3.7 million lines in all took 4.1 minutes, then 3.7, and 3.5 GB. With 16 cores that should be about 2.5 minutes at most, and 12 GB. That is worked out from how long each job took, and not measured |
| Do more agents say the same? | Yes. Three made-up companies gave exactly the same tables with one agent as with three that did parts of each other's jobs, also when every helper stopped with an error or crashed. So did two larger ones with 15 agents at the same time |

The tests are in [tests](tests), and each one says at the top how to start it:

| | |
| --- | --- |
| [made_up.py](tests/made_up.py) | Makes up the files of eight kinds of businesses |
| [test_faults.py](tests/test_faults.py) | Breaks one agent or one shared function at a time |
| [test_helpers.py](tests/test_helpers.py) | Agents that do parts of each other's jobs: is the result the same, and what if a helper fails? |
| [test_layouts.py](tests/test_layouts.py) | The same shops in 68 layouts, as planning systems and Excel write them |
| [test_dates.py](tests/test_dates.py) | The same files with 100 kinds of dates: is every date the day that it was? |
| [test_small_mistakes.py](tests/test_small_mistakes.py) | One small mistake at a time in good files: does everything else stay as it was? |
| [test_everyday.py](tests/test_everyday.py) | What happens when somebody simply uses it: a name with a comma in it, a copy of a file, a file that is not there one week, an answer in a whole sentence |
| [test_excess.py](tests/test_excess.py) | Shops in which a few things have far too much stock: are the lines right, and better than the usual rule of twelve weeks? |
| [test_looking_back.py](tests/test_looking_back.py) | Runs on five days in a row: does a later run say rightly what came of the earlier ones? |
| [test_strange_files.py](tests/test_strange_files.py) | Files that are empty, cut off, locked or no table at all |
| [test_libraries.py](tests/test_libraries.py) | A library is missing, damaged or fails |
| [test_bad_files.py](tests/test_bad_files.py) | Files that open well, but are wrong inside |
| [test_weeks.py](tests/test_weeks.py) | Several weeks in a row: does it remember, and does it listen to a person? |
| [test_directions.py](tests/test_directions.py) | Each way in which a person can give directions: is it followed? |
| [test_wishes.py](tests/test_wishes.py) | Lines in `directions.csv`, also strange ones: is each followed, and does the forecast add up afterwards? |
| [test_codes.py](tests/test_codes.py) | Numbers that could be something else: stores numbered from 0, 5 pieces sold, codes with a few letters in between, and forecasts that are far off |
| [test_item_changes.py](tests/test_item_changes.py) | Items that replace each other, and brand-new ones |
| [test_ranges.py](tests/test_ranges.py) | Does the range around a forecast hold as often as it says? |
| [test_other_plans.py](tests/test_other_plans.py) | Without promotions, or with many: does the forecast change as much as it should? |
| [test_story.py](tests/test_story.py) | Lines of the story that are spoiled on purpose |
| [test_pages.py](tests/test_pages.py) | Do the separate pages follow the settings, and does every link lead somewhere? |
| [test_dashboard.py](tests/test_dashboard.py) | The numbers on the dashboard, in a real browser with all kinds of filters, and numbers that are spoiled on purpose |
| [test_network.py](tests/test_network.py) | Networks that go on for a year after today: is the map right, is the plan right, and is a cheaper split really cheaper? |
| [test_theirs.py](tests/test_theirs.py) | Companies with a planning system of their own: are its rules found, and are the lines that would be different really better? |
| [test_supply.py](tests/test_supply.py) | The pages about the network and what to buy, in a real browser, with a click on everything |
| [test_parcels.py](tests/test_parcels.py) | Parcels that are on their way: when will each one be there, and which will never come? Also on 99,000 real ones, which you download yourself |
| [test_open_files.py](tests/test_open_files.py) | Somebody has the memory, the questions or the settings open, and types in them before, during and after a run |
| [test_windows.py](tests/test_windows.py) | The same on a real Windows PC, where Windows itself says that a file is open |
| [test_public.py](tests/test_public.py) | Public files with real sales. They are downloaded, and are not in this repository |
| [speed.py](tests/speed.py) | How long a large folder takes |

Every change is also tried on a new Windows PC before it gets in, with [these steps](.github/workflows/try.yml).

Before that, many [experiments](docs/experiments.md) tried out each part, also those for version 2.

## Data and privacy

This repository is public. Real data never belongs in it: `.gitignore` blocks CSV, Excel, Parquet and database files, and every example uses made-up numbers. The swarm reads files on your own PC and sends nothing anywhere. Nobody has to share a file, a column name or a screenshot to use it or to get it repaired.
