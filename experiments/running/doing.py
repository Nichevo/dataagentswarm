"""How the swarm is doing: one page about the brains themselves, and not about your data.

It is made after every run, from what the runner wrote down:

    runs.csv            one line for each run                      jobs.csv       one line for each job of the last runs
    chosen.csv          the method for each number, in each run    hardware.csv   how much this PC gets done with more brains at once
    rule-changes.csv    every change of your rules                 work.csv       what the Planner decided for each number, and why
    what-helps.csv      what each method brings, and how long it takes

It has the same shape as the page with the story. Short lines come first, and each one opens to show what is behind it.
"""
import json
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from page import SCRIPT, STYLE, method, table
from rules import EVERYONE, Rules
from telling import named
from watching import BUSY, LEFT_OUT, STARTING, chain, final, grown, most_data, needs, replay, room, slower, still_to_go, what_if, where

USUAL = 8                                       # runs that say what is usual
CLEARLY = 1.3                                   # this many times as long as usual is worth a word
WORTH = .1                                              # a change that makes a run less than this much shorter is not worth telling
WENT_WRONG = {"too long": "took too long, and was stopped", "crashed": "crashed", "error": "ran into an error", "too much memory": "needed too much memory, and was stopped", "made room": "had to make room for others, and was started again later"}
REASONS = {"jobs": ("There was more to do.", "There was less to do."), "data": ("There was more data.", "There was less data."), "other programs": ("Other programs were using this PC at the same time.", "Fewer other programs were using this PC."),
           "the PC": ("The PC itself was slower.", "The PC itself was faster."), "brains": ("Some brains were slower by themselves.", "Some brains were faster by themselves.")}
SHOWN = 40                                      # runs in the chart

