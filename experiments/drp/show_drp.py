"""Puts what the brains find out about a planning system on one page.

    python show_drp.py cover --seed 8

Makes one of the five companies of systems.py, gives its files to the brains, and writes out/<system>/page.html. The page opens
in any browser and needs no internet. The company is made up, so the last line can say what was really true.
"""
import argparse
import json
import sys
import warnings
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "any-data"))
from comparing import BOTH, marks                                                       # noqa: E402
from connecting import Data, connect                                                    # noqa: E402
from describing import describe, listed                                                 # noqa: E402
from expecting import forecasts, will_happen                                            # noqa: E402
from explaining import CAUSES, came_in, labels_of, measures, nothing_came, reasons, remembers, who_and_when, why_empty      # noqa: E402
from planning import facts_about, learn, place_of                                       # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import WAYS, best_safety, lines_for, past_of, really, replay             # noqa: E402
from sensitivity import one_at_a_time                                                   # noqa: E402
from systems import FAMILIES, SYSTEMS, Company                                                    # noqa: E402

GOAL = .98                                              # the share of what customers want that they should get
INPUTS = {"safety": ("The safety stock", .75, 1.25, "25%"), "forecast": ("The forecast", .9, 1.1, "10%"), "error": ("How far off the forecast is", .75, 1.25, "25%"), "late": ("How late trucks are", 0, 2, "never, or twice as late"),
          "short": ("Shortages at the warehouse", 0, 1, "none, or as now"), "truck": ("How long a trip takes", -1, 1, "one week"), "size": ("The size of a case", .5, 2, "half, or double"), "often": ("The time between trucks", 1, 2, "as now, or double")}


