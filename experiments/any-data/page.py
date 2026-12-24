"""Puts the story on one page that opens in any browser, with nothing to install and nothing sent anywhere.

Short lines come first. Each one opens to show a chart, the numbers behind it, and what can be done with it.
"""
import json
import re
from html import escape

import numpy as np
import pandas as pd

from telling import date, days, in_words, named

TO_DO = dict(
    out="Look at these first, while there is still time to do something about it.",
    late="When you plan, count on the usual delay and not on the promised date.",
    target="Compare it with what the brains expect if nothing changes. Where the two are far apart, one of them is wrong, or something has to be done to get there.",
    change="Check that whatever it needs, and whatever depends on it, is ready for this.",
    group="Decide on the total where you can. For each single one, keep more in hand.",
    news="There is nothing to do. If you know better, correct the line in the memory.")
WHY = {"because": "There was probably more to go out than there was. Do not read this as a real drop.",
       "follows from": "The reason lies with the other number, so look there first.",
       "was the plan": "This was planned, so there is probably nothing to look into.",
       "every year": "If this is right, there is nothing to do. The brains will count on it next year.",
       "nothing in the files": "If you know why, and it comes back every year, write it in the memory. The brains will then count on it."}

STYLE = """
:root{color-scheme:light dark;--page:light-dark(#f6f6f4,#111);--card:light-dark(#fff,#191919);--ink:light-dark(#191919,#efefef);--quiet:light-dark(#5f5f5f,#a5a5a5);--line:light-dark(#e4e4e0,#333);--blue:light-dark(#257de0,#338ced);--wash:light-dark(#257de01a,#338ced26);--mark:light-dark(#f2a60033,#d28e0544)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:760px;margin:0 auto;padding:24px 16px 64px}h1{font-size:24px;line-height:1.25;margin:0 0 4px}h2{font-size:17px;margin:32px 0 8px}
p{margin:8px 0}.quiet{color:var(--quiet);font-size:14px}details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:8px 0}
summary{cursor:pointer;padding:12px 14px 12px 36px;position:relative;list-style:none}summary::-webkit-details-marker{display:none}
summary::before{content:"";position:absolute;left:16px;top:20px;width:7px;height:7px;border:solid var(--quiet);border-width:0 2px 2px 0;transform:rotate(-45deg)}
details[open]>summary::before{transform:rotate(45deg)}summary:focus-visible{outline:2px solid var(--blue);border-radius:10px}
.more{padding:0 14px 14px 36px}.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:14px;width:100%;margin:8px 0}
th,td{text-align:right;padding:5px 0 5px 14px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums;white-space:nowrap}th{font-weight:600;color:var(--quiet)}
th:first-child,td:first-child{text-align:left;padding-left:0}td.words,th.words{text-align:left;white-space:normal;min-width:120px}
.chart{position:relative;margin:10px 0}.chart svg{display:block;width:100%}.chart text{fill:var(--quiet);font-size:12px}
.tip{position:absolute;pointer-events:none;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:4px 8px;font-size:13px;white-space:nowrap;box-shadow:0 2px 8px #0002}.tip b{display:block}
@media (max-width:480px){.more{padding:0 14px 14px}th,td{padding-left:6px;font-size:13px}td.words,th.words{min-width:64px}}
"""

