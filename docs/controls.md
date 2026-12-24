# DataAgentSwarm: controls

Start with [the plan](plan.md), which is short. The brains work by themselves, so they need limits. This page says who decides, what is checked at each gate, what is written down, and how well it did in the tests.

## Who decides

That depends on how much it is about, how sure the brains are, and whether it can be taken back. How sure they are is not a feeling. For each kind of decision it is set by how often it was right in earlier tests.

![The brains only settle what they are sure of and what can be taken back](images/who-decides.png)

*Who decides*

The limits are in one small file that you can open and change:

| Limit | Value | What it means |
| --- | --- | --- |
| missing | 10% | A file waits if this share of its newest lines is not there |
| past | 2% | A file waits if this share of the past is different from last time |
| jump | 3 times | A file waits if everything in it, or in one place, is this many times as much or as little as usual |
| list | 10% | A list waits if this share of its lines is gone, or says something else in one column |
| expect | 25% | A forecast waits if it moved by more than this since last time and nothing explains it |
| small | 1% | Something is small if it is about less than this share of what is sold, sent or made |
| sure | 90% | The brains do something by themselves only if they are at least this sure |

## The first gate: what comes in

One bad file can spoil everything that leans on it. So each new file is put next to the last good one before anything else looks at it. The guard does not know what a file is about. It asks what can be asked of any file:

- **Is it there?** Or is a file, a column or part of a list gone?
- **Is it new?** Or is it the file of last week, while the others moved on? Each file has its own rhythm, as a plan for the year stays the same for months.
- **Is it complete?** Or are there fewer lines than ever before, or shops that were always there and are gone together?
- **Is the past still the same?** Small corrections in the last four weeks are normal. A past that is really different is not.
- **Is it in the same units?** Or is everything in it, or everything of one place, suddenly ten times as much?
- **Is it really this week?** Or are the new numbers the ones of the week before?

Lines that are in there twice are taken out, and a column that has another heading is known by what is in it. That happens in a copy, as your files are never changed. A file that cannot be trusted waits, and the last good ones are used until you say that it is fine.

Before all this, the file has to open. If it doesn’t, because it is empty, cut off or not a table at all, it is put aside in the same way, and you get a question. [The plan](plan.md) shows what the brains can sort out by themselves.

The test had 48 made-up data sets that nothing had been tried on before. 32 of them had nothing to do with supply. For each one, a file was damaged in up to 13 ways:

| What was done to a file | Times | Stopped or put right |
| --- | --- | --- |
| A third of the places missing in the newest week | 48 | 48 |
| The file of last week again | 48 | 48 |
| The newest week in there twice | 48 | 48 |
| Ten times as much in the newest week | 48 | 44 |
| Ten times as much, for one place only | 20 | 20 |
| Another heading, or two that changed places | 80 | 80 |
| The past rewritten | 48 | 48 |
| The newest week is a copy of the one before | 48 | 47 |
| A file cut off, or not there | 96 | 96 |
| A list with lines missing, or with one column sorted | 96 | 96 |
| **All together** | **580** | **575** |

Four of the five that got through were files with the weather. Ten times as much rain as usual does happen, so the guard could not know.

A guard that stops good files is no use either. In the same test, 384 good weeks came by, each with a few small corrections. It stopped 3 of them. In the very first try it had stopped 71 of 192, nearly all because a yearly plan had not changed. That is how the rhythm of each file came in.

**What would a bad file do if nobody stopped it?** We let all 13 kinds through on five companies with a planning system:

| File | Sales forecast is off by | Stock in 8 weeks is off by |
| --- | --- | --- |
| Nothing is wrong | 7.5% | 18% |
| A file cut off, or the newest week in there twice | No result at all | No result at all |
| Ten times as much in the newest week | 36.1% | 46% |
| The past rewritten | 14.1%, and no result for one company | 26% |
| The file of last week again | 7.5% | 32% |
| **With the Guard, which goes on with the files of last week** | **8.5%** | **21%** |

The other eight kinds did little harm or none. Waiting costs a little as well, so the Guard tells you at once which file it is and why.

## Mistakes in lists

A wrong line in a list of items, stores or suppliers is harder to see, because nothing is missing.

![There are three ways to see a mistake in a list](images/mistakes-in-a-list.png)

