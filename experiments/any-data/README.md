# Any data

Two small swarms that are told nothing about the files they get. The first works out what is in them, forecasts what comes next and remembers what it learned. The second turns the results into one page, and checks every sentence before anyone reads it. None of it is a language model.

They were tried on eight made-up businesses, from a chain of shops to a farm and a gym. No file name, heading or topic is built in.

```
conda env create -f ../../environment.yml       # once. Or without conda: pip install -r requirements.txt
conda activate dataagentswarm
python show.py shops            # from files to page in about 20 seconds. Open out/shops/page.html
python show.py gym --runs 3     # three runs, four weeks apart, so that there is something to remember
```

![The top of the example page](../../docs/images/example-page.png)

## What is in the folder

| File | What it does |
| --- | --- |
| `opening.py` | Opens a file, also if it is not quite a table. If that is too hard, it makes a question for you out of it |
| `linking.py` | The Linker: finds the columns in different files that hold the same things, also if the codes are written differently |
| `joining.py` | The Join checker: finds rows that match nothing, and things that are in a list twice |
| `codes.py` | Ways to write a code. The Linker and the Join checker share it |
| `reading.py` | Works out what each column is: a date, a thing, an amount that adds up, a level that is read at one moment, or something known ahead |
| `connecting.py` | Finds how the files connect: what goes in and out, what goes into what, which plan belongs to what, and which outside influences matter |
| `answering.py` | Answers "what comes next?" and "how long will it take?", and picks the method on days in the past with the rest hidden. With many things, first a quick look at a part of them |
| `carrying.py` | One of the methods: a vote on where a number is heading |
| `sharing.py` | One of the methods: a model that learns from all things at once. It needs LightGBM or scikit-learn, and is only tried if the others miss by more than 5%. What it looks at was chosen by a test: [features](../features) |
| `ready_made.py` | One of the methods: a small model that others have already trained on very many series. It needs onnxruntime. The file of the model is in [swarm/methods](../../swarm/methods). It is also averaged with the other methods, and has to win on earlier days |
| `totalling.py` | One of the methods: first the total of each group, for each day, and then the single things put right so that they add up to it. It needs LightGBM or scikit-learn too, and is tried last |
| `allocating.py` | Shares a number from above, such as a target for a region or a year, out over what is below it |
| `guarding.py` | The first gate. Puts each new file next to the last good one before anything else looks at it |
| `doubting.py` | Finds mistakes in lists, such as a case size that is ten times too large |
| `noticing.py` | Finds what was far from what was expected, and looks for the reason in the other files |
| `tracking.py` | Says what changed since last week or last month, and if that is more than usual |
| `slicing.py` | Cuts the results by family, shop, country and so on, and finds the slice that explains the most |
| `remembering.py` | Keeps the memory: one line for each belief, with a score that goes up and down with every new file |
| `versions.py`, `storing.py` | A history of every change to a plan, in one file that works like git: who proposed it, who said yes, and what came of it. It needs nothing but Python itself |
| `libraries.py` | Which libraries are there, and the way around each one that is not. `python libraries.py` says what is on your PC |
| `sums.py` | Three short sums, so that SciPy is not needed |
| `writing.py`, `paper.py` | Write the results as plain CSV files, for the second swarm |
| `telling.py` | Writes sentences, and next to each one a list of what it claims |
| `checking.py` | Works out every claim again from the files, with its own code |
| `graphs.py` | Draws several files in one graph, such as stock, sales and the forecast |
| `page.py` | Puts the sentences on one page that needs no internet, with the charts and tables folded underneath |
| `businesses.py` | Makes the eight made-up businesses, with the truth to mark against |
| `show.py` | Runs everything on one of the made-up businesses |
| `test_*.py` | The tests below |
| `results/` | What each test printed. `first-try.txt` is from before anything was fixed |

## What the tests showed

Every number here comes from made-up businesses that were not used to build or tune anything. What each test printed is in [results](results).

### Do they understand files they know nothing about?

Every file and column name was hidden. There are five versions of each business, with three years of history. The miss is over the next 12 weeks.

```
python test_brains.py --seeds 61 62 63 64 65 --ways plain messy "6 months"
```

| | Columns right | Connections found | False | Miss of a simple average | Miss of the brains |
| --- | --- | --- | --- | --- | --- |
| Shops | 165 of 165 | 20 of 20 | 0 | 21.5% | **7.7%** |
| Clinic | 146 of 150 | 24 of 25 | 1 | 15.4% | **7.3%** |
| Water | 154 of 155 | 20 of 20 | 0 | 19.9% | **12.9%** |
| Help desk | 130 of 130 | 19 of 20 | 0 | 6.9% | **5.3%** |
| Bike hire | 155 of 155 | 20 of 20 | 0 | 31.6% | **20.4%** |
| Farm | 170 of 175 | 15 of 20 | 0 | 22.3% | **14.8%** |
| Library | 198 of 200 | 25 of 25 | 0 | 10.2% | **3.1%** |
| Gym | 195 of 195 | 25 of 25 | 0 | 7.6% | **2.0%** |

