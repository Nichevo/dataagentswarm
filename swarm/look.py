"""How the page looks, and the charts on it. They draw themselves in the browser, with nothing to install and nothing sent anywhere. The dashboard has files of its own."""
from pathlib import Path

DASHBOARD_STYLE, DASHBOARD_SCRIPT = (Path(__file__).with_name(f"dashboard.{kind}").read_text(encoding="utf-8") for kind in ("css", "js"))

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
th:first-child,td:first-child{text-align:left;padding-left:0;white-space:normal}td.words,th.words{text-align:left;white-space:normal;min-width:120px}
.chart{position:relative;margin:10px 0}.chart svg{display:block;width:100%}.chart text{fill:var(--quiet);font-size:12px}
.tip{position:absolute;pointer-events:none;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:4px 8px;font-size:13px;white-space:nowrap;box-shadow:0 2px 8px #0002}.tip b{display:block}
a{color:var(--blue)}a:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:4px}nav{display:flex;flex-wrap:wrap;gap:4px 20px;margin:0 0 16px;font-size:14px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}.card{display:flex;flex-direction:column;gap:2px;color:var(--ink);text-decoration:none;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.card:hover{border-color:var(--quiet)}.card b{color:var(--blue)}.card span{color:var(--quiet);font-size:14px}
pre{font:13px/1.5 ui-monospace,Consolas,monospace;margin:0;padding:8px 10px;background:var(--page);border-radius:8px}.flag{font-size:13px;font-weight:600;background:var(--mark);border-radius:6px;padding:1px 8px;margin-left:6px}.careful{background:var(--mark);border-radius:10px;padding:10px 14px}
@media (max-width:480px){.more{padding:0 14px 14px}th,td{padding-left:6px;font-size:13px}td.words,th.words{min-width:64px}}
"""

SCRIPT = """
const data=JSON.parse(document.getElementById('data').textContent),NS='http://www.w3.org/2000/svg';
const add=(p,tag,a,text)=>{const e=document.createElementNS(NS,tag);for(const k in a)e.setAttribute(k,a[k]);if(text!=null)e.textContent=text;p.appendChild(e);return e};
const short=v=>Math.abs(v)>=1e6?+(v/1e6).toPrecision(3)+'M':Math.abs(v)>=1e4?+(v/1e3).toPrecision(3)+'K':(+v.toPrecision(3)).toLocaleString('en');
const day=t=>new Date(t).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
function draw(box,d=data[box.dataset.chart]){                      // `ago`, the same dates a year before, is only there on the dashboard
  const W=box.clientWidth,H=190,L=46,R=10,T=10,B=24;if(!W)return;box.textContent='';
  const [down,up]=(d.off||[0,0]).map(k=>k*d.ahead.reduce((s,p)=>s+Math.abs(p[1]),0)/(d.ahead.length||1));      // the range is as wide in each step
  const all=[...d.real,...d.ahead],t=all.map(p=>Date.parse(p[0])),high=Math.max(...d.real.map(p=>p[1]),...d.ahead.map(p=>p[1]+up),...(d.ago||[]).map(p=>p[1]),1e-9),ten=10**Math.floor(Math.log10(high)),step=[.2,.5,1,2,5].map(k=>k*ten).find(k=>high/k<=4.2),top=high*1.05;
  const x=v=>L+(v-t[0])/(t[t.length-1]-t[0]||1)*(W-L-R),y=v=>H-B-Math.max(v,0)/top*(H-T-B);
  const s=add(box,'svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':d.title});
  const path=(ps,f)=>ps.map((p,i)=>(i?'L':'M')+x(Date.parse(p[0])).toFixed(1)+' '+y(f(p[1])).toFixed(1)).join('');
  if(d.mark)add(s,'rect',{x:x(Date.parse(d.mark[0])),y:T,width:Math.max(x(Date.parse(d.mark[1]))-x(Date.parse(d.mark[0])),4),height:H-T-B,fill:'var(--mark)'});
  for(let v=0;v<=high;v+=step){add(s,'line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:'var(--line)'});add(s,'text',{x:L-6,y:y(v)+4,'text-anchor':'end'},short(v))}
  const years=[];for(let q=new Date(t[0]);q<=t[t.length-1];q=new Date(Date.UTC(q.getUTCFullYear(),q.getUTCMonth()+(W<460?6:3),1)))years.push(q);
  years.forEach((q,i)=>{if(x(+q)>L-1&&x(+q)<W-60||i==0)add(s,'text',{x:Math.max(x(+q),L),y:H-6},q.toLocaleDateString('en-GB',{month:'short',year:'2-digit',timeZone:'UTC'}))});
  if(d.ago&&d.ago.length)add(s,'path',{d:path(d.ago,v=>v),fill:'none',stroke:'var(--ago)','stroke-width':2,'stroke-linejoin':'round'});
  if(d.ahead.length){const last=d.real[d.real.length-1],f=[last,...d.ahead];
    add(s,'path',{d:path(f.map((p,i)=>[p[0],p[1]+(i&&up)]),v=>v)+path(f.map((p,i)=>[p[0],p[1]-(i&&down)]).reverse(),v=>v).replace('M','L')+'Z',fill:'var(--wash)'});
    add(s,'path',{d:path(f,v=>v),fill:'none',stroke:'var(--blue)','stroke-width':2,'stroke-dasharray':'5 4'})}
  add(s,'path',{d:path(d.real,v=>v),fill:'none',stroke:'var(--blue)','stroke-width':2,'stroke-linejoin':'round'});
  const line=add(s,'line',{y1:T,y2:H-B,stroke:'var(--quiet)',visibility:'hidden'}),dot=add(s,'circle',{r:4,fill:'var(--blue)',stroke:'var(--card)','stroke-width':2,visibility:'hidden'});
  const tip=document.createElement('div');tip.className='tip';tip.hidden=true;box.appendChild(tip);
  const show=e=>{const px=e.clientX-box.getBoundingClientRect().left;let i=0;t.forEach((v,k)=>{if(Math.abs(x(v)-px)<Math.abs(x(t[i])-px))i=k});
    const at=x(t[i]);line.setAttribute('x1',at);line.setAttribute('x2',at);dot.setAttribute('cx',at);dot.setAttribute('cy',y(all[i][1]));line.removeAttribute('visibility');dot.removeAttribute('visibility');
    tip.textContent='';const b=document.createElement('b');b.textContent=short(all[i][1])+(i>=d.real.length?' forecast':'');tip.append(b,day(t[i]));
    const ago=(d.ago||[]).find(p=>p[0]==all[i][0]);if(ago)tip.append(document.createElement('br'),'a year before: '+short(ago[1]));tip.hidden=false;tip.style.top='4px';tip.style.left=Math.min(Math.max(at+8,0),W-tip.offsetWidth-4)+'px'};
  box.onpointermove=box.onpointerdown=show;box.onpointerleave=()=>{tip.hidden=true;line.setAttribute('visibility','hidden');dot.setAttribute('visibility','hidden')};
}
const drawAll=()=>document.querySelectorAll('.chart[data-chart]').forEach(b=>{if(b.closest('details').open)draw(b)});
document.querySelectorAll('details').forEach(d=>d.addEventListener('toggle',()=>d.querySelectorAll('.chart').forEach(b=>draw(b))));addEventListener('resize',drawAll);drawAll();
"""
