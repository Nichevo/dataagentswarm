"""The graphs that every page shares. They draw themselves in the browser, with nothing to install and nothing sent anywhere.

    together    several numbers in one graph, when they tell one story: the stock, with what was sold and what was expected.
                Numbers that add up, or that can be compared, share one scale. Something in another unit gets its own strip
                under the graph, with the same weeks. There are never two scales in one graph
    explore     all the numbers, to look for yourself. Pick a family, a region or a store, and split what is left by anything
                else. Every way to cut the data that the brains found is there
"""
from html import escape

HELPERS = """
const data=JSON.parse(document.getElementById('data').textContent),NS='http://www.w3.org/2000/svg';
const add=(p,tag,a,text)=>{const e=document.createElementNS(NS,tag);for(const k in a)if(a[k]!=null)e.setAttribute(k,a[k]);if(text!=null)e.textContent=text;p.appendChild(e);return e};
const make=(p,tag,a={},text)=>{const e=Object.assign(document.createElement(tag),a);if(text!=null)e.textContent=text;p.appendChild(e);return e};
const day=t=>new Date(t).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}),num=v=>v>=1e4?(+(v/1e3).toPrecision(3)).toLocaleString('en')+'K':(+v.toPrecision(3)).toLocaleString('en');
const ticks=(low,high,most=4)=>{const ten=10**Math.floor(Math.log10(high-low)),step=[.1,.2,.5,1,2,5].map(k=>k*ten).find(k=>(high-low)/k<=most+.2)||ten,out=[];for(let v=Math.ceil(low/step-1e-9)*step;v<=high+1e-9;v+=step)out.push(+v.toFixed(6));return out};
function frame(box,d,H,m={}){const W=box.clientWidth,L=m.L??46,R=m.R??12,T=m.T??12,B=m.B??26;box.textContent='';const s=add(box,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':d.title||''});return{W,H,L,R,T,B,s}}
function months(f,dates,x){let last=-99;dates.forEach((t,i)=>{const q=new Date(t);if(q.getUTCDate()<=7&&x(i)-last>58&&x(i)<f.W-44){last=x(i);add(f.s,'text',{x:x(i),y:f.H-7},q.toLocaleDateString('en-GB',{month:'short',year:'2-digit',timeZone:'UTC'}))}})}
function level(f,y,low,high,unit=''){ticks(low,high).forEach(v=>{add(f.s,'line',{x1:f.L,x2:f.W-f.R,y1:y(v),y2:y(v),stroke:'var(--line)'});add(f.s,'text',{x:f.L-6,y:y(v)+4,'text-anchor':'end'},num(v)+unit)})}
const path=ps=>ps.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join('');
const line=(f,ps,c,w=2,dash)=>add(f.s,'path',{d:path(ps),fill:'none',stroke:c,'stroke-width':w,'stroke-linejoin':'round','stroke-dasharray':dash});
function label(f,x,y,text,c='var(--ink)',anchor='start'){const e=add(f.s,'text',{x,y,'text-anchor':anchor,style:`fill:${c};font-weight:600`},text);const b=e.getBBox();if(b.x+b.width>f.W-2)e.setAttribute('x',x-(b.x+b.width-f.W+2));if(b.x<2)e.setAttribute('x',x+2-b.x);return e}
function key(box,items){const k=document.createElement('p');k.className='key';for(const [mark,text] of items){const s=make(k,'span');make(s,'i',{className:mark});s.append(text)}box.prepend(k)}
function hover(box,f,points,wide){const tip=document.createElement('div');tip.className='tip';tip.hidden=true;box.appendChild(tip);const ring=add(f.s,'circle',{r:5,fill:'none',stroke:'var(--ink)','stroke-width':2,visibility:'hidden'});
  f.s.onpointermove=f.s.onpointerdown=e=>{const r=f.s.getBoundingClientRect(),X=e.clientX-r.left,Y=e.clientY-r.top;let b=points[0],m=1e9;for(const p of points){const q=wide?Math.abs(p.x-X)+Math.abs(p.y-Y)*.05:Math.hypot(p.x-X,p.y-Y);if(q<m){m=q;b=p}}
    ring.setAttribute('cx',b.x);ring.setAttribute('cy',b.y);if(!b.quiet)ring.removeAttribute('visibility');else ring.setAttribute('visibility','hidden');tip.textContent='';const t=document.createElement('b');t.textContent=b.main;tip.append(t,b.more||'');tip.hidden=false;tip.style.top=Math.max(b.y+f.s.offsetTop0-54,0)+'px';tip.style.left=Math.min(Math.max(b.x-tip.offsetWidth/2,0),f.W-tip.offsetWidth-2)+'px'};
  f.s.offsetTop0=f.s.getBoundingClientRect().top-box.getBoundingClientRect().top;f.s.onpointerleave=()=>{tip.hidden=true;ring.setAttribute('visibility','hidden')}}
"""

