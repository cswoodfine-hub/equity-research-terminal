// The Financials tab's arithmetic and words. Nothing here draws or touches the page.
export const MINUS='\u2212',DASH='\u2014';
export const SIGN={USD:'$',EUR:'\u20ac',GBP:'\u00a3',CHF:'CHF ',DKK:'DKK '};
export const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
export const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const has=v=>v!==null&&v!==undefined&&!Number.isNaN(v);
export const fix=(v,p)=>has(v)?(Number(v.toFixed(p))<0?MINUS:'')+Math.abs(v).toLocaleString('en-GB',{minimumFractionDigits:p,maximumFractionDigits:p}):DASH;
export const pct=(v,p=1,sign=false)=>has(v)?(sign&&v>0?'+':'')+fix(v*100,p)+'%':DASH;
/* money at its own scale: [figure, unit] */
export const scale=v=>!has(v)?[DASH,'']:Math.abs(v)>=1e9?[fix(v/1e9,1),'bn']:Math.abs(v)>=1e6?[fix(v/1e6,Math.abs(v)<1e7?1:0),'mm']:v===0?['0','']:[fix(v/1e6,2),'mm'];
export const cash=(v,c,sign=false)=>{if(!has(v))return DASH;const [a,u]=scale(Math.abs(v));return (v<0?MINUS:sign?'+':'')+(SIGN[c]??c+' ')+a+u};
export const day=iso=>{const [y,m,d]=iso.split('-');return `${+d} ${MON[m-1]} ${y}`};
export const dm=iso=>{const [,m,d]=iso.split('-');return `${+d} ${MON[m-1]}`};
export const my=iso=>{const [y,m]=iso.split('-');return `${MON[m-1]} ${y}`};
export const mys=iso=>{const [y,m]=iso.split('-');return `${MON[m-1]} ${y.slice(2)}`};
export const daysOf=iso=>Date.parse(iso+'T00:00:00Z')/864e5;
export const near=(a,b,within=8)=>Math.abs(daysOf(a)-daysOf(b))<=within;
export const tone=v=>!has(v)||v===0?'':v>0?'up':'down';
export const ord=n=>n+(n%100>10&&n%100<14?'th':['th','st','nd','rd'][n%10]||'th');
/* The change on a year. A loss has no growth rate: it widens, narrows, or turns. */
export function change(now,was,better=1){
  if(!has(now)||!has(was)||was===0)return null;
  if(now<0&&was<0){const r=now/was;return {t:r>=2?`loss ${fix(r,1)}\u00d7 last year's`:r>1?`loss ${pct(r-1,0)} wider`:`loss ${pct(1-r,0)} smaller`,c:r>1?'down':'up'}}
  if(now<0)return {t:'from a profit',c:'down'};
  if(was<0)return {t:'from a loss',c:'up'};
  const g=now/was-1;return {t:(g>9?fix(now/was,0)+'\u00d7':pct(g,Math.abs(g)<1?1:0,true)),c:better?tone(g*better):''};
}
/* The basis in hand: its periods, the series behind them, and a statement line on that axis. */
export function axisOf(d,basis){
  const b=d[basis]; if(!b)return null;
  // Opening periods with neither sales nor a result say nothing on their own.
  const full=e=>b.s.some(r=>near(r.period_end,e)&&(has(r.revenue)||has(r.net)));let inc=b.st.income.p;const k0=inc.findIndex(p=>full(p[1]));if(k0>0)inc=inc.slice(k0);
  const bal=b.st.balance.p,src=inc.length>=bal.length||inc.length>1?inc:bal;
  const ends=src.map(p=>p[1]),labels=src.map(p=>p[0]);
  const at=e=>ends.findIndex(x=>near(x,e));
  const place=(ps,vs)=>{const out=ends.map(()=>null);ps.forEach((p,i)=>{const k=at(p[1]);if(k>=0)out[k]=vs[i]});return out};
  const lines={};
  for(const k of ['income','balance','cashflow']){const S=b.st[k];lines[k]=S.l.map(l=>({k:l[0],n:l[1],u:l[2],role:l[3],v:place(S.p,l[4]),d:place(S.p,l[5]),note:l[6]}))}
  const base={};for(const k in lines)base[k]=place(b.st[k].p,b.st[k].base||[]);
  const names={};for(const k in lines)names[k]=place(b.st[k].p,b.st[k].p.map(p=>p[0]));
  const s=ends.map(e=>b.s.find(r=>near(r.period_end,e))||{});
  const ago=ends.map(e=>ends.findIndex(x=>Math.abs(daysOf(e)-daysOf(x)-365)<=9));
  const file=ends.map(e=>{const k=Object.keys(b.f).find(x=>near(x,e));return k?b.f[k]:null});
  const get=(st,key)=>(lines[st].find(l=>l.k===key)||{}).v||ends.map(()=>null);
  // One meaning of cash on the whole page: what the terminal counts as cash, which takes in the investments a company can sell.
  const I=d.cash?.inputs||{},use=(I.cash_lines||['CashAndEquivalents','ShortTermInvestments']).map(k=>k==='MarketableSecuritiesNoncurrent'?'LongTermInvestments':k),L=ends.length-1;
  const val=(k,i)=>(lines.balance.find(l=>l.k===k)||{v:[]}).v[i],same=has(I.cash)&&near(I.balance_sheet_as_of||'1900-01-01',ends[L]||'2000-01-01');
  let liquid=ends.map((_,i)=>has(val('CashAndEquivalents',i))?use.reduce((t,k)=>t+(val(k,i)||0),0):null);
  if(same&&Math.abs(liquid[L]-I.cash)>1e6)liquid=liquid.map((v,i)=>i===L?I.cash:null);
  const debt=ends.map((_,i)=>val('TotalDebt',i)??null),nd=ends.map((_,i)=>has(liquid[i])&&has(debt[i])?debt[i]-liquid[i]:null);
  const row=lines.balance.find(l=>l.k==='NetDebt');if(row){row.v=nd;row.d=nd.map(()=>1);row.note='Total debt less cash and the investments the company can sell'}
  return {basis,liquid,debt,nd,ends,labels,lines,base,names,s,ago,file,get,n:ends.length,last:ends.length-1};
}
export const pick=(ax,k)=>ax.s.map(r=>has(r[k])?r[k]:null);
export const over=(a,b)=>a.map((v,i)=>has(v)&&b[i]>0?v/b[i]:null);
export const yoy=(ax,v,i=ax.last)=>ax.ago[i]>=0?v[ax.ago[i]]:null;