SCRIPT = """
const data=JSON.parse(document.getElementById('data').textContent),NS='http://www.w3.org/2000/svg';
const add=(p,tag,a,text)=>{const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(text!=null)e.textContent=text;p.appendChild(e);return e};
const short=v=>Math.abs(v)>=1e6?+(v/1e6).toPrecision(3)+'M':Math.abs(v)>=1e4?+(v/1e3).toPrecision(3)+'K':(+v.toPrecision(3)).toLocaleString('en');
const day=t=>new Date(t).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
function draw(box){
  const d=data[box.dataset.chart],W=box.clientWidth,H=190,L=46,R=10,T=10,B=24;if(!W)return;box.textContent='';
  const all=[...d.real,...d.ahead],t=all.map(p=>Date.parse(p[0])),high=Math.max(...d.real.map(p=>p[1]),...d.ahead.map(p=>p[1]*(1+d.miss)),1e-9),ten=10**Math.floor(Math.log10(high)),step=[.2,.5,1,2,5].map(k=>k*ten).find(k=>high/k<=4.2),top=high*1.05;
  const x=v=>L+(v-t[0])/(t[t.length-1]-t[0]||1)*(W-L-R),y=v=>H-B-Math.max(v,0)/top*(H-T-B);
  const s=add(box,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':d.title});
  const path=(ps,f)=>ps.map((p,i)=>(i?'L':'M')+x(Date.parse(p[0])).toFixed(1)+' '+y(f(p[1])).toFixed(1)).join('');
  if(d.mark)add(s,'rect',{x:x(Date.parse(d.mark[0])),y:T,width:Math.max(x(Date.parse(d.mark[1]))-x(Date.parse(d.mark[0])),4),height:H-T-B,fill:'var(--mark)'});
  for(let v=0;v<=high;v+=step){add(s,'line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:'var(--line)'});add(s,'text',{x:L-6,y:y(v)+4,'text-anchor':'end'},short(v))}
  const years=[];for(let q=new Date(t[0]);q<=t[t.length-1];q=new Date(Date.UTC(q.getUTCFullYear(),q.getUTCMonth()+(W<460?6:3),1)))years.push(q);
  years.forEach((q,i)=>{if(x(+q)>L-1&&x(+q)<W-60||i==0)add(s,'text',{x:Math.max(x(+q),L),y:H-6},q.toLocaleDateString('en-GB',{month:'short',year:'2-digit',timeZone:'UTC'}))});
  if(d.ahead.length){const last=d.real[d.real.length-1],f=[last,...d.ahead];
    add(s,'path',{d:path(f,(v)=>v*(1+(v==last[1]?0:d.miss)))+path([...f].reverse(),(v)=>v*(1-(v==last[1]?0:d.miss))).replace('M','L')+'Z',fill:'var(--wash)'});
    add(s,'path',{d:path(f,v=>v),fill:'none',stroke:'var(--blue)','stroke-width':2,'stroke-dasharray':'5 4'})}
  add(s,'path',{d:path(d.real,v=>v),fill:'none',stroke:'var(--blue)','stroke-width':2,'stroke-linejoin':'round'});
  const line=add(s,'line',{y1:T,y2:H-B,stroke:'var(--quiet)',visibility:'hidden'}),dot=add(s,'circle',{r:4,fill:'var(--blue)',stroke:'var(--card)','stroke-width':2,visibility:'hidden'});
  const tip=document.createElement('div');tip.className='tip';tip.hidden=true;box.appendChild(tip);
  const show=e=>{const px=e.clientX-box.getBoundingClientRect().left;let i=0;t.forEach((v,k)=>{if(Math.abs(x(v)-px)<Math.abs(x(t[i])-px))i=k});
    const at=x(t[i]);line.setAttribute('x1',at);line.setAttribute('x2',at);dot.setAttribute('cx',at);dot.setAttribute('cy',y(all[i][1]));line.removeAttribute('visibility');dot.removeAttribute('visibility');
    tip.textContent='';const b=document.createElement('b');b.textContent=short(all[i][1])+(i>=d.real.length?' forecast':'');tip.append(b,day(t[i]));tip.hidden=false;tip.style.top='4px';tip.style.left=Math.min(Math.max(at+8,0),W-tip.offsetWidth-4)+'px'};
  box.onpointermove=box.onpointerdown=show;box.onpointerleave=()=>{tip.hidden=true;line.setAttribute('visibility','hidden');dot.setAttribute('visibility','hidden')};
}
const drawAll=()=>document.querySelectorAll('.chart').forEach(b=>{if(b.closest('details').open)draw(b)});
document.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',()=>d.querySelectorAll('.chart').forEach(draw)));addEventListener('resize',drawAll);drawAll();
"""