DRAW = """
const box=document.querySelector('.runs'),lanes=document.querySelector('.lanes'),pc=document.querySelector('.pc'),said=v=>v<1?v.toFixed(2)+' s':v<10?v.toFixed(1)+' s':v<120?Math.round(v)+' s':(v/60).toFixed(1)+' min';
const steps=(high,n)=>{const ten=10**Math.floor(Math.log10(high)),step=[.2,.5,1,2,5,10].map(k=>k*ten).find(k=>high/k<=n);return Array.from({length:Math.floor(high/step+1e-9)+1},(_,i)=>i*step)};
function hover(box,marks){const tip=document.createElement('div');tip.className='tip';tip.hidden=true;box.appendChild(tip);
  marks.forEach(([mark,head,...more])=>{const show=e=>{tip.textContent='';const b=document.createElement('b');b.textContent=head;tip.append(b,...more.filter(Boolean).flatMap((m,i)=>i?[document.createElement('br'),m]:[m]));tip.hidden=false;
    const r=box.getBoundingClientRect();tip.style.left=Math.min(Math.max(e.clientX-r.left+10,0),Math.max(r.width-tip.offsetWidth-4,0))+'px';tip.style.top=(e.clientY-r.top+14)+'px'};
    mark.addEventListener('pointermove',show);mark.addEventListener('pointerdown',show);mark.addEventListener('pointerleave',()=>tip.hidden=true)})}
function runs(){const d=all.runs,W=box.clientWidth,H=190,L=46,T=12,B=24;if(!W||!d.length)return;box.textContent='';
  const s=add(box,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':'How long each run took'}),high=Math.max(...d.map(r=>r.took),all.usual?all.usual[1]:0)*1.05,y=v=>H-B-v/high*(H-T-B),w=(W-L)/Math.max(d.length,8),marks=[];
  steps(high,4).forEach(v=>{add(s,'line',{x1:L,x2:W,y1:y(v),y2:y(v),stroke:'var(--line)'});add(s,'text',{x:L-6,y:y(v)+4,'text-anchor':'end'},said(v).replace('.0 ',' ').replace('0.00 s','0'))});
  if(all.usual)add(s,'rect',{x:L,width:w*d.length,y:y(all.usual[1]),height:Math.max(y(all.usual[0])-y(all.usual[1]),2),fill:'var(--wash)'});
  d.forEach((r,i)=>{const x=L+i*w+Math.min(w*.14,4),b=Math.max(w-2*Math.min(w*.14,4),2),h=H-B-y(r.took);
    add(s,'path',{d:`M${x} ${H-B}v${-Math.max(h-3,0)}q0 -3 3 -3h${Math.max(b-6,0)}q3 0 3 3v${Math.max(h-3,0)}z`,fill:i==d.length-1?'var(--blue)':'var(--bar)'});
    if(r.mark)add(s,'text',{x:x+b/2,y:y(r.took)-4,'text-anchor':'middle',class:'strong'},r.mark);
    marks.push([add(s,'rect',{x:L+i*w,width:w,y:T,height:H-T-B,fill:'transparent'}),said(r.took),r.when,...r.words])});
  add(s,'text',{x:L,y:H-6},d[0].when.split(',')[0]);if(d.length>3)add(s,'text',{x:L+w*d.length,y:H-6,'text-anchor':'end'},d[d.length-1].when.split(',')[0]);hover(box,marks)}
function lane(){const d=all.lanes,W=lanes.clientWidth,side=W>=520,L=side?112:0,R=6,T=6,row=11,gap=side?9:22;if(!W||!d.length)return;lanes.textContent='';
  let y=T;const at=d.map(l=>{const here=y+(side?0:14);y=here+l.rows*row+(side?gap:gap-14);return here}),H=y+20,s=add(lanes,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':'What each kind of brain did during the run'}),x=v=>L+v/all.took*(W-L-R),marks=[];
  steps(all.took,W<520?4:8).forEach(v=>{add(s,'line',{x1:x(v),x2:x(v),y1:T,y2:H-20,stroke:'var(--line)'});add(s,'text',{x:x(v),y:H-6,'text-anchor':v?'middle':'start'},v?said(v).replace('.0 ',' '):'0')});
  d.forEach((l,k)=>{add(s,'text',side?{x:L-10,y:at[k]+l.rows*row/2+3,'text-anchor':'end'}:{x:0,y:at[k]-4},l.name);
    l.jobs.forEach(j=>{const bar=add(s,'rect',{x:x(j.from),y:at[k]+j.row*row,width:Math.max(x(j.to)-x(j.from)-1,1.5),height:row-2,rx:2,fill:j.chain?'var(--blue)':'var(--bar)'});marks.push([bar,l.name+', '+said(j.to-j.from),...j.words])})});hover(lanes,marks)}
function hardware(){const d=all.pc;if(!pc||!d.length)return;const W=Math.min(pc.clientWidth,460),H=200,L=40,T=12,B=36;if(!W)return;pc.textContent='';
  const s=add(pc,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,style:`width:${W}px`,role:'img','aria-label':'How much this PC gets done with more brains at once'}),most=d[d.length-1].brains,high=Math.max(...d.map(p=>p.high))*1.1,x=v=>L+v/most*(W-L-12),y=v=>H-B-v/high*(H-T-B),marks=[];
  steps(high,5).forEach(v=>{add(s,'line',{x1:L,x2:W,y1:y(v),y2:y(v),stroke:'var(--line)'});add(s,'text',{x:L-6,y:y(v)+4,'text-anchor':'end'},v?v+'×':'0')});
  add(s,'path',{d:`M${x(0)} ${y(0)}L${x(Math.min(high,most))} ${y(Math.min(high,most))}`,stroke:'var(--quiet)','stroke-dasharray':'2 4',fill:'none'});
  add(s,'path',{d:d.map((p,i)=>(i?'L':'M')+x(p.brains)+' '+y(p.speed)).join(''),fill:'none',stroke:'var(--blue)','stroke-width':2});
  d.forEach(p=>{add(s,'circle',{cx:x(p.brains),cy:y(p.speed),r:4,fill:'var(--blue)',stroke:'var(--card)','stroke-width':2});add(s,'text',{x:x(p.brains),y:H-B+16,'text-anchor':'middle'},p.brains);
    marks.push([add(s,'circle',{cx:x(p.brains),cy:y(p.speed),r:14,fill:'transparent'}),p.brains+(p.brains==1?' brain':' brains'),p.speed.toFixed(1)+' times as much as one brain'])});
  add(s,'text',{x:W,y:H-4,'text-anchor':'end'},'brains at work at the same time');hover(pc,marks)}
const everything=()=>{runs();lane();hardware()};document.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',everything));addEventListener('resize',everything);everything();
"""