*Part of the list of items of a made-up company. The three mistakes were put in, and these are the answers that came out*

The brains work with a copy. If they are at least 90% sure, they repair the line in there and tell you. If they are less sure, they ask you, and use their best guess until you answer. Such a guess was right 64 of 67 times. If they have no idea, nothing uses that value.

The test had 20 made-up companies that nothing had been tried on before, with 16 kinds of mistakes in their lists:

| Mistake | Put in | Found | Right value known |
| --- | --- | --- | --- |
| A line that is in there twice, or twice with another case size | 40 | 40 | 40 |
| An item that is missing from its list | 20 | 15 | 15 |
| A family that is wrong, misspelled or blank | 60 | 60 | 59 |
| A code typed wrong | 20 | 20 | 20 |
| A case size that is ten times too large, has its digits swapped, or is in words | 60 | 60 | 60 |
| A supplier in the wrong country | 20 | 20 | 20 |
| Cells that moved one column | 20 | 20 | 19 |
| A trip in weeks instead of days, or ten times too long | 40 | 35 | 33 |
| A safety stock that is ten times too large | 20 | 20 | 20 |
| A safety stock that is blank | 20 | 20 | 0 |
| **All together** | **320** | **310** | **286** |

No list says what a blank safety stock should be, because it is a decision and not a fact. But if your planning system uses that number, its own plan gives it away, and the brains read it there. Otherwise they ask you.

On the same 20 companies without any mistakes there were 4 false alarms, and there were none on 32 businesses that have nothing to do with supply.

**How much do they hurt?** Less than we thought. We put up to three mistakes of one kind in the lists of five companies. Eleven of the 16 kinds did no harm, even if nobody looked. The brains go by what really happens, so they see the real case size in the shipments. The other five did, and after the check they hardly do any more:

| Mistake | Stock in 8 weeks is off by, without a mistake | If nobody looks | After the check |
| --- | --- | --- | --- |
| An item that is missing from its list | 19% | 30% | 20% |
| A family that is blank | 23% | 33% | 23% |
| Cells that moved one column | 23% | 33% | 23% |
| A safety stock that is ten times too large | 9% | 172% | 9% |
| A safety stock that is blank | 9% | 28% | 9% |

*This is only about the items and stores that the mistakes are about*

The first try was not that good. Three mistakes of the same kind in one list hid each other, and a blank stayed blank although there was a good guess. Both are repaired.

## The second gate: what is worked out

The files can be fine, and a method can still go wrong, for example for one family only. So what is expected now is put next to what was expected last time for the same weeks. If a group moved by more than 25% and there is no news that explains it, the old number stays until you have looked.

The test had 8 made-up companies that were looked at every week:

| What happened | Times | Had to wait |
| --- | --- | --- |
| A method was made to go wrong for one family or region | 178 | 176 |
| The same, for a group that there was real news about | 14 | 0 |
| A normal week | 48 | 12 |

**The 12 normal weeks looked like false alarms.** We looked into five of them, and each time it was right to wait. Somebody had just put a forecast in the files right, and the brains still took off their own correction as well. So their new number was 26 to 31% too low. The old one, which was used in its place, was at most 6% off.

**What this gate cannot see.** If there is news about a group and a method goes wrong for it in the same week, the news explains the jump and nothing waits.

## The last gate: what leaves this PC, and what is written down

Nothing leaves this PC by itself, and the swarm does not use the internet. The brains do not place orders, change your planning system or write to anybody. Their advice is a line on the page, and you follow it or you don’t.

If something breaks, version 1 will write a small report for whoever repairs it. It says which agent failed and what kind of column it was working on, without any name or value from your files. It stays on your PC as well, until you have read it and pass it on yourself.

Every decision is one line in a file that opens in Excel. These are lines from the example company:

| When | Who | Did | About | Before | After | Why | Decides |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 Jun | Guard | put right | the file shipments |  |  | 418 lines were in there twice | does it and tells you |
| 1 Jun | List checker | put right | item 1084, case | 40 | 4 | 97% of the shipments of this item are a multiple of 4 | does it and tells you |
| 1 Jun | Reviewer | let through | take 30% off the forecast of snacks | 6.0 weeks of stock | 2.9 weeks | it is always about 44% too high | you do it |