class Findings:
    """Everything that goes on the page, worked out once."""

    def __init__(self, files):
        self.tables, today = read(files)
        self.data, self.learned = Data(self.tables, today), learn(self.tables)
        self.found = connect(self.data)
        self.past = past = past_of(self.data, self.found, self.learned)
        self.rows, self.rule, _ = self.learned.rules["sells"]
        self.item, self.place = past.things.iloc[:, 1 - place_of(self.learned.sheet.rows)].to_numpy(), past.things.iloc[:, place_of(self.learned.sheet.rows)].to_numpy()
        self.size, self.count = past.wanted.mean(axis=1), len(past.dates)
        self.labels, self.numbers = labels_of(self.data, self.learned), measures(self.learned, past)
        self.different = {k: who_and_when(k, *self.numbers[k], self.labels, self.item) for k in ("forecast", "sent", "late")}
        self.lean = np.ones(len(self.item))
        for d in self.different["forecast"]:
            self.lean[d.rows] *= d.value / d.rest
        self.causes, _ = why_empty(self.learned, past, 1 / self.lean)
        self.now = replay(self.learned, past)
        self.guesses, self.best, tried, *_ = forecasts(self.data, self.found, self.learned, past)
        self.off = marks(tried).set_index("forecast")["off"] if tried else None
        self.after = will_happen(self.learned, past, self.guesses[self.best])
        numbers, _ = facts_about(self.learned.sheet, self.tables, self.rows)
        facts = self.labels | {k: a.sum(axis=1) / np.maximum(b.sum(axis=1), 1e-9) for k, (a, b) in self.numbers.items() if k in ("forecast", "late", "sent")} | numbers | {f"{k} in weeks of sales": v / self.size for k, v in numbers.items()}
        self.why = reasons(past.stock.mean(axis=1) / self.size, facts, self.item)
        self.week = "month" if self.learned.step > 20 else "week"

    # What each chart shows

    def plan_chart(self):
        """One item in one store: the plan, and the same worked out by the brains."""
        s, n = self.learned.sheet, int(self.learned.until()[self.rows].min())
        mine = self.learned.plan()
        trucks = (s.x[self.learned.arrive][self.rows][:, :n] > 0).sum(axis=1)
        k = int(np.argmin(np.abs(trucks - n / 3) + np.abs(np.log(self.size / 12)) * 2))
        row, level = self.rows[k], np.max([x.level(self.learned.demand()[self.rows]) for x in self.rule.line], axis=0)[k]
        return dict(kind="plan", dates=days(s.dates[:n]), left=nice(s.x[self.learned.balance.left][row][:n]), mine=nice(mine["left"][row][:n]), arrives=nice(self.learned.arrivals()[row][:n]), line=nice(level[:n]),
                    title=f"Item {self.item[k]} in store {self.place[k]}")

    def chain_chart(self, d):
        """One shortage, step by step, from the weeks before to the weeks after."""
        weeks = range(max(d.first - 8, 0), min(d.last + 8, self.count))
        who, came, left = came_in(self.data, self.past)
        mine, of = np.isin(who, self.item[d.rows]), lambda x: x[:, list(weeks)]
        sent, asked = self.numbers["sent"]
        steps = {"Reached the warehouse": (came[mine].sum(axis=0) / left[mine].sum(axis=0).mean()), "Sent, of what stores asked": sent[d.rows].sum(axis=0) / np.maximum(asked[d.rows].sum(axis=0), 1e-9),
                 "Shelves with stock": 1 - ((self.past.stock <= 0) & (self.past.wanted > 0))[d.rows].mean(axis=0)}
        return dict(kind="chain", dates=days(self.past.dates[list(weeks)]), steps=[dict(name=k, values=nice(np.clip(of(v[None])[0], 0, 1), 3)) for k, v in steps.items()], title=f"{d.who}: from the warehouse to the shelf")

    def scatter_chart(self):
        """How much stock there is against how far the forecast is off, for each item and store."""
        group = next((r for r in self.why if r.groups and len(r.groups) <= 3), None)
        names = self.labels[group.name] if group else np.full(len(self.item), "all")
        x, y = (a.sum(axis=1) / b.sum(axis=1) for a, b in (self.numbers["forecast"], (self.past.stock, self.past.wanted)))
        lines = []
        for g in np.unique(names):
            a, b, at = x[names == g], y[names == g], np.linspace(x[names == g].min(), x[names == g].max(), 12)
            straight, bent = np.polyfit(a, b, 1), np.polyfit(np.log(a), np.log(b), 1)
            shapes = [lambda v: np.polyval(straight, v), lambda v: np.exp(np.polyval(bent, np.log(v)))]
            lines.append([nice(at, 3), nice(min(shapes, key=lambda line: ((line(a) - b) ** 2).sum())(at), 3)])
        return dict(kind="scatter", names=[str(g) for g in np.unique(names)], label=group.name.split(".")[-1].replace("each ", "") if group else "", points=[[round(float(a), 3), round(float(b), 2), int(np.flatnonzero(np.unique(names) == g)[0]), f"{i} in {p}"] for a, b, g, i, p in zip(x, y, names, self.item, self.place)], lines=lines)

    def surprise_chart(self):
        """What is left in the stock of a piece too many, week after week, where trucks are late and where they are not. Both places have the same plan, if there are two."""
        found = {m.place: m for m in remembers(self.learned, self.past)}
        plan = {p: (int(self.learned.weeks[self.rows][self.place == p][0]), int(self.rule.every[self.place == p][0])) for p in found}
        late = [p for d in self.different["late"] for p in np.unique(self.place[d.rows])]
        pairs = [(a, b) for b in late for a in found if a not in late and plan[a] == plan[b] and found[a].weeks < found[b].weeks]
        a, b = pairs[0] if pairs else (min(found, key=lambda p: found[p].weeks), max(found, key=lambda p: found[p].weeks))
        return dict(kind="surprise", week=self.week, lines=[dict(name=p, weeks=found[p].weeks, left=nice(found[p].left[:found[b].weeks + 5], 2)) for p in (a, b)]), plan[a][0] if pairs else None

    def tornado_chart(self):
        low = {"truck": -1 if self.learned.weeks[self.rows].min() > 1 else 0}
        inputs = {k: (low.get(k, a), 1 if k != "truck" else 0, b) for k, (_, a, b, _) in INPUTS.items() if not (k == "size" and not self.rule.size.any()) and not (k == "late" and not any(x.any() for x in self.past.longer))}
        table, now = one_at_a_time(lambda **k: replay(self.learned, self.past, **k).summary()["empty"], inputs)
        table = table[table.moves > .0005]
        return dict(kind="tornado", now=round(100 * now, 2), rows=[dict(name=INPUTS[r.input][0], by=INPUTS[r.input][3] if self.week == "week" else INPUTS[r.input][3].replace("week", self.week), low=round(100 * r.at_low, 2), high=round(100 * r.at_high, 2)) for r in table.itertuples()])

    def safety_chart(self):
        """Stock against service, for three ways to set the safety stock, over the last part of the past."""
        table = best_safety(self.learned, self.past, GOAL).set_index("way")
        start = max(int(self.learned.weeks.max()) + 1, self.count // 3)
        middle, out = (start + self.count) // 2, []
        play = lambda short=0, **k: replay(self.learned, self.past, start=middle - int(self.learned.weeks.max()) - 2, short=short, **k).summary()
        for way, line in lines_for(self.learned, self.past, slice(0, middle)).items():
            points = [play(**line(d)) for d in table.loc[way, "dial"] * np.linspace(.3, 2.2, 11)]
            points = sorted((p["stock"], p["served"]) for p in points)
            out.append(dict(name=way, points=[[round(a, 2), round(100 * b, 2)] for a, b in points], best=[round(table.loc[way, "stock"], 2), round(100 * table.loc[way, "served"], 2)]))
        now = play()
        return dict(kind="safety", goal=100 * GOAL, names=["The safety stocks of now, turned down", f"The same {self.week}s for all", "As far as the forecast is usually wrong"], now=[round(now["stock"], 2), round(100 * now["served"], 2)], lines=out), table, play(short=1)["served"]

    def ahead_chart(self, rows):
        s, n = self.learned.sheet, self.after.stock.shape[1]
        plan = np.maximum(s.x[self.learned.balance.left][self.rows][:, :n], 0)
        back = range(self.count - n, self.count)
        return dict(kind="ahead", before=days(self.past.dates[list(back)]), dates=days(s.dates[:n]), real=nice(self.past.stock[rows][:, list(back)].sum(axis=0)), plan=nice(plan[rows].sum(axis=0)), brains=nice(self.after.stock[rows].sum(axis=0)))


def days(dates):
    return [f"{d:%Y-%m-%d}" for d in dates]


def nice(x, digits=1):
    return [round(float(v), digits) for v in x]


def percent(v, digits=0):
    return f"{100 * v:.{digits}f}%"


def count(v):
    return f"{v:,.0f}" if v >= 100 else f"{v:.2g}"


def lean_words(v):
    return f"{percent(abs(v - 1))} too {'high' if v > 1 else 'low'}"


SCRIPT = """
const data=JSON.parse(document.getElementById('data').textContent),NS='http://www.w3.org/2000/svg';
const add=(p,tag,a,text)=>{const e=document.createElementNS(NS,tag);for(const k in a)if(a[k]!=null)e.setAttribute(k,a[k]);if(text!=null)e.textContent=text;p.appendChild(e);return e};
const day=t=>new Date(t).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}),num=v=>v>=1e4?(+(v/1e3).toPrecision(3)).toLocaleString('en')+'K':(+v.toPrecision(3)).toLocaleString('en');
const ticks=(low,high,most=4)=>{const ten=10**Math.floor(Math.log10(high-low)),step=[.1,.2,.5,1,2,5].map(k=>k*ten).find(k=>(high-low)/k<=most+.2)||ten,out=[];for(let v=Math.ceil(low/step-1e-9)*step;v<=high+1e-9;v+=step)out.push(+v.toFixed(6));return out};
function frame(box,d,H,m={}){const W=box.clientWidth,L=m.L??46,R=m.R??12,T=m.T??12,B=m.B??26;box.textContent='';const s=add(box,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':d.title||''});return{W,H,L,R,T,B,s}}
function months(f,dates,x){let last=-99;dates.forEach((t,i)=>{const q=new Date(t);if(q.getUTCDate()<=7&&x(i)-last>58&&x(i)<f.W-44){last=x(i);add(f.s,'text',{x:x(i),y:f.H-7},q.toLocaleDateString('en-GB',{month:'short',year:'2-digit',timeZone:'UTC'}))}})}
function level(f,y,low,high,unit=''){ticks(low,high).forEach(v=>{add(f.s,'line',{x1:f.L,x2:f.W-f.R,y1:y(v),y2:y(v),stroke:'var(--line)'});add(f.s,'text',{x:f.L-6,y:y(v)+4,'text-anchor':'end'},num(v)+unit)})}
const path=ps=>ps.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join('');
const line=(f,ps,c,w=2,dash)=>add(f.s,'path',{d:path(ps),fill:'none',stroke:c,'stroke-width':w,'stroke-linejoin':'round','stroke-dasharray':dash});
function label(f,x,y,text,c='var(--ink)',anchor='start'){const e=add(f.s,'text',{x,y,'text-anchor':anchor,style:`fill:${c};font-weight:600`},text);const b=e.getBBox();if(b.x+b.width>f.W-2)e.setAttribute('x',x-(b.x+b.width-f.W+2));if(b.x<2)e.setAttribute('x',x+2-b.x);return e}
function key(box,items){const k=document.createElement('p');k.className='key';for(const [mark,text] of items){const i=document.createElement('i');i.className=mark;k.append(i,text+' ')}box.prepend(k)}
function hover(box,f,points,wide){const tip=document.createElement('div');tip.className='tip';tip.hidden=true;box.appendChild(tip);const ring=add(f.s,'circle',{r:5,fill:'none',stroke:'var(--ink)','stroke-width':2,visibility:'hidden'});
  f.s.onpointermove=f.s.onpointerdown=e=>{const r=f.s.getBoundingClientRect(),X=e.clientX-r.left,Y=e.clientY-r.top;let b=points[0],m=1e9;for(const p of points){const q=wide?Math.abs(p.x-X)+Math.abs(p.y-Y)*.05:Math.hypot(p.x-X,p.y-Y);if(q<m){m=q;b=p}}
    ring.setAttribute('cx',b.x);ring.setAttribute('cy',b.y);if(!b.quiet)ring.removeAttribute('visibility');else ring.setAttribute('visibility','hidden');tip.textContent='';const t=document.createElement('b');t.textContent=b.main;tip.append(t,b.more||'');tip.hidden=false;tip.style.top=Math.max(b.y+f.s.offsetTop0-54,0)+'px';tip.style.left=Math.min(Math.max(b.x-tip.offsetWidth/2,0),f.W-tip.offsetWidth-2)+'px'};
  f.s.offsetTop0=f.s.getBoundingClientRect().top-box.getBoundingClientRect().top;f.s.onpointerleave=()=>{tip.hidden=true;ring.setAttribute('visibility','hidden')}}
const charts={
  plan(box,d){const f=frame(box,d,230),n=d.left.length,x=i=>f.L+8+i/(n-1)*(f.W-f.L-f.R-16),top=Math.max(...d.left)*1.08,y=v=>f.H-f.B-v/top*(f.H-f.T-f.B);level(f,y,0,top);
    const w=Math.max((f.W-f.L-f.R)/n*.5,3);d.arrives.forEach((v,i)=>{if(v)add(f.s,'rect',{x:x(i)-w/2,y:y(v),width:w,height:y(0)-y(v),rx:2,fill:'var(--wash2)'})});
    line(f,d.line.map((v,i)=>[x(i),y(v)]),'var(--quiet)',1.5,'4 4');line(f,d.left.map((v,i)=>[x(i),y(v)]),'var(--grey)',2);d.mine.forEach((v,i)=>add(f.s,'circle',{cx:x(i),cy:y(v),r:3.5,fill:'var(--blue)',stroke:'var(--card)','stroke-width':1.5}));months(f,d.dates,x);
    hover(box,f,d.left.map((v,i)=>({x:x(i),y:y(v),main:num(v)+' left',more:day(d.dates[i])+(d.arrives[i]?', '+num(d.arrives[i])+' arrive':'')})),1);key(box,[['l grey','Stock left, in the plan'],['o','The same, worked out by the brains'],['b','Arrives'],['l dash','May not fall under']])},
  chain(box,d){const n=d.dates.length,row=54,f=frame(box,d,row*d.steps.length+24,{L:0,R:0}),w=f.W/n,pts=[];d.steps.forEach((s,k)=>{add(f.s,'text',{x:0,y:k*row+16,style:'fill:var(--ink)'},s.name);s.values.forEach((v,i)=>{add(f.s,'rect',{x:i*w+1,y:k*row+23,width:w-2,height:22,rx:2,fill:'var(--blue)','fill-opacity':(.05+.95*v).toFixed(2),stroke:v<.12?'var(--line)':'none'});pts.push({x:(i+.5)*w,y:k*row+34,quiet:1,main:Math.round(v*100)+'%',more:`${d.week} of `+day(d.dates[i])})})});months(f,d.dates,i=>i*w+1);hover(box,f,pts)},
  causes(box,d){const row=44,f=frame(box,d,row*d.rows.length,{L:0,R:0}),top=Math.max(...d.rows.map(r=>r.value)),wide=f.W-58;d.rows.forEach((r,i)=>{const w=Math.max(r.value/top*wide,2);add(f.s,'text',{x:0,y:i*row+14,style:'fill:var(--ink)'},r.name);add(f.s,'rect',{x:0,y:i*row+20,width:w,height:14,rx:3,fill:i?'var(--grey)':'var(--blue)'});add(f.s,'text',{x:w+7,y:i*row+32,style:'fill:var(--ink)'},Math.round(r.value)+'%')})},
  scatter(box,d){const f=frame(box,d,280,{B:40}),X=d.points.map(p=>p[0]),Y=d.points.map(p=>p[1]).sort((a,b)=>a-b),lo=Math.min(...X)-.03,hi=Math.max(...X)+(d.names.length>1?.13:.03),top=Math.max(Y[Math.floor(Y.length*.995)],...d.lines.flatMap(l=>l[1]))*1.04,x=v=>f.L+(v-lo)/(hi-lo)*(f.W-f.L-f.R),y=v=>f.H-f.B-Math.min(v,top)/top*(f.H-f.T-f.B),shade=[1,.62,.32];level(f,y,0,top);
    ticks(lo,hi,5).filter(v=>x(v)<f.W-20).forEach(v=>add(f.s,'text',{x:x(v),y:f.H-22,'text-anchor':'middle'},(v>1?'+':'')+Math.round((v-1)*100)+'%'));add(f.s,'text',{x:(f.L+f.W-f.R)/2,y:f.H-5,'text-anchor':'middle'},'How much too high the forecast is');add(f.s,'line',{x1:x(1),x2:x(1),y1:f.T,y2:f.H-f.B,stroke:'var(--quiet)','stroke-dasharray':'3 4'});
    d.points.forEach(p=>add(f.s,'circle',{cx:x(p[0]),cy:y(p[1]),r:3,fill:'var(--blue)','fill-opacity':(shade[p[2]]*.55).toFixed(2)}));d.lines.forEach((l,k)=>{const ps=l[0].map((v,i)=>[x(v),y(l[1][i])]);line(f,ps,'var(--blue)',2.5).setAttribute('stroke-opacity',shade[k]);const e=ps[ps.length-1];if(d.names.length>1)label(f,e[0]+5,e[1]+4,d.label+' '+d.names[k])});
    hover(box,f,d.points.map(p=>({x:x(p[0]),y:y(p[1]),main:num(p[1])+` ${d.week}s of stock`,more:p[3]+', forecast '+(p[0]>1?'+':'')+Math.round((p[0]-1)*100)+'%'})))},
  surprise(box,d){const f=frame(box,d,220,{B:40}),n=d.lines[0].left.length,top=Math.max(...d.lines.flatMap(l=>l.left))*1.15,low=Math.min(0,...d.lines.flatMap(l=>l.left)),x=i=>f.L+i/n*(f.W-f.L-f.R),y=v=>f.H-f.B-(v-low)/(top-low)*(f.H-f.T-f.B),pts=[];level(f,y,0,top);
    d.lines.forEach((l,k)=>{const c=k?'var(--blue)':'var(--grey2)',ps=[];l.left.forEach((v,i)=>{ps.push([x(i),y(v)],[x(i+1),y(v)]);pts.push({x:x(i+.5),y:y(v),main:num(Math.max(v,0))+' pieces left',more:`${l.name}, ${i} ${d.week}${i==1?'':'s'} later`})});line(f,ps,c,2.5)});
    for(let i=0;i<n;i+=f.W<460?2:1)add(f.s,'text',{x:x(i+.5),y:f.H-22,'text-anchor':'middle'},i);add(f.s,'text',{x:(f.L+f.W-f.R)/2,y:f.H-5,'text-anchor':'middle'},`${d.week}s after one piece less was sold than expected`);hover(box,f,pts);key(box,d.lines.map((l,k)=>[k?'l':'l grey2',`${l.name}: gone after ${l.weeks} ${d.week}s`]))},
  tornado(box,d){const row=46,f=frame(box,d,row*d.rows.length+22,{L:34,R:40}),all=d.rows.flatMap(r=>[r.low,r.high]),lo=Math.min(d.now,...all),hi=Math.max(d.now,...all),x=v=>f.L+(v-lo)/(hi-lo||1)*(f.W-f.L-f.R);
    d.rows.forEach((r,i)=>{add(f.s,'line',{x1:x(d.now),x2:x(d.now),y1:i*row+17,y2:i*row+37,stroke:'var(--ink)','stroke-width':1.5});add(f.s,'text',{x:0,y:i*row+14,style:'fill:var(--ink)'},r.name).append(...(()=>{const t=document.createElementNS(NS,'tspan');t.textContent='  '+r.by;t.setAttribute('style','fill:var(--quiet)');t.setAttribute('dx',4);return[t]})());
      for(const [v,c] of [[r.low,'var(--grey)'],[r.high,'var(--blue)']]){if(v==d.now)continue;const a=Math.min(x(v),x(d.now)),w=Math.max(Math.abs(x(v)-x(d.now)),2);add(f.s,'rect',{x:a,y:i*row+20,width:w,height:14,rx:3,fill:c});add(f.s,'text',{x:v>d.now?x(v)+5:x(v)-5,y:i*row+32,'text-anchor':v>d.now?'start':'end'},v.toFixed(1)+'%')}});
    label(f,x(d.now),f.H-4,`now ${d.now.toFixed(1)}%`,'var(--ink)','middle');key(box,[['b2 grey','Less, or lower'],['b2','More, or higher']])},
  safety(box,d){const f=frame(box,d,270,{B:40}),pts=[],all=[...d.lines.flatMap(l=>l.points),d.now],lo=Math.max(Math.min(...all.map(p=>p[1])),93),x0=0,x1=Math.max(d.now[0]*1.12,...d.lines.map(l=>l.best[0]*1.3)),x=v=>f.L+(v-x0)/(x1-x0)*(f.W-f.L-f.R),y=v=>f.H-f.B-(v-lo)/(100-lo)*(f.H-f.T-f.B);level(f,y,lo,100,'%');
    ticks(x0,x1,6).forEach(v=>add(f.s,'text',{x:x(v),y:f.H-22,'text-anchor':'middle'},v));add(f.s,'text',{x:(f.L+f.W-f.R)/2,y:f.H-5,'text-anchor':'middle'},`Stock in the stores, in ${d.week}s of sales`);add(f.s,'line',{x1:f.L,x2:f.W-f.R,y1:y(d.goal),y2:y(d.goal),stroke:'var(--quiet)','stroke-dasharray':'3 4'});
    d.lines.forEach((l,k)=>{const c=k==2?'var(--blue)':k?'var(--grey2)':'var(--grey)',ps=l.points.filter(p=>p[1]>=lo&&p[0]<=x1);line(f,ps.map(p=>[x(p[0]),y(p[1])]),c,2.5);ps.forEach(p=>pts.push({x:x(p[0]),y:y(p[1]),main:num(p[0])+` ${d.week}s, `+p[1].toFixed(1)+'% served',more:d.names[k]}));add(f.s,'circle',{cx:x(l.best[0]),cy:y(l.best[1]),r:5,fill:c,stroke:'var(--card)','stroke-width':2});if(k==2)label(f,x(l.best[0])-9,y(l.best[1])-7,l.best[0].toFixed(1)+` ${d.week}s`,'var(--blue)','end')});
    add(f.s,'circle',{cx:x(d.now[0]),cy:y(d.now[1]),r:5,fill:'var(--ink)',stroke:'var(--card)','stroke-width':2});label(f,x(d.now[0]),y(d.now[1])+20,`now, ${d.now[0].toFixed(1)} ${d.week}s`,'var(--ink)','middle');pts.push({x:x(d.now[0]),y:y(d.now[1]),main:num(d.now[0])+` ${d.week}s, `+d.now[1].toFixed(1)+'% served',more:'as it is now'});hover(box,f,pts);key(box,d.lines.map((l,k)=>[k==2?'l':k?'l grey2':'l grey',`${d.names[k]}: ${l.best[0].toFixed(1)} ${d.week}s`]))},
  ahead(box,d){const f=frame(box,d,230,{R:16}),b=d.real.length,n=b+d.plan.length,x=i=>f.L+i/(n-1)*(f.W-f.L-f.R),top=Math.max(...d.real,...d.plan,...d.brains,...(d.later||[]))*1.12,y=v=>f.H-f.B-v/top*(f.H-f.T-f.B),from=[[x(b-1),y(d.real[b-1])]],after=v=>from.concat(v.map((q,i)=>[x(b+i),y(q)])),dates=[...d.before,...d.dates],pts=[];level(f,y,0,top);
    add(f.s,'line',{x1:x(b-1),x2:x(b-1),y1:f.T,y2:f.H-f.B,stroke:'var(--quiet)','stroke-dasharray':'3 4'});line(f,d.real.map((v,i)=>[x(i),y(v)]),'var(--ink)',2);line(f,after(d.plan),'var(--grey)',2.5);line(f,after(d.brains),'var(--blue)',2.5);if(d.later)d.later.forEach((v,i)=>add(f.s,'circle',{cx:x(b+i),cy:y(v),r:3,fill:'var(--ink)'}));months(f,dates,x);
    d.real.forEach((v,i)=>pts.push({x:x(i),y:y(v),main:num(v)+' in stock',more:day(dates[i])}));d.brains.forEach((v,i)=>{pts.push({x:x(b+i),y:y(v),main:num(v)+', say the brains',more:day(dates[b+i])});pts.push({x:x(b+i),y:y(d.plan[i]),main:num(d.plan[i])+', says the plan',more:day(dates[b+i])});if(d.later)pts.push({x:x(b+i),y:y(d.later[i]),main:num(d.later[i])+', what happened',more:day(dates[b+i])})});hover(box,f,pts);
    key(box,[['l ink','Stock so far'],['l grey','The plan'],['l','The brains'],...(d.later?[['o ink','What happened later']]:[])])}};
const draw=b=>{if(b.clientWidth)charts[data[b.dataset.chart].kind](b,data[b.dataset.chart])},drawAll=()=>document.querySelectorAll('.chart').forEach(b=>{if(b.closest('details').open)draw(b)});
document.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',()=>d.querySelectorAll('.chart').forEach(draw)));addEventListener('resize',drawAll);drawAll();
"""
MORE_STYLE = """
:root{--grey:light-dark(#b3b3ae,#6a6a66);--grey2:light-dark(#85857f,#95958f);--wash2:light-dark(#257de03d,#338ced55)}
h3{font-size:15px;margin:18px 0 4px}ul{margin:4px 0;padding-left:20px}li{margin:3px 0}.key{font-size:13px;color:var(--quiet);margin:0 0 6px;line-height:1.9}.key i{display:inline-block;vertical-align:middle;margin:0 6px 2px 0;font-style:normal}.key i:not(:first-child){margin-left:14px}
.key .l{width:18px;border-top:3px solid var(--blue)}.key .l.grey{border-color:var(--grey)}.key .l.grey2{border-color:var(--grey2)}.key .l.ink{border-color:var(--ink)}.key .l.dash{border-top:2px dashed var(--quiet)}.key .o{width:8px;height:8px;border-radius:50%;background:var(--blue)}.key .o.ink{background:var(--ink)}
.key .b{width:9px;height:13px;border-radius:2px;background:var(--wash2)}.key .b2{width:13px;height:10px;border-radius:2px;background:var(--blue)}.key .b2.grey{background:var(--grey)}code{font-size:14px;background:var(--wash);border-radius:5px;padding:2px 6px}
"""


class Page:
    """Turns the findings into lines. Each one opens to show its charts."""

    def __init__(self, f, later=None):                      # `later` is what really happened after today, if it is known
        self.f, self.later, self.charts = f, later, []

    def chart(self, d, note=""):
        self.charts.append(dict(week=self.f.week) | d)
        return f"<div class=chart data-chart={len(self.charts) - 1}></div>" + (f"<p class=quiet>{escape(note)}</p>" if note else "")

    def empty(self):
        f = self.f
        total, short = sum(float(v.mean()) for v in f.causes.values()), f.different["sent"]
        causes = sorted(({"name": CAUSES[k][0].upper() + CAUSES[k][1:], "value": round(100 * float(v.mean()) / total, 1)} for k, v in f.causes.items() if v.mean() > .01 * total), key=lambda r: -r["value"])
        text, inside = f"Shelves were empty {percent(really(f.past, f.now).summary()['empty'], 1)} of the time.", ""
        if short:
            d = short[0]
            nothing = nothing_came(d, came_in(f.data, f.past), f.past, f.learned)
            part = f.causes["short"].mean() / total
            text += f" {'Nearly all' if part > .95 else 'About half' if .45 < part < .56 else f'About {percent(part)}'} of that goes back to one shortage: for {nothing[1] - nothing[0] + 1} {f.week}s, no {str(d.who).lower()} reached the warehouse."
            inside += f"<p>No file says that. The brains worked it out from the stock in the warehouse and from what left it. Follow the gap down:</p>" + self.chart(f.chain_chart(d), f"{d.who}, for each {f.week}. The stronger the blue, the more.")
        helped = " A forecast that is too high also helped here: it left more stock than needed, and that is useful in a shortage." if f.causes["lean"].mean() < -.01 * total else ""
        return text, inside + "<h3>Why shelves were empty</h3>" + self.chart(dict(kind="causes", rows=causes, title="Why shelves were empty"), f"Share of all empty shelves. The brains play the past again with each cause taken away, and with every combination of them, so the parts add up.{helped}")

    def forecast(self):
        f, found = self.f, self.f.different["forecast"]
        text = f"The forecast of {', and that of '.join(f'{str(d.who).lower()} is always about {lean_words(d.value / d.rest)}' for d in found)}. The plan does not know that."
        why, stock = next((r for r in f.why if r.name == "forecast"), None), f.past.stock.mean(axis=1) / f.size
        rows = [[d.who, lean_words(d.value / d.rest), f"{np.average(stock[d.rows], weights=f.size[d.rows]):.1f} {f.week}s"] for d in found]
        rest = np.setdiff1d(np.arange(len(f.item)), np.concatenate([d.rows for d in found]))
        inside = self.chart(f.scatter_chart(), f"Each dot is one item in one store. Upwards is more stock, in {f.week}s of sales.")
        if why:
            inside = f"<p>A forecast that is 10% higher goes with about {percent(why.per)} more stock.</p>" + inside
        from page import table
        inside += table(["", "Forecast", "Stock"], [*rows, ["All others", "about right", f"{np.average(stock[rest], weights=f.size[rest]):.1f} {f.week}s"]], [1])
        if f.off is not None:
            names = {"given": "The forecast in the files", "corrected": "The same, corrected", "their own": "One the brains make themselves", BOTH: "Halfway between those two"}
            inside += f"<p>So the brains score it first. They take out what is always too high or too low, and make a forecast of their own to compare it with. This is how far off each one was on earlier {f.week}s, with the rest hidden. The best one is used.</p>" + \
                table(["", "Off by", ""], [[names[k], percent(v), "used" if k == f.best else ""] for k, v in f.off.items() if k in names], [2])
        return text, inside

    def ahead(self):
        from page import table
        f, parts, words, sent = self.f, [], [], []
        plan, n = f.learned.sheet.x[f.learned.ship][f.rows], f.after.stock.shape[1]
        k = min(8, n) - 1
        total = lambda x, rows: count(x[rows][:, :k + 1].sum())
        for d in f.different["forecast"]:
            c = f.ahead_chart(d.rows)
            if self.later:
                c["later"] = nice(self.later["stock"][d.rows][:, :n].sum(axis=0))
            words.append((c["brains"][k] / c["plan"][k] - 1, d.who, k + 1))
            parts.append(f"<h3>{escape(d.who)}</h3>" + self.chart(c | dict(title=f"Stock of {d.who}")))
        for who, rows in [(d.who, d.rows) for d in f.different["forecast"]] + [("Everything", np.arange(len(f.item)))]:
            sent.append([who, total(plan, rows), total(f.after.sent, rows), *([total(self.later["sent"], rows)] if self.later else [])])
        change, who, k = max(words, key=lambda w: abs(w[0]))
        text = f"In {k} {f.week}s there will be about {percent(abs(change))} {'more' if change > 0 else 'less'} {str(who).lower()} in the stores than the plan says."
        return text, "<p>The plan believes its own forecast, so it expects the stock to be back to normal soon. The brains use a better forecast for what customers will buy, and let the plan send what it would send.</p>" + "".join(parts) + f"<h3>Shipments to the stores in the next {k} {f.week}s</h3>" + \
            table(["", "The plan", "The brains", *(["What happened"] if self.later else [])], sent) + ("<p class=quiet>What happened later is known because this company is made up. The brains did not see it.</p>" if self.later else "")

    def late(self):
        f, found = self.f, self.f.different["late"]
        c, planned = f.surprise_chart()
        slow = listed(sorted(d.who for d in found))
        by = np.mean([d.value for d in found])
        first, last = c["lines"][0], c["lines"][-1]
        return f"Trucks to {slow} take {'a ' + f.week if abs(by - 1) < .2 else f'{by:.1f} {f.week}s'} longer than the plan counts on.", \
            f"<p>The list of shipments says so, and the stock itself says the same. When less is sold than expected, the stock stays too high until the next plan sends less and that truck arrives. " + (f"The plan counts on {planned} {f.week}{'s' if planned > 1 else ''} for both {first['name']} and {last['name']}. " if planned else "") + \
            f"In {first['name']} it takes {first['weeks']} {f.week}s until the surplus is gone, and in {last['name']} {last['weeks']}.</p>" + self.chart(c, "How many pieces too many are in stock, for each piece that was not sold. It grows at first, because the next trucks are already on their way.")

    def safety(self):
        c, table, served = self.f.safety_chart()
        best, now = table.loc[WAYS[2]], c["now"]
        return f"{best.stock:.1f} {self.f.week}s of stock in the stores could serve {percent(best.served)} of what customers want. Now there are {now[0]:.1f} {self.f.week}s, for {percent(now[1] / 100, 1).replace('100.0', '100')}.", \
            f"<p>For that, set each safety stock by how far off the forecast of that item in that store usually is, and leave out what is always too high or too low. The three dots are three ways to set it that all aim for {percent(GOAL)}. They were set on the first part of the past, and this is how they did on the last part.</p>" + self.chart(c, "How much of what customers want they get, against the stock that it takes.") + \
            f"<p>All of this counts on a warehouse that has enough. With the shortage above in it, the stock of now served {percent(served)}, and {best.stock:.1f} {self.f.week}s would have served {percent(best.short)}.</p>"

    def matters(self):
        c = self.f.tornado_chart()
        first = [r["name"][0].lower() + r["name"][1:] for r in c["rows"][:2]]
        return f"Empty shelves depend most on {first[0]}, and then on {first[1]}.", "<p>One thing is changed at a time, and the past is played again. The longer the bar, the more it matters.</p>" + self.chart(c, f"How often shelves would have been empty. With nothing changed it comes out at {c['now']:.1f}%.")

    def rules(self):
        f = self.f
        said, redone = describe(f.learned, f.tables), f.learned.redone()
        blocks = "".join(f"<h3>{escape(k[0].upper() + k[1:])}</h3><ul>{''.join(f'<li>{escape(x)}</li>' for x in v)}</ul>" for k, v in said.items() if k != "stock")
        c = f.plan_chart()
        cells = (f.learned.until() * 3).sum()
        return "How this DRP system works, in plain words.", f"<p>Nobody told the brains. They tried the usual building blocks until these wrote the same plan again. {'All' if min(redone.values()) > .9995 else percent(min(redone.values()), 1) + ' of the'} {count(cells)} numbers are the same.</p><p><code>{escape(said['stock'][0])}</code></p>{blocks}<h3>{escape(c['title'])}</h3>" + self.chart(c)

    def trust(self, truth):
        from page import table
        f, real = self.f, really(self.f.past, self.f.now)
        a, b = f.now.summary(), real.summary()
        rows = [["Shelves empty", percent(a["empty"], 1), percent(b["empty"], 1)], ["Customers got what they wanted", percent(a["served"], 1), percent(b["served"], 1)], [f"Stock, in {f.week}s of sales", f"{a['stock']:.2f}", f"{b['stock']:.2f}"]]
        return "How far can you trust this page?", "<p>The brains first play the past again with nothing changed. If that does not come out as it really was, nothing else here counts.</p>" + table(["", "Played", "Really"], rows) + (f"<p>This company is made up, so the truth is known: {escape(truth)}</p>" if truth else "")

    def make(self, title, about, truth=""):
        from page import STYLE
        f, lines = self.f, [self.empty()]
        lines += [self.forecast(), self.ahead()] if f.different["forecast"] else []
        lines += [self.late()] if f.different["late"] else []
        lines += [self.safety(), self.matters(), self.rules()]
        fold = lambda text, inside, open_=False: f"<details{' open' if open_ else ''}><summary>{escape(text)}</summary><div class=more>{inside}</div></details>"
        body = f"<h1>{escape(title)}</h1><p class=quiet>{escape(about)} Tap a line to see what is behind it.</p>{''.join(fold(*x, i == 0) for i, x in enumerate(lines))}<h2>If you want more</h2>{fold(*self.trust(truth))}"
        inside = json.dumps(self.charts, default=float).replace("</", "<\\/")
        return f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{escape(title)}</title><style>{STYLE}{MORE_STYLE}</style></head><body><main>{body}</main><script type=application/json id=data>{inside}</script><script>{SCRIPT}</script></body></html>"


def main():
    warnings.filterwarnings("ignore")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("system", choices=list(SYSTEMS), nargs="?", default="cover")
    parser.add_argument("--seed", type=int, default=8, help="another number makes another company of the same kind")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    company = Company(args.system, args.seed)
    f = Findings({k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in company.files(hide=False).items()})
    kept = company.system.times[0]
    mine = np.array([(int(i) - 1000) // 7 * len(company.region) + int(p[1:]) - 1 for i, p in zip(f.item, f.place)])
    later = {k: np.array([w[k] for w in company.past[kept:]]).T[mine] for k in ("stock", "sent")}
    late = [f"S{k + 1:02d}" for k in np.flatnonzero(company.late)]
    truth = f"the forecast of {FAMILIES[company.high].lower()} is {lean_words(company.wrong[company.high])}, that of {FAMILIES[company.low].lower()} is {lean_words(company.wrong[company.low])}, " + (f"trucks to {listed(late)} take a {f.week} longer, " if late else "") + \
        f"and {FAMILIES[company.stop[0]].lower()} could not be made for {company.stop[2] - company.stop[1]} {f.week}s."
    page = Page(f, later).make("What the brains found out about a DRP system", f"A made-up company with {len(company.case)} items, {len(company.region)} stores and a warehouse. Made from its files up to {f.past.dates[-1] + (f.learned.sheet.dates[0] - f.past.dates[-1]) - pd.Timedelta(days=1):%d %b %Y}.", truth)
    folder = args.out / args.system.replace(" ", "-")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "page.html").write_text(page)
    print(f"Open {folder / 'page.html'}")


if __name__ == "__main__":
    main()