CHARTS = """
const INKS={area:'var(--blue)',ink:'var(--ink)',grey:'var(--grey2)',blue:'var(--blue)'};
const charts={
  together(box,d){
    const under=(d.strips||[]).length,f=frame(box,d,(d.height||230)+under*44,{B:26+under*44}),n=d.dates.length,x=i=>f.L+(i+.5)/n*(f.W-f.L-f.R),floor=f.H-f.B,top=(Math.max(...d.series.flatMap(s=>s.values.filter(v=>v!=null)))||1)*1.06,y=v=>floor-v/top*(floor-f.T),wide=(f.W-f.L-f.R)/n;
    (d.shade||[]).forEach(s=>add(f.s,'rect',{x:x(s.first)-wide/2,y:f.T,width:(s.last-s.first+1)*wide,height:floor-f.T,fill:'var(--mark)'}));
    level(f,y,0,top);
    d.series.forEach(s=>{const parts=[];let now=null;s.values.forEach((v,i)=>{if(v==null)now=null;else{if(!now)parts.push(now=[]);now.push([x(i),y(v)])}});
      parts.forEach(ps=>{if(s.as=='area')add(f.s,'path',{d:path(ps)+`L${ps[ps.length-1][0].toFixed(1)} ${y(0)}L${ps[0][0].toFixed(1)} ${y(0)}Z`,fill:'var(--wash2)'});line(f,ps,INKS[s.as]||s.as,s.as=='area'?1.5:2,s.dash?'5 4':null)})});
    if(d.split){const at=x(d.split)-wide/2;add(f.s,'line',{x1:at,x2:at,y1:f.T,y2:floor,stroke:'var(--quiet)','stroke-dasharray':'3 4'});add(f.s,'text',{x:at-4,y:f.T+10,'text-anchor':'end'},'today')}
    (d.strips||[]).forEach((s,k)=>{const base=floor+(k+1)*44-6,high=Math.max(...s.values,s.least||0)*1.05||1;add(f.s,'text',{x:f.L,y:base-28},`${s.name}, up to ${num(Math.max(...s.values))}${s.unit||''}`);s.values.forEach((v,i)=>{const h=v/high*22;if(h>.3)add(f.s,'rect',{x:x(i)-Math.max(wide-2,1)/2,y:base-h,width:Math.max(wide-2,1),height:h,rx:1,fill:'var(--grey2)'})});add(f.s,'line',{x1:f.L,x2:f.W-f.R,y1:base,y2:base,stroke:'var(--line)'})});
    months(f,d.dates,i=>x(i)-wide/2);
    const cross=add(f.s,'line',{y1:f.T,y2:f.H-26,stroke:'var(--ink)','stroke-width':1,visibility:'hidden'}),tip=make(box,'div',{className:'tip',hidden:true});
    f.s.onpointermove=f.s.onpointerdown=e=>{const i=Math.max(0,Math.min(n-1,Math.floor((e.clientX-f.s.getBoundingClientRect().left-f.L)/wide)));cross.setAttribute('x1',x(i));cross.setAttribute('x2',x(i));cross.removeAttribute('visibility');tip.textContent='';make(tip,'b',{},(d.week||'week')[0].toUpperCase()+(d.week||'week').slice(1)+' of '+day(d.dates[i]));
      const row=(mark,name,v)=>{const r=make(tip,'span',{className:'row'});make(r,'i',{className:mark});r.append(name);make(r,'em',{},v)};d.series.forEach(s=>{if(s.values[i]!=null)row(s.as=='area'?'b':s.as=='ink'?'l ink':s.as=='grey'?'l grey2':'l',s.short||s.name,num(s.values[i]))});(d.strips||[]).forEach(s=>row('b2 grey',s.name,num(s.values[i])+(s.unit||'')));
      (d.shade||[]).forEach(s=>{if(i>=s.first&&i<=s.last)make(tip,'span',{className:'row'},s.text)});tip.hidden=false;tip.style.top='26px';const at=x(i)+12;tip.style.left=(at+tip.offsetWidth>f.W?Math.max(x(i)-12-tip.offsetWidth,0):at)+'px'};
    f.s.onpointerleave=()=>{tip.hidden=true;cross.setAttribute('visibility','hidden')};
    key(box,[...d.series.filter(s=>s.name).map(s=>[s.as=='area'&&!s.dash?'b':(s.as=='ink'?'l ink':s.as=='grey'?'l grey2':'l')+(s.dash?' broken':''),s.name]),...[...new Set((d.shade||[]).map(s=>s.text))].map(t=>['mark',t])])},
  explore(box,d){
    const n=d.dates.length,all=d.numbers.sold.length,state=box.state||(box.state={pick:d.labels.map(()=>''),by:d.first||0,most:10});box.textContent='';
    const fits=(r,skip)=>state.pick.every((g,k)=>k==skip||g===''||d.labels[k].of[r]==g),rows=[...Array(all).keys()].filter(r=>fits(r));
    const bar=make(box,'div',{className:'pick'});
    d.labels.forEach((l,k)=>{const lab=make(bar,'label',{},l.name),s=make(lab,'select');make(s,'option',{value:''},'all');const there=new Set();for(let r=0;r<all;r++)if(fits(r,k))there.add(l.of[r]);[...there].sort((a,b)=>a-b).forEach(g=>make(s,'option',{value:g},l.groups[g]));s.value=state.pick[k];
      s.onchange=()=>{state.pick[k]=s.value===''?'':+s.value;if(state.by==k)state.by=finer(k);charts.explore(box,d)}});
    const finer=k=>{const inside=(d.inside[k]||[]).find(i=>state.pick[i]==='');return inside??[...d.labels.keys()].find(i=>state.pick[i]===''&&i!=k)??k};
    const sum=(name,at,of=rows)=>{let t=0;for(const r of of){const v=d.numbers[name][r];for(const i of at)t+=v[i]}return t},span=(from,to)=>[...Array(to-from).keys()].map(i=>i+from);
    const empty=(at,of=rows)=>{let t=0;for(const r of of)for(const i of at)if(!d.numbers.stock[r][i])t++;return t/(of.length*at.length||1)};
    const name=state.pick.map((g,k)=>g===''?'':d.labels[k].groups[g]).filter(Boolean).join(', ')||'Everything';
    make(box,'h3',{},name+(rows.length<all?` (${rows.length} of ${all} items in stores)`:''));
    const k=d.span,last=span(n-k,n),was=[['before that',span(n-2*k,n-k)],['a year ago',n>=d.year+k?span(n-k-d.year,n-d.year):null]],week=d.week,sign=v=>{const p=Math.round(v*100);return isFinite(v)?(p>0?'+':p<0?'\\u2212':'')+Math.abs(p)+'%':''};
    const cover=(at,of=rows)=>sum('stock',at,of)/Math.max(sum('sold',at,of),1e-9),lean=(at,of=rows)=>sum('forecast',at,of)/Math.max(sum('sold',at,of),1e-9)-1;
    const table=(head,body,go)=>{const t=make(make(box,'div',{className:'scroll'}),'table'),h=make(t,'tr');head.forEach(x=>make(h,'th',{},x));body.forEach((r,i)=>{const tr=make(t,'tr');r.forEach((v,j)=>{const td=make(tr,'td');if(go&&!j){const b=make(td,'button',{className:'go'},v);b.onclick=()=>go(i)}else td.textContent=v})})};
    if(rows.length){table([`Last ${k} ${week}s`,'Now',...was.filter(w=>w[1]).map(w=>w[0])],[['Sold',num(sum('sold',last)),...was.filter(w=>w[1]).map(w=>sign(sum('sold',last)/sum('sold',w[1])-1))],['Stock, on average',num(sum('stock',last)/k),...was.filter(w=>w[1]).map(w=>sign(sum('stock',last)/sum('stock',w[1])-1))],[`Stock, in ${week}s of sales`,cover(last).toFixed(1),...was.filter(w=>w[1]).map(w=>cover(w[1]).toFixed(1))],['Shelves empty',(100*empty(last)).toFixed(1)+'%',...was.filter(w=>w[1]).map(w=>(100*empty(w[1])).toFixed(1)+'%')],['Forecast, too high (+)',sign(lean(last)),...was.filter(w=>w[1]).map(w=>sign(lean(w[1])))]]);
      const total=name=>span(0,n).map(i=>Math.round(sum(name,[i])));charts.together(make(box,'div',{className:'chart in'}),{dates:d.dates,week,height:210,title:'Stock, sales and forecast of '+name,series:[{name:'In stock',as:'area',values:total('stock')},{name:'Sold',as:'ink',values:total('sold')},{name:'Forecast',as:'grey',values:total('forecast')}],shade:[]});
      const lab=make(make(box,'div',{className:'pick'}),'label',{},'Split by'),s=make(lab,'select');d.labels.forEach((l,i)=>{if(state.pick[i]==='')make(s,'option',{value:i},l.name)});s.value=state.by;s.onchange=()=>{state.by=+s.value;state.most=10;charts.explore(box,d)};
      const l=d.labels[state.by],groups={};rows.forEach(r=>(groups[l.of[r]]??=[]).push(r));const list=Object.entries(groups).map(([g,of])=>[+g,of,sum('sold',last,of)]).sort((a,b)=>b[2]-a[2]);
      table([l.name,'Sold','Change',`Stock, ${week}s`,'Empty','Forecast'],list.slice(0,state.most).map(([g,of,sold])=>[l.groups[g],num(sold),sign(sold/sum('sold',was[0][1],of)-1),cover(last,of).toFixed(1),(100*empty(last,of)).toFixed(0)+'%',sign(lean(last,of))]),i=>{state.pick[state.by]=list[i][0];state.by=finer(state.by);charts.explore(box,d)});
      if(list.length>state.most){const b=make(box,'button',{className:'go'},`Show all ${list.length}`);b.onclick=()=>{state.most=1e9;charts.explore(box,d)}}}
    else make(box,'p',{},'Nothing fits all of these.');
    if(state.pick.some(g=>g!=='')){const b=make(bar,'button',{className:'go'},'Clear');b.onclick=()=>{state.pick=d.labels.map(()=>'');charts.explore(box,d)}}}
};
"""