/** What a product block sits beside: the period of the statements it covers, or -1. A year's
    products carry no end date, so a year is matched on its name. */
export function periodOf(P,ax){
  if(!ax)return -1;
  if(P.end)return ax.ends.findIndex(e=>near(e,P.end));
  const named=ax.labels.indexOf(P.label);
  return named>=0?named:ax.ends.findIndex(e=>new Date((daysOf(e)-10)*864e5).toISOString().slice(2,4)===P.label.slice(-2));
}
/** The change in the result, one line at a time. The parts add to the change exactly: the last
    is whatever the filed lines leave. */
export function bridge(ax){
  const L=ax?ax.last:0,G=ax?ax.ago[L]:-1;
  if(!ax||G<0||!has(ax.s[L].net)||!has(ax.s[G].net))return null;
  const a=ax.s[L],b=ax.s[G],parts=[];
  const put=(n,k,s)=>{const x=a[k],y=b[k];if((!has(x)&&!has(y))||(!x&&!y))return;parts.push({n,k,x:x||0,y:y||0,add:s*((x||0)-(y||0))})};
  put('Revenue','revenue',1);put('Cost of sales','cogs',-1);put('R&D','rd',-1);put('SG&A','sga',-1);
  const split=has(a.opex_other)&&has(b.opex_other)?'opex_other':has(a.pretax_other)&&has(b.pretax_other)?'pretax_other':null;
  if(split)put(split==='opex_other'?'Other operating':'Other costs',split,-1);
  const rest=(a.net-b.net)-parts.reduce((z,r)=>z+r.add,0);
  if(Math.abs(rest)>1e3)parts.push(split&&has(a.other)&&has(b.other)
    ?{n:split==='opex_other'?'Interest, tax':'Tax, other',k:'other',x:a.other,y:b.other,add:rest,t:split==='opex_other'?'Everything between operating income and net income: interest, investments, other items and tax':'Tax and anything after it'}
    :{n:'Everything else',add:rest,t:'What the filed lines above do not explain'});
  return {now:a,was:b,label:ax.labels[L],before:ax.labels[G],parts,add:a.net-b.net};
}