- **They mostly know what they do not know.** Of the 12 columns that are missing from the table they were not sure about 11, and got one wrong. Of the 7 connections they asked about 6, five of them on the farm.
- **They are not tied to a topic.** Five of the eight businesses were new to them when they were first tried. That first try got 839 of 855 columns right and found 105 of 110 connections, with 6 false ones on the farm. What went wrong was fixed before the last round.
- **The layout makes no difference.** A file per year, months across the top, total rows, dollar signs and other date styles gave the same answers.
- **Short history is harder.** With six months of history the average miss over all forecasts went from 9.9% to 13.9%, and a simple average missed by 17.8%. They found 157 of the 175 connections and asked about 7, and 2 false ones appeared.

### What if one file writes its codes in its own way?

The brains match files by what is in the columns. That only works if a code is written in the same way everywhere: with SKU-1001 in one file and 1001 in the others, every link of that column is lost, and nobody notices. The Linker (`linking.py`) comes before the reader. It tries a few simple ways to tidy up a code, and uses the simplest one that makes the files fit.

```
python test_linking.py --seeds 146 147 148 149 150       # about four minutes
python test_linking.py --brains --seeds 146 147          # what it does to everything that comes after, about a minute
```

Five new versions of the eight businesses, with all headings hidden, and one thing wrong each time:

| What was wrong in one file | Cases | Linked before | With the Linker |
| --- | --- | --- | --- |
| A word in front of the code, such as SKU-1001 | 40 | 0% | **100%** |
| A name behind the code, such as 1001 blue 500 ml | 40 | 0% | **100%** |
| Both, in two different files | 35 | 16% | **100%** |
| Spaces, dots and dashes in the code | 40 | 5% | **95%** |
| Two codes in one column, such as S1-1001 | 40 | 0% | **100%** |
| Other codes, and a list that translates them | 35 | 0% | **100%** |
| Zeros in front | 10 | 100% | 100% |
| Nothing | 40 | 100% | 100%, and nothing was changed |

- **No false links**, and no amount or date was changed. In a round before this one, on other versions, it twice took an amount for a code. That was repaired, and these are the results after that.
- **Small numbers prove nothing.** Stores 1 to 20 and shelves 1 to 20 look the same. It goes by the headings, and asks if they do not help. Until somebody answers, the two are kept apart.
- **The files are checked before they are joined.** The Join checker counts the rows that match nothing, and finds things that are in a list twice, so that everything about them would count twice. It saw all 20 cases.
- **What comes after profits.** With other codes in one file, the brains found 51 of 70 connections. After the Linker it was 68, as many as with the files as they should be.
- **What it missed**: two files with codes such as 100.1, which look like a number with a decimal.

- **They are two small agents.** The Linker finds the columns that belong together. The Join checker comes after it, and is the one that finds what matches nothing and what is in a list twice.

Both are separate steps so far. `put_right` in the test shows how they go before `read`.

### Are the backtests honest?

The method for each number is chosen on four days in the past, with everything after them hidden. For all 280 forecasts together, the brains expected to miss by 10.9%. They really missed by 9.9%, and a simple average by 17.7%.

They were better than the simple average in 188 of the 280, the same in 54, and worse in 38.

### Can they share out a number from above?

A target is often made for a region, a family or a year. In a store it is of no use until somebody breaks it down. The brains have several ways to do that: by how much each thing sold lately, with or without the shape of the year, by the same time last year, or by their own forecasts. They go back to earlier days, share out the real total of what came next, and see which way comes closest to what each store really sold of each item. A region gets a way of its own if that was clearly closer.

```
python test_allocating.py --seeds 126 129 130 --processes 3
```

There are ten kinds of files with a target, such as one line for each region and month, a year as a heading, or a single number for next year. The brains are not told what they are. In three companies they understood all ten kinds each time, and what they shared out always added up to the target, in whole pieces.

