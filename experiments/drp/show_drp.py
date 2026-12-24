"""Puts what the brains find out about a planning system on one page.

    python show_drp.py cover --seed 8

Makes one of the five companies of systems.py, and lets the brains look at its files as they were a month ago, a week ago and
today. Writes out/<system>/page.html, which opens in any browser and needs no internet, and keeps what they thought each time in
out/<system>/runs. The company is made up, so the last line can say what was really true.
"""
import argparse
import json
import shutil
import sys
import warnings
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "any-data"))
from comparing import BOTH                                                              # noqa: E402
from describing import describe, listed                                                 # noqa: E402
from doubting import GUESS                                                              # noqa: E402
from explaining import CAUSES, came_in, nothing_came                                    # noqa: E402
from findings import Findings, nice                                                     # noqa: E402
from graphs import STYLE as GRAPHS                                                      # noqa: E402
from graphs import look, script                                                         # noqa: E402
from guarding import Gate, Log, limits_in, may                                          # noqa: E402
from keeping import EARLY, groups_of, keep, look_back                                   # noqa: E402
from page import STYLE, table                                                           # noqa: E402
from replaying import WAYS, really, replay                                              # noqa: E402
from scenarios import ENOUGH, GIVEN, NOW, SHORT, TIMES, Scenarios                         # noqa: E402
from systems import FAMILIES, SYSTEMS, Company                                          # noqa: E402
from tracking import ahead_since, earlier, findings_since, lists_since                  # noqa: E402
from versions import Versions, in_words                                                 # noqa: E402

CHARTS = """
Object.assign(charts,{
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
    key(box,[['l ink','Stock so far'],['l grey','The plan'],['l','The brains'],...(d.later?[['o ink','What happened later']]:[])])},
  whatif(box,d){const st=box.state??={pick:[0,0,Math.max(d.names[2].findIndex(n=>n.includes('as much as now')),0),0],show:0},[a,b,c,e]=st.pick,past=d.past[a][b][c][e],soon=d.soon[a][b][c],now=d.past[0][0][0][e],later=d.soon[0][0][0],n=past.w[0].length,m=soon.w[0].length,same=!st.pick.slice(0,3).some(v=>v),again=()=>{const at=document.activeElement?.dataset?.at;charts.whatif(box,d);if(at)box.querySelector(`[data-at="${at}"]`).focus()};
    box.textContent='';const bar=make(box,'div',{className:'pick long'}),pick=(name,options,value,put,at)=>{const s=make(make(bar,'label',{},name),'select');s.dataset.at=at;options.forEach((o,i)=>make(s,'option',{value:i},o));s.value=value;s.onchange=()=>{put(+s.value);again()}};
    ['Forecast','Trucks','Safety stock','Warehouse, until now'].forEach((name,k)=>{if(d.names[k].length>1)pick(name,d.names[k],st.pick[k],v=>st.pick[k]=v,'p'+k)});pick('Show',['Stock in the stores','Sent to the stores','Shelves empty, in %','Sold'],st.show,v=>st.show=v,'show');
    const k=st.show,by=k==2?10:1,on=x=>x[k].map(v=>v/by),none=q=>Array(q).fill(null),real=on(d.real.w),mine=on(past.w),ahead=on(soon.w),was=on(later.w),g=make(box,'div',{className:'chart in'});
    charts.together(g,{dates:d.dates,week:d.week,height:230,title:'What would happen',split:n,shade:[],series:[{name:'What really happened',as:'ink',values:[...real,...none(m)]},...(same?[]:[{name:'As it is now, in the weeks to come',short:'As it is now',as:'grey',dash:1,values:[...none(n-1),real[n-1],...was]}]),{name:same?'The same, played by the brains':'Your choice',as:'blue',values:[...mine,...none(m)]},{name:'',short:same?'Played by the brains':'Your choice',as:'blue',dash:1,values:[...none(n-1),real[n-1],...ahead]}]});
    const pc=v=>(v/10).toFixed(1)+'%',row=(name,f,i)=>[name,i==9?num(d.real.w[1].reduce((p,q)=>p+q)/n):f(d.real.s[i]),i==9?num(now.w[1].reduce((p,q)=>p+q)/n):f(now.s[i]),i==9?num(past.w[1].reduce((p,q)=>p+q)/n):f(past.s[i])],coming=(name,f,i)=>[name,'',f(later.s[i]),f(soon.s[i])],
      table=(head,rows)=>{const t=make(make(box,'div',{className:'wide'}),'table'),h=make(make(t,'thead'),'tr'),bd=make(t,'tbody');head.forEach(x=>make(h,'th',{},x));rows.forEach(q=>{const l=make(bd,'tr');q.forEach((x,i)=>make(l,i||q.length>1?'td':'th',q.length>1?{}:{colSpan:head.length},x))})},w=v=>(v/100).toFixed(1);
    table(['','Really','Played, as it is now','Your choice'],[[`The last ${n} ${d.week}s`],row('Customers got what they wanted',pc,0),row('Shelves empty',pc,1),row(`Stock, in ${d.week}s of sales`,w,2),row(`Sent, each ${d.week}`,num,9),[`The next ${m} ${d.week}s`],coming('Customers get what they want',pc,0),coming('Shelves empty',pc,1),coming(`Stock, in ${d.week}s of sales`,w,2)]);
    if(!same){make(box,'h3',{},`Who gains and who loses, in the last ${n} ${d.week}s`);table(['','Shelves empty, now','Your choice','Stock now',`Your choice`],d.groups.map((q,i)=>[q,pc(now.g[i][1]),pc(past.g[i][1]),w(now.g[i][2]),w(past.g[i][2])]))}
    if(st.pick.some((v,i)=>v)){const z=make(bar,'button',{className:'go'},'As it is now');z.onclick=()=>{st.pick=[0,0,0,0];again()}}},
  against(box,d){const f=frame(box,d,300,{B:40}),top=d.top,x=v=>f.L+Math.min(v,top)/top*(f.W-f.L-f.R),y=v=>f.H-f.B-Math.min(v,top)/top*(f.H-f.T-f.B);level(f,y,0,top);
    ticks(0,top,6).forEach(v=>add(f.s,'text',{x:x(v),y:f.H-22,'text-anchor':'middle'},v));add(f.s,'text',{x:(f.L+f.W-f.R)/2,y:f.H-5,'text-anchor':'middle'},`The best safety stock, in ${d.week}s of sales`);line(f,[[x(0),y(0)],[x(top),y(top)]],'var(--quiet)',1.5,'4 4');
    d.points.forEach(p=>add(f.s,'circle',{cx:x(p[0]),cy:y(p[1]),r:3,fill:p[1]>p[0]?'var(--blue)':'var(--ink)','fill-opacity':.45}));
    hover(box,f,d.points.map(p=>({x:x(p[0]),y:y(p[1]),main:`${num(p[1])} ${d.week}s now, best is ${num(p[0])}`,more:p[2]})));key(box,[['o','More than needed'],['o ink','Too little']])}});
"""
MORE_STYLE = GRAPHS + """
h3{font-size:15px;margin:18px 0 4px}ul{margin:4px 0;padding-left:20px}li{margin:3px 0}code{font-size:14px;background:var(--wash);border-radius:5px;padding:2px 6px}
.pick.long select{max-width:min(290px,76vw)}.tree{margin:12px 0}.ver{border:0;border-radius:0;background:none;margin:0;position:relative}.ver summary{padding:9px 4px 9px 44px;min-height:44px}.ver summary::before{display:none}.ver .more{padding:0 4px 12px 44px}
.ver::after{content:"";position:absolute;left:8px;top:0;bottom:0;width:2px;background:var(--line);z-index:0}.ver:first-child::after{top:22px}.ver:last-child::after{bottom:auto;height:22px}.ver svg{position:absolute;left:0;top:0;width:34px;height:44px;z-index:1;fill:none;stroke:var(--grey);stroke-width:2}
.ver circle{fill:var(--card);stroke:var(--grey)}.ver circle.on{fill:var(--ink);stroke:var(--ink)}.ver circle.in{fill:var(--blue);stroke:var(--blue)}
.tag{font-size:12px;color:var(--quiet);border:1px solid var(--line);border-radius:20px;padding:1px 8px;margin-left:8px;white-space:nowrap}.yes::before,.no::before{display:inline-block;width:18px;font-weight:600}.yes::before{content:"✓";color:var(--blue)}.no::before{content:"✗"}.tried{list-style:none;padding:0}
"""