def table(head, rows, words=()):
    """`words` holds the places of the columns that hold text rather than numbers."""
    cell = lambda tag, i, v: f"<{tag}{' class=words' if i in words else ''}>{escape(str(v))}</{tag}>"
    return f"<div class=scroll><table><tr>{''.join(cell('th', i, h) for i, h in enumerate(head))}</tr>{''.join('<tr>' + ''.join(cell('td', i, v) for i, v in enumerate(r)) + '</tr>' for r in rows)}</table></div>"


def number(v):
    return "" if pd.isna(v) else f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.3g}"


def short(d):
    """A date without its year, as everything in a table is close to today."""
    return f"{d.day} {d:%b}"


def method(name):
    """ "pattern of each family, with promotions.discount", in the words of the rest of the page."""
    return re.sub(r"with ([\w ]+\.\w+)", lambda m: f"with {named(m[1])}", name)


def percent(v, sign=False):
    return "" if pd.isna(v) else f"{100 * v:{'+' if sign else ''}.0f}%"


class Page:
    def __init__(self, teller, checker):
        self.teller, self.checker, self.charts = teller, checker, []

    def chart(self, about, things=None, mark=None, title="", place="", miss=np.nan, long=364):
        """A number through time: what happened, and what is forecast. `things` says which parts of it, or everything."""
        teller = self.teller
        real, ahead = (lines[lines.index.isin(things)] if things is not None else lines for lines in (teller.happened(about), teller.ahead(about)))
        n = teller.numbers[teller.numbers.about == about].iloc[0]
        real, ahead = real.sum(), ahead.sum()
        if n.every == "day":                                    # a day is too short to see anything in
            week = lambda s: s.groupby(teller.today - pd.to_timedelta((teller.today - s.index).days // 7 * 7, unit="D")).agg(["mean" if n.kind == "a level" else "sum", "size"])
            real, ahead = (w[w["size"] >= w["size"].max()].iloc[:, 0] for w in (week(real), week(ahead)))
        real = real[real.index > teller.today - pd.Timedelta(days=long)]
        points = lambda s: [[f"{d:%Y-%m-%d}", float(f"{v:.5g}")] for d, v in s.items()]
        miss = np.nan_to_num(teller.totals[(teller.totals.about == about) & (teller.totals.level == "everything")].misses_by.iloc[0] if things is None else miss)
        self.charts.append(dict(title=title or named(about), real=points(real), ahead=points(ahead), miss=float(miss), mark=mark and [f"{d:%Y-%m-%d}" for d in mark]))
        note = f"{named(about)}{f' of {place}' if place else ''}, for each {'week' if n.every == 'day' else n.every}{', on average' if n.kind == 'a level' and n.every == 'day' else ''}. The dashed part is the forecast" + (f", and the shaded area shows how far off it usually is ({percent(miss)})." if miss > .005 else ".")
        return f"<div class=chart data-chart={len(self.charts) - 1}></div><p class=quiet>{escape(note)}</p>"

    def members(self, about, level, group):
        """The single things in a group, by the names used in the results."""
        teller = self.teller
        rows, things = teller.totals[teller.totals.about == about], teller.numbers[teller.numbers.about == about].things.iloc[0].split(", ")
        fine, at = rows[rows.level == ", ".join(things)].group, things.index(level.split(" of ")[-1].split(" in ")[-1])
        who = {group} if level in things else set(rows[(rows.level == level) & (rows.group == group)].members.iloc[0].split("; "))
        return {g for g in fine if g.split(", ")[at] in who}

    def more(self, line):
        """What is behind one line."""
        d, teller, out = line.detail, self.teller, []
        to_do = TO_DO.get(line.kind) or next((v for k, v in WHY.items() if k in line.text), "")
        if to_do:
            out.append(f"<p>{escape(to_do)}</p>")
        if line.kind == "late":
            rows = d["rows"].head(8)
            out.append(table(["", *(["For"] if rows.thing.fillna("").any() else []), "Promised", "Expected", "Late by"],
                             [[r.row, *([r.thing] if rows.thing.fillna("").any() else []), short(r.promised), short(r.expected), days(r.late)] for r in rows.itertuples()], [1] if rows.thing.fillna("").any() else ()))
            if len(d["rows"]) > 8:
                out.append(f"<p class=quiet>The 8 latest of {len(d['rows'])}. All of them are in waits.csv.</p>")
        elif line.kind == "out":
            out.append(self.chart(d["about"], [d["thing"]], title=line.text, place=d["thing"]))
            rows = d["rows"].head(8)
            out.append(table(["", "Runs out"], [[r.thing, short(r.date)] for r in rows.itertuples()]) + ("<p class=quiet>The first 8. All of them are in the folder forecast.</p>" if len(d["rows"]) > 8 else ""))
        elif line.kind == "change":
            rows = teller.totals[teller.totals.about == d["about"]]
            if d.get("level"):
                r = rows[(rows.level == d["level"]) & (rows.group == d["group"])].iloc[0]
                out.append(self.chart(d["about"], self.members(d["about"], d["level"], d["group"]), title=line.text, place=teller.place(d["level"], r)[0], miss=r.misses_by))
            else:
                out.append(self.chart(d["about"], title=line.text))
            level = d.get("level") or next((v for v in rows.level.unique() if v != "everything"), "everything")
            show = rows[rows.level.isin(["everything", level])]
            show = show.assign(change=show.next / show["last"] - 1).sort_values("last", ascending=False)
            out.append(table(["", "Before", "Next", "Change", "Off by"], [[g.group if g.level != level or not g.level.startswith("group") else teller.place(g.level, g)[0], number(g.last), number(g.next), percent(g.change, True), percent(g.misses_by)]
                                                                                 for g in show.head(9).itertuples()]))
            n = teller.numbers[teller.numbers.about == d["about"]].iloc[0]
            also = [in_words(b) for b in teller.beliefs if b.used and b.belief in ("in and out", "follows", "planned by", "moved by") and (b.about == d["about"] or d["about"] in b.says)]
            out.append(f"<p class=quiet>Method: {escape(method(n.method))}." + (f" Connected: {escape('; '.join(also))}." if also else "") + "</p>")
        elif line.kind == "target":
            rows = teller.shared[teller.shared.source == d["source"]]
            each = rows.groupby("group", sort=False).agg(given=("given", "sum"), came=("came", "sum"), expected=("expected", "sum"), way=("way", "first")).sort_values("given", ascending=False)
            came, first, last = each.came.sum() > 0, rows["first"].min(), rows["last"].max()
            out.append(table(["", "Asked for", *(["Came already"] if came else []), "The brains expect", "Difference", "Shared out by"],
                             [[r.Index, number(r.given), *([number(r.came)] if came else []), number(r.expected), percent(r.given / r.expected - 1 if r.expected else np.nan, True), r.way] for r in each.head(12).itertuples()], [5 if came else 4]))
            r = rows.iloc[0]
            off = f" Tried on earlier periods, one share was off by about {percent(r.off)} in a month. Shared evenly it would have been {percent(r.evenly)}." if r.off == r.off else " There is too little history to try it on."
            out.append(f"<p class=quiet>{escape(f'{date(first)} to {date(last)}.{off} All shares are in the folder shared.')}</p>")
        elif line.kind == "odd":
            level = next((c for c in str(teller.numbers[teller.numbers.about == d["about"]].things.iloc[0]).split(", ") if d["thing"] in set(teller.totals[(teller.totals.about == d["about"]) & (teller.totals.level == c)].group)), None)
            every = dict(day=7, week=7, month=31)[teller.numbers[teller.numbers.about == d["about"]].every.iloc[0]]
            out.append(self.chart(d["about"], self.members(d["about"], level, d["thing"]) if level else None, (d["first"] - pd.Timedelta(days=every / 2), d["last"] + pd.Timedelta(days=every / 2)), line.text, "" if d["thing"] == "all" else d["thing"]))
        elif line.kind == "group":
            out.append(self.how_far_off(d["about"]))
        return "".join(out)

    def how_far_off(self, about):
        """How far off the forecast is, one by one and for each way to add it up."""
        rows = self.teller.totals[(self.teller.totals.about == about) & (self.teller.totals["last"].abs() > 0)]
        off = {level: (r.misses_by * r["last"].abs()).sum() / r["last"].abs().sum() for level, r in rows.groupby("level", sort=False)}
        things = self.teller.numbers[self.teller.numbers.about == about].things.iloc[0]
        say = lambda level: "Everything together" if level == "everything" else f"One by one, for each {' and '.join(things.split(', '))}" if level == things else "In groups that the brains found" if level.startswith("group found") else \
            "In two groups, the biggest and the smallest" if level.startswith("size of") else f"For each {level.split(' of ')[0].replace('_', ' ')}"
        return table([named(about), "Usually off by"], [[say(level), percent(v)] for level, v in off.items()])

    def make(self, title):
        teller, checker = self.teller, self.checker
        top, rest, old, left_out = teller.tell(checker)
        lines = lambda some: "".join(f"<details><summary>{escape(line.text)}</summary><div class=more>{self.more(line)}</div></details>" for line in some)
        fold = lambda name, inside: f"<details><summary>{escape(name)}</summary><div class=more>{inside}</div></details>" if inside else ""
        off = []
        for n in teller.numbers.itertuples():
            r = teller.totals[teller.totals.about == n.about]
            groups = r[r.level.str.contains(" of |group found") & (r["last"] > 0)]
            off.append([named(n.about), percent(r[r.level == "everything"].misses_by.iloc[0]), percent(np.average(groups.misses_by, weights=groups["last"].abs()) if len(groups) else np.nan), percent(n.misses_by) if n.things == n.things else "", method(n.method)])
        beliefs = [[in_words(b), f"{100 * b.score:.0f}%" if not b.yours else "yours"] for b in teller.beliefs if b.used and b.belief != "method"]
        claims = sum(len(line.claims) for line in top + rest + old)
        why = "".join(f"<li>{escape(line.text)}<br><span class=quiet>The checker: {escape('; '.join(problems))}.{' A simpler line took its place.' if instead else ' Left out.'}</span></li>" for line, problems, instead in left_out)
        body = f"""<h1>{escape(title)}</h1><p class=quiet>Made from the files up to {date(teller.today)}. Tap a line to see what is behind it.</p>
{lines(top) or '<p>Nothing important has changed.</p>'}
{'<h2>Questions for you</h2>' + ''.join(f'<p>{escape(q)}</p>' for q in teller.questions.question.head(3)) + (f'<p class=quiet>{len(teller.questions) - 3} more in questions.csv.</p>' if len(teller.questions) > 3 else '') if len(teller.questions) else ''}
<h2>If you want more</h2>
{fold(f'{len(rest)} more things that stand out', lines(rest) + (f'<p class=quiet>{teller.more} smaller things of the same kinds were left out.</p>' if teller.more else '')) if rest else ''}{fold(f'{len(old)} things you were told last time and that are still true', lines(old)) if old else ''}
{fold('How far off the forecasts usually are', table(['', 'Total', 'Groups', 'Each', 'Method'], off, [4]))}
{fold(f'What the brains believe, and how sure they are ({len(beliefs)} lines)', table(['', 'Score'], [[b[0][0].upper() + b[0][1:], b[1]] for b in beliefs], [0]))}
{fold(f'How this page was checked: {claims} claims agree with the files, {len(left_out)} {"line was" if len(left_out) == 1 else "lines were"} changed or left out', '<p>A separate checker worked out every number in these lines again from the files, with its own code. Only the forecasts themselves cannot be in the files. If the checker got another answer, the storyteller tried a simpler line. If that failed too, the line was left out.</p>' + (f'<ul>{why}</ul>' if why else ''))}"""
        inside = json.dumps(self.charts).replace("</", "<\\/")
        return f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{escape(title)}</title><style>{STYLE}</style></head><body><main>{body}</main><script type=application/json id=data>{inside}</script><script>{SCRIPT}</script></body></html>"