START = """
const draw=b=>{if(b.clientWidth&&b.dataset.chart!=null)charts[data[b.dataset.chart].kind](b,data[b.dataset.chart])},drawAll=()=>document.querySelectorAll('.chart').forEach(b=>{if(!b.closest('details')||b.closest('details').open)draw(b)});
document.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',()=>d.querySelectorAll('.chart').forEach(draw)));addEventListener('resize',drawAll);drawAll();
document.querySelectorAll('[data-look]').forEach(b=>b.onclick=()=>{const box=document.querySelector('.explore'),d=data[box.dataset.chart],want=JSON.parse(b.dataset.look),pick=d.labels.map(l=>{const g=l.groups.indexOf(want[l.name]);return g<0?'':g});box.state={pick,by:pick.findIndex(g=>g===''),most:10};const fold=box.closest('details');fold.open=true;draw(box);fold.scrollIntoView({behavior:'smooth'})});
"""

STYLE = """
:root{--grey:light-dark(#b3b3ae,#6a6a66);--grey2:light-dark(#85857f,#95958f);--wash2:light-dark(#257de03d,#338ced55)}
.key{font-size:13px;color:var(--quiet);margin:0 0 6px;line-height:1.7;display:flex;flex-wrap:wrap;gap:0 14px}.key span{white-space:nowrap}.key i,.tip i{display:inline-block;vertical-align:middle;margin:0 6px 2px 0;font-style:normal}
.l{width:18px;border-top:3px solid var(--blue)}.l.grey{border-color:var(--grey)}.l.grey2{border-color:var(--grey2)}.l.ink{border-color:var(--ink)}.l.dash{border-top:2px dashed var(--quiet)}.l.broken{border-top-style:dashed}.o{width:8px;height:8px;border-radius:50%;background:var(--blue)}.o.ink{background:var(--ink)}
.key .b,.tip .b{width:9px;height:13px;border-radius:2px;background:var(--wash2);border-top:2px solid var(--blue)}.b2{width:13px;height:10px;border-radius:2px;background:var(--blue)}.b2.grey{background:var(--grey)}.key .mark{width:13px;height:13px;border-radius:2px;background:var(--mark)}
.tip .row{display:flex;align-items:center;gap:2px}.tip em{font-style:normal;margin-left:auto;padding-left:14px;font-variant-numeric:tabular-nums;font-weight:600}
.pick{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:end;margin:8px 0}.pick label{font-size:13px;color:var(--quiet);display:grid;gap:2px}.pick select{font:inherit;font-size:14px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 8px;max-width:150px}
@media (max-width:480px){.more td:first-child,.more th{white-space:normal}.more th{line-height:1.25;vertical-align:bottom}}
.go{font:inherit;font-size:14px;color:var(--blue);background:none;border:0;padding:4px 0;cursor:pointer;text-align:left}.go:hover{text-decoration:underline}.go:focus-visible,.pick select:focus-visible{outline:2px solid var(--blue);border-radius:4px}
"""


def script(more=""):
    """Everything a page needs, with the charts of its own in `more`, as Object.assign(charts,{...})."""
    return HELPERS + CHARTS + more + START


def look(text, **where):
    """A button that opens the graphs at one place: look("Snacks", Family="Snacks")."""
    from json import dumps
    return f"<p><button class=go data-look='{escape(dumps(where), quote=True)}'>{escape(text)}</button></p>"