MOST = 4                                                # changes at the top of the page. Smaller ones are together in one line


def percent(v, digits=0):
    return f"{100 * v:.{digits}f}%"


def count(v):
    return f"{v:,.0f}" if v >= 100 else f"{v:.2g}"


def lean_words(v):
    return f"{percent(abs(v - 1))} too {'high' if v > 1 else 'low'}"


def date(d):
    return f"{d.day} {d:%B}"


def lower(name):
    """A family in the middle of a sentence. A code stays as it is, and so does a region: snacks in North."""
    name = str(name)
    return name if any(c.isdigit() for c in name) else name[:1].lower() + name[1:]


class Page:
    """Turns the findings into lines. Each one opens to show its charts."""

    def __init__(self, f, runs=(), later=None, gate=None, log=None, versions=None, scenarios=None, processes=1):  # `runs` are earlier runs. `later` is what really happened after today, if it is known
        self.f, self.runs, self.later, self.charts, self.gate, self.log, self.versions, self.scenarios, self.processes = f, list(runs), later, [], gate, log, versions, scenarios, processes
        self.week_ago, self.month_ago = (earlier(self.runs, f.date, d) for d in ((30, 91) if f.week == "month" else (7, 28)))

    def chart(self, d, note=""):
        self.charts.append(dict(week=self.f.week) | d)
        return f"<div class=chart data-chart={len(self.charts) - 1}></div>" + (f"<p class=quiet>{escape(note)}</p>" if note else "")

    def itself(self, label, who):
        """A button to look at one group in the part of the page where everything can be filtered. A corner sets two filters."""
        clean = lambda n: n.split(".")[-1].replace("each ", "").replace("_", " ").capitalize()
        return look(f"Look at {lower(who)} yourself", **dict(zip(map(clean, label.split(" and ")), str(who).split(" in "))))

    # What changed

    def changes(self):
        f, out, told = self.f, [], set()
        when = f.past.dates
        now = f.run()
        for tag, before in ((f"new this {f.week}", self.week_ago), ("new this month" if f.week == "week" else "new this quarter", self.month_ago)):
            if before is None:
                continue
            for r in findings_since(now, before):
                key = r["what"], r["who"]
                if key in told or r["state"] in ("same", "weaker", "stronger") or (r["what"], r["state"]) == ("forecast", "over"):
                    continue                                                            # what became of advice is told somewhere else
                told.add(key)
                who, since, name = r["who"], f"since {date(r['first'])}", lower(r["who"])
                rows = np.flatnonzero(f.group(r["label"]) == r["who"])
                first = int(np.searchsorted(when, r["first"]))
                band = [(first, f.count - 1, {"sold": "Sells more or less than expected", "late": "Trucks came later", "sent": "The warehouse ran short", "forecast": "The forecast is off"}[r["what"]])]
                if r["what"] == "sold":
                    if r["state"] == "over":
                        continue
                    m = next(m for m in f.moved if (m.label, str(m.who)) == (r["label"], who))
                    x, after, n = r["value"], f.if_it_lasts(m), min(10, f.after.stock.shape[1])
                    how = "about twice as much as" if 1.8 < x < 2.3 else "about half of what is" if .43 < x < .57 else f"{percent(abs(x - 1))} {'more' if x > 1 else 'less'} than"
                    none = np.array([(after.stock[rows][f.place[rows] == p][:, :n].sum(axis=0) <= 0) for p in np.unique(f.place[rows])])
                    gone = int(none.any(axis=1).sum())
                    out.append((f"{('Item ' if 'item' in r['label'] and who[0].isdigit() else '') + who} sells {how} expected, {since}.", tag,
                                self.chart(f.combined(rows, f"{who}: stock, sales and forecast", weeks=26, ahead=n, shade=band, after=after), "Everything here is in pieces, so it shares one scale. The dashed lines show what happens if it goes on like this, and nobody changes the plan.")
                                + (f"<p>If it goes on like this, {gone} of {len(none)} stores will run out, the first one in the week of {date(f.learned.sheet.dates[int(np.argmax(none.any(axis=0)))])}. The brains cannot know if it will. If you know the reason, such as a promotion or one large order, you do.</p>" if gone else "<p>The plan can cope with it for now.</p>") + self.itself(r["label"], who)))
                elif r["what"] == "late":
                    out.append((f"Trucks to {who} {'also arrive' if any(d.first == 0 for d in f.different['late']) else 'arrive'} {'a ' + f.week if abs(r['value'] - 1) < .2 else format(r['value'], '.1f') + ' ' + f.week + 's'} later than the plan counts on, {since}." if r["state"] == "new" else f"Trucks to {who} are on time again.", tag,
                                "<p>Ask what is behind it before you change anything. If it stays like this, the plan has to count on it.</p>" + self.chart(f.combined(rows, f"{who}: stock, sales and forecast", weeks=26, shade=band), "The shaded weeks are the ones in which the late trucks left.") + self.itself(r["label"], who)))
                elif r["what"] == "sent":
                    out.append((f"The warehouse sends less {name} than the stores ask for, {since}." if r["state"] == "new" else f"The warehouse has enough {name} again.", tag, self.chart(f.combined(rows, f"{who}: stock, sales and forecast", weeks=26, shade=band)) + self.itself(r["label"], who)))
                else:
                    out.append((f"The forecast of {name} is {lean_words(r['value'] / r['usual'])}, {since}.", tag, self.chart(f.combined(rows, f"{who}: stock, sales and forecast", weeks=26, shade=band)) + self.itself(r["label"], who)))
        small = out[MOST:]
        return out[:MOST] + self.new_plan() + ([(f"{len(small)} smaller changes.", "", "".join(f"<h3>{escape(text)}</h3>{inside}" for text, _, inside in small))] if small else []) + [self.the_rest()]

    def new_plan(self):
        """What is expected, and what the plan sends, compared with a month ago and for the same weeks."""
        f, before = self.f, self.month_ago
        if before is None:
            return []
        from slicing import tells_most
        out, now = [], f.run()
        index = pd.MultiIndex.from_frame(f.past.things)
        for about, words in (("sent", "The plan now sends {} than it did a month ago"), ("sold", "The brains expect {} than a month ago")):
            both, weeks = ahead_since(now, before, about)
            both = both.reindex(index).fillna(0)
            s = tells_most(both["then"], both["now"], f.labels, f.item)
            if abs(s.change) < .05 or abs(s.after - s.before) < .02 * both["then"].sum():
                continue
            more = f"{percent(abs(s.change))} {'more' if s.change > 0 else 'less'}{'' if s.who == 'everything' else ' ' + ('of item ' if 'item' in s.label and str(s.who)[0].isdigit() else '') + lower(s.who)}"
            label = next(n for n in f.labels if len(np.unique(f.labels[n])) <= 5) if s.label == "everything" else s.label
            rows = [[g, count(both["then"][f.labels[label] == g].sum()), count(both["now"][f.labels[label] == g].sum()), f"{100 * (both['now'][f.labels[label] == g].sum() / max(both['then'][f.labels[label] == g].sum(), 1e-9) - 1):+.0f}%".replace("-", "−")] for g in np.unique(f.labels[label])]
            rows = sorted(rows, key=lambda r: -abs(float(r[3].replace("−", "-")[:-1])))[:6]
            out.append((words.format(more) + f", for the same {len(weeks)} {f.week}s.", "", table(["", "A month ago", "Now", "Change"], rows + [["Everything", count(both["then"].sum()), count(both["now"].sum()), f"{100 * (both['now'].sum() / both['then'].sum() - 1):+.0f}%".replace("-", "−")]])
                        + (f"<p class=quiet>The Slicer tried every way to cut this. Without {lower(s.who)}, the change would be {100 * s.rest:+.0f}%.</p>".replace("-", "−") if s.label != "everything" else "")))
        return out[:2]

    def the_rest(self):
        """The usual numbers, next to those of earlier weeks, and how far each of them usually moves."""
        from tracking import usual_move
        f, past, k = self.f, self.f.past, self.f.every
        sold, stock, forecast, wanted = (x.sum(axis=0) for x in (past.sold, past.stock, past.forecast, past.wanted))
        empty = ((past.stock <= 0) & (past.wanted > 0)).mean(axis=0)
        year = 12 if f.week == "month" else 52
        smooth = lambda x: pd.Series(x).rolling(4, min_periods=1).mean().to_numpy()
        lines = {"Sold": (sold, count, 1), "In stock": (stock, count, 1), f"Stock, in {f.week}s of sales": (stock / np.maximum(smooth(wanted), 1e-9), lambda v: f"{v:.1f}", 1), "Shelves empty": (empty, lambda v: percent(v, 1), 0), "Forecast, too high (+)": (forecast / wanted - 1, lambda v: f"{100 * v:+.0f}%".replace("-", "−"), 0)}
        rows, far = [], 0
        for name, (x, show, share) in lines.items():
            move = usual_move(np.log(np.maximum(x, 1e-9)) if share else x, 1)
            now = np.log(x[-1] / x[-2]) if share else x[-1] - x[-2]
            far += abs(now) > 3 * move
            rows.append([name, show(x[-1]), show(x[-2]), show(x[-1 - k]), show(x[-1 - year]) if len(x) > year else "", ("±" + (percent(np.exp(move) - 1) if share else f"{100 * move:.1f} points"))])
        return (f"{'All other numbers moved' if not far else 'Apart from that, most numbers moved'} as much as they usually do.", "", table(["", f"Last {f.week}", "Before that", f"{k} {f.week}s ago", "A year ago", "Usual move"], rows))

    # What to do

    def to_do(self):
        f, out = self.f, []
        for a in f.advice:
            if a.verdict == "no":
                continue
            before, after = a.gives
            tried = "".join(f"<li class={'yes' if fine else 'no'}>{escape(words)}</li>" for _, fine, words in a.checks)
            who = "all stores" if a.kind == "line" else lower(a.about)
            short = f"For {who}: " if a.kind != "line" else ""
            inside = f"<p>{escape(a.because)} This is for {escape(a.who)}.{' It takes ' + escape(a.cost) + ', and the files do not say what that costs. So this is your choice.' if a.cost else ''}</p>"
            if a.kind == "forecast":
                inside += self.chart(f.combined(a.rows, f"{a.about}: stock, sales and forecast"), "The stock, what was sold and what was expected share one scale, as they are all pieces.")
            if a.kind == "line":
                c, best, served = f.safety_chart()
                inside += self.chart(c, "How much of what customers want they get, against the stock that it takes. The three dots are three ways to set the safety stock, set on the first part of the past and shown on the last part. The warehouse always has enough here.") + \
                    f"<p>With the shortage above in it, the stock of now served {percent(served)}, and {best.loc[WAYS[2], 'stock']:.1f} {f.week}s would have served {percent(best.loc[WAYS[2], 'short'])}. So this is your choice: less stock, or more to live on when the warehouse runs short.</p>"
            else:
                inside += table([short.strip(), "Now", "With this alone"], [["Stock, in " + f.week + "s of sales", f"{before['stock']:.1f}", f"{after['stock']:.1f}"], ["Shelves empty", percent(before["empty"], 1), percent(after["empty"], 1)]])
            inside += f"<h3>What the Reviewer tried</h3><ul class=tried>{tried}</ul>"
            if a.kind == "forecast":
                inside += self.itself(next(n for n, g in (f.labels | f.corners).items() if a.about in g), a.about)
            tag = "your choice" if a.verdict == "your choice" else ""
            out.append((a.text + ".", tag, inside))
        if ask := self.ask():
            out.append(ask)
        if no := [a for a in f.advice if a.verdict == "no"]:
            out.append((f"{len(no)} other idea{'s' if len(no) > 1 else ''} did not pass the review.", "", "".join(f"<h3>{escape(a.text)}</h3><ul class=tried>{''.join(f'<li class=no>{escape(words)}</li>' for _, fine, words in a.checks if not fine)}</ul>" for a in no)))
        return out

    def ask(self):
        """Something that no setting can take away."""
        f = self.f
        for d in f.different["sent"]:
            nothing = nothing_came(d, came_in(f.data, f.past), f.past, f.learned)
            lost = (replay(f.learned, f.past, short=0).sold.sum() - f.now.sold.sum())
            return (f"Find out why no {lower(d.who)} reached the warehouse for {nothing[1] - nothing[0] + 1} {f.week}s.", "ask", f"<p>It began on {date(f.past.dates[nothing[0]])}. No setting of the plan would have prevented it. Without it, customers would have bought about {count(lost)} pieces more. The brains cannot see the reason in these files, but someone will know.</p>") if nothing else None

    def followed(self):
        f, out = self.f, []
        for d, since, real, played, without, told in f.followed(self.runs):
            weeks = f.count - since
            worked = real["empty"] < .7 * without["empty"] or real["stock"] < .9 * without["stock"]
            out.append((f"The forecast of {lower(d.who)} was put right on {date(f.past.dates[since])}. {'It worked.' if worked else 'It did not help much.'}", "done",
                        self.chart(f.combined(d.rows, f"{d.who}: stock, sales and forecast", shade=[(since, f.count - 1, "The forecast is right")]), f"Before that, the forecast was {lean_words(d.value / d.rest)}. The stock follows after a few {f.week}s.") +
                        table([str(d.who), "Shelves empty", f"Stock, in {f.week}s"], [["What really happened since", percent(real["empty"], 1), f"{real['stock']:.1f}"], ["The same, played by the brains", percent(played["empty"], 1), f"{played['stock']:.1f}"], ["If nothing had been done", percent(without["empty"], 1), f"{without['stock']:.1f}"]]) +
                        "<p class=quiet>The last line is the same weeks with the same customers, but with the old forecast. So a good or a bad season does not count.</p>"))
        return out

    def history(self):
        """Every version of the plan and every proposal next to it, with what came of it. Drawn like the branches of a tree, the newest on top."""
        if self.versions is None:
            return None
        v, f, groups, lines, score = self.versions, self.f, groups_of(self.f), [], []
        every = v.history()
        DRAWN = {"plan": "<circle cx=9 cy=22 r=5 class=on />", "change": "<path d='M9 44C9 34 25 36 25 22S9 10 9 0'/><circle cx=25 cy=22 r=5 class=in />", "open": "<path d='M9 44C9 34 25 36 25 24'/><circle cx=25 cy=22 r=5 />",
                 "turned down": "<path d='M9 44C9 34 25 36 25 27'/><path d='M21 18l8 8m0-8l-8 8' class=x />"}
        for r in every:
            came, mine = r["came"], r["who"] == "You"
            inside, tag, text = [], "", r["did"][0].upper() + r["did"][1:]
            if r["state"] == "plan":
                before = [x for x in every if x["state"] == "plan" and x["when"] < r["when"]]
                text = f"{text} came in."
                inside.append(f"<p>{self.moved_between(before[0]['full'], r['full'])}</p>" if before else "<p>The first plan that the brains saw.</p>")
            else:
                changes = v.changes(v.repo.object_store[r["full"]].parents[0], r["full"])
                if came:
                    tag = {"helped": "it helped" if r["state"] == "change" else "it would have helped", "made it worse": "it made things worse" if r["state"] == "change" else "it would have made things worse"}.get(came["says"], "no clear difference")
                    score.append((r["who"], r["state"], came["says"]))
                elif r["state"] == "change":
                    tag = "too early to say"
                waits = "waits for you" if r["state"] == "open" else "turned down" if r["state"] == "turned down" else ""
                tag = " · ".join(x for x in (waits, tag) if x)
                text = f"You changed the plan: {r['did']}." if mine else f"You said yes to: {r['did']}." if r["state"] == "change" else f"{text}."
                inside.append(f"<p>{escape(r['why'][0].upper() + r['why'][1:])}{'' if r['why'].endswith('.') else '.'} {'Proposed by the ' + r['who'] + ' on ' + date(r['made']) + '.' if not mine else ''}</p>")
                inside.append(f"<p class=quiet>What it changes in the plan: {escape(in_words(changes, groups))}. That is {len(changes):,} numbers.</p>")
                if r["answer"]:
                    inside.append(f"<p>{'The Reviewer said no: ' if r['state'] == 'turned down' else ''}{escape(r['answer'])}</p>")
                rows, e = [], r["expects"] or {}
                if "empty" in e:
                    rows += [["Shelves empty", *(percent(x, 1) for x in e["empty"])], [f"Stock, in {f.week}s of sales", *(f"{x:.1f}" for x in e["stock"])]]
                if "off" in e:
                    rows += [["Forecast off by", *(percent(x) for x in e["off"])]]
                if rows:
                    inside.append(table(["What was expected of it", "Without", "With"], rows))
                if came and "needed" in came:
                    inside.append(table([f"What came of it, after {came['weeks']} {f.week}s", "Without", "With"], [["Shelves empty", *(percent(x, 1) for x in came["empty"])], [f"Stock, in {f.week}s of sales", *(f"{x:.1f}" for x in came["stock"])], [f"Stock that it takes to serve {percent(f.goal)}, everywhere", *(f"{x:.2f}" for x in came["needed"])]]))
                    inside.append("<p class=quiet>The brains played these weeks again with it and without it, for the customers that really came.</p>")
                elif came:
                    lean = lambda x: "about right" if abs(x) < .02 else f"{percent(abs(x))} too {'high' if x > 0 else 'low'}"
                    inside.append(table([f"What came of it, after {came['weeks']} {f.week}s", "Without", "With"], [["Forecast off by", percent(came["off_without"]), percent(came["off_with"])], ["All together", lean(came["leans_without"]), lean(came["leans_with"])]]))
            lines.append(f"<details class=ver><summary><svg viewBox='0 0 34 44' aria-hidden=true>{DRAWN[r['state']]}</svg><span><span class=quiet>{r['when'].day} {r['when']:%b}</span> {escape(text)}{f'<span class=tag>{escape(tag)}</span>' if tag else ''}</span></summary><div class=more>{''.join(inside)}</div></details>")
        yes = [x for x in score if x[1] == "change"]
        good = sum(x[2] == "helped" for x in yes)
        text = f"Of the {len(yes)} changes you said yes to that can be scored by now, {good if good else 'none'} helped." if len(yes) > 1 else "Every plan and every change is kept, with what came of it."
        waiting = sum(r["state"] == "open" for r in every)
        return text, "", f"<p>The line on the left is your plan. A branch is a proposal, and it only becomes part of the plan if you say yes. {waiting} still wait for you. When {EARLY} {f.week}s have passed, each one is held against what customers really wanted, also the ones that nobody said yes to.</p><div class=tree>{''.join(lines)}</div>" + \
            "<p class=quiet>All of this is in the folder “plans”, which any program for git can open. A version never changes, so you can always go back to an earlier one, or take one change out again. That makes a new version too.</p>"

    def moved_between(self, a, b):
        """How two plans differ, for the weeks that are in both."""
        (x, y), f = ((self.versions.get(k)["weeks"] for k in (a, b))), self.f
        both = x.index.intersection(y.index)
        n, words = len(both.get_level_values(-1).unique()), []
        for c in ("forecast", "shipments"):
            before, after = x.loc[both, c], y.loc[both, c]
            different = (abs(before - after) > .005 + .001 * abs(before)).mean()
            words.append(f"{percent(different)} of the numbers for {c} are different, and together they are {percent(abs(after.sum() / before.sum() - 1), 1)} {'higher' if after.sum() > before.sum() else 'lower'}")
        return f"For the {n} {f.week}s that are also in the plan before, {words[0]}. {words[1][0].upper() + words[1][1:]}."

    # What is going on

    def empty(self):
        f = self.f
        total, short = sum(float(v.mean()) for v in f.causes.values()), f.different["sent"]
        causes = sorted(({"name": CAUSES[k][0].upper() + CAUSES[k][1:], "value": round(100 * float(v.mean()) / total, 1)} for k, v in f.causes.items() if v.mean() > .01 * total), key=lambda r: -r["value"])
        text, inside = f"Shelves were empty {percent(really(f.past, f.now).summary()['empty'], 1)} of the time.", ""
        if short:
            d = short[0]
            nothing = nothing_came(d, came_in(f.data, f.past), f.past, f.learned)
            part = f.causes["short"].mean() / total
            text += f" {'Nearly all' if part > .95 else 'About half' if .45 < part < .56 else f'About {percent(part)}'} of that goes back to one shortage: for {nothing[1] - nothing[0] + 1} {f.week}s, no {lower(d.who)} reached the warehouse."
            inside += self.chart(f.combined(d.rows, f"{d.who}: stock, sales and forecast", shade=[(*nothing, f"No {lower(d.who)} reached the warehouse")]), f"{d.who} in all stores together. The stock lasted a while. Then it ran out, and sales stopped, although the forecast shows that customers still wanted it.") + \
                f"<p>No file says that nothing came in. The brains worked it out from the stock in the warehouse and from what left it. Follow the gap down:</p>" + self.chart(f.chain_chart(d), f"{d.who}, for each {f.week}. The stronger the blue, the more.") + self.itself(d.label, d.who)
        helped = " A forecast that is too high also helped here: it left more stock than needed, and that is useful in a shortage." if f.causes["lean"].mean() < -.01 * total else ""
        return text, "", inside + "<h3>Why shelves were empty</h3>" + self.chart(dict(kind="causes", rows=causes, title="Why shelves were empty"), f"Share of all empty shelves. The brains play the past again with each cause taken away, and with every combination of them, so the parts add up.{helped}")

    def relation(self):
        f = self.f
        why, stock = next((r for r in f.why if r.name == "forecast"), None), f.past.stock.mean(axis=1) / f.size
        if not why:
            return None
        rows = [[d.who, lean_words(d.value / d.rest), f"{np.average(stock[d.rows], weights=f.size[d.rows]):.1f} {f.week}s"] for d in f.different["forecast"] if d.open]
        rest = np.setdiff1d(np.arange(len(f.item)), np.concatenate([d.rows for d in f.different["forecast"]] or [[]]).astype(int))
        inside = self.chart(f.scatter_chart(), f"Each dot is one item in one store. Upwards is more stock, in {f.week}s of sales.") + table(["", "Forecast", "Stock"], [*rows, ["All others", "about right", f"{np.average(stock[rest], weights=f.size[rest]):.1f} {f.week}s"]], [1])
        if f.off is not None:
            names = {"given": "The forecast in the files", "corrected": "The same, corrected", "their own": "One the brains make themselves", BOTH: "Halfway between those two"}
            inside += f"<p>So the brains score a forecast before they use it. They take out what is always too high or too low, and make one of their own to compare it with. This is how far off each one was on earlier {f.week}s, with the rest hidden.</p>" + table(["", "Off by", ""], [[names[k], percent(v), "used" if k == f.best else ""] for k, v in f.off.items() if k in names], [2])
        return f"Where the forecast is 10% higher, there is about {percent(why.per)} more stock.", "", inside

    def ahead(self):
        f, parts, words, sent = self.f, [], [], []
        plan, n = f.learned.sheet.x[f.learned.ship][f.rows], f.after.stock.shape[1]
        k = min(8, n) - 1
        total = lambda x, rows: count(x[rows][:, :k + 1].sum())
        leaning = [d for d in f.different["forecast"] if d.open]
        if not leaning:
            return None
        for d in leaning:
            c = f.ahead_chart(d.rows)
            if self.later:
                c["later"] = nice(self.later["stock"][d.rows][:, :n].sum(axis=0))
            words.append((c["brains"][k] / c["plan"][k] - 1, d.who, k + 1))
            parts.append(f"<h3>{escape(str(d.who))}</h3>" + self.chart(c | dict(title=f"Stock of {d.who}")))
        for who, rows in [(d.who, d.rows) for d in leaning] + [("Everything", np.arange(len(f.item)))]:
            sent.append([who, total(plan, rows), total(f.after.sent, rows), *([total(self.later["sent"], rows)] if self.later else [])])
        change, who, k = max(words, key=lambda w: abs(w[0]))
        text = f"In {k} {f.week}s there will be about {percent(abs(change))} {'more' if change > 0 else 'less'} {lower(who)} in the stores than the plan says."
        return text, "", "<p>The plan believes its own forecast, so it expects the stock to be back to normal soon. The brains use a better forecast for what customers will buy, and let the plan send what it would send.</p>" + "".join(parts) + f"<h3>Shipments to the stores in the next {k} {f.week}s</h3>" + \
            table(["", "The plan", "The brains", *(["What happened"] if self.later else [])], sent) + ("<p class=quiet>What happened later is known because this company is made up. The brains did not see it.</p>" if self.later else "")

    def matters(self):
        c = self.f.tornado_chart()
        first = [r["name"][0].lower() + r["name"][1:] for r in c["rows"][:2]]
        return f"Empty shelves depend most on {first[0]}, and then on {first[1]}.", "", "<p>One thing is changed at a time, and the past is played again. The longer the bar, the more it matters.</p>" + self.chart(c, f"How often shelves would have been empty. With nothing changed it comes out at {c['now']:.1f}%.")

    # What if

    def what_if(self):
        """Another forecast, other trucks or another safety stock, to try out. And the safety stocks of now next to the best ones."""
        f, s = self.f, self.scenarios
        if s is None:
            return []
        chart, played = s.chart(self.processes)
        (goal, same), week, n = s.goals, f.week, s.count - s.middle
        now, best = (played[GIVEN, NOW, k, SHORT] for k in (NOW, same))
        now_, best_ = (played[GIVEN, NOW, k, ENOUGH if ENOUGH in s.supply else SHORT] for k in (NOW, same))
        stocks, pieces = s.safety_stocks(), lambda p: p.past.stock.sum(axis=0).mean()
        high, low = ((stocks["is"] == k).sum() for k in ("too high", "too low"))
        weeks = stocks[["safety stock now", same]].to_numpy() / s.size[:, None]
        worst = lambda side: (stocks.assign(gap=stocks["safety stock now"] - stocks[same])[stocks["is"] == side].sort_values("gap", ascending=side == "too low").head(6))
        show = lambda t: table(["", "Now", "Best"], [[" in ".join(map(str, r[:f.past.things.shape[1]])), count(r["safety stock now"]), count(r[same])] for _, r in t.iterrows()])
        where = f"They are in the list “{s.listed[0].split('.')[0]}”, and the plan {'goes' if s.listed[2] else 'does not go'} by them." if s.listed else f"No file has a safety stock in pieces, so this is what the plan keeps at least, on average over the next {len(f.learned.sheet.dates) // 2} {week}s."
        groups = [(str(g), of == g) for label, of in f.labels.items() if label != "everything" and 1 < len(np.unique(of)) <= 5 for g in np.unique(of)]
        by_group = table(["", f"Now, {week}s", f"Best, {week}s"], [[g, *(f"{stocks[c][mine].sum() / s.size[mine].sum():.1f}" for c in ("safety stock now", same))] for g, mine in groups])
        served = lambda p: percent(p.past.summary()["served"], 1)
        return [("What if the forecast, the trucks or the safety stocks were different? Pick one and see.", "", f"<p>The brains play the last {n} {week}s again by the rules of this DRP system, with your choice, next to what really happened. Then they play the next {s.weeks} {week}s. Nobody knows those, so what happened after {TIMES} earlier {week}s happens again, and this is the average.</p>" + self.chart(chart)
                 + f"<p class=quiet>Every forecast only knows what was known at that time, except the one that is always right. The best safety stocks are set on the {week}s before these {n}. In the {week}s to come, the warehouse always has enough.</p>"),
                (f"{high} of the {len(stocks)} safety stocks are higher than they need to be, and {low} are too low.", "your choice",
                 f"<p>{where} The best ones depend on how far off each forecast usually is, and on how late the trucks are. A forecast that is always too high is no reason for less, because somebody may put it right. If the warehouse always had enough, they would have served {served(best_)} of what customers wanted and those of now {served(now_)}, with {count(pieces(best))} instead of {count(pieces(now))} pieces in the stores.</p>"
                 + self.chart(dict(kind="against", top=round(float(np.quantile(weeks, .99)) * 1.05, 1), points=[[round(float(b), 2), round(float(a), 2), f"{i} in {p}"] for (a, b), i, p in zip(weeks, f.item, f.place)], title="Safety stocks of now against the best ones"), "Each dot is an item in a store. Upwards is its safety stock of now. On the dashed line, that is just right.")
                 + "<p>There is a price. " + f"In the last {n} {week}s, the warehouse ran short. With the best ones, {served(best)} of what customers wanted would have been there, instead of {served(now)}. " * (ENOUGH in s.supply) + f"And shelves would have been empty {percent(best.past.summary()['empty'], 1)} of the time instead of {percent(now.past.summary()['empty'], 1)}, mostly for items that sell little.{' So keep more for what the warehouse often runs out of.' if ENOUGH in s.supply else ''}</p>"
                 + by_group + "<h3>Far too high, in pieces</h3>" + show(worst("too high")) + ("<h3>Too low, in pieces</h3>" + show(worst("too low")) if low else "") + "<p class=quiet>All of them are in the file safety_stocks.csv.</p>")]

    # If you want more

    def checked(self):
        """What was checked before anything else looked at the files, and who decided what."""
        gate, log = self.gate, self.log
        out = []
        if gate:
            found = {c.file: c for c in gate.checks}
            rows = [[name, f"{len(t.rows):,}", {"used": "Fine", "put right": "Put right", "held": "Not used"}[found[name].does] if name in found else "Fine", (found[name].why[0].upper() + found[name].why[1:] + ".") if name in found else ""] for name, t in gate.tables.items()]
            held = [c for c in gate.checks if c.does == "held"]
            text = f"All {len(rows)} files were let in" + (f". In {listed([c.file for c in gate.checks])}, something was put right first." if gate.checks else ".") if not held else f"{listed([c.file for c in held])} did not pass the first check, so last {self.f.week}'s files were used."
            out.append((text, "", f"<p>Each new file is compared with the one of last {self.f.week}. Is it there, is it new, is it complete, is the past still the same, and are the numbers in the same units? A file that cannot be trusted waits, and the brains keep to the last good one until you have said what is right.</p>" + table(["File", "Lines", "", ""], rows, [2, 3])))
        if log:
            mine = [r for r in log.lines if r["when"] == log.lines[-1]["when"] and r["did"] != "looked at"]
            alone, told, you = ([r for r in mine if r["decides"] == k] for k in ("does it", "does it and tells you", "you do it"))
            asks = [r for r in mine if r["decides"] == "asks you first"]
            rows = [[r["who"], r["did"][0].upper() + r["did"][1:] + " " + r["about"], {"does it": "The brains", "does it and tells you": "The brains, and they tell you", "asks you first": "You, before it is used", "you do it": "You"}[r["decides"]]] for r in mine]
            out.append((f"The brains decided {len(alone) + len(told)} thing{'s' if len(alone) + len(told) != 1 else ''} by themselves, and leave {len(asks) + len(you)} to you.", "", "<p>They may only decide something if they are sure, and if it can be taken back. Small things are written down, and larger ones are told. Nothing ever leaves the computer or changes your planning system. You can change these limits in one small file.</p>" + table(["Who", "What", "Who decides"], rows, [1, 2]) +
                        f"<p class=quiet>Every decision is one line in the record: when, who, what, before, after and why. It has {len(log.lines)} lines now, and {'none was changed afterwards' if log.broken() is None else f'line {log.broken() + 1} was changed afterwards'}.</p>"))
        return out

    def rules(self):
        f = self.f
        said, redone = describe(f.learned, f.tables), f.learned.redone()
        blocks = "".join(f"<h3>{escape(k[0].upper() + k[1:])}</h3><ul>{''.join(f'<li>{escape(x)}</li>' for x in v)}</ul>" for k, v in said.items() if k != "stock")
        c = f.plan_chart()
        cells = (f.learned.until() * 3).sum()
        return "How this DRP system works, in plain words", "", f"<p>Nobody told the brains. They tried the usual building blocks until these wrote the same plan again. {'All' if min(redone.values()) > .9995 else percent(min(redone.values()), 1) + ' of the'} {count(cells)} numbers are the same.</p><p><code>{escape(said['stock'][0])}</code></p>{blocks}<h3>{escape(c['title'])}</h3>" + self.chart(c)

    def mistakes(self):
        d = self.f.doubts
        if not len(d):
            return "No mistakes were found in the lists.", "", "<p>Every list was checked against itself, against the other files and against what really happened.</p>"
        say = lambda v: "" if v is None or v != v else f"{v:g}" if isinstance(v, float) else str(v)
        return f"{len(d)} mistake{'s' if len(d) > 1 else ''} in the lists {'were' if len(d) > 1 else 'was'} dealt with before anything used {'them' if len(d) > 1 else 'it'}.", "", "<p>Your files are not changed. The brains work with a copy, and use what is under “Should be” in there. Where that is a question mark, nothing uses the value. Please correct the list itself.</p>" + \
            table(["List", "About", "Column", "It says", "Should be", "Why"], [[r.file, r.about, r.column, say(r.value) or "nothing", "once" if r.kind == "twice" else say(r.better) or "?", r.why[0].upper() + r.why[1:] + "."] for r in d.itertuples()], [5])

    def trust(self, truth):
        f, real = self.f, really(self.f.past, self.f.now)
        a, b = f.now.summary(), real.summary()
        rows = [["Shelves empty", percent(a["empty"], 1), percent(b["empty"], 1)], ["Customers got what they wanted", percent(a["served"], 1), percent(b["served"], 1)], [f"Stock, in {f.week}s of sales", f"{a['stock']:.2f}", f"{b['stock']:.2f}"]]
        return "How far can you trust this page?", "", "<p>The brains first play the past again with nothing changed. If that does not come out as it really was, nothing else here counts.</p>" + table(["", "Played", "Really"], rows) + (f"<p>This company is made up, so the truth is known: {escape(truth)}</p>" if truth else "")

    def make(self, title, about, truth=""):
        fold = lambda text, tag, inside, open_=False: f"<details{' open' if open_ else ''}><summary>{escape(text)}{f'<span class=tag>{escape(tag)}</span>' if tag else ''}</summary><div class=more>{inside}</div></details>"
        part = lambda name, lines: f"<h2>{escape(name)}</h2>" + "".join(fold(*x) for x in lines if x) if any(lines) else ""
        body = f"<h1>{escape(title)}</h1><p class=quiet>{escape(about)} Tap a line to see what is behind it.</p>" + part("What changed", self.changes() if self.runs else []) + part("What to do", self.to_do() + self.followed() + [self.history()]) + \
            part("What is going on", [self.empty(), self.ahead(), self.relation(), self.matters()])
        body += part("What if", self.what_if())
        body += f"<h2>Look for yourself</h2><details open><summary>Filter and cut all the numbers in any way the files know</summary><div class=more>{self.chart(self.f.everything()).replace('class=chart', 'class=" chart explore"'.replace(' chart', 'chart'))}</div></details>"
        body += part("If you want more", [*self.checked(), self.mistakes(), self.rules(), self.trust(truth)])
        inside = json.dumps(self.charts, default=float, separators=(",", ":")).replace("</", "<\\/")
        return f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{escape(title)}</title><style>{STYLE}{MORE_STYLE}</style></head><body><main>{body}</main><script type=application/json id=data>{inside}</script><script>{script(CHARTS)}</script></body></html>"