def seconds(v):
    return f"{v:.2f} seconds" if v < .1 else f"{v:.1f} seconds" if v < 9.95 else f"{v:.0f} seconds" if v < 120 else f"{v / 60:.1f} minutes" if v < 7200 else f"{v / 3600:.1f} hours"


def much(v):
    return f"{v:,.0f} MB" if v < 1500 else f"{v / 1024:,.1f} GB"


def when(v):
    t = pd.Timestamp(v)
    return f"{t.day} {t:%b %Y, %H:%M}"


def a(name):
    return f"{'an' if name[0].lower() in 'aeiou' else 'a'} {name}"


class Doing:
    def __init__(self, folder, rules):
        """`rules` are the ones that the last run kept to."""
        read = lambda name: pd.read_csv(Path(folder) / f"{name}.csv", keep_default_na=False, na_values=dict.fromkeys(NUMBERS, [""]), dtype=dict(needs=str, stopped=str, skill=str, about=str, said=str)) if (Path(folder) / f"{name}.csv").exists() else pd.DataFrame()
        self.rules, self.runs, self.jobs, self.chosen, self.changes, self.pc, self.work, self.helps = rules, *map(read, ("runs", "jobs", "chosen", "rule-changes", "hardware", "work", "what-helps"))
        self.last, self.now = self.runs.iloc[-1], self.jobs[self.jobs.run == self.jobs.run.max()]
        self.before = self.runs[(self.runs.run < self.last.run) & (self.runs.stopped == "")].tail(USUAL)
        self.limits = {b: self.rules.at_once(b) for b in self.rules.known[0] if self.rules.at_once(b)}
        self.brains = int(self.last.brains)
        self.seen = self.now.memory.max() > 0 and self.last.memory_limit > 0           # without the library psutil, nobody knows how much memory a brain takes
        self.memory = self.last.memory_limit if self.seen else np.inf

    # The lines. Each is (what a person should know, what is behind it)

    def against(self, run):
        """One run next to the ones before it: what is usual, why this one was different, and what slower() makes of it."""
        before = self.runs[(self.runs.run < run.run) & (self.runs.stopped == "")].tail(USUAL)
        if len(before) < 3:
            return None, "", None
        jobs, usual, why = self.jobs[self.jobs.run <= run.run], before.took.median(), ""
        s, ratio, wrong = slower(jobs), run.took / usual, jobs[(jobs.run == run.run) & jobs.how.isin(list(WENT_WRONG))]
        if abs(np.log(ratio)) <= np.log(CLEARLY):
            return usual, "", s
        if ratio > 1 and len(wrong) and wrong.took.max() > (run.took - usual) / 2:
            first = wrong.loc[wrong.took.idxmax()]
            return usual, f"The {first.brain} {WENT_WRONG[first.how]}. That cost {seconds(first.took)}.", s
        if s:
            side_by_side, was = run.work / run.took, (before.work / before.took).median()
            if abs(np.log(side_by_side / was)) > abs(np.log(s["work"] / s["usual"])):
                why = f"{'Fewer' if ratio > 1 else 'More'} brains could work side by side: {side_by_side:.1f} on average, and {was:.1f} is usual."
            else:
                most = max((r for r in s["reasons"].items() if abs(r[1]) > .02 * s["usual"] and (r[1] > 0) == (ratio > 1)), key=lambda r: abs(r[1]), default=None)
                why = self.own(s) if most and most[0] == "brains" and ratio > 1 and s["own"] else REASONS[most[0]][int(ratio < 1)] if most else ""
        return usual, why, s

    def time(self):
        """How long the last run took, against what is usual, and why."""
        took, text = self.last.took, f"The last run took {seconds(self.last.took)}."
        usual, why, s = self.against(self.last)
        if usual is None:
            return text, f"<p>After {3 - len(self.before)} more {'run' if len(self.before) == 2 else 'runs'} this page can say what is usual.</p>"
        body = ""
        if s:
            reasons = [(k, v) for k, v in s["reasons"].items() if abs(v) > .02 * s["usual"]]
            body = f"<p>All brains together needed {seconds(s['work'])} of work, and {seconds(s['usual'])} is usual.</p>" + (table(["What made the difference", "Seconds"], [[{"jobs": "the number of jobs", "data": "the amount of data", "brains": "the brains themselves", "the PC": "the speed of the PC"}.get(k, k), f"{v:+.1f}".replace("-", "−")] for k, v in reasons]) if reasons else "")
            body += "".join(f"<p>{escape(self.own(dict(own=[o])))}</p>" for o in s["own"])
        return (f"The last run took {seconds(took)}. That is as usual." if abs(np.log(took / usual)) <= np.log(CLEARLY) else f"The last run took {seconds(took)}, and {seconds(usual)} is usual.{' ' + why if why else ''}"), body

    def slow_runs(self):
        """The earlier runs that took clearly longer than usual, and why."""
        rows = []
        for r in self.runs[(self.runs.run >= self.jobs.run.min()) & (self.runs.stopped == "")].tail(SHOWN).iloc[::-1].itertuples():
            usual, why, _ = self.against(r)
            if usual and r.took > CLEARLY * usual:
                rows.append([when(r.when), f"{r.took:.0f} s", f"{usual:.0f} s", why])
        return f"<p>Runs that took clearly longer than usual:</p>{table(['', 'Took', 'Usual', 'Why'], rows, [3])}" if rows else "<p>None of them took clearly longer than usual.</p>"

    @staticmethod
    def own(s):
        brain, skill, extra, times, _ = s["own"][0]
        return f"The {brain} was {times:.1f} times as slow as usual{f' with “{skill}”' if skill else ''}, which cost {seconds(extra)}."

    def planned(self):
        """What the Planner decided for each number, and why. Then what there was no time for, and what helps most."""
        if not len(self.work) or self.last.stopped:
            return []
        w = self.work.sort_values("order")
        looked, left = w[w["what to do"].str.startswith("look")], int(w["tries left out"].sum())
        some = "all numbers" if len(looked) == len(w) else f"{len(looked)} of the {len(w)} numbers"
        text = f"The Planner let {some} keep their method." if not len(looked) else f"The Planner had the brains look for the best method for {some}, because {looked.why.mode().iloc[0]}."
        text = text.replace(some, "all numbers") if not len(looked) else text + (f" There was no time for {left} of the tries, so what helps most came first." if left else " There was time for everything.")
        body = "<p>What it decided for each number, with the most useful first:</p>" + table(["", "What to do", "Why", "Tries left out", "What came of it"], [[self.name(j.about), j["what to do"], j.why, int(j["tries left out"]), j["what came of it"]] for _, j in w.iterrows()], [1, 2, 4])
        h = self.helps.sort_values("takes off (%)", ascending=False)
        body += "<p>What each method usually takes off the miss when it is tried. The Planner learns this from its own runs:</p>" + table(["", "Takes off", "Seconds for a million rows", "Tries"], [[method(m), f"{off:.1f}%", f"{sec:.0f}", int(n)] for m, _, n, off, sec in h.itertuples(index=False)])
        return [(text, body + "<p>To change the plan, open <b>work.csv</b> in the same folder as this page. Write “first”, “not now” or “look again” in the last column.</p>")]

    def stuck(self):
        """What held the run up, and what would make it shorter."""
        jobs, spent = self.now, where(self.now, self.brains, self.limits)
        now, options = what_if(jobs, self.brains, self.limits, self.memory, int(self.last.cores))
        all_ = sum(s for _, s in spent)
        best = next((o for o in options.itertuples() if o.what in ("limit", "brains", "memory", "limits")), None)
        waits = next(((brain, s) for (why, brain), s in spent if why == "waits for"), None)
        if best and best.saves > max(WORTH * now, .5):
            to = f"in {seconds(best.seconds)} instead of {seconds(now)}"
            text = {"limit": f"You let at most {self.limits.get(best.brain, 0):.0f} {best.brain}{'s' if self.limits.get(best.brain, 0) > 1 else ''} work at once, and that holds the run up. With {'no limit' if best.to == np.inf else f'{best.to:.0f}'}, it would be done {to}.",
                    "limits": f"Your limits hold the run up. Without them, it would be done {to}.", "brains": f"With {best.to:.0f} brains at once instead of {self.brains}, a run would be done {to}.", "memory": f"There is too little memory for more brains at once. With twice as much, a run would be done {to}."}[best.what]
        elif waits:
            text = f"More brains would not make a run much shorter. For {100 * waits[1] / all_:.0f}% of the time, there was nothing to do for the others until {a(waits[0])} was ready."
        else:
            text = "Nothing holds the brains up. There is work for all of them, most of the time."
        name = lambda why, brain: {"limit": f"your limit for the {brain}", "memory": "too little memory for one more", "waits for": f"nothing else could be done until the {brain} was ready"}.get(why, why)
        rows = [[name(why, brain), f"{s:.1f}", f"{100 * s / all_:.0f}%"] for (why, brain), s in spent if s > .01 * all_]
        do = lambda o: {"limit": f"{'no limit' if o.to == np.inf else f'at most {o.to:.0f}'} for the {o.brain}", "limits": "no limits at all", "brains": f"{o.to:.0f} brains at once", "cores": f"a PC with {o.to:.0f} cores, and as many more brains", "faster": f"the {o.brain} twice as fast", "memory": "twice as much memory"}[o.what]
        changes = [[do(o), f"{o.seconds:.1f}", f"{o.saves:.1f}"] for o in options.head(6).itertuples() if o.saves > .01 * now]
        return text, f"<p>Where the time of the run went:</p>{table(['', 'Seconds', ''], rows, [0])}" + (f"<p>What would make it shorter. This was worked out from the jobs of the last run, which would take {seconds(now)} in the same way as now.</p>{table(['With', 'Seconds', 'Saves'], changes, [0])}" if changes else "")

    def room(self):
        """How many brains this PC can run, and how many the work can keep busy."""
        r = room(self.now, self.memory, int(self.last.cores))
        speed = self.speed()
        cores = int(next(p["brains"] for p in speed if p["speed"] >= .9 * max(q["speed"] for q in speed))) if speed else r["cores"]
        most, useful = min(cores, r["memory"]), max(1, round(r["useful"]))
        text = f"This PC can run {most} {'brain' if most == 1 else 'brains'} at once. " + (f"The work of the last run can keep only {useful} of them busy." if useful < most else "The work of the last run can keep all of them busy." if useful < 2 * most else f"The work of the last run could keep about {useful} busy, so a larger PC would help.")
        body = table(["What sets the limit", "Brains"], [["the cores of this PC" + (", measured" if speed else ""), cores], *([[f"its memory, if each brain takes as much as the largest one ({much(r['largest'])})", r["memory"]]] if self.seen else []), ["how much of the work can be done side by side", f"{r['useful']:.1f}"]], [0])
        if speed:
            mine = next(p for p in speed if p["brains"] == cores)
            body += f"<p>{cores} brains at once get {mine['speed']:.1f} times as much done as one{', and more brains hardly add to that' if speed[-1]['brains'] > cores else ''}. The dotted line is what it would be if every brain had a PC to itself.</p><div class='chart pc'></div>"
        return text, body

    def need(self):
        """How much processor time and memory each kind of brain needs, and each method, and what that would be with more data."""
        brains, methods, jobs = needs(self.now), needs(self.now, "skill"), final(self.now)
        busy, large = brains.index[0], brains.memory.idxmax()
        text = f"The {busy} needs the most processor time, {100 * brains.work.iloc[0] / brains.work.sum():.0f}% of all." + (f" The {large} needs the most memory, {much(brains.memory.max())}." if self.seen else " Nobody could see how much memory they take, because the library psutil is not used. So this run had few brains at work at once.")
        first = self.runs.iloc[0]
        if len(self.runs) > 1 and self.seen and self.last.memory > 1.1 * first.memory > 0:
            text += f" In the first run that was {much(first.memory)}, with {first.rows / self.last.rows:.0%} of the rows of now."
        line = lambda name, r: [name, int(r.jobs), f"{r.work:.1f}", f"{r.longest:.1f}", much(r.memory) if self.seen else "?"]
        body = "<p>Each kind of brain in the last run. The seconds are processor time, and the memory is that of the largest one, with the data that it holds:</p>"
        body += table(["", "Jobs", "Seconds", "Longest", "Memory", "At once"] + ["Your limit"] * bool(self.limits), [[*line(b, r), self.together(jobs[(jobs.brain == b) & (jobs.took > 0)])] + ([f"{self.limits[b]:.0f}" if b in self.limits else ""] if self.limits else []) for b, r in brains.iterrows()])
        body += f"<p>Each method:</p>{table(['', 'Jobs', 'Seconds', 'Longest', 'Memory'], [line(method(m), r) for m, r in methods.iterrows()])}" if len(methods) else ""
        if not self.seen:
            return text, body
        rows, memory = [], self.memory
        for times in (1, 2, 5, 10):
            more, fit = grown(self.now, times), int(most_data(self.now, memory) >= times)
            count = min(self.brains, max(int(memory // max(more.memory.max(), 1)), 1))
            rows.append(["as now" if times == 1 else f"{times} times as much", much(more.memory.max()), count if fit else "it does not fit", seconds(replay(more, count, self.limits, memory, int(self.last.cores))[0]) if fit else ""])
        return text, body + f"<p>With more data. This was worked out from the last run, and from how much longer a job took when it had more rows:</p>{table(['Data', 'Largest brain', 'Brains at once', 'A run takes'], rows, [0])}"

    @staticmethod
    def together(jobs):
        return max(int(((jobs.started <= t) & (jobs.ended > t + 1e-6)).sum()) for t in jobs.started)

    def speed(self):
        """How much more gets done with more brains at once. Each round is held against its own time with one brain, as the speed of a PC goes up and down."""
        if not len(self.pc):
            return []
        p = self.pc[self.pc.run == self.pc.run.max()]
        p = p.merge(p[p.brains == 1][["round", "speed"]], on="round", suffixes=("", "_one"))
        p = p.assign(x=p.speed / p.speed_one).groupby("brains").x.agg(["median", "max"])
        return [dict(brains=int(k), speed=float(v["median"]), high=float(v["max"])) for k, v in p.iterrows()]

    def problems(self):
        """What went wrong, now and before."""
        wrong = self.jobs[self.jobs.how.isin(list(WENT_WRONG))]
        now, runs, stopped = wrong[wrong.run == self.last.run], dict(zip(self.runs.run, self.runs.when)), self.last.stopped
        rows = [[when(runs[j.run]), f"{j.brain}{f', “{j.skill}”' if j.skill else ''}", j.about, WENT_WRONG[j.how] + (f": {j.said}" if j.said else ""), f"{j.took:.0f}"] for j in wrong.iloc[::-1].head(12).itertuples()]
        body = table(["", "Brain", "Its work", "What happened", "Seconds"], rows, [1, 2, 3]) + "<p>A brain that hangs, crashes or takes too much is stopped. The run goes on without that try, and nothing else changes.</p>" if rows else ""
        if stopped:
            return f"The last run was stopped. {stopped} The pages of the run before it are still there.", body
        before = len(wrong) - len(now)
        if not len(now):
            return "No brain had a problem in the last run." + (f" There {'was 1 problem' if before == 1 else f'were {before} problems'} in the {len(self.jobs.run.unique()) - 1} runs before it." if before else ""), body
        first = now.iloc[0]
        return (f"{'1 brain' if len(now) == 1 else f'{len(now)} brains'} had a problem in the last run. The {first.brain} {WENT_WRONG[first.how]}, at its work on {self.name(first.about)}{f' with “{first.skill}”' if first.skill else ''}. The run went on without it."), body

    @staticmethod
    def name(about):
        return named(about) if "." in about else about

    def set_rules(self):
        """The rules that a person set, what they held back, and what they cost."""
        mine, held = self.in_words(), self.now[self.now.how.isin(LEFT_OUT)]
        costs = self.costs()
        text = "You have not set any rules for the brains." if not mine else f"{'1 rule' if len(mine) == 1 else f'{len(mine)} rules'} of yours {'counts' if len(mine) == 1 else 'count'}." + (
            f" Without “{costs[0][1]}”, {self.name(costs[0][0])} is usually off by {100 * costs[0][3]:.1f}%, and it was {100 * costs[0][2]:.1f}%." if costs and costs[0][3] == costs[0][3] and costs[0][3] > costs[0][2] else f" There is no forecast for {self.name(costs[0][0])} any more." if costs and costs[0][3] != costs[0][3] else " They do not make any forecast worse." if self.forbidden() else "")
        body = "".join(f"<p>{escape(r)}</p>" for r in mine)
        body += table(["What your rules cost", "Was used before", "Usually off by, then", "Now"], [[self.name(n), m, f"{100 * a_:.1f}%", f"{100 * b:.1f}%" if b == b else "no forecast"] for n, m, a_, b in costs], [1]) if costs else ""
        body += f"<p>In the last run, {len(held)} {'job was' if len(held) == 1 else 'jobs were'} not started because of a rule.</p>" if len(held) else ""
        body += table(["Changed", "Rule", "Was", "Now"], [[when(c.when), f"{c.line}: {c.column}", c.was or "empty", c.now or "empty"] for c in self.changes.iloc[::-1].head(12).itertuples()], [1, 2, 3]) if len(self.changes) else ""
        return text, body + "<p>To change a rule, open <b>brains.csv</b> or <b>methods.csv</b> in the same folder as this page.</p>"

    def in_words(self):
        """The rules that are not as they came."""
        as_it_came, out = Rules(*self.rules.known).cells(), []
        for (file, line, column), v in self.rules.cells().items():
            if v == as_it_came[file, line, column]:
                continue
            out.append({("methods.csv", "allowed"): f"“{line}” may not be used.", ("methods.csv", "brains"): f"“{line}” may only be used by the {v}." if v else f"“{line}” may not be used by any brain.", ("methods.csv", "only for"): f"“{line}” may only be used for {v}.",
                        ("methods.csv", "not for"): f"“{line}” may not be used for {v}.", ("methods.csv", "most times in a run"): f"“{line}” may be used {v} times in a run.", ("methods.csv", "longest (seconds)"): f"A try with “{line}” may take {v} seconds.",
                        ("brains.csv", "at most at once"): f"At most {v} {'brains' if line == EVERYONE else line + ('' if v == '1' else 's')} may work at once.", ("brains.csv", "longest (seconds)"): f"After {v} seconds, a run finishes with the best that it has." if line == EVERYONE else f"{a(line).capitalize()} may take {v} seconds for a job.",
                        ("brains.csv", "things to look at"): f"{a(line).capitalize()} takes a quick look at about {v} things." if v != "0" else "There are no quick looks: every method is tried on everything.",
                        ("brains.csv", "most memory (MB)"): f"All brains together may take {v} MB of memory." if line == EVERYONE else f"{a(line).capitalize()} may take {v} MB of memory."}[file, column])
        return out

    def forbidden(self):
        return [m for m in self.rules.methods if not all(self.rules.allowed(m, about) for about in {"", *(self.chosen.about if len(self.chosen) else [])})]

    def costs(self):
        """For each number whose method may not be used any more: that method, how far off it usually was, and how far off the forecast is now."""
        out = []
        for about, mine in self.chosen.groupby("about") if len(self.chosen) else ():
            before = [(r, m) for r in mine[mine.run < self.last.run].itertuples() for m in self.rules.methods if m in skills_of(r.method, self.rules.methods) and not self.rules.allowed(m, about)]
            if before:
                now = mine[mine.run == self.last.run]
                out.append((about, before[-1][1], before[-1][0].misses_by, now.misses_by.iloc[0] if len(now) else np.nan))
        return sorted(out, key=lambda o: -(o[3] - o[2]) if o[3] == o[3] else -np.inf)

    # The page

    def lanes(self):
        """The jobs of the last run, for each kind of brain, in as many rows as there were at work at once."""
        jobs, out, long = self.now[self.now.took > 0].sort_values("started"), [], set(chain(self.now))
        for brain in self.rules.known[0]:
            rows, mine = [], []
            for j in jobs[jobs.brain == brain].itertuples():
                row = next((i for i, end in enumerate(rows) if end <= j.started + 1e-3), len(rows))
                rows[row:row + 1] = [j.ended]
                mine.append({"from": round(j.started, 3), "to": round(j.ended, 3), "row": row, "chain": j.job in long, "words": [w for w in (self.name(j.about), method(j.skill) if j.skill else "", WENT_WRONG.get(j.how, "")) if w]})
            if mine:
                out.append(dict(name=brain, rows=len(rows), jobs=mine))
        return out

    def history(self):
        """What to show for each run in the chart."""
        changed, out = self.changes.groupby("run").size().to_dict() if len(self.changes) else {}, []
        for r in self.runs.tail(SHOWN).itertuples():
            words = [f"{r.rows / 1000:,.0f} thousand rows" if r.rows >= 1000 else f"{r.rows:.0f} rows", f"{r.work:.0f} seconds of work", f"{int(r.problems)} {'problem' if r.problems == 1 else 'problems'}" if r.problems else "", "your rules changed" if changed.get(r.run) and r.run > 1 else "", "stopped" if r.stopped else ""]
            out.append(dict(took=round(r.took, 2), when=when(r.when), words=[w for w in words if w], mark="!" if r.problems or r.stopped else ""))
        return out

    def make(self, title="How the swarm is doing"):
        lines = [self.time(), *self.planned(), self.stuck(), self.room(), self.need(), self.problems(), self.set_rules()]
        self.said = [text for text, _ in lines]
        usual = [float(self.before.took.quantile(q)) for q in (.25, .75)] if len(self.before) >= 3 else None
        data = json.dumps(dict(took=round(float(self.last.took), 3), runs=self.history(), usual=usual, lanes=self.lanes(), pc=self.speed())).replace("</", "<\\/")
        opened = "".join(f"<details><summary>{escape(text)}</summary><div class=more>{body}</div></details>" if body else f"<div class=line>{escape(text)}</div>" for text, body in lines)
        questions = "<h2>About your rules and this PC</h2>" + "".join(f"<p>{escape(q)}</p>" for q in self.rules.questions) if self.rules.questions else ""
        body = f"""<h1>{escape(title)}</h1><p class=quiet>Run {int(self.last.run)}, {when(self.last.when)}. {int(self.last.jobs)} jobs for {len(self.lanes())} kinds of brain, on a PC with {int(self.last.cores)} cores. Tap a line to see what is behind it.</p>
{opened}{questions}
<h2>The last run</h2><p class=quiet>Each bar is one job. <span class=key style="background:var(--blue)"></span>the chain that the run had to wait for <span class=key style="background:var(--bar)"></span>jobs that were done next to it</p><div class="chart lanes"></div>
<h2>Every run so far</h2><p class=quiet>How long each run took{'. The light band is what is usual' if usual else ''}. A “!” marks a run in which a brain had a problem.</p><div class="chart runs"></div>{self.slow_runs()}"""
        shared = SCRIPT.split("function draw(box)")[0].replace("const data=JSON", "const all=JSON")
        return f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{escape(title)}</title><style>{STYLE}{MORE_STYLE}</style></head><body><main>{body}</main><script type=application/json id=data>{data}</script><script>{shared}{DRAW}</script></body></html>"


NUMBERS = ("took", "work", "cpu", "memory", "pace", "rows", "misses_by", "started", "ended", "asked", "for_cores", "for_limit", "for_memory", "memory_limit", "cores", "peak")
MORE_STYLE = """:root{--bar:light-dark(#c9c9c4,#4c4c4c)}.key{display:inline-block;width:14px;height:9px;border-radius:2px;margin:0 6px 0 10px}.line{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:8px 0;padding:12px 14px 12px 36px}
.chart .strong{fill:var(--ink);font-weight:700}.tip{white-space:normal;max-width:240px;z-index:2}"""


def skills_of(tool, methods):
    """The names of the methods in what was chosen, such as "pattern of each one, with a vote on where it is heading"."""
    from answering import skills
    return [m for m in skills(tool) if m in methods]


def page(folder, rules, title="How the swarm is doing"):
    """Makes the page, and returns its short lines."""
    d = Doing(folder, rules)
    (Path(folder) / "swarm.html").write_text(d.make(title), encoding="utf-8")
    return d.said
