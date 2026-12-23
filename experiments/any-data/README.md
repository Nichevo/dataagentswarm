# Any data

Two small swarms that are told nothing about the files they get. The first works out what is in them, forecasts what comes next and remembers what it learned. The second turns the results into one page, and checks every sentence before anyone reads it. None of it is a language model.

They were tried on eight made-up businesses, from a chain of shops to a farm and a gym. No file name, heading or topic is built in.

```
pip install -r requirements.txt
python show.py shops            # from files to page in about 20 seconds. Open out/shops/page.html
python show.py gym --runs 3     # three runs, four weeks apart, so that there is something to remember
```

![The top of the example page](../../docs/images/example-page.png)

## What is in the folder

| File | What it does |
| --- | --- |
| `reading.py` | Works out what each column is: a date, a thing, an amount that adds up, a level that is read at one moment, or something known ahead |
| `connecting.py` | Finds how the files connect: what goes in and out, what goes into what, which plan belongs to what, and which outside influences matter |
| `answering.py` | Answers "what comes next?" and "how long will it take?", and picks the method on days in the past with the rest hidden |
| `noticing.py` | Finds what was far from what was expected, and looks for the reason in the other files |
| `remembering.py` | Keeps the memory: one line for each belief, with a score that goes up and down with every new file |
| `writing.py` | Writes the results as plain CSV files, for the second swarm |
| `telling.py` | Writes sentences, and next to each one a list of what it claims |
| `checking.py` | Works out every claim again from the files, with its own code |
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
python test_brains.py --seeds 41 42 43 44 45 --ways plain messy "6 months"
```

| | Columns right | Connections found | False | Miss of a simple average | Miss of the brains |
| --- | --- | --- | --- | --- | --- |
| Shops | 165 of 165 | 20 of 20 | 0 | 21.1% | **7.7%** |
| Clinic | 148 of 150 | 23 of 25 | 2 | 18.0% | **10.4%** |
| Water | 152 of 155 | 20 of 20 | 0 | 17.4% | **13.9%** |
| Help desk | 130 of 130 | 19 of 20 | 0 | 7.2% | **5.9%** |
| Bike hire | 155 of 155 | 20 of 20 | 0 | 24.6% | **16.2%** |
| Farm | 174 of 175 | 15 of 20 | 0 | 21.9% | **17.5%** |
| Library | 198 of 200 | 25 of 25 | 0 | 9.5% | **3.3%** |
| Gym | 195 of 195 | 25 of 25 | 0 | 5.9% | **2.9%** |

- **They mostly know what they do not know.** Of the 8 columns that are missing from the table they were not sure about 7, and got one wrong. Of the 8 connections they asked about 6, five of them on the farm.
- **They are not tied to a topic.** Five of the eight businesses were new to them when they were first tried. That first try got 839 of 855 columns right and found 105 of 110 connections, with 6 false ones on the farm. What went wrong was fixed before the last round.
- **The layout makes no difference.** A file per year, months across the top, total rows, dollar signs and other date styles gave the same answers.
- **Short history is harder.** With six months of history the average miss over all forecasts went from 10.3% to 14.0%. They found 139 of the 175 connections, and 7 false ones. For water, the farm and bike hire they were then only about as good as a simple average.

### Are the backtests honest?

The method for each number is chosen on four days in the past, with everything after them hidden. For all 280 forecasts together, the brains expected to miss by 10.4%. They really missed by 10.3%, and a simple average by 16.1%.

They beat the simple average in 177 of the 280, stayed with it in 62, and were clearly worse in 24.

### Do they notice what no file explains?

```
python test_noticing.py --seeds 41 42 43 44 45
```

Every business has something from outside that pushes it up or down, such as promotions, the weather or holidays. The file about it was taken away. The brains still noticed when it was at work: 291 of their 318 strongest surprises were at the right time. By luck it would be 1 in 5. With the file back, the number of surprises fell from 1,429 to 239.

### Do they find groups by themselves?

```
python test_groups.py --seeds 41 42 43 44 45 46 47 48 49 50
```

The shops have three product families, and the file that says so was taken away. In four of ten versions the brains found the three families exactly, and in one more nearly. In the other five they put two families together. That was right as well: those two really did rise and fall together, never more than 5% apart, while the next closest two were at least 22% apart.

The forecast was just as good with the groups they found as with the real families: 11.7% both times. Without any groups it was 11.8%, so groups help the reader more than the forecast.

### What if a file is missing?

```
python test_brains.py --seeds 41 42 --ways plain "one less" "one only"
```

Every file was taken away in turn, 156 times in all. No false connection appeared, and 952 of 986 answers stayed the same. Where an answer needed the missing file, it got worse, and the brains said so in advance. Without the production file, for example, they forecast raw materials from sales, and missed by 4.4% in place of 2.4%. They expected 4.0%.

Every file was also tried on its own. Of 530 columns, 511 were still right, 15 were marked as not sure, and 4 were wrong.

### Does the memory help, and does it look after itself?

```
python test_memory.py --seeds 51 52
```

The brains ran once every four weeks for a year, in 16 made-up businesses. Each time they saw only what was in the files on that day.

| | Without a memory | With a memory |
| --- | --- | --- |
| Time for one run, on one CPU core | 4.8 seconds | **1.1 seconds** |
| How often a number changes method | 4.0 times a year | **0.5 times a year** |
| Miss over the next 12 weeks | **9.6%** | 9.9% |
| The same after a year, if only the last six months of the files are left | 12.9% | **9.5%** |

- **Staying with a method costs a little accuracy**: 0.3 points here. That is the price of a forecast that does not change its mind every month.
- **Wrong beliefs go away.** Of 119 that were put in on purpose, 20 were still believed after three months and 11 after a year. They did harm while they lasted: the average miss over that year was 12.5%.
- **When the world changes, the memory follows.** In one version of the year, plans were no longer followed and outside influences stopped working. Of 45 beliefs that stopped being true, 18 were still used after three months and 4 after eight. When everything went back to how it was, 36 of the 45 came back.
- **What a person changes stays that way.** All 32 deleted lines stayed away, and all 29 corrected lines were still used a year later.

### Does the storyteller tell the truth?

```
python test_story.py --seeds 41 42 43 44 45
```

Of 306 sentences, 276 passed the checker as they were, 18 were replaced by a simpler one, and 12 were left out. Then 2,055 mistakes were put in on purpose, one at a time:

| Mistake | Caught |
| --- | --- |
| Another size | 436 of 447 |
| Another thing, such as the wrong item | 163 of 169 |
| Up in place of down | 347 of 347 |
| Other weeks | 199 of 201 |
| Another reason | 68 of 68 |
| A number that comes from nowhere | 276 of 276 |
| A mistake in the results themselves | 277 of 277 |
| Results of four weeks ago | 270 of 270 |

All 19 that got through are about how far something was from what was expected. What to expect is partly a matter of opinion, so there the checker only asks for the same direction and about the same size.

The checker also found a real mistake in the analysis. In the clinic it kept turning down surprises, and it was right: the weekly flu numbers were only used on Mondays.

## Limits

- **The data is made up**, and tidier than real data. Nothing here has seen a real file yet.
- **The businesses are small**, with up to 100 pairs of store and item. A full-size run still has to be tried. Most of the time goes to looking for connections, trying methods, and working out how far off the forecast is for each group.
- **The checker cannot check a forecast.** It checks that the sentence matches the forecast, and that the forecast was made from today's files.
- **Reasons are clues, not proof.** "Stock had run out" means that it was empty at the time, not that nothing else happened.