def text(files):
    """As if they were read from .csv files."""
    return {k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in files.items()}


def write_down(log, gate, f, before, limits):
    """Everything that was decided in this run, and who has the last word."""
    from functools import partial
    add = partial(log.add, when=f"{f.date:%Y-%m-%d}")
    add("Guard", "looked at", f"{len(gate.tables)} files")
    for c in gate.checks:
        add("Guard", {"held": "set aside", "put right": "put right"}[c.does], f"the file {c.file}", why=c.why, decides="does it and tells you")
    for d in f.doubts.itertuples():
        say = lambda v: "nothing" if v is None or v != v else f"{v:g}" if isinstance(v, float) else str(v)
        what, about = {"twice": ("took out", f"the second line of {d.about} in {d.file}"), "missing": ("added", f"{d.about} to {d.file}")}.get(d.kind) or \
            (("changed" if d.sure >= limits["sure"] else "guessed", f"the {d.column} of {d.about} in {d.file} from {say(d.value)} to {say(d.better)}") if d.better is not None and d.sure >= GUESS else ("left out", f"the {d.column} of {d.about} in {d.file}"))
        add("List checker", what, about, before=say(d.value), after=say(d.better), why=d.why, decides=may(d.part, d.sure, limits=limits))
    if before is None or before.used != f.best:
        add("Forecaster", "now uses" if before else "uses", {"given": "the forecast in the files", "corrected": "the forecast in the files, corrected", "their own": "its own forecast"}.get(f.best, "halfway between the forecast in the files and its own"), before=before.used if before else "", after=f.best, why="it was the closest on earlier weeks", decides="does it and tells you")
    for _, who, change, _ in f.waiting:
        add("Forecaster", "did not use", f"a new expectation for {lower(str(who))}", before="100%", after=f"{100 * (1 + change):.0f}%", why="it moved that far since last time, and nothing happened that explains it", decides="asks you first")
    for a in getattr(f, "advice", ()):
        no = next((words for _, fine, words in a.checks if not fine), "")
        add("Reviewer", "turned down" if a.verdict == "no" else "let through", f"“{a.text}”", before=f"{a.gives[0]['stock']:.2f}", after=f"{a.gives[1]['stock']:.2f}", why=no or a.because, decides="does it" if a.verdict == "no" else "you do it")


