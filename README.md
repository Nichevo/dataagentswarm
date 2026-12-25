# DataAgentSwarm

A swarm of small programs, called brains. They read a folder of data files, work out for themselves what is in them, and tell you what is going on and what comes next. They are ordinary code and not a language model, and they run on one normal PC without a graphics card.

Nobody tells them what the data is about, so they are not tied to any topic. Supply chain is one example. It is not built in.

**Status: version 1 works on a folder of your own CSV files, on one PC.** So far it was only tested on made-up businesses and on public files with real sales. It shows what is going on and what comes next. Advice on what to order, make or ship comes with version 2.

![Who passes what to whom](docs/images/parts.png)

## Use it on your own files

You need conda. If you don't have it yet, [Miniforge](https://conda-forge.org/download) is a small and free one. Open its prompt in the folder of this repository, and type:

```
conda env create
conda activate dataagentswarm
python -m swarm FILES KEEP
```

- The first line only has to be done once. It reads [environment.yml](environment.yml) and downloads about 85 MB on Windows, 90 MB on a Mac and 130 MB on Linux.
- `FILES` is the folder with your CSV files, such as `C:\data\files`. They are only read, and never changed. If you have Excel files, save them as CSV first.
- `KEEP` is a private folder for everything that the swarm makes and remembers, such as `C:\data\swarm`. It is made if it is not there. This code is public, so the swarm refuses to start if one of the two folders is inside this one.

Then open `page.html` in your private folder. Nothing leaves your PC. If you put newer files in the folder, start it again in the same way.

<img src="docs/images/page.png" width="560" alt="The page for a made-up chain of shops. It starts with the stock that should run out, with a chart">

To try it first, let it make up the files of a chain of shops. The other businesses are clinic, water, help desk, bike hire, farm, library and gym:

```
python tests/made_up.py shops ../try
python -m swarm ../try/shops ../try/swarm
```

### What is in your private folder

| | |
| --- | --- |
| `page.html` | What stands out, what comes next, and how sure that is. Tap a line for its chart and numbers |
| `questions.csv` | What the swarm could not find out. Write your answer in the last column if you like. Nothing waits for it |
| `memory.csv` | What it learned, with a score for each line. Write “no” in the column `yours` if a line is wrong, or what is right. You can also take a line out |
| `settings.csv` | How far to look ahead, how long a run may take, how many agents may work at the same time, which agents or methods are not allowed, and `copy to`: a second place, such as another disk, where a copy of all this goes after each run |
| `runs` | A folder for each run, with every table that the agents wrote. `report.txt` in it says how the run went, without a single name or value out of your files |

### Give it directions

The swarm works things out by itself, so all of this is optional. It follows you in these ways today:

| You want to | Do this |
| --- | --- |
| Look at one part, such as one family or region | Put only those files in a folder, and give it a private folder of its own |
| Tell it what is coming | Add a file with dates in the future, such as planned promotions, holidays or your own forecast. It checks on the past how much each one matters, and corrects a forecast that is always too high or too low |
| Look further ahead or less far | `days ahead` in `settings.csv` |
| Rule out a method or an agent | `not allowed` and `switched off` in `settings.csv`, separated by commas. `memory.csv` and the tables in `runs` have the names |
| Say that something is wrong | “no” in the column `yours` of that line in `memory.csv` |
| Choose the method yourself | Its name in the column `yours` of a line that starts with `method` |
| Say what kind of column it is | `amount` (adds up), `level` (a reading) or `ahead` (known in advance) in the column `yours` of a line that starts with `column`. If the swarm was not sure there is no line yet, so add one with `kind`, `about` and `yours` |
| Answer a question | The last column of `questions.csv` |

What you change in the memory also holds in later runs. You cannot ask for something in words yet, such as “focus on these stores”, “keep this total” or “this new group sells like that one”.

### How it is put together

Every agent is one file in [swarm/agents](swarm/agents) with one job. The first lines of the file say what it reads, what it writes and what it cares about. Agents never call each other. They read plain tables from the folder of the run and write their own, and [folder.py](swarm/tools/folder.py) has a list of all those tables.

| | |
| --- | --- |
| Reading | Opener, Linker, Reader, Guard, List checker, Join checker |
| Finding out | Connector, Timer, Successor, Counter, Measurer |
| Looking ahead | Judge, Forecaster |
| Learning | Examiner, Tracker, Memory |
| Telling | Slicer, Storyteller, Story checker |

The [Runner](swarm/runner.py) starts them in a fixed order with a time limit. What several agents need is in [swarm/tools](swarm/tools), and the forecast methods are in [swarm/methods](swarm/methods). To change the swarm, change one agent, or add one and put its name in the Runner.

