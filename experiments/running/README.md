# Running the brains

How a few workers do the jobs of many brains on one PC, by rules that you set. After each run it says how the swarm itself is doing: what took long, what had to wait, what went wrong, and what would make it quicker.

The brains are the ones of [any-data](../any-data). Nothing is added to what they can do.

```
conda env create -f ../../environment.yml       # once. Or without conda: pip install -r ../any-data/requirements.txt
conda activate dataagentswarm
python diary.py out/diary       # fourteen weekly runs of made-up shops, in which things go wrong on purpose. About two minutes. Open out/diary/out/swarm.html
```

## How it works

- **A brain is a role, and not a program of its own.** The runner keeps a few plain processes alive, as many as the PC can feed, and leaves one core free for you. A free one takes the next job, whatever kind of brain that needs. So a brain is there the moment there is work for it, and gone when the job is done.
- **Your rules are in two small files.** `brains.csv` says how many of each kind may work at the same time, for how long and with how much memory. `methods.csv` says which method may be used, by which brain, for which numbers and how often. The swarm writes both with everything in them that it can do, so you only change a word. There is one gate, and every job has to go through it.
- **A brain that hangs, crashes or eats all the memory is stopped.** The answer that it did not give is replaced by a safe one, such as "this method was not tried", and everything else goes on. If the run cannot do without it, the last page stays as it was and says why.
- **A Planner decides what gets done.** It makes a work list, `work.csv`, with what to do about each number and why. A number whose method does what it promised keeps it, and that takes hardly any time. If you set how long a run may take and not everything fits, there are two rounds: first what helps most, for every number, and then what was left out, for as long as there is time. It learns from its own runs what helps, in `what-helps.csv`. Write "first", "not now" or "look again" in the work list, and the next run keeps to it. The Planner never decides what is true.
- **Quick and detailed looks.** With many things, a Scout first tries every method on a part of them, and only the best few are tried on everything.
- **Every job is written down.** What it was about, how long it took, how much memory it needed, and what it had to wait for. From that, the page works out what held a run up, and how much quicker it would be with one more brain, a higher limit or a larger PC.

| File | What it does |
| --- | --- |
| `running.py` | Starts the processes, gives them work, keeps to the rules, and writes down what every job did |
| `rules.py` | Reads the two files with rules, and tells you what it made of them |
| `planning.py` | The Planner: what has to be done, in which order, and what can wait |
| `swarm.py` | Cuts one run of both swarms into jobs, and says which one needs which. Also measures how many brains the PC can run |
| `watching.py` | Works out where the time went, what would be quicker, what each brain and method needs, and what is slower than usual |
| `doing.py` | Puts that on one page |
| `diary.py` | The fourteen weekly runs |
| `test_running.py`, `test_strange.py`, `test_libraries.py` | The tests below |

## What the tests showed

| Question | Result |
| --- | --- |
| Do many brains give the same answers as one? | Yes. The files were the same to the last letter, for all eight made-up businesses |
| Do they keep to the rules? | In 22 runs with rules drawn at random there were 1,610 jobs. 355 were held back by a rule, and none got through that should not have |
| What if a brain hangs, crashes, fails or eats all the memory? | It is stopped, and the job is tried once more. In 24 runs 95 things went wrong on purpose, and each was seen as what it was. The page was always made, no other number changed, and it says which numbers are missing |
| What if a file is too strange? | It works out what it can, such as semicolons or a title above the table. The rest is put aside with a question, and everything else goes on. All 12 runs with a strange file ended with a page (`test_strange.py`). If a file was fine last time and is broken today, the one of last time is used until you answer |
| What if a library is missing, damaged, or fails while it works? | It goes around it, and says on the page what is missing and what to type. [All 8 runs](results/libraries.txt) without one ended with a page, and 4 of them did not before (`test_libraries.py`) |
| Can it say what a change would bring? | In 84 checks against real runs with that change it was 9% off in the middle, and 22% or less in nine of ten. It was right about quicker or slower 70 out of 70 times |
| Can it say what made a run slower? | It named the right reason in 12 of 12 staged cases, and said "as usual" when nothing had changed |
| Does the Planner help when there is little time? | Yes, unless there is hardly any time. With half of the time for tries, larger files were forecast as well as with all of it: 7.5% off, and 12.6% in the usual order |

How far off the forecasts were, on 22 made-up businesses that were not used while building the Planner:

| Time for trying methods | 10 shops with 200 items, usual order | With the Planner | Small businesses, usual order | With the Planner |
| --- | --- | --- | --- | --- |
| All that they need | 7.5% | 7.5% | 9.1% | 9.1% |
| Half of it | 12.6% | 7.5% | 11.3% | 9.8% |
| 30% of it | 13.7% | 10.2% | 13.4% | 10.5% |
| 10% of it | 17.6% | 17.7% | 15.3% | 14.7% |

### How long, and how much memory

Made-up shops with three years of sales, stock and deliveries, on 4 cores and 16 GB of memory, with 3 brains at the same time.

| Stores and items | Lines in the files | First run | Next run | Processor time | Largest brain | All together |
| --- | --- | --- | --- | --- | --- | --- |
| 10 by 200 | 0.8 million | 11 seconds | 6 seconds | 23 seconds | 0.3 GB | 0.8 GB |
| 20 by 500 | 3.6 million | 36 seconds | 19 seconds | 1.3 minutes | 1.0 GB | 2.4 GB |
| 20 by 1,000 | 7.3 million | 62 seconds | 52 seconds | 2.2 minutes | 1.9 GB | 3.5 GB |

The newest methods came after these measurements. Old and new version were timed right after each other on the same PC, which was slower at that time: 14 and 24 seconds for the smallest of these files, 40 and 47 for the middle ones, and 101 and 107 for the largest. So they cost another 5 to 10 seconds.

The very first full-size run took 12.4 minutes. Its own page showed what to do about that. For example, the brain that checks the story looked up the same rows again for every sentence, and the brain that looks back worked out each earlier day twice.

Worked out from those runs, and not measured: with 7 brains on 8 cores the three sizes take 8, 24 and 47 seconds, and with 15 brains on 16 cores 8, 23 and 46. Some jobs have to wait for others, so more brains hardly make one run quicker. They do help with several sets of files.

### How many brains one PC can run

The swarm measures this by giving the same small job to one brain, then to two, and so on. Twice on the same PC with 4 cores, three hours apart:

| Brains at the same time | 1 | 2 | 3 | 4 | 6 | 8 |
| --- | --- | --- | --- | --- | --- | --- |
| Times as much done | 1.0 | 2.0 | 2.9 | 3.9 | 3.4 | 3.3 |
| Three hours later | 1.0 | 1.8 | 2.5 | 3.0 | 3.3 | 2.9 |

So more brains than cores hardly help. With 20 stores by 1,000 items there is memory for 5 of the largest brains on this PC, and the work can keep about 3 of them busy.