def decide(plans, f):
    """What the person in this story does with the plan: a week after the first run they say yes to one piece of advice, and later they have an idea of their own that does not work out."""
    open_ = [name for name in ("forecast-paper", *plans.proposals()) if name in plans.proposals()]
    if open_:
        plans.accept(open_[0], "You", "It passed all the tests of the Reviewer, and you said yes a week later.", when=f.date + pd.Timedelta(days=7))
    first, drinks = f.date + pd.Timedelta(days=49), set(f.item[next(g for g in f.labels.values() if "Drinks" in g) == "Drinks"].astype(str))

    def more(tables):
        weeks = tables["weeks"].copy()
        dates = weeks.index.get_level_values(-1)
        weeks.loc[weeks.index.get_level_values("item").isin(drinks) & (dates >= first) & (dates < first + pd.Timedelta(days=28)), "forecast"] *= 1.2
        return tables | dict(weeks=weeks)
    plans.propose("drinks-in-april", more, "You", f"20% more drinks in the four weeks from {first.day} {first:%B}", "There would be a promotion.", when=first - pd.Timedelta(days=7))
    plans.accept("drinks-in-april", "You", "The files know nothing about a promotion, so the Reviewer could not check it. It is scored afterwards.", when=first - pd.Timedelta(days=7))