## The idea

- **Simple, but adaptable.** The agents know a handful of basic kinds of data, such as "adds up over time" and "a reading at one moment". They work out the rest from the numbers.
- **They build their own understanding.** They guess how files fit together, test the guess, and keep it only if it holds up. When something surprises them, they look for the reason in the other files.
- **They remember, and mark themselves.** What they learned is in one small table. Every new file puts each line to the test. You can correct or delete any line, but you never have to.
- **Any agent can fail.** Then the others work with what there is, and the page says what is missing.
- **They ask, and carry on.** What is too hard becomes a question for you, and the rest of the run goes on.
- **Few libraries.** Only numpy and pandas are needed. If another one is missing or does not start, the agents go around it.
- **No cheating.** Methods are chosen on days in the past with the rest hidden. A method that has the job keeps it until another one is clearly better.
- **Telling is separate from working out.** A storyteller writes a few plain sentences. A checker works out every number in them again from your files before you see them.
- **People decide.** The swarm explains. It never places an order.

## Read more

| | |
| --- | --- |
| [The plan](docs/plan.md) | Start here. Short, with a picture for each part |
| [Details](docs/details.md) | The reasons behind it, longer lists, and what could go wrong |
| [Controls](docs/controls.md) | Who decides, what is checked at each gate, and what is written down |
| [Competitions and lessons](docs/competitions.md) | How the brains do against the best forecasters, and what holds them back |
| [What the experiments showed](docs/experiments.md) | The results of all the tests that came before version 1 |
| [Supply chain example](docs/supply-chain.md) | How much to order, make, ship and hold, and what lead time to plan with |

## What the tests of version 1 showed

Made-up businesses are tidier than real data. So the last test was on eight public files with real sales, which brought ten mistakes to light that the made-up ones had never shown. They are repaired, but files of your own may well show the next one.

| Question | Result |
| --- | --- |
| How close are the forecasts? | In eight made-up businesses with new numbers, 7.9% off. On the real files between 7% off (orders at warehouses) and 83% off (single kinds of pasta in a shop). That is about as good as the test version, which was put next to 30 published methods in [Competitions and lessons](docs/competitions.md) |
| Does every run end with a page? | Yes. Each of the 19 agents was made to stop with an error, to crash and to hang, and was switched off. 118 shared functions were broken one at a time, in two ways. All 21 folders with strange files, such as an empty one or one with no dates at all, had a page too. So did all 8 runs with an extra library missing or damaged. Without numpy or pandas it cannot start, and one sentence says what to type |
| Is the story true? | The Story checker confirmed all 184 lines that were true, and caught all 366 that were spoiled on purpose |
| Does it notice a damaged file? | 90 of 93 were stopped or put right. None of 48 normal weeks was stopped |
| Does it notice that a new item replaced an old one? | 36 of 40 were found, and none that was not there. Forecasts of brand-new items were 15.7% off instead of 26.7% |
| How long does it take? | For 500 items in 20 stores with three years of days, 2 minutes the first time and 1 minute after that. That is on a PC with 4 cores, and the largest agent took 1.8 GB of memory |

The tests are in [tests](tests), and each one says at the top how to start it:

| | |
| --- | --- |
| [made_up.py](tests/made_up.py) | Makes up the files of eight kinds of businesses |
| [test_faults.py](tests/test_faults.py) | Breaks one agent or one shared function at a time |
| [test_strange_files.py](tests/test_strange_files.py) | Files that are empty, cut off, locked or no table at all |
| [test_libraries.py](tests/test_libraries.py) | A library is missing, damaged or fails |
| [test_bad_files.py](tests/test_bad_files.py) | Files that open well, but are wrong inside |
| [test_weeks.py](tests/test_weeks.py) | Several weeks in a row: does it remember, and does it listen to a person? |
| [test_directions.py](tests/test_directions.py) | Each way in which a person can give directions: is it followed? |
| [test_item_changes.py](tests/test_item_changes.py) | Items that replace each other, and brand-new ones |
| [test_story.py](tests/test_story.py) | Lines of the story that are spoiled on purpose |
| [test_public.py](tests/test_public.py) | Public files with real sales. They are downloaded, and are not in this repository |
| [speed.py](tests/speed.py) | How long a large folder takes |

Before that, many [experiments](docs/experiments.md) tried out each part, also those for version 2.

## Data and privacy

This repository is public. Real data never belongs in it: `.gitignore` blocks CSV, Excel, Parquet and database files, and every example uses made-up numbers. The swarm reads files on your own PC and sends nothing anywhere. Nobody has to share a file, a column name or a screenshot to use it or to get it repaired.