With the real total of each region over the next 12 weeks, the sales of each item in each store were 10.1% to 11.2% off per four weeks. They had expected 9.8% to 10.3%. Shared out evenly it would have been 62% to 68%. [Real sales files](../competitions#sharing-a-number-from-above-out) are harder.

If two targets cannot both be true, because the regions add up to something else than the families, they use the first one, say so, and ask.

### From the top down, or from the bottom up?

The brains can forecast each thing and add those up, or forecast the total and share that out. For large files a model of the totals does the second part (`totalling.py`). For small ones there is now a simpler way. Tried on small parts of the real sales files:

- Purely from the top down was worse more often than not, and for restaurants by 12% to 18%.
- Choosing between many ways on four earlier days did not help either. Four days are too few to tell them apart.
- **Halfway between the two was steadily better.** So that is what they use for a file with few things, unless it did more than 3% worse on the earlier days.

On 35 parts of eight real files that had not been used for this, it was closer 13 times and further off 3 times. On average the single things were 1.7% closer, and the total 2.1%.

### Do they notice what no file explains?

```
python test_noticing.py --seeds 61 62 63 64 65
```

Every business has something from outside that pushes it up or down, such as promotions, the weather or holidays. The file about it was taken away. The brains still noticed when it was at work: 300 of their 332 strongest surprises were at the right time. By luck it would be 1 in 5. With the file back, the number of surprises fell from 1,362 to 229.

### Do they find groups by themselves?

```
python test_groups.py --seeds 61 62 63 64 65 66 67 68 69 70
```

The shops have three product families, and the file that says so was taken away. In four of ten versions the brains found the three families exactly, and in three more nearly: 93%, 95% and 98% of all pairs were right. In the other three they put two families together. That was right as well: those two really did rise and fall together, never more than 7% apart, while the next closest two were at least 16% apart.

### What if a file is missing?

```
python test_brains.py --seeds 61 62 --ways plain "one less" "one only"
```

Every file was taken away in turn, 156 times in all. No false connection appeared, and 945 of 986 answers stayed the same.

Every file was also tried on its own. Of 530 columns, 509 were still right, 17 were marked as not sure, and 4 were wrong.

### Do they change their mind when a new file or column comes in?

```
python test_new_fields.py --seeds 72
```

In 38 cases something that matters was hidden for three runs, such as the plan, the promotions or the weather. The brains drew their conclusions without it. Then it came in, with its past.

| On the first run with it | What it does was found | Miss of the numbers that hang on it |
| --- | --- | --- |
| Brains with a past without it | 48 | 5% |
| Brains that had it from the start | 48 | 5% |
| Brains without a memory | 48 | 5% |

Without it, they missed by 7%. So what they had learned before did not get in the way. That was not so at first: a new column with a plan was not seen as something new, and nobody looked at it. This test found that.

What you wrote in the memory yourself always counts. But if the new rows say otherwise three times in a row, you get a question about it.

### Does the memory help, and does it look after itself?

```
python test_memory.py --seeds 71 72
```

The brains ran once every four weeks for a year, in 16 made-up businesses. Each time they saw only what was in the files on that day.

| | Without a memory | With a memory |
| --- | --- | --- |
| Time for one run, on one CPU core | 8.3 seconds | **1.8 seconds** |
| How often a number changes method | 5.2 times a year | **0.5 times a year** |
| Miss over the next 12 weeks | **9.4%** | 9.6% |
| The same after a year, if only the last six months of the files are left | 14.6% | **10.8%** |
| If only the last three months are left | 18.8% | **12.0%** |

- **Staying with a method costs a little accuracy**: 0.2 points here. That is the price of a forecast that does not change its mind every month.
- **Wrong beliefs go away.** Of 118 that were put in on purpose, 21 were still believed after three months and 9 after a year.
- **When the world changes, the memory follows.** In one version of the year, plans were no longer followed and outside influences stopped working. Of 45 beliefs that stopped being true, 17 were still used after three months and 4 after seven. When everything went back to how it was, 36 of the 45 came back.
- **What a person changes stays that way.** All 32 deleted lines stayed away, and all 30 corrected lines were still used a year later.

### Does the storyteller tell the truth?

```
python test_story.py --seeds 61 62 63 64 65
```

Of 279 sentences, 252 passed the checker as they were, 19 were replaced by a simpler one, and 8 were left out. Then 1,985 mistakes were put in on purpose, one at a time:

| Mistake | Caught |
| --- | --- |
| Another size | 388 of 408 |
| Another thing, such as the wrong item | 150 of 155 |
| Up in place of down | 365 of 365 |
| Other weeks | 205 of 207 |
| Another reason | 32 of 32 |
| A number that comes from nowhere | 252 of 252 |
| A total that was counted twice | 135 of 135 |
| Two groups mixed up | 24 of 24 |
| A forecast that was changed later | 117 of 117 |
| Results of four weeks ago | 290 of 290 |

Most of the 27 that got through are about how far something was from what was expected. What to expect is partly a matter of opinion, so there the checker only asks for the same direction and about the same size.

The checker also found a real mistake in the analysis. In the clinic it kept turning down surprises, and it was right: the weekly flu numbers were only used on Mondays.

## Limits

- **The data is made up**, and tidier than real data. The tables on this page were made before the changes of 24 December 2026. Most of those tests were done again after them, with other made-up businesses, and gave the same picture.
- **The businesses are small**, with up to 100 pairs of store and item. [Running the brains](../running) has full-size runs, with 20 stores and 1,000 items.
- **Real sales are harder.** [Competitions](../competitions) shows what happened on 13 sets of real files, next to the best forecasters.
- **The checker cannot check a forecast.** It checks that the sentence matches the forecast, and that the forecast was made from today's files.
- **Reasons are clues, not proof.** "Stock had run out" means that it was empty at the time, not that nothing else happened.