# What happens to the company while time moves on: somebody puts the forecast of one family right, trucks to another store become late, and one item suddenly sells twice as much
STORY = ((-14, "forecast", "Paper", 1.24), (-5, "late", 6, 1), (-2, "sales", 30, 2.))


def main():
    warnings.filterwarnings("ignore")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("system", choices=list(SYSTEMS), nargs="?", default="cover")
    parser.add_argument("--seed", type=int, default=8, help="another number makes another company of the same kind")
    parser.add_argument("--still", action="store_true", help="nothing changes while time moves on")
    parser.add_argument("--processes", type=int, default=4, help="how many choices of \"what if\" are worked out at once")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    folder, changes = args.out / args.system.replace(" ", "-"), () if args.still else STORY
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "record.csv").unlink(missing_ok=True)
    shutil.rmtree(folder / "plans", ignore_errors=True)
    limits, log, runs, good, plans = limits_in(folder), Log(folder / "record.csv"), [], None, Versions(folder / "plans")
    for now in (-4, -1, 0) if args.still else (-15, -4, -1, 0):                             # fifteen weeks ago, a month ago, a week ago and today
        company = Company(args.system, args.seed, now=now, changes=changes)
        files = text(company.files(hide=False))
        if now == 0 and not args.still:                                                     # the newest shipments are in their file twice, and somebody makes two mistakes in the list of items
            t, items = files["shipments"], files["items"]
            files["shipments"] = pd.concat([t, t[t["left"] > str(f.past.dates[-1])]], ignore_index=True)
            line = items.index[items["item"] == "1084"][0]
            if "case" in items:
                items.loc[line, "case"] = str(int(items.loc[line, "case"]) * 10)
            files["items"] = pd.concat([items, items[items["item"] == "1147"]], ignore_index=True)
        gate = Gate(files, good, limits)
        f, good = Findings(gate.use, full=now in (-15, 0), before=runs[-1] if runs else None, limits=limits), gate.use
        write_down(log, gate, f, runs[-1] if runs else None, limits)
        keep(plans, f)
        if now == -15:
            decide(plans, f)
        look_back(plans, f)
        runs.append(f.run())
        runs[-1].save(folder / "runs")
    runs.pop()
    kept = company.system.times[0]
    mine = np.array([(int(i) - 1000) // 7 * len(company.region) + int(p[1:]) - 1 for i, p in zip(f.item, f.place)])
    later = {k: np.array([w[k] for w in company.past[kept:]]).T[mine] for k in ("stock", "sent")}
    late = [f"S{k + 1:02d}" for k in np.flatnonzero(company.late)]
    truth = f"the forecast of {FAMILIES[company.high].lower()} is {lean_words(company.wrong[company.high])}, that of {FAMILIES[company.low].lower()} {'was' if changes else 'is'} {lean_words(company.wrong[company.low])}{' until 23 February' if changes else ''}, " + (f"trucks to {listed(late)} take a {f.week} longer, " if late else "") + \
        f"and {FAMILIES[company.stop[0]].lower()} could not be made for {company.stop[2] - company.stop[1]} {f.week}s." + (" Since 27 April, trucks to S07 are a week late too. Item 1210 sells twice as much since 18 May. The shipments of the last week are in their file twice, and two mistakes were put in the list of items." if changes else "")
    scenarios = Scenarios(f, processes=args.processes)
    scenarios.safety_stocks().to_csv(folder / "safety_stocks.csv", index=False)
    page = Page(f, runs, later, gate, log, plans, scenarios, args.processes).make("What the brains found out about a DRP system", f"A made-up company with {len(company.case)} items, {len(company.region)} stores and a warehouse. Made from its files up to {f.date - pd.Timedelta(days=1):%d %B %Y}, and compared with a week and a month before.", truth)
    (folder / "page.html").write_text(page)
    print(f"Open {folder / 'page.html'}")


if __name__ == "__main__":
    main()