Each line also has a short code that is worked out from the line itself and the one above it. If somebody changes a line or takes one out later, the codes no longer fit, and the swarm says from which line on. The test made 300 of such changes, and all 300 were noticed.

## Rules for the brains

Two small files say what each brain may do. The swarm writes both itself, with a line for everything that it can do. So you only ever change a word, and an empty cell means that there is no limit.

| File and column | You write, for example | What happens |
| --- | --- | --- |
| methods.csv, allowed | *no* for the vote | Nobody uses it any more. A number that had it gets the best of the others |
| methods.csv, brains | *Maker* for the recent average | The Challenger leaves it alone |
| methods.csv, only for | *sales* | It is used for the file sales, and for nothing else |
| methods.csv, not for | *stock; pro\** | It is used for everything except the file stock and all names that start with “pro” |
| methods.csv, most times in a run | *20* | It is tried 20 times, and not once more |
| brains.csv, at most at once | *1* for the Reviewer | There is never more than one Reviewer at work |
| brains.csv, most memory | *1000* for the Maker | A Maker that needs more than 1,000 MB is stopped |
| Both files, longest | *60* | A brain that takes more than 60 seconds is stopped, and the rest goes on |
| brains.csv, longest, on the line “all together” | *600* | After ten minutes nothing new is tried. The run finishes with the best that it has |

The names are those of the test version. In version 1, the Forecaster takes the place of the Scout, the Maker and the Challenger, and the Judge that of the Reviewer.

If the swarm does not understand a word, it takes the careful side. A method is only used once you clearly say yes, and a rule with a misspelled name counts for the name that looks most like it. The swarm tells you what it made of it. Every change of a rule is kept, with the day.

One thing cannot be switched off. The Story checker guards the others, so its line says *always*.

Brains can also go wrong by themselves:

| What goes wrong | What the swarm does |
| --- | --- |
| A brain hangs | It is stopped after your limit, or after ten minutes if you set none |
| A brain crashes | It is started once more. If it crashes again, the run goes on without that try |
| A brain runs into an error | The run goes on without that try, and the error is kept |
| The brains need more memory than there is | The last one that started is stopped, and does its job later, alone |
| A file can’t be opened | You get a question, and the run goes on with the file of last time, or without it |
| Something fails that everything waits for, such as code that all brains share | The run stops, and says where. The pages of the run before stay as they were. In version 1 this should be rare, as a number whose tool fails gets a very simple forecast instead |

In the test, 22 runs had rules drawn at random. No rule was broken in 1,610 jobs. In 24 other runs, 95 brains were made to hang, crash, run into an error or eat all memory. All 95 were stopped and called what they were, and nothing changed that they were not working on.

## What you can change yourself

All of it is in small files that open in Excel. The swarm makes them, and works fine if you never open one:

| File | What is in it |
| --- | --- |
| limits.csv | When a file has to wait, and how sure the brains must be to do something by themselves |
| brains.csv | How many of each kind may work at once, for how long, and with how much memory |
| methods.csv | Which methods may be used, by which brains, for which numbers, and how often. In the test version, the work list of the Planner is next to it, in work.csv |
| memory.csv | What the swarm believes. A line that you change is used from then on, and a line that you delete stays away. If new data says something else than your line three times in a row, you get a question about it |

## Where this comes from

- **Nobody checks their own work.** Auditors speak of [three lines](https://www.theiia.org/globalassets/documents/resources/the-iias-three-lines-model-an-update-of-the-three-lines-of-defense-july-2020/three-lines-model-updated-english.pdf): those who do the work, those who help them to control its risks, and those who look at it from outside. Here the Forecaster makes a forecast, the Judge tests it on weeks that the Forecaster did not see, and the Story checker works every sentence out again with its own code.
- **A model is watched as long as it is used.** The [guidance of the American central bank](https://www.federalreserve.gov/supervisionreg/srletters/SR2602a1.pdf) for large banks describes a list of all models, independent experts who question them, and a regular check whether a model still does what was expected.
- **Small changes by hand are hardly worth it.** A study of [60,000 forecasts in four companies](https://eprints.lancs.ac.uk/48874/1/Document.pdf) looked at what planners did to them. Small changes helped little, raising a forecast usually made it worse, and lowering it usually made it better. So the swarm leaves the small things to the numbers, and asks you only where you may know something that is in no file.
